"""St. Optatus of Milevis, *Against the Donatists* (5.6a, the expansion sweep's section 5): O. R.
Vassall-Phillips's translation (*The Work of St. Optatus, Bishop of Milevis, against the
Donatists*, London: Longmans, Green, 1917), pp. 1–297, from Roger Pearse's transcription checked
against the scan `theworkofstoptat00philuoft` and two others (`ocr/typed.py`, OCR work
`vassall-phillips-optatus`).

One document. A chapter is a section, cited by its book and number ("Against the Donatists, Book
2, Chapter 3"), its title (in the print's margin) standing first in its text. Left out: the
translator's preface, notes and summary at the head of each book, the passages found in some
manuscripts of Book 7 only (printed after it as "Pseudo-Optatus"), and the appendix of documents.
"""
from __future__ import annotations

import os
import re
import sys
from dataclasses import dataclass, field

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from identity import anchor as make_anchor  # noqa: E402
from ingest.cyril_scans import _pieces  # noqa: E402
from ingest.cyril_vol47 import read_paragraphs  # noqa: E402
from ingest.pieces import piece_anchors, piece_reference  # noqa: E402
from model import Document, Passage  # noqa: E402
from normalize.roman import from_roman  # noqa: E402
from ocr.fixes import read_text  # noqa: E402
from ocr.label import label_passage  # noqa: E402
from registry import ANCHOR_SCHEME, resolve_document_id  # noqa: E402

WORK = "vassall-phillips-optatus"
SCAN = "theworkofstoptat00philuoft"
SOURCE = "church-fathers"
SLUG, TITLE, AUTHOR = "against-the-donatists", "Against the Donatists", "Optatus of Milevis"
SOURCE_KEY = f"{SOURCE}/{SCAN}/{SLUG}"
CHAPTERS = (28, 26, 14, 9, 11, 8, 5)      # the last number in each book
NOT_PRINTED = {(2, 25)}                   # the print goes from XXIV to XXVI
PARAGRAPHS = 1159      # in the frozen text, the headings with them
_ORDINALS = ("FIRST", "SECOND", "THIRD", "FOURTH", "FIFTH", "SIXTH", "SEVENTH")
_BOOKS = {f"BOOK THE {n}": k for k, n in enumerate(_ORDINALS, 1)}
_CHAPTER = re.compile(r"^([IVXL]+)\. ([A-Z].+[.?])$")
# Slips the transcription is prone to: no space after a stop, a stray space or mark.
_SLIP = re.compile(r"[a-z][,;:.][a-z]|\b\w+ s\b|\w [,;:?!]|\s[\"'](?=[\s?!.,]|$)|-{2}|[{}]")
LABEL_CHARS = 110
SHORT_TAIL = 200
# Over Book 3, Chapters 13 and 14, which other editions number Book 7, Chapter 6 and 7.
HEADING = "APPENDIX TO BOOK III."


@dataclass
class Section:
    book: int
    number: int
    title: str
    paragraphs: list[str] = field(default_factory=list)
    pages: list[int] = field(default_factory=list)      # the page each opens on
    end: int = 0

    @property
    def name(self) -> str:
        return f"Book {self.book}, Chapter {self.number}"

    @property
    def label(self) -> str:
        """The section's name with its title, cut at a clause where it is long."""
        title = self.title.rstrip(".")
        if len(title) > LABEL_CHARS:
            cut = [m.start() for m in re.finditer(r"[.,;:]", title) if 30 <= m.start() <= LABEL_CHARS]
            title = title[:cut[-1] if cut else title.rfind(" ", 0, LABEL_CHARS)] + " …"
        return f"{self.name}, {title}"


def _printed(data: dict) -> set[int]:
    """The pages the text stands on: the print has blank pages between the books."""
    return {int(x) for p in data["passages"] for x in p["pages"]}


