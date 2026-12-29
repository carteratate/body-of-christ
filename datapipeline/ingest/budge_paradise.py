"""The desert fathers in E. A. Wallis Budge's *The Paradise or Garden of the Holy Fathers* (2 vols.,
London: Chatto & Windus, 1907; 5.6a, the expansion sweep's section 5), each volume collated from five
or six scans of that printing; the comparisons run against `paradiseorgarden01ann` and
`paradiseorgarden02ann` (`ocr/typed.py`, OCR works `budge-paradise-1` and `budge-paradise-2`).

Budge translates the Syriac collection that ʿEnanishoʿ arranged in the seventh century from older
texts. Four of them are documents here: the Sayings of the Holy Fathers (Volume II, both books), the
Second Book of the Histories, the "Asketikon" of the monks of Tabenna (Pachomius) and the Histories
of the Monks of Egypt (the *Historia Monachorum*; Volume I). A chapter is a section; a saying keeps
its number.

Left out: what the corpus already has in another translation (the Life of Anthony, Palladius's
*Lausiac History* and its epilogue, and in the Second Book the chapters in `ELSEWHERE`); the appendix
to Volume II, questions and answers from a later commentary on this collection; the "Here endeth"
lines; and Budge's introduction, notes and indexes. The circumflexes Budge prints on names ("Abbâ")
are dropped, and so are the quotation marks he repeats at the head of each line.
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

VOLUMES = {1: ("budge-paradise-1", "paradiseorgarden01ann"),
           2: ("budge-paradise-2", "paradiseorgarden02ann")}
SOURCE = "church-fathers"
AUTHOR = "Anonymous"


@dataclass(frozen=True)
class Book:
    volume: int
    slug: str
    title: str
    chapters: int           # its chapters, the unnumbered ones too
    paragraphs: int         # the paragraphs kept, headings not counted


# In the print's order; a chapter i opens each of Volume I's.
SAYINGS = Book(2, "the-sayings-of-the-holy-fathers", "The Sayings of the Holy Fathers", 19, 1316)
HISTORIES = Book(1, "the-second-book-of-the-histories",
                 "The Second Book of the Histories of the Fathers and Monks", 45, 147)
ASKETIKON = Book(1, "the-asketikon-of-the-monks-of-tabenna",
                 "The Asketikon, or the History of the Monks of Tabenna", 21, 55)
MONKS = Book(1, "the-histories-of-the-monks-of-egypt", "The Histories of the Monks of Egypt", 30, 124)
BOOKS = (SAYINGS, HISTORIES, ASKETIKON, MONKS)
# The pages that open with a paragraph: the one before it ends on the page before.
TOPS = {
    1: frozenset((
        197, 205, 209, 212, 223, 226, 228, 231, 243, 248, 250, 260, 267, 270, 278, 283, 296, 311,
        313, 317, 320, 368, 374, 379)),
    2: frozenset((
        3, 14, 22, 36, 39, 40, 46, 47, 50, 62, 66, 77, 84, 86, 91, 98, 108, 121, 122, 124, 126, 130,
        132, 136, 141, 149, 158, 161, 169, 175, 178, 180, 196, 197, 198, 199, 217, 222, 226, 227,
        237, 239, 244, 245, 250, 253, 261, 269, 274)),
}


# Chapters of the Second Book that the corpus has in another translation: Jerome's Lives of Paul
# and of Malchus (NPNF2-06) and six of Palladius's (the Lausiac History, Clarke).
ELSEWHERE = {1: "Lausiac History 18", 2: "Jerome, Life of Paulus", 9: "Lausiac History 43",
             10: "Lausiac History 19", 11: "Lausiac History 39", 12: "Lausiac History 39",
             14: "Lausiac History 38", 15: "Jerome, Life of Malchus"}
# Volume I's epilogue by Palladius, which closes the Lausiac History (ch. 71).
EPILOGUE = "Further remarks by the writer Palladius"
# The two parts of Volume II that have no chapter number, by the words that open them.
UNNUMBERED = {"Excellent Counsels concerning Fornication": "counsels",
              "Demonstrations which are suitable to Lazy Men": "demonstrations"}
# The sayings' numbers, by book; the print skips 133 in Book II and leaves each first one unnumbered.
SAYING_NUMBERS = ([n for n in range(2, 636)], [n for n in range(2, 604) if n != 133])
# Headings too long for a label, and what stands for them there.
SHORT = {", [a work] which was composed by Bishop Palladius for the Prefect Lausus": "",
         'By the might of our Lord Jesus Christ we begin to write the "Asketikon," that is to say, the History':
             "The History"}
_CHAPTER = re.compile(r"^Chapter ([ivxl]+)( a)?\. (?=\S)")
_NUMBER = re.compile(r"^(\d{1,3})\. (?=\S)")
_QUESTION = re.compile(r"^(?:\d{1,3}\. )?B(?:\.|ROTHER\.) ")
# Slips of the scans: stray marks, a space before a stop or none after one, a quotation mark with a
# space on both sides or on neither, two marks run together, a word cut at a hyphen.
_SLIP = re.compile(r"[{}*/\\^•_|<>⟦⟧¿%°▲£#]| [,;:?!.]|— |  |[a-z][,;:!?][A-Za-z]|\w\"\w"
                   r"|(?<!\S)[\"'](?!\S)|\(\?\)\W{0,3}\(\?\)|-\.|\"\"|''|\w-(?:\s|$)|[,;:]{2}|\( | \)")
_ENDS = re.compile(r"[.!?:)][\"']*$|\]$")


@dataclass
class Chapter:
    key: str
    label: str
    name: str                                           # as its passages are cited
    heading: str
    book: int = 0                                       # of the Sayings
    paragraphs: list[str] = field(default_factory=list)
    numbers: list[int] = field(default_factory=list)    # the saying each paragraph belongs to
    pages: list[int] = field(default_factory=list)      # the page each opens on
    ends: list[int] = field(default_factory=list)       # and the page each ends on


def _paragraphs(volume: int, data: dict) -> list[tuple[str, int, int]]:
    """(text, first page, last page) of each paragraph of a volume."""
    found = [(p.text.strip(), int(p.page)) for p in read_paragraphs(data)]
    last = int(data["passages"][-1]["pages"][-1])
    out = []
    for i, (text, page) in enumerate(found):
        after = found[i + 1][1] if i + 1 < len(found) else last
        out.append((text, page, after - (i + 1 < len(found) and after in TOPS[volume] and after > page)))
    return out


def chapters(volume: int, data: dict) -> dict[str, list[Chapter]]:
    """A volume's chapters by the slug of their book; raises unless every one is there, in order,
    the sayings in the print's numbering, and no slip of the scans is left."""
    work = VOLUMES[volume][0]
    books = [b for b in BOOKS if b.volume == volume]
    out: dict[str, list[Chapter]] = {b.slug: [] for b in books}
    at, part, chapter, last = -1, 0, None, 0
    seen: tuple[list[int], list[int]] = ([], [])
    for text, page, end in _paragraphs(volume, data):
        m = _CHAPTER.match(text)
        extra = next((k for opens, k in UNNUMBERED.items() if text.startswith(opens)), None) if volume == 2 else None
        if text == EPILOGUE:
            chapter = Chapter("", "", "", text)         # read, and left out
            continue
        if m or extra:
            if m:
                number = from_roman(m[1])
                if number == 1 and volume == 1 or at < 0:
                    at, last = at + 1, 0
                if number == 1:
                    part, last = part + 1, 0
                # Print slips: two chapters are numbered xv in the Asketikon; Book II of the
                # Sayings runs from i to xvi.
                twice = books[at] is ASKETIKON and number == last == 15 or m[2]
                jump = volume == 2 and part == 2 and (last, number) == (1, 16)
                if number != last + 1 and not twice and not jump:
                    raise ValueError(f"{work}: chapter {m[1]} after {last} on p. {page}")
                last = number
                title = text[m.end():]
                key, name = f"chapter-{number}" + ("a" if twice else ""), f"Chapter {m[1]}" + (m[2] or "")
                label = f"{name}. {title}"
                if twice and not m[2]:
                    name += " (second)"
            else:
                key, name, label = extra, text.split(" ", 2)[0] + " " + text.split(" ", 2)[1], text
                name = {"counsels": "Excellent Counsels", "demonstrations": "Demonstrations"}[extra]
            for long, short in SHORT.items():
                label = label.replace(long, short)
            if volume == 2:
                key, name, label = (f"book-{part}-{key}", f"Book {'I' * part}, {name}", f"Book {'I' * part}, {label}")
            chapter = Chapter(key, label, name, text, part if volume == 2 else 0)
            out[books[at].slug].append(chapter)
            continue
        if chapter is None:
            raise ValueError(f"{work}: text before the first chapter: {text[:60]!r}")
        if slip := _SLIP.search(text):
            raise ValueError(f"{work}: a slip on p. {page}: {text[max(0, slip.start() - 20):slip.end() + 20]!r}")
        if not _ENDS.search(text):
            raise ValueError(f"{work}: a paragraph cut short on p. {page}: {text[-60:]!r}")
        n = _NUMBER.match(text) if volume == 2 else None
        if n:
            seen[chapter.book - 1].append(int(n[1]))
        chapter.numbers.append(int(n[1]) if n else seen[chapter.book - 1][-1] if volume == 2 and seen[chapter.book - 1] else 1)
        chapter.paragraphs.append(text)
        chapter.pages.append(page)
        chapter.ends.append(end)
    if volume == 2 and list(seen) != list(SAYING_NUMBERS):
        wrong = [sorted(set(a) ^ set(b)) for a, b in zip(seen, SAYING_NUMBERS)]
        raise ValueError(f"{work}: the sayings' numbers do not run on: {wrong}")
    for book in books:
        found = out[book.slug]
        counts = len(found), sum(len(c.paragraphs) for c in found)
        if counts != (book.chapters, book.paragraphs):
            raise ValueError(f"{work}: {book.title}: chapters and paragraphs {counts}, not {(book.chapters, book.paragraphs)}")
    out[HISTORIES.slug] = [c for c in out.get(HISTORIES.slug, []) if c.key not in {f"chapter-{n}" for n in ELSEWHERE}]
    return {b.slug: out[b.slug] for b in books}


