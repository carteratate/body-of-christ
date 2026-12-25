"""Louis of Granada's *The Sinner's Guide*, read from the Noonan translation ("a new and
revised translation by a Father of the same Order", Boston: T. B. Noonan & Co., 1885;
corpus-cleanup 5.6c). The translator's Introduction says this edition is "revised,
rearranged, and, where it seemed opportune, also abridged", and its credit says so.

The work is read from 1.2f's frozen OCR text, `ocr/texts/<work>.json`, which its config
(`ocr/works/<work>.json`) cleans from the edition's Internet Archive scan. Gregory XIII's brief
to the author, the translator's Introduction, the contents and the page-foot notes are left
out (rule G; Carter, 8 Dec 2026): the clean-up keeps the notes apart, and the marks that call
them are taken off here (`strip_calls`). Every passage carries the scanned-text label
(`ocr.label`).

The book's title over Chapter I ("THE SINNER'S GUIDE.") is left out. Then come forty-eight
chapters, each "CHAPTER I." and its title, printed in capitals ("THE FIRST MOTIVE WHICH
OBLIGES US TO PRACTISE VIRTUE AND TO SERVE GOD: …"): the reader shows "Chapter I" (level 1)
and the title in title case, as Teresa's are (level 2). Some chapters are divided into
sections, each opening with its heading, printed as two lines ("SECTION I." and, in italics,
"General Remedies."): the reader shows "Section I: General Remedies", a level-3 heading
inside the chapter. A section of the reader is a chapter.

Quotation marks are printed curly (“ ” and ‘ ’), so closing them up to their words needs no
reading of context: an opening mark takes the space after it off, a closing mark the space
before it.
"""
from __future__ import annotations

import os
import re
import sys
from dataclasses import dataclass, field

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from headings import mark, paragraphs, with_headings  # noqa: E402
from identity import PIECE_MARK, anchor as make_anchor  # noqa: E402
from ingest.common import split_display_passage  # noqa: E402
from ingest.pieces import piece_reference  # noqa: E402
from ingest.teresa_scans import _MARKS, MAX_CHARS, _mark, _title  # noqa: E402
from ingest.thml_doc import _clip as clip_label  # noqa: E402
from model import Document, Passage  # noqa: E402
from normalize.roman import from_roman, to_roman  # noqa: E402
from normalize.text import clean_text  # noqa: E402
from ocr.fixes import read_text  # noqa: E402
from ocr.label import label_passage  # noqa: E402
from registry import ANCHOR_SCHEME, resolve_document_id  # noqa: E402

# Registered under `medieval` until 5.1b.4 renames it; published as `theologians`.
SOURCE = "medieval"
AUTHOR = "Louis of Granada"

WORK = "noonan-granada-sinners-guide"
SCAN = "sinnersguide00luis"
SLUG = "sinners-guide"
TITLE = "The Sinner's Guide"
YEAR = 1556
GENRE = "treatise"
CHAPTERS = 48
SOURCE_LINE = ("The Sinner's Guide, by Ven. Louis of Granada, O.P., a new and revised translation "
               "by a Father of the same Order, abridged (Boston: T. B. Noonan & Co., 1885), "
               "Internet Archive scan, OCR checked against the page images (1.2f)")

_BOOK_TITLE = re.compile(r"^THE SINNER[’']S GUIDE\.?$")
_CHAPTER = re.compile(r"^CHAPTER ([IVXL]+)\.?$")
_SECTION = re.compile(r"^SECTION ([IVX]+)\.?$", re.IGNORECASE)

# A note call: figures set close after a word or its punctuation ("world,1"). The book calls
# its notes with marks (*, †), which `_MARKS` takes off.
_CALL = re.compile(r"(?<=[A-Za-z.,;:!?’”)\]])\d{1,2}(?=[\s.,;:!?’”)\]]|$)")


def strip_calls(text: str) -> str:
    text = _CALL.sub("", text)
    return re.sub(r"[ ]{2,}", " ", _MARKS.sub(_mark, text)).strip()


