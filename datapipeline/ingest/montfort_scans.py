"""St. Louis-Marie Grignion de Montfort's *A Treatise on the True Devotion to the Blessed
Virgin*, read from Frederick William Faber's translation, second edition (London: Burns and
Lambert, 1863; corpus-cleanup 5.6c).

The work is read from 1.2f's frozen OCR text, `ocr/texts/<work>.json`, which its config
(`ocr/works/<work>.json`) cleans from the edition's Internet Archive scan (a Google scan).
Faber's Translator's Preface, the Preface to the French Edition, the contents, the page-foot
notes, the printer's line and the publisher's catalogue are left out (rule G): the first and
last lie outside the pages read, the notes are kept apart by the clean-up, and the marks that
call them are taken off here. Every passage carries the scanned-text label (`ocr.label`).

The book is Montfort's Introduction ("INTRODUCTION."), then two Parts ("PART I." and its
title, a level-1 heading pair on the Part's first section). The book's title over Part I
("TRUE DEVOTION TO THE BLESSED VIRGIN.") and the closing "THE END." are left out. A chapter is
printed as a Roman numeral and its title in capitals ("I. EXCELLENCE AND NECESSITY OF
DEVOTION TO OUR BLESSED LADY."): the reader shows "I. Excellence and Necessity of Devotion to
Our Blessed Lady" (level 2). Heads inside a chapter (the numbered italic heads such as "1. On False
Devotions to our Lady." and "1. Before Communion.", Part II's "MANNER OF PRACTISING THIS
DEVOTION …" and the Formula of Consecration, "CONSECRATION OF OURSELVES TO JESUS CHRIST …")
are level 3. Part II opens with Montfort's preliminary observations, printed under the Part's
title with no head of their own; they are a section labelled "Part II: Preliminary
Observations", as the contents name them. A section of the reader is the Introduction, Part
II's preliminary observations, or a chapter.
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
AUTHOR = "Louis de Montfort"

WORK = "faber-montfort-true-devotion"
SCAN = "TreatiseTrueDevotionBlessedVirgin"
SLUG = "true-devotion"
TITLE = "A Treatise on the True Devotion to the Blessed Virgin"
YEAR = 1712
GENRE = "treatise"
CHAPTERS = (2, 4)    # the chapters of each Part
SOURCE_LINE = ("A Treatise on the True Devotion to the Blessed Virgin, by Louis-Marie Grignon de "
               "Montfort, translated from the original French by Frederick William Faber, 2nd "
               "edition (London: Burns and Lambert, 1863), Internet Archive scan, OCR checked "
               "against the page images (1.2f)")

_INTRODUCTION = re.compile(r"^INTRODUCTION\.?$")
_BOOK_TITLE = re.compile(r"^TRUE DEVOTION TO THE BLESSED VIRGIN\.?$")
_END = re.compile(r"^THE END\.?$")
_PART = re.compile(r"^PART ([IVX]+)\.?$")
# A chapter: a numeral and its title in capitals.
_CHAPTER = re.compile(r"^([IVX]+)\. ([^a-z]+?)\.?$")
# A head inside a chapter: the numbered italic heads ("1. On False Devotions to our Lady.",
# "1. External Practices.", "1. Before Communion."), and Part II's heads in capitals (the
# manner of practising this devotion at Communion, and the Formula of Consecration).
_INNER = re.compile(r"^(?:\d\. (?:On [^.]+|External Practices|Particular and Interior Practices "
                    r"[^.]+|Before Communion|At Communion|After Holy Communion)"
                    r"|MANNER OF PRACTISING [^a-z]+|CONSECRATION OF OURSELVES TO JESUS CHRIST[^a-z]+)"
                    r"\.?$")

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
_HYPHENATED: frozenset[str] = frozenset()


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


def _caps_title(text: str) -> str:
    text = _text(text).rstrip(".")
    return _title(text) if text.isupper() else text


def sections(data: dict, trace: list[tuple[_Para, str, str]] | None = None,
             chapters: tuple[int, ...] = CHAPTERS) -> list[_Section]:
    """The Introduction, Part II's preliminary observations and the chapters, in order.
    `trace`, where given, gets each paragraph as the build sets it: (the paragraph read, its
    text, its role: text, heading or dropped)."""
    paras = read_paragraphs(data)
    trace = trace if trace is not None else []
    out: list[_Section] = []
    held: list[tuple[_Para, str]] = []   # a Part's heading pair, waiting for its first section
    part = chapter = 0
    counts = [0] * len(chapters)
    k = 0
    while k < len(paras):
        para = paras[k]
        plain = strip_calls(para.text)
        if _INTRODUCTION.match(plain) and not out:
            section = _Section("introduction", "Introduction", "Introduction")
            out.append(section)
            section.add(para, "Introduction", 1)
            trace.append((para, "Introduction", "heading"))
        elif (_BOOK_TITLE.match(plain) and not part) or _END.match(plain):
            trace.append((para, para.text, "dropped"))
        elif m := _PART.match(plain):
            if from_roman(m.group(1)) != part + 1 or k + 1 >= len(paras):
                raise ValueError(f"{TITLE}: {plain!r} after Part {part}")
            part, chapter = part + 1, 0
            title = _caps_title(paras[k + 1].text)
            heading = f"Part {to_roman(part)}"
            held += [(para, heading), (paras[k + 1], title)]
            trace += [(para, heading, "heading"), (paras[k + 1], title, "heading")]
            k += 1
        elif (m := _CHAPTER.match(plain)) and part and not _INNER.match(plain):
            if from_roman(m.group(1)) != chapter + 1:
                raise ValueError(f"{TITLE}: {plain!r} after Part {part}, chapter {chapter}")
            chapter += 1
            counts[part - 1] = chapter
            title = f"{m.group(1)}. {_caps_title(m.group(2))}"
            short = f"Part {to_roman(part)}, Chapter {m.group(1)}"
            section = _Section(f"part-{part}/chapter-{chapter}",
                               f"{short}: {_caps_title(m.group(2))}", short)
            out.append(section)
            for p, text in held:
                section.add(p, text, 1)
            held.clear()
            section.add(para, title, 2)
            trace.append((para, title, "heading"))
        elif _INNER.match(plain) and chapter:
            text = _caps_title(para.text)
            out[-1].add(para, text, 3)
            trace.append((para, text, "heading"))
        else:
            if held:
                # Text under a Part's title before its first chapter: Part II's preliminary
                # observations.
                where = f"Part {to_roman(part)}"
                section = _Section(f"part-{part}/preliminary",
                                   f"{where}: Preliminary Observations",
                                   f"{where}, Preliminary Observations")
                out.append(section)
                for p, text in held:
                    section.add(p, text, 1)
                held.clear()
            if not out:
                raise ValueError(f"{TITLE}: text before the Introduction: {para.text[:60]!r}")
            text = _text(para.text)
            out[-1].add(para, text)
            trace.append((para, text, "text"))
        k += 1
    if counts != list(chapters) or held:
        raise ValueError(f"{TITLE}: chapters {counts}, the book has {list(chapters)}")
    if empty := [s.key for s in out if all(q in s.heads for q in s.paragraphs)]:
        raise ValueError(f"{TITLE}: sections with no text: {empty}")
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
        chapter_key = make_anchor(SLUG, *section.key.split("/"))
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
            # The Introduction's heading is its label (H8).
            marks = [mark(a, b, level=heads[content[a:b]],
                          chapter_title=content[a:b] == section.label == "Introduction")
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
