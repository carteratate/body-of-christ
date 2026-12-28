"""*On the Sacraments* (De Sacramentis), translated by T. Thompson (5.6a, the expansion sweep's
section 5): *St. Ambrose "On the Mysteries" and the Treatise On the Sacraments by an unknown
author*, edited by J. H. Srawley (London: SPCK, 1919), pp. 75–140, read from the scan
`stambroseonmyste00ambr` (OCR work `thompson-de-sacramentis`).

One document, credited to Ambrose as the Catechism credits it (`attributions.py` holds the
doubt the print's title states). A section for each chapter of its six books; the numbered
paragraphs run on through a book, and the build refuses one lost. Left out: the introduction,
the editor's summary under each chapter's number, the notes, and *On the Mysteries*, which the
corpus has in the Nicene and Post-Nicene Fathers.

Scripture the print sets in italics is quoted in the frozen text, with curly marks; the build
sets every mark straight.
"""
from __future__ import annotations

import os
import re
import sys
from dataclasses import dataclass, field

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from identity import anchor as make_anchor  # noqa: E402
from ingest.cyril_scans import _pieces  # noqa: E402
from ingest.pieces import piece_anchors, piece_reference  # noqa: E402
from model import Document, Passage  # noqa: E402
from normalize.roman import from_roman, to_roman  # noqa: E402
from ocr.fixes import read_text  # noqa: E402
from ocr.label import label_passage  # noqa: E402
from registry import ANCHOR_SCHEME, resolve_document_id  # noqa: E402

WORK = "thompson-de-sacramentis"
SCAN = "stambroseonmyste00ambr"
SOURCE = "church-fathers"
SLUG = "on-the-sacraments"
TITLE = "On the Sacraments"
AUTHOR = "Ambrose"
# Each book's (chapters, last paragraph number).
BOOKS = ((6, 24), (7, 24), (2, 15), (6, 29), (4, 30), (5, 26))
_HEADING = re.compile(r"^(BOOK|CHAPTER) ([IVX]+)$")
_NUMBER = re.compile(r"^(\d+)\. ")
_STRAIGHT = str.maketrans("“”‘’", "\"\"''")


@dataclass
class Section:
    book: int
    chapter: int
    paragraphs: list[str] = field(default_factory=list)
    pages: list[tuple[int, int]] = field(default_factory=list)   # each paragraph's first, last

    @property
    def label(self) -> str:
        return f"Book {to_roman(self.book)}, Chapter {to_roman(self.chapter)}"


def clean(text: str) -> str:
    """A paragraph with its quotation marks, dashes and spacing set as one. The scan sets the
    print's own marks straight, a space on either side of them: each second one closes."""
    parts = text.split('"')
    if len(parts) % 2 == 0:
        raise ValueError(f"{WORK}: a quotation mark without its pair: {text[:60]!r}")
    for k in range(1, len(parts), 2):
        parts[k] = f"“{parts[k].strip()}”"
        if parts[k + 1][:1].isalnum():
            parts[k + 1] = " " + parts[k + 1]
    text = re.sub(r"\s*—\s*", "—", "".join(parts).translate(_STRAIGHT))
    return re.sub(r" {2,}", " ", text).strip()


def cleaned(paragraphs: list[str]) -> list[str]:
    """Each paragraph cleaned; a speech that runs over two (the Canon, Book IV, 21 and 22) is
    paired across them."""
    out: list[str] = []
    held: list[str] = []
    for text in paragraphs:
        held.append(text)
        if len(held) == 2 or text.count('"') % 2 == 0:
            out += clean("\n\n".join(held)).split("\n\n")
            held = []
    return out + [clean(t) for t in held]


def sections(data: dict) -> list[Section]:
    out: list[Section] = []
    book = number = 0

    def ends(where: str) -> None:
        """Refuse a book that closes before its last chapter and paragraph."""
        if book and (out[-1].chapter, number) != BOOKS[book - 1]:
            raise ValueError(f"{WORK}: Book {book} ends at chapter {out[-1].chapter}, "
                             f"paragraph {number}, before {where}")

    for n, p in enumerate(data["passages"], 1):
        if int(p["id"]) != n:
            raise ValueError(f"{WORK}: passage {n:04} lost")
        first, last = int(p["pages"][0]), int(p["pages"][-1])
        for k, text in enumerate(t.strip() for t in p["text"].split("\n\n")):
            if not text or text == "CONCERNING THE SACRAMENTS":
                continue
            heading, m = _HEADING.match(text), _NUMBER.match(text)
            if heading and heading[1] == "BOOK":
                ends(text)
                book, number = book + 1, 0
                if from_roman(heading[2]) != book:
                    raise ValueError(f"{WORK}: out of order: {text}")
            elif heading:
                chapter = out[-1].chapter + 1 if out and out[-1].book == book else 1
                if from_roman(heading[2]) != chapter:
                    raise ValueError(f"{WORK}: out of order: Book {book}, {text}")
                out.append(Section(book, chapter))
            elif m and int(m[1]) == number + 1 and out and out[-1].book == book:
                number += 1
                out[-1].paragraphs.append(text)
                out[-1].pages.append((first, last))
            elif not m and k == 0 and p.get("continues"):
                out[-1].paragraphs[-1] += " " + text       # cut by the passage before
                out[-1].pages[-1] = (out[-1].pages[-1][0], last)
            else:
                raise ValueError(f"{WORK}: out of place after Book {book}, paragraph {number}: "
                                 f"{text[:60]!r}")
    ends("the end")
    if book != len(BOOKS):
        raise ValueError(f"{WORK}: {book} books, not {len(BOOKS)}")
    for section in out:
        section.paragraphs = cleaned(section.paragraphs)
    return out


def source_key() -> str:
    return f"{SOURCE}/{SCAN}/{SLUG}"


def build_documents(data: dict | None = None) -> list[Document]:
    data = data if data is not None else read_text(WORK)
    passages: list[Passage] = []
    for section in sections(data):
        chapter_key = make_anchor(SLUG, f"book-{section.book}-chapter-{section.chapter}")
        cut = _pieces(section.paragraphs, ())
        for n, (anchor, (first, body)) in enumerate(zip(piece_anchors(chapter_key, cut), cut), 1):
            after = cut[n][0] if n < len(cut) else len(section.paragraphs)
            pages = range(section.pages[first][0], section.pages[max(first, after - 1)][1] + 1)
            passages.append(label_passage(Passage(
                content=body,
                reference=piece_reference(f"{TITLE}, {section.label}", None, None, n, len(cut)),
                anchor=anchor, chapter_key=chapter_key, chapter_label=section.label,
                position=len(passages), unit_label=None,
                metadata={"pages": [str(x) for x in pages]}),
                data["metadata"]["scan_id"]))
    return [Document(
        id=resolve_document_id(SOURCE, source_key(), (SOURCE, SLUG)),
        collection=SOURCE, title=TITLE, author=AUTHOR, year=None,
        metadata={"source": "T. Thompson's translation, edited by J. H. Srawley (London: SPCK, "
                            "1919), read from the Internet Archive scan (1.2f)",
                  "source_key": source_key(), "source_file": f"{SCAN}/",
                  "url": f"https://archive.org/details/{SCAN}",
                  "genre": "sermon", "anchor_scheme": ANCHOR_SCHEME},
        passages=passages)]


__all__ = ["TITLE", "WORK", "build_documents", "clean", "sections", "source_key"]
