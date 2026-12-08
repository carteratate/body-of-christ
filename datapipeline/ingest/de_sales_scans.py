"""St. Francis de Sales's works read from scanned editions of Mackey's *Library of St.
Francis de Sales* (corpus-cleanup 5.6c): one PR per work.

Each work is read from 1.2f's frozen OCR text, `ocr/texts/<work>.json`, which its config
(`ocr/works/<work>.json`) cleans from the edition's Internet Archive scan. The translator's
preface and the page-foot notes are left out (rule G): the clean-up keeps the notes apart,
and the marks that call them (*, †, ‡, § and the OCR's readings of them) are taken off here
(`teresa_scans.strip_marks`). Every passage carries the scanned-text label (`ocr.label`).

*The Catholic Controversy* (vol. III, 3rd ed., 1909) is the Saint's General Introduction,
then three Parts: I, Mission (13 chapters); II, the Rule of Faith (an introduction and eight
Articles of chapters); III, Church Doctrines and Institutions (an introduction and two
Articles, the second with its own introduction; the work ends unfinished in it). A section
is the General Introduction, a Part's or an Article's introduction, or a chapter. The
headings stand as printed: "PART I." and its title ("Mission.", in black letter) level 1,
"ARTICLE I." and its title (one line or two) level 2, "INTRODUCTION." and "CHAPTER I." with
its title level 2 under a Part and level 3 under an Article; each goes into the first
section under it. A chapter with no text (II, III, XVI, a blank sheet) has no section.
"""
from __future__ import annotations

import os
import re
import sys
from dataclasses import dataclass, field

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from headings import mark, paragraphs, with_headings  # noqa: E402
from identity import PIECE_MARK, anchor as make_anchor  # noqa: E402
from ingest.pieces import piece_reference  # noqa: E402
from ingest.common import split_display_passage  # noqa: E402
from ingest.teresa_scans import MAX_CHARS, _capitals, _numeral, roman, strip_marks  # noqa: E402
from ingest.teresa_scans import _title as teresa_title  # noqa: E402
from ingest.thml_doc import _clip as clip_label  # noqa: E402
from model import Document, Passage  # noqa: E402
from normalize.text import clean_text  # noqa: E402
from ocr.fixes import read_text  # noqa: E402
from ocr.label import label_passage  # noqa: E402
from registry import ANCHOR_SCHEME, resolve_document_id  # noqa: E402

# Registered under `medieval` until 5.1b.4 renames it; published as `theologians`.
SOURCE = "medieval"
AUTHOR = "Francis de Sales"


@dataclass(frozen=True)
class Work:
    work: str            # the OCR work (`ocr/works/<work>.json`)
    scan: str            # the Internet Archive item
    slug: str            # the source key's last part and the anchors' first
    title: str           # as its rights-inventory row names it
    year: int
    genre: str
    source: str          # the document's `source` line
    date_display: str | None = None


CATHOLIC_CONTROVERSY = Work(
    "mackey-catholic-controversy", "catholiccontrove00sain", "catholic-controversy",
    "The Catholic Controversy", 1595, "treatise",
    "H. B. Mackey, The Catholic Controversy, Library of St. Francis de Sales III, 3rd ed. "
    "(London: Burns & Oates, 1909), Internet Archive scan, OCR checked against the page "
    "images (1.2f)",
    date_display="1595 to 1596")
WORKS = (CATHOLIC_CONTROVERSY,)

_INTRO = re.compile(r"^AUTHOR'S GENERAL INTRODUCTION\.?$")
_PART = re.compile(r"^PART ([IVX]+)\.$")
_ARTICLE = re.compile(r"^ARTICLE ([IVX]+)\.$")
_CHAPTER = re.compile(r"^CHAPTER ([IVXL]+)\.$")
_INTRODUCTION = re.compile(r"^INTRODUCTION\.$")
# The translator's own paragraph set in the text, in square brackets ("[This title is at the
# top of a blank sheet … Tr.]", p. 216): his, so left out with his preface (rule G).
_TRANSLATORS = re.compile(r"^\[.*\bTr\.\]$", re.S)