def _close_up(text: str) -> str:
    """The print's spacing: a dash closed up, and each curly quotation mark closed up to the
    words it encloses."""
    text = re.sub(r"[ ]*—[ ]*", "—", text)
    text = re.sub(r"([“‘])[ ]+", r"\1", text)
    text = re.sub(r"[ ]+”", "”", text)
    # A closing single mark before punctuation or a space; an apostrophe opening a word
    # ("’tis") keeps its space.
    return re.sub(r"[ ]+’(?=[\s;,.:!?”]|$)", "’", text)


def _text(para_text: str) -> str:
    return _close_up(strip_calls(para_text))


@dataclass
class _Para:
    text: str
    pages: list[str]
    source: str
    also: list[str] = field(default_factory=list)

    def from_passage(self, passage_id: str) -> bool:
        return passage_id == self.source or passage_id in self.also


@dataclass
class _Section:
    key: str
    label: str
    short: str
    paragraphs: list[str] = field(default_factory=list)
    heads: dict[str, int] = field(default_factory=dict)
    pages: list[str] = field(default_factory=list)

    def add(self, para: _Para, text: str, level: int | None = None) -> None:
        self.paragraphs.append(text)
        if level:
            self.heads[text] = level
        for page in para.pages:
            if page and page not in self.pages:
                self.pages.append(page)


# Words the printer broke at a real hyphen across two passages, kept hyphenated.
_HYPHENATED = frozenset({"breast-plates", "death-bed", "vain-glory"})


def _join(paragraph: str, rest: str) -> str:
    """A paragraph and its continuation in the next passage; a word the printer broke
    across them is joined whole."""
    if (re.search(r"[a-z]-$", paragraph) and rest[:1].islower()
            or re.search(r"[A-Z]-$", paragraph) and rest[:2].isupper()):
        word = (re.search(r"[A-Za-z]+-$", paragraph).group().lower()
                + re.match(r"[A-Za-z]+", rest).group().lower())
        if word in _HYPHENATED:
            return paragraph + rest
        return paragraph[:-1] + rest
    return f"{paragraph} {rest}"


def read_paragraphs(data: dict) -> list[_Para]:
    """The work's paragraphs in order; a passage that opens inside the paragraph before it
    (`continues`) is joined to it. A passage left empty has none."""
    out: list[_Para] = []
    for p in data["passages"]:
        for k, q in enumerate(t.strip() for t in p["text"].split("\n\n")):
            if not q:
                continue
            if k == 0 and p.get("continues") and out:
                out[-1].text = _join(out[-1].text, q)
                out[-1].also.append(p["id"])
                out[-1].pages += [pg for pg in p["pages"] if pg not in out[-1].pages]
                continue
            out.append(_Para(q, list(p["pages"]), p["id"]))
    return out


def _section_heading(number: int, title: str) -> str:
    """A section's heading as the reader shows it: the print's two lines, "SECTION I." and
    its title in italics ("General Remedies."), as one ("Section I: General Remedies")."""
    title = _text(title).rstrip(".")
    return f"Section {to_roman(number)}: {_title(title) if title.isupper() else title}"


