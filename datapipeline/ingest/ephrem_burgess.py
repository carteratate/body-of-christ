"""Ephrem's *Select Metrical Hymns and Homilies*, translated by Henry Burgess (London: Robert B.
Blackader, 1853; 5.6a, the expansion sweep's section 5), collated from three scans of that
printing; the comparison runs against `selectmetricalhy00ephrrich` (`ocr/typed.py`, OCR work
`burgess-ephrem`).

Two documents: thirty-five hymns and nine metrical homilies, each piece a section with its title
in the text. A strophe is one paragraph, its lines kept. Hymns 1 to 34 are labelled disputed
(`attributions.WORKS`); Hymn 35 and the homilies are Ephrem's. A row of asterisks on p. 137 is the
print's mark for a lost verse. Left out: Burgess's introduction, his notes and remarks on the
metre, his references to the Roman edition, and the "Prayer of Ephraem" that closes the notes.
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
from model import Document, Passage, Work  # noqa: E402
from normalize.roman import from_roman  # noqa: E402
from ocr.fixes import read_text  # noqa: E402
from ocr.label import label_passage  # noqa: E402
from registry import ANCHOR_SCHEME, resolve_document_id  # noqa: E402

WORK = "burgess-ephrem"
SCAN = "selectmetricalhy00ephrrich"
SOURCE = "church-fathers"
AUTHOR = "Ephrem the Syrian"


@dataclass(frozen=True)
class Book:
    opens: str           # its half-title, as the print has it
    slug: str
    title: str
    unit: str
    count: int           # its hymns or homilies
    strophes: int
    lines: int
    works: tuple[tuple[str, str, int], ...] = ()     # (key, title, last hymn)


BOOKS = (
    Book("METRICAL HYMNS.", "metrical-hymns", "Select Metrical Hymns", "Hymn", 35, 271, 1642,
         (("hymns-1-34", "Hymns 1 to 34", 34), ("hymn-35", "Hymn 35", 35))),
    Book("METRICAL HOMILIES.", "metrical-homilies", "Select Metrical Homilies", "Homily", 9, 115, 987),
)
_PIECE = re.compile(r"^([IVXL]+)\. ([A-Z].*)\.$")
_LOST = "* * * * *"
# Slips of the scans: figures and stray marks, a space before a stop or none after one, a
# quotation mark with a space on both sides or on neither, a line cut at a hyphen.
_SLIP = re.compile(r"\d|[{}*/\\^•_|<>\[\]⟦⟧¿]| [,;:?!.—]|— |  |[a-z][,;:.!?][A-Za-z]"
                   r"|\w\"\w|(?<!\S)\"(?!\S)|\w-$|&(?!c\.)", re.M)


@dataclass
class Section:
    number: int
    title: str
    heads: list[str]                                    # its title and subtitle
    paragraphs: list[str] = field(default_factory=list)
    pages: list[int] = field(default_factory=list)      # the page each opens on
    end: int = 0


def sections(data: dict) -> dict[str, list[Section]]:
    """Each book's pieces by its slug; raises unless every one is there, in order, with its
    strophes and lines."""
    pages_of = {p["id"]: p["pages"] for p in data["passages"]}
    verse_pages: set[int] = set()
    out: dict[str, list[Section]] = {}
    left = list(BOOKS)
    opens: list[int] = []
    pieces: list[Section] = []
    for para in read_paragraphs(data):
        text, page = para.text.strip(), int(para.page)
        if slip := _SLIP.search(text.replace(_LOST, "")):
            raise ValueError(f"{WORK}: a slip on p. {page}: {text[max(0, slip.start() - 20):slip.end() + 20]!r}")
        verse_pages.update(int(p) for p in pages_of[para.source])
        if left and text == left[0].opens:
            pieces = out[left.pop(0).slug] = []
        elif not out:
            raise ValueError(f"{WORK}: text before the hymns: {text[:60]!r}")
        elif (m := _PIECE.match(text)) and "\n" not in text:
            if from_roman(m[1]) != len(pieces) + 1:
                raise ValueError(f"{WORK}: piece {m[1]} where {len(pieces) + 1} is due")
            opens.append(page)
            pieces.append(Section(len(pieces) + 1, m[2], [f"{m[2]}."], [f"{m[2]}."], [page]))
        else:
            piece = pieces[-1]
            if "\n" not in text:
                if len(piece.paragraphs) != 1:
                    raise ValueError(f"{WORK}: a strophe of one line on p. {page}: {text!r}")
                piece.heads.append(text)
            piece.paragraphs.append(text)
            piece.pages.append(page)
    # Its last page of verse: the last before the next piece opens, on a page of its own.
    for piece, after in zip((s for found in out.values() for s in found), opens[1:] + [10**4]):
        piece.end = max(p for p in verse_pages if p < after)
    for book in BOOKS:
        found = out.get(book.slug, [])
        strophes = [p for s in found for p in s.paragraphs if p not in s.heads]
        counts = len(found), len(strophes), sum(p.count("\n") + 1 for p in strophes)
        if counts != (book.count, book.strophes, book.lines):
            raise ValueError(f"{WORK}: {book.title}: pieces, strophes and lines {counts}, not "
                             f"{(book.count, book.strophes, book.lines)}")
    return out


def build_document(book: Book, found: list[Section], scan: str) -> Document:
    source_key = f"{SOURCE}/{SCAN}/{book.slug}"
    passages: list[Passage] = []
    for section in found:
        name = f"{book.unit} {section.number}"
        chapter_key = make_anchor(book.slug, f"{book.unit.lower()}-{section.number}")
        cut = _pieces(section.paragraphs, section.heads)
        pages = section.pages + [section.end]
        for n, (anchor, (first, body)) in enumerate(zip(piece_anchors(chapter_key, cut), cut), 1):
            after = cut[n][0] if n < len(cut) else len(section.paragraphs)
            passages.append(label_passage(Passage(
                content=body, reference=piece_reference(f"{book.title}, {name}", None, None, n, len(cut)),
                anchor=anchor, chapter_key=chapter_key, chapter_label=f"{name}, {section.title}",
                position=len(passages), unit_label=None,
                work_key=next((key for key, _, to in book.works if section.number <= to), None),
                metadata={"pages": [str(x) for x in range(pages[first], pages[after] + 1)]}), scan))
    return Document(
        id=resolve_document_id(SOURCE, source_key, (SOURCE, SCAN, book.slug)),
        collection=SOURCE, title=book.title, author=AUTHOR, year=None,
        metadata={"source": "Select Metrical Hymns and Homilies of Ephraem Syrus, translated by "
                            "Henry Burgess (London: Robert B. Blackader, 1853), collated from "
                            "three Internet Archive scans (1.2f)",
                  "source_key": source_key, "source_file": f"{SCAN}/",
                  "url": f"https://archive.org/details/{SCAN}",
                  "genre": "poem", "anchor_scheme": ANCHOR_SCHEME},
        passages=passages,
        works=[Work(work_key=key, ordinal=n, title=title, author=AUTHOR)
               for n, (key, title, _) in enumerate(book.works, 1)])


def build_documents(data: dict | None = None) -> list[Document]:
    data = read_text(WORK) if data is None else data
    found = sections(data)
    return [build_document(b, found[b.slug], data["metadata"]["scan_id"]) for b in BOOKS]


__all__ = ["BOOKS", "WORK", "build_documents", "sections"]