def _title_line(text: str) -> bool:
    """A line of a title set in capitals, not the next heading."""
    return _capitals(text) and not any(r.match(text) for r in (
        _PART, _ARTICLE, _CHAPTER, _INTRODUCTION, _INTRO))


def _plain(text: str) -> str:
    """A heading as the reader sees it, its call marks off."""
    return strip_marks(text).strip()


def _title(text: str) -> str:
    """A title for the reader's label: one set in capitals in title case, as Teresa's are."""
    if not _capitals(text):
        return text.rstrip(".")
    # Title-cased whole, its italic "(continued)" kept small ("Second Mark (continued). The True").
    out = re.sub(r"\(Continued(\.?)\)", r"(continued\1)", teresa_title(text.upper()))
    # A sentence opening after "(continued.)" is capitalized as after a full stop.
    out = re.sub(r"(\.\)\s+)([a-z])", lambda m: m.group(1) + m.group(2).upper(), out)
    return out.rstrip(".")


@dataclass
class _Para:
    text: str
    page: str
    source: str = ""     # the id of the checked passage it comes from
    # The passages a paragraph runs on into (`continues`), and their pages.
    also: list[str] = field(default_factory=list)
    more_pages: list[str] = field(default_factory=list)

    def from_passage(self, passage_id: str) -> bool:
        return passage_id == self.source or passage_id in self.also


@dataclass
class _Section:
    key: str
    label: str
    short: str = ""      # the citation ("Part II, Introduction", "Part I, Chapter IV")
    paragraphs: list[str] = field(default_factory=list)
    sources: list[_Para] = field(default_factory=list)
    heads: dict[str, int] = field(default_factory=dict)
    pages: list[str] = field(default_factory=list)

    def add(self, para: _Para, text: str, level: int | None = None) -> None:
        self.paragraphs.append(text)
        self.sources.append(para)
        if level:
            self.heads[text] = level
        for page in [para.page, *para.more_pages]:
            if page not in self.pages:
                self.pages.append(page)


# Words printed with a hyphen that the page broke at it ("guess-" / "work", p. 160).
_HYPHENATED = frozenset({"guess-work"})


def _join(paragraph: str, rest: str) -> str:
    """A paragraph and its continuation in the next passage; a word the printer broke
    across them ("touch-" / "stone") is joined whole."""
    m = re.search(r"(\w+)-$", paragraph)
    if m and rest[:1].islower():
        word = m.group(1) + "-" + re.match(r"\w*", rest).group()
        return paragraph + rest if word.lower() in _HYPHENATED else paragraph[:-1] + rest
    return f"{paragraph} {rest}"


def read_paragraphs(data: dict) -> list[_Para]:
    """The work's paragraphs in order; a passage that opens inside the paragraph before it
    (`continues`) is joined to it."""
    out: list[_Para] = []
    for p in data["passages"]:
        for k, q in enumerate(t.strip() for t in p["text"].split("\n\n")):
            if not q:
                continue
            if k == 0 and p.get("continues") and out:
                out[-1].text = _join(out[-1].text, q)
                out[-1].also.append(p.get("id", ""))
                out[-1].more_pages += [pg for pg in p["pages"] if pg != out[-1].page]
                continue
            out.append(_Para(q, p["pages"][0], p.get("id", ""),
                             more_pages=list(p["pages"][1:])))
    return out


