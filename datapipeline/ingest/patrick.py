"""St. Patrick's two writings (5.6a, the expansion sweep's section 5): the *Confession* and the
*Letter* to the soldiers of Coroticus, in Newport J. D. White's translation (*St. Patrick: His
Writings and Life*, Translations of Christian Literature; London: SPCK, 1920), pp. 31–51 and
54–60, collated from two scans and read against the page images (`ocr/typed.py`, OCR work
`white-patrick`).

Two documents. Each is one chapter, its passages packed from whole numbered sections and cited
by them ("The Confession of St. Patrick, §16–18"). Left out: White's introductions and notes,
his references to the Bible at the foot of the page, the Lorica (a hymn attributed to Patrick),
the three Sayings, and Muirchu's *Life*.
"""
from __future__ import annotations

import os
import re
import sys
from dataclasses import dataclass, field

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from identity import anchor as make_anchor  # noqa: E402
from ingest.cyril_scans import MAX_CHARS  # noqa: E402
from ingest.cyril_vol47 import read_paragraphs  # noqa: E402
from ingest.pieces import pack_units, piece_reference  # noqa: E402
from model import Document, Passage  # noqa: E402
from normalize.text import fold_ligatures  # noqa: E402
from ocr.fixes import read_text  # noqa: E402
from ocr.label import label_passage  # noqa: E402
from registry import ANCHOR_SCHEME, resolve_document_id  # noqa: E402

WORK = "white-patrick"
SCAN = "stpatrickhiswrit00whituoft"
SOURCE = "church-fathers"
AUTHOR = "Patrick"


@dataclass(frozen=True)
class Writing:
    heading: str        # the print's title
    slug: str
    title: str
    genre: str
    sections: int
    paragraphs: int


WRITINGS = (
    Writing("CONFESSION", "confession", "The Confession of St. Patrick", "other", 62, 75),
    Writing("THE LETTER", "letter-to-the-soldiers-of-coroticus",
            "Letter to the Soldiers of Coroticus", "letter", 21, 25),
)
_NUMBER = re.compile(r"^(\d+)\. (?=[A-Z])")
# What the collation could leave behind: a note's number, a stray mark, a space beside a stop or a dash
# (after its number a section has no figure in it).
_SLIP = re.compile(r"\d| —|— |  |\.\.|\w [,;:?!.]|[a-z][,;:][a-z]|[{}*/\\^•_|<>]")


@dataclass
class Section:
    number: int
    paragraphs: list[str] = field(default_factory=list)
    pages: list[int] = field(default_factory=list)      # the page each opens on
    end: int = 0


def sections(data: dict) -> dict[str, list[Section]]:
    """Each writing's numbered sections; raises unless every one is there, in order."""
    ends = {p["id"]: int(p["pages"][-1]) for p in data["passages"]}
    headings = [w.heading for w in WRITINGS]
    out: dict[str, list[Section]] = {}
    here: list[Section] = []
    last = 0
    for para in read_paragraphs(data):
        text, page = para.text.strip(), int(para.page)
        if text in headings:
            if text != headings[len(out)]:
                raise ValueError(f"{WORK}: {text} where {headings[len(out)]} is due")
            if here:                              # the next title opens a page of its own
                here[-1].end = max(int(p) for x in data["passages"] for p in x["pages"]
                                   if int(p) < page)
            here = out[text] = []
            continue
        if slip := _SLIP.search(_NUMBER.sub("", text)):
            raise ValueError(f"{WORK}: a slip on p. {page}: "
                             f"{_NUMBER.sub('', text)[max(0, slip.start() - 20):slip.end() + 10]!r}")
        if number := _NUMBER.match(text):
            if int(number[1]) != len(here) + 1:
                raise ValueError(f"{WORK}: section {number[1]} where {len(here) + 1} is due")
            if here:
                here[-1].end = min(last, page)
            here.append(Section(int(number[1])))
        here[-1].paragraphs.append(text)
        here[-1].pages.append(page)
        last = ends[para.source]
        here[-1].end = max(page, last)
    for w in WRITINGS:
        found = out.get(w.heading, [])
        count = sum(len(s.paragraphs) for s in found)
        if (len(found), count) != (w.sections, w.paragraphs):
            raise ValueError(f"{WORK}: {w.title}: {len(found)} sections and {count} paragraphs, "
                             f"not {w.sections} and {w.paragraphs}")
    return out


def source_key(writing: Writing) -> str:
    return f"{SOURCE}/{SCAN}/{writing.slug}"


def _document(writing: Writing, found: list[Section], scan_id: str) -> Document:
    chapter_key = make_anchor(writing.slug)
    passages: list[Passage] = []
    pieces = pack_units([(str(s.number), "\n\n".join(s.paragraphs)) for s in found], MAX_CHARS)
    if not all(p.opens for p in pieces):
        raise ValueError(f"{WORK}: a passage opens inside a section")
    for piece in pieces:
        first, last = found[piece.first], found[piece.last]
        passages.append(label_passage(Passage(
            content=fold_ligatures(piece.text),
            reference=piece_reference(f"{writing.title},", f"§{first.number}",
                                      str(last.number) if last is not first else None, 1, 1),
            anchor=make_anchor(writing.slug, str(first.number)), chapter_key=chapter_key,
            chapter_label=writing.title, position=len(passages), unit_label=None,
            metadata={"pages": [str(x) for x in range(first.pages[0], last.end + 1)]}), scan_id))
    return Document(
        id=resolve_document_id(SOURCE, source_key(writing), (SOURCE, SCAN, writing.slug)),
        collection=SOURCE, title=writing.title, author=AUTHOR, year=None,
        metadata={"source": "Newport J. D. White's translation (St. Patrick: His Writings and "
                            "Life, London: SPCK, 1920), collated from two Internet Archive "
                            "scans (1.2f)",
                  "source_key": source_key(writing), "source_file": f"{SCAN}/",
                  "url": f"https://archive.org/details/{SCAN}",
                  "genre": writing.genre, "anchor_scheme": ANCHOR_SCHEME},
        passages=passages)


def build_documents(data: dict | None = None) -> list[Document]:
    data = read_text(WORK) if data is None else data
    found = sections(data)
    return [_document(w, found[w.heading], data["metadata"]["scan_id"]) for w in WRITINGS]


__all__ = ["WORK", "WRITINGS", "build_documents", "sections"]