def sections(data: dict) -> list[Section]:
    """The chapters; raises unless every one is there, in order."""
    ends = {p["id"]: int(p["pages"][-1]) for p in data["passages"]}
    printed = _printed(data)
    out: list[Section] = []
    book = count = last = 0
    for para in read_paragraphs(data):
        text, page = para.text.strip(), int(para.page)
        count += 1
        chapter = _CHAPTER.match(text)
        if (text in _BOOKS or chapter) and out and out[-1].book == book:
            # A book closes before the title page of the next.
            out[-1].end = max(x for x in printed if x < page) if text in _BOOKS else min(last, page)
        if text == HEADING:
            pass
        elif text in _BOOKS:
            book += 1
            if _BOOKS[text] != book:
                raise ValueError(f"{WORK}: {text} where Book {book} is due")
        elif slip := _SLIP.search(text):
            raise ValueError(f"{WORK}: a slip on p. {page}: {text[max(0, slip.start() - 20):slip.end() + 10]!r}")
        elif chapter:
            due = 1 + max((s.number for s in out if s.book == book), default=0)
            due += (book, due) in NOT_PRINTED
            if from_roman(chapter[1]) != due:
                raise ValueError(f"{WORK}: Book {book}: Chapter {chapter[1]} where {due} is due")
            out.append(Section(book, due, chapter[2], [chapter[2]], [page]))
        elif out and out[-1].book == book:
            out[-1].paragraphs.append(text)
            out[-1].pages.append(page)
        # Else the print's title, or the summary at the head of a book.
        last = ends[para.source]
        if out and out[-1].book == book:
            out[-1].end = max(page, last)
    found = tuple(max((s.number for s in out if s.book == b), default=0) for b in range(1, 8))
    if found != CHAPTERS:
        raise ValueError(f"{WORK}: {found} chapters, not {CHAPTERS}")
    if count != PARAGRAPHS:
        raise ValueError(f"{WORK}: {count} paragraphs, not {PARAGRAPHS}")
    if empty := [s.name for s in out if len(s.paragraphs) < 2]:
        raise ValueError(f"{WORK}: no text under {empty}")
    return out


def build_documents(data: dict | None = None) -> list[Document]:
    data = read_text(WORK) if data is None else data
    passages: list[Passage] = []
    printed = _printed(data)
    for section in sections(data):
        chapter_key = make_anchor(SLUG, f"book-{section.book}", f"chapter-{section.number}")
        cut = _pieces(section.paragraphs, section.paragraphs[:1])
        if len(cut) > 1 and len(cut[-1][1]) < SHORT_TAIL:      # a line or two is no passage
            (first, body), (_, tail) = cut[-2:]
            cut[-2:] = [(first, f"{body}\n\n{tail}")]
        pages = section.pages + [section.end]
        for n, (anchor, (first, body)) in enumerate(zip(piece_anchors(chapter_key, cut), cut), 1):
            after = max(cut[n][0], first + 1) if n < len(cut) else len(section.paragraphs)
            passages.append(label_passage(Passage(
                content=body,
                reference=piece_reference(f"{TITLE}, {section.name}", None, None, n, len(cut)),
                anchor=anchor, chapter_key=chapter_key, chapter_label=section.label,
                position=len(passages), unit_label=None,
                metadata={"pages": [str(x) for x in range(pages[first], pages[after] + 1)
                                    if x in printed]}),
                data["metadata"]["scan_id"]))
    return [Document(
        id=resolve_document_id(SOURCE, SOURCE_KEY, (SOURCE, SCAN, SLUG)),
        collection=SOURCE, title=TITLE, author=AUTHOR, year=None,
        metadata={"source": "O. R. Vassall-Phillips's translation (The Work of St. Optatus, London: "
                            "Longmans, Green, 1917), Roger Pearse's transcription checked against "
                            "three Internet Archive scans (1.2f)",
                  "source_key": SOURCE_KEY, "source_file": f"{SCAN}/",
                  "url": f"https://archive.org/details/{SCAN}",
                  "genre": "treatise", "anchor_scheme": ANCHOR_SCHEME},
        passages=passages)]


__all__ = ["TITLE", "WORK", "build_documents", "sections"]