def sections(work: Work, data: dict, paras: list[_Para] | None = None,
             dropped: list[_Para] | None = None) -> list[_Section]:
    """The work's sections; `dropped`, where given, gets each paragraph left out."""
    paras = paras if paras is not None else read_paragraphs(data)
    dropped = dropped if dropped is not None else []
    out: list[_Section] = []
    held: list[tuple[_Para, str, int]] = []      # headings waiting for their section
    part = article = 0
    names = {"part": "", "article": ""}
    k = 0

    def open_section(key: str, label: str, short: str = "") -> _Section:
        section = _Section(key, label, short or label.split(":")[0])
        for p, text, level in held:
            section.add(p, text, level)
        held.clear()
        out.append(section)
        return section

    while k < len(paras):
        para = paras[k]
        text = _plain(para.text)
        nxt = _plain(paras[k + 1].text) if k + 1 < len(paras) else ""
        if _TRANSLATORS.match(text):
            dropped.append(para)
        elif _INTRO.match(text):
            open_section("introduction", "Author's General Introduction").add(para, text, 1)
        elif m := _PART.match(text):
            part, article = roman(m.group(1)), 0
            names["part"] = _title(nxt)
            held += [(para, text, 1), (paras[k + 1], nxt, 1)]
            k += 1
        elif m := _ARTICLE.match(text):
            article = roman(m.group(1))
            names["article"] = _title(nxt)
            held.append((para, text, 2))
            # Its title, in one line or two (a short title, then a long one), in capitals.
            while k + 1 < len(paras) and _title_line(_plain(paras[k + 1].text)):
                k += 1
                held.append((paras[k], _plain(paras[k].text), 2))
        elif _INTRODUCTION.match(text):
            # A Part's introduction, or an Article's (Part III, Article II, Purgatory).
            if article:
                where = f"Part {_numeral(part)}, Article {_numeral(article)}"
                section = open_section(f"part-{part}/article-{article}/introduction",
                                       f"{where}: {names['article']}, Introduction",
                                       f"{where}, Introduction")
            else:
                section = open_section(f"part-{part}/introduction",
                                       f"Part {_numeral(part)}: {names['part']}, Introduction",
                                       f"Part {_numeral(part)}, Introduction")
            section.add(para, text, 3 if article else 2)
        elif m := _CHAPTER.match(text):
            n = roman(m.group(1))
            where = (f"part-{part}/article-{article}" if article else f"part-{part}")
            prefix = (f"Part {_numeral(part)}, Article {_numeral(article)}" if article
                      else f"Part {_numeral(part)}")
            section = open_section(f"{where}/chapter-{n}",
                                   f"{prefix}, Chapter {_numeral(n)}: {_title(nxt)}")
            # Under a Part, level 2; under an Article, level 3.
            section.add(para, text, 3 if article else 2)
            section.add(paras[k + 1], nxt, 3 if article else 2)
            k += 1
        else:
            if held:
                # Every Article opens on an introduction or a chapter.
                raise ValueError(f"{work.title}: text under a heading with no section: "
                                 f"{para.text[:60]!r}")
            if not out:
                raise ValueError(f"{work.title}: text before the General Introduction")
            out[-1].add(para, strip_note_calls(para.text))
        k += 1
    if held:
        raise ValueError(f"{work.title}: headings with no text after them")
    # A chapter with no text: its heading stands over a blank sheet in the Saint's
    # manuscript (Part II, Article III, Chapter XVI; the translator's bracketed line says
    # so and is left out), so it has no section.
    kept = [s for s in out if any(q not in s.heads for q in s.paragraphs)]
    dropped += [p for s in out if s not in kept for p in s.sources]
    return kept


# The OCR's readings of the note calls beyond `strip_marks`' marks: a lone "t", "f" or "J"
# for a dagger after a word ("Augustine t reckon", "Carthage J (at which"), and a run of
# three apostrophes for an asterisk ("the Scripture: ''' whence").
# Also one set close after a word's punctuation ("Christ.X My", "yourselves.J") or before a
# closing bracket ("Council f), the book").
# One alone after a sentence's end that closes the paragraph ("confusion. J"), and a "J"
# read into the word it follows ("Vincent of LerinsJ also"), which no word ends in.
_LETTER_CALL = re.compile(r"(?<=[\w.,;:!?\"'’”)])\s[tfJ](?=\s)|(?<=[.,;:!?])[XJtf](?=\s|$)"
                          r"|\s[tfJ](?=\))|(?<=[.!?])\s[JXtf]$|(?<=[a-z])J(?=[\s.,;:]|$)")
_QUOTE_CALL = re.compile(r"\s?'{3}")


# A section sign before a number cites a section ("Institutions (c. 5, § 10)"): not a call.
_SECTION_SIGN = re.compile(r"§(?=\s?\d)")


