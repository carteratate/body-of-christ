"""Ephrem's Rhythms on the Faith, translated by J. B. Morris in *Select Works of S. Ephrem the Syrian*
(Library of the Fathers 41, Oxford: John Henry Parker, 1847; 5.6a, the expansion sweep's section 5),
collated from three scans of that printing; the comparison runs against `selectworksofsep41ephr`
(`ocr/typed.py`, OCR work `morris-ephrem`).

Two documents: the eighty Rhythms upon the Faith against the Disputers (Beck's Hymns on Faith 1 to
80) and the Three Rhythms concerning the Faith (Beck's six Sermones de Fide, which the edition Morris
had divides into three). A section is one of the print's numbered paragraphs, its number kept in the
text. Left out: the Rhythms on the Nativity and The Pearl, which are already here from NPNF2-13; the
Rhythm against the Jews, which Beck does not think Ephrem's; and Morris's preface, notes, side notes
and indexes.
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
from ocr.fixes import read_text  # noqa: E402
from ocr.label import label_passage  # noqa: E402
from registry import ANCHOR_SCHEME, resolve_document_id  # noqa: E402

WORK = "morris-ephrem"
SCAN = "selectworksofsep41ephr"
SOURCE = "church-fathers"
AUTHOR = "Ephrem the Syrian"


@dataclass(frozen=True)
class Book:
    opens: str           # its title, as the print has it
    slug: str
    title: str
    count: int           # its Rhythms
    sections: int        # their numbered sections, in all


BOOKS = (
    Book("THE RHYTHMS OF ST. EPHREM THE SYRIAN UPON THE FAITH, AGAINST THE DISPUTERS.",
         "rhythms-upon-the-faith", "Rhythms upon the Faith, against the Disputers", 80, 367),
    Book("THREE RHYTHMS CONCERNING THE FAITH.",
         "three-rhythms-concerning-the-faith", "Three Rhythms concerning the Faith", 3, 80),
)
# The print's own numbering, where it repeats a number.
NUMBERS = {("rhythms-upon-the-faith", 9): [1, 2, 3, 4, 5, 5, 6],
           ("rhythms-upon-the-faith", 25): [1, 3, 3, 4, 5, 6]}
# The one line of the text that is no numbered section, after Rhythm 65.
TUNE = "Here end seventeen Rhythms to the tune of Bardesanes' Odes."
_ONES = ("FIRST SECOND THIRD FOURTH FIFTH SIXTH SEVENTH EIGHTH NINTH TENTH ELEVENTH TWELFTH THIRTEENTH "
         "FOURTEENTH FIFTEENTH SIXTEENTH SEVENTEENTH EIGHTEENTH NINETEENTH").split()
_TENS = {2: "TWENT", 3: "THIRT", 4: "FORT", 5: "FIFT", 6: "SIXT", 7: "SEVENT", 8: "EIGHT"}
_SECTION = re.compile(r"^(\d{1,2})\. (?=[A-Z'\"\[])")
# Slips of the scans: figures and stray marks, a space before a stop or none after one, a
# quotation mark with a space on both sides or on neither, a word cut at a hyphen.
_SLIP = re.compile(r"\d|[{}*/\\^•_|<>⟦⟧¿%°▲]| [,;:?!.—]|— |  |[a-z][,;:.!?][A-Za-z]"
                   r"|\w\"\w|(?<!\S)[\"'](?!\S)|\w-(?:\s|$)|[,;:.]{2}")
_ENDS = (".", "!", "?", ".'", "!'", "?'", '."', ":")


def heading(number: int) -> str:
    """The print's heading of a Rhythm: "RHYTHM THE TWENTY-SECOND."."""
    tens, ones = divmod(number, 10)
    if number < 20:
        name = _ONES[number - 1]
    else:
        name = f"{_TENS[tens]}Y-{_ONES[ones - 1]}" if ones else f"{_TENS[tens]}IETH"
    return f"RHYTHM THE {name}."


@dataclass
class Rhythm:
    number: int
    paragraphs: list[str] = field(default_factory=list)
    numbers: list[int] = field(default_factory=list)    # the section each belongs to
    pages: list[int] = field(default_factory=list)      # the page each opens on
    end: int = 0