def sections(data: dict, trace: list[tuple[_Para, str, str]] | None = None,
             chapters: int = CHAPTERS) -> list[_Section]:
    """The chapters, in order. `trace`, where given, gets each paragraph as the build sets
    it: (the paragraph read, its text, its role: text, heading or dropped)."""
    paras = read_paragraphs(data)
    trace = trace if trace is not None else []
    out: list[_Section] = []
    chapter = 0
    section_no = 0
    k = 0
    while k < len(paras):
        para = paras[k]
        plain = strip_calls(para.text)
        if _BOOK_TITLE.match(plain) and not out:
            trace.append((para, para.text, "dropped"))
        elif m := _CHAPTER.match(plain):
            if from_roman(m.group(1)) != chapter + 1 or k + 1 >= len(paras):
                raise ValueError(f"{TITLE}: {plain!r} after chapter {chapter}")
            chapter += 1
            section_no = 0
            raw = _text(paras[k + 1].text)
            title = (_title(raw) if raw.isupper() else raw).rstrip(".")
            where = f"Chapter {to_roman(chapter)}"
            section = _Section(f"chapter-{chapter}", f"{where}: {title}", where)
            out.append(section)
            section.add(para, where, 1)
            section.add(paras[k + 1], title, 2)
            trace += [(para, where, "heading"), (paras[k + 1], title, "heading")]
            k += 1
        elif m := _SECTION.match(plain):
            if not out or from_roman(m.group(1)) != section_no + 1:
                raise ValueError(f"{TITLE}: {plain!r} after chapter {chapter}, "
                                 f"section {section_no}")
            if k + 1 >= len(paras):
                raise ValueError(f"{TITLE}: {plain!r} has no title")
            section_no += 1
            text = _section_heading(section_no, paras[k + 1].text)
            out[-1].add(para, text, 3)
            # The title's own line is part of the one heading the reader shows.
            trace += [(para, text, "heading"), (paras[k + 1], paras[k + 1].text, "dropped")]
            k += 1
        else:
            if not out:
                raise ValueError(f"{TITLE}: text before Chapter I: {para.text[:60]!r}")
            text = _text(para.text)
            out[-1].add(para, text)
            trace.append((para, text, "text"))
        k += 1
    if chapter != chapters:
        raise ValueError(f"{TITLE}: {chapter} chapters, the book has {chapters}")
    if empty := [s.key for s in out if all(q in s.heads for q in s.paragraphs)]:
        raise ValueError(f"{TITLE}: chapters with no text: {empty}")
    return out


def _pieces(paragraphs: list[str], heads: frozenset[str]) -> list[tuple[int, str]]:
    """Paragraphs packed up to `MAX_CHARS`, a longer one cut on its own; headings never stand
    alone: those ending a piece go on with the text under them."""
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


def source_key() -> str:
    return f"theologians/{SCAN}/{SLUG}"


def build_document(data: dict | None = None) -> Document:
    data = data if data is not None else read_text(WORK)
    did = resolve_document_id(SOURCE, source_key(), (SOURCE, SLUG))
    passages: list[Passage] = []
    for section in sections(data):
        chapter_key = make_anchor(SLUG, section.key)
        heads = {clean_text(t).strip(): v for t, v in section.heads.items()}
        pieces = _pieces(section.paragraphs, frozenset(section.heads))
        label = clip_label(section.label)
        seen: dict[int, int] = {}
        for k, (first, body) in enumerate(pieces, 1):
            seen[first] = seen.get(first, 0) + 1
            anchor = chapter_key if k == 1 else (
                f"{chapter_key}{PIECE_MARK}p{first + 1}"
                + (f"-{seen[first]}" if seen[first] > 1 else ""))
            content = "\n\n".join(clean_text(q) for q in body.split("\n\n"))
            marks = [mark(a, b, level=heads[content[a:b]])
                     for a, b in paragraphs(content) if content[a:b] in heads]
            passage = Passage(
                content=content,
                reference=piece_reference(f"{TITLE}, {section.short}", None, None, k,
                                          len(pieces)),
                anchor=anchor, chapter_key=chapter_key, chapter_label=label,
                position=len(passages), unit_label=None,
                metadata=with_headings({"pages": section.pages}, marks))
            passages.append(label_passage(passage, data["metadata"]["scan_id"]))
    return Document(
        id=did, collection=SOURCE, title=TITLE, author=AUTHOR, year=YEAR,
        metadata={"source": SOURCE_LINE, "source_key": source_key(),
                  # The scan lies in `sources/theologians/`, beside this source key's folder.
                  "source_file": f"../theologians/{SCAN}/",
                  "url": f"https://archive.org/details/{SCAN}",
                  "genre": GENRE, "anchor_scheme": ANCHOR_SCHEME},
        passages=passages)


def reader_view(data: dict, passage_id: str) -> list[tuple[str, str]]:
    """A checked passage as the build sets it, for the check page (1.2f)."""
    trace: list[tuple[_Para, str, str]] = []
    sections(data, trace)
    return [(clean_text(text), role) for para, text, role in trace
            if para.from_passage(passage_id)]


def build_documents() -> list[Document]:
    return [build_document()]