def strip_note_calls(text: str) -> str:
    text = _SECTION_SIGN.sub("\x00", text)
    return strip_marks(_QUOTE_CALL.sub("", _LETTER_CALL.sub("", text))).replace("\x00", "§")


def _packed(paragraphs: list[str], heads: frozenset[str]) -> list[tuple[int, str]]:
    """Teresa's packing (`teresa_scans._pieces`), but headings never stand alone: those
    ending a piece go on with the text under them, all of them."""
    out: list[tuple[int, str]] = []
    current: list[str] = []
    first = 0
    for i, para in enumerate(paragraphs):
        if current and len("\n\n".join(current + [para])) > MAX_CHARS:
            held = []
            while current and current[-1] in heads:
                held.insert(0, current.pop())
            if current:
                out.append((first, "\n\n".join(current)))
            current, first = held, i - len(held)
        if not current:
            first = i
        current.append(para)
    if current:
        out.append((first, "\n\n".join(current)))
    pieces: list[tuple[int, str]] = []
    for first, text in out:
        pieces += [(first, t) for t in split_display_passage(text, MAX_CHARS)]
    return pieces


def source_key(work: Work) -> str:
    return f"theologians/{work.scan}/{work.slug}"


def build_document(work: Work, data: dict | None = None) -> Document:
    data = data if data is not None else read_text(work.work)
    did = resolve_document_id(SOURCE, source_key(work), (SOURCE, work.slug))
    passages: list[Passage] = []
    for section in sections(work, data):
        chapter_key = make_anchor(work.slug, *section.key.split("/"))
        heads = {clean_text(t).strip(): level for t, level in section.heads.items()}
        pieces = _packed(section.paragraphs, frozenset(section.heads))
        label = clip_label(section.label)
        seen: dict[int, int] = {}
        for k, (first, body) in enumerate(pieces, 1):
            seen[first] = seen.get(first, 0) + 1
            anchor = chapter_key if k == 1 else (
                f"{chapter_key}{PIECE_MARK}p{first + 1}"
                + (f"-{seen[first]}" if seen[first] > 1 else ""))
            content = "\n\n".join(clean_text(q) for q in body.split("\n\n"))
            # The General Introduction's heading repeats its label (H8).
            marks = [mark(a, b, level=heads[content[a:b]],
                          chapter_title=section.key == "introduction"
                          and heads[content[a:b]] == 1)
                     for a, b in paragraphs(content) if content[a:b] in heads]
            passage = Passage(
                content=content,
                reference=piece_reference(f"{work.title}, {section.short}",
                                          None, None, k, len(pieces)),
                anchor=anchor, chapter_key=chapter_key, chapter_label=label,
                position=len(passages), unit_label=None,
                metadata=with_headings({"pages": section.pages}, marks))
            passages.append(label_passage(passage, data["metadata"]["scan_id"]))
    return Document(
        id=did, collection=SOURCE, title=work.title, author=AUTHOR, year=work.year,
        metadata={"source": work.source, "source_key": source_key(work),
                  "source_file": f"../theologians/{work.scan}/",
                  "url": f"https://archive.org/details/{work.scan}",
                  "genre": work.genre, "anchor_scheme": ANCHOR_SCHEME},
        passages=passages, date_display=work.date_display)


def reader_view(data: dict, passage_id: str) -> list[tuple[str, str]]:
    """A checked passage as the build sets it, for the check page (1.2f)."""
    work = next(w for w in WORKS if w.work == data["work"])
    paras = read_paragraphs(data)
    order = {id(p): k for k, p in enumerate(paras)}
    out = []
    dropped: list[_Para] = []
    for section in sections(work, data, paras, dropped):
        for para, text in zip(section.sources, section.paragraphs):
            if para.from_passage(passage_id):
                role = "heading" if text in section.heads else "text"
                out.append((order[id(para)], clean_text(text), role))
    out += [(order[id(p)], clean_text(p.text), "dropped") for p in dropped
            if p.from_passage(passage_id)]
    return [(text, role) for _, text, role in sorted(out, key=lambda e: e[0])]


def build_documents() -> list[Document]:
    return [build_document(w) for w in WORKS]