def build_document(book: Book, found: list[Chapter]) -> Document:
    scan = VOLUMES[book.volume][1]
    source_key = f"{SOURCE}/{scan}/{book.slug}"
    passages: list[Passage] = []
    for c in found:
        chapter_key = make_anchor(book.slug, c.key)
        # A question goes with its answer.
        cut = _pieces(c.paragraphs, [q for q in c.paragraphs if _QUESTION.match(q)])
        starts = [first for first, _ in cut]
        for n, (anchor, (first, body)) in enumerate(zip(piece_anchors(chapter_key, cut), cut), 1):
            after = max(starts[n], first + 1) if n < len(cut) else len(c.paragraphs)
            labels, part, parts = (None, None), n, len(cut)
            if book is SAYINGS:
                labels = (str(c.numbers[first]), str(c.numbers[after - 1]))
                same = [k for k, s in enumerate(starts)
                        if (c.numbers[s], c.numbers[(max(starts[k + 1], s + 1) if k + 1 < len(cut)
                                                     else len(c.paragraphs)) - 1]) == (c.numbers[first], c.numbers[after - 1])]
                part, parts = same.index(n - 1) + 1, len(same)
            reference = piece_reference(f"{book.title}, {c.name}" + ("" if labels[0] is None else ","), *labels, part, parts)
            if labels[0] is not None and parts > 1:
                reference += f" (part {part} of {parts})"
            passages.append(label_passage(Passage(
                content=body, reference=reference, anchor=anchor, chapter_key=chapter_key,
                chapter_label=c.label, position=len(passages), unit_label=None,
                metadata={"pages": [str(x) for x in range(c.pages[first], c.ends[after - 1] + 1)]}), scan))
    return Document(
        id=resolve_document_id(SOURCE, source_key, (SOURCE, scan, book.slug)),
        collection=SOURCE, title=book.title, author=AUTHOR, year=None,
        metadata={"source": f"The Paradise or Garden of the Holy Fathers, translated by E. A. Wallis Budge "
                            f"(vol. {book.volume}, London: Chatto & Windus, 1907), collated from the "
                            "Internet Archive's scans (1.2f)",
                  "source_key": source_key, "source_file": f"{scan}/",
                  "url": f"https://archive.org/details/{scan}",
                  "genre": "other", "anchor_scheme": ANCHOR_SCHEME},
        passages=passages)


def build_documents(data: dict[int, dict] | None = None) -> list[Document]:
    data = {v: read_text(work) for v, (work, _) in VOLUMES.items()} if data is None else data
    found = {v: chapters(v, d) for v, d in data.items()}
    return [build_document(b, found[b.volume][b.slug]) for b in BOOKS]


__all__ = ["BOOKS", "VOLUMES", "build_documents", "chapters"]