def rhythms(data: dict) -> dict[str, list[Rhythm]]:
    """Each book's Rhythms by its slug; raises unless every one is there, in order, with its
    sections."""
    ends = {p["id"]: int(p["pages"][-1]) for p in data["passages"]}
    out: dict[str, list[Rhythm]] = {}
    left = list(BOOKS)
    last = 0
    for para in read_paragraphs(data):
        text, page = para.text.strip(), int(para.page)
        if left and text == left[0].opens:
            found = out[left.pop(0).slug] = []
        elif not out:
            raise ValueError(f"{WORK}: text before the Rhythms: {text[:60]!r}")
        elif text.startswith("RHYTHM THE "):
            if text != heading(len(found) + 1):
                raise ValueError(f"{WORK}: {text!r} where {heading(len(found) + 1)!r} is due")
            found.append(Rhythm(len(found) + 1))
        else:
            rhythm = found[-1]
            m = _SECTION.match(text)
            body = text[m.end():] if m else text
            if slip := _SLIP.search(body):
                raise ValueError(f"{WORK}: a slip on p. {page}: {body[max(0, slip.start() - 20):slip.end() + 20]!r}")
            if not m and rhythm.paragraphs and text != TUNE or not text.endswith(_ENDS):
                raise ValueError(f"{WORK}: a section cut short on p. {page}: {text[:40]!r} … {text[-40:]!r}")
            rhythm.paragraphs.append(text)
            rhythm.numbers.append(int(m[1]) if m else rhythm.numbers[-1] if rhythm.numbers else 1)
            rhythm.pages.append(page)
        last = max(page, ends[para.source])
        for done in out[BOOKS[len(out) - 1].slug][-1:]:
            done.end = last
    for book in BOOKS:
        found = out.get(book.slug, [])
        for r in found:
            numbers = [n for n, p in zip(r.numbers, r.paragraphs) if p != TUNE]
            if numbers != NUMBERS.get((book.slug, r.number), list(range(1, len(numbers) + 1))):
                raise ValueError(f"{WORK}: {book.title}, Rhythm {r.number}: sections {numbers}")
        counts = len(found), sum(len(r.paragraphs) for r in found)
        if counts != (book.count, book.sections):
            raise ValueError(f"{WORK}: {book.title}: Rhythms and sections {counts}, not {(book.count, book.sections)}")
    return out


def build_document(book: Book, found: list[Rhythm], scan: str) -> Document:
    source_key = f"{SOURCE}/{SCAN}/{book.slug}"
    passages: list[Passage] = []
    for rhythm in found:
        name = f"Rhythm {rhythm.number}"
        chapter_key = make_anchor(book.slug, f"rhythm-{rhythm.number}")
        cut = _pieces(rhythm.paragraphs, ())
        pages = rhythm.pages + [rhythm.end]
        for n, (anchor, (first, body)) in enumerate(zip(piece_anchors(chapter_key, cut), cut), 1):
            after = max(cut[n][0], first + 1) if n < len(cut) else len(rhythm.paragraphs)
            labels = (None, None) if len(cut) == 1 else (str(rhythm.numbers[first]), str(rhythm.numbers[after - 1]))
            passages.append(label_passage(Passage(
                content=body,
                reference=piece_reference(f"{book.title}, {name}" + ("" if labels[0] is None else ","),
                                          *labels, n, len(cut)),
                anchor=anchor, chapter_key=chapter_key, chapter_label=name,
                position=len(passages), unit_label=None,
                metadata={"pages": [str(x) for x in range(pages[first], pages[after] + 1)]}), scan))
    return Document(
        id=resolve_document_id(SOURCE, source_key, (SOURCE, SCAN, book.slug)),
        collection=SOURCE, title=book.title, author=AUTHOR, year=None,
        metadata={"source": "Select Works of S. Ephrem the Syrian, translated by J. B. Morris "
                            "(A Library of Fathers 41, Oxford: John Henry Parker, 1847), collated "
                            "from three Internet Archive scans (1.2f)",
                  "source_key": source_key, "source_file": f"{SCAN}/",
                  "url": f"https://archive.org/details/{SCAN}",
                  "genre": "poem", "anchor_scheme": ANCHOR_SCHEME},
        passages=passages)


def build_documents(data: dict | None = None) -> list[Document]:
    data = read_text(WORK) if data is None else data
    found = rhythms(data)
    return [build_document(b, found[b.slug], data["metadata"]["scan_id"]) for b in BOOKS]


__all__ = ["BOOKS", "WORK", "build_documents", "rhythms"]
