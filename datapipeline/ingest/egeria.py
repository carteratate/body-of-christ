"""Egeria's *Pilgrimage* (5.6a, the expansion sweep's section 5): *The Pilgrimage of Etheria*,
translated by M. L. McClure and C. L. Feltoe (Translations of Christian Literature; London: SPCK,
1919), pp. 1–96, from A. K. M. Adam's typed text (CCEL) corrected against the scan
`pilgrimageofethe00mccliala` (`ocr/typed.py`, OCR work `mcclure-egeria`).

One document. Each of the translators' titles opens a chapter, cited by its title. In the second
part, on the services at Jerusalem, a chapter is a numbered title of one of its eight parts
("Holy Week and the Festivals at Easter: Good Friday"); titles lettered (a), (b) stay in the text.
Left out: the introduction, the footnotes, and "(Much is wanting.)" over the first line, where the
only manuscript begins in mid-sentence, and the title "Jerusalem" over the second part. Its other gaps are marked in the text, as printed.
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
from normalize.text import fold_ligatures  # noqa: E402
from ocr.fixes import read_text  # noqa: E402
from ocr.label import label_passage  # noqa: E402
from registry import ANCHOR_SCHEME, resolve_document_id  # noqa: E402

WORK = "mcclure-egeria"
SCAN = "pilgrimageofethe00mccliala"
SOURCE = "church-fathers"
SLUG, TITLE, AUTHOR = "pilgrimage", "The Pilgrimage of Etheria", "Egeria"
SOURCE_KEY = f"{SOURCE}/{SCAN}/{SLUG}"
PARAGRAPHS = 168      # in the frozen text, the titles with them
JOURNEYS = (
    "The Approach to Sinai", "The Ascent of Sinai", "Horeb", "The Bush",
    "The Sites in the Valley and the Return to Faran", "Faran to Clysma",
    "Clysma to the City of Arabia", "Rameses",
    "Epiphany at the City of Arabia. Return to Jerusalem", "Visit to the Jordan Valley", "Mount Nebo", "Visit to Ausitis",
    "The City of Melchizedek", "Ænon", "The City of Elijah. The Brook Cherith",
    "Burial-Place of Job. Return to Jerusalem", "Journey into Mesopotamia",
    "Antioch to Mesopotamia. The Crossing of the Euphrates", "Edessa",
    "The Story of King Abgarus", "Charræ (Haran)", "Rachel's Well. The Return to Antioch",
    "Antioch to Tarsus", "Visit to S. Thecla's Church. Return to Constantinople",
)
SERVICES = "Jerusalem"                    # the print's title over the second part
PARTS = (3, 2, 4, 5, 13, 2, 5, 0)         # the numbered titles in each of its parts
_FURNITURE = "(Much is wanting.)"
_PART = re.compile(r"^([IVX]+)\. (?=[A-Z])")
_NUMBERED = re.compile(r"^(\d+)\. (?=[A-Z\"])")
_LETTERED = re.compile(r"^\([a-e]\) [A-Z]")
_GAP = re.compile(r"^\[A leaf is (?:torn out|wanting)\.\]$")
_ENDS = (".", "?", "!", '"', ":", "…", "]")
_SLIP = re.compile(r"\d| —|— |  |\.\.|\w [,;:?!.]|[a-z][,;:][a-z]|\" [a-z]+ \"|[a-rt-z]' [a-z]| \"[,;:.]|[{}*/\\^•_|<>]")


@dataclass
class Section:
    key: str
    label: str
    heads: list[str]                                    # its titles, as the text prints them
    paragraphs: list[str] = field(default_factory=list)
    pages: list[int] = field(default_factory=list)      # the page each opens on
    end: int = 0


def _short(title: str) -> str:
    """A numbered title for a label: without its number, its first lettered part, and what
    follows a dash."""
    title = _NUMBERED.sub("", title).split("—")[0]
    return title.rstrip(".").split(". ")[0]


def sections(data: dict) -> list[Section]:
    """The chapters; raises unless every title is there, in order, over its text."""
    ends = {p["id"]: int(p["pages"][-1]) for p in data["passages"]}
    out: list[Section] = []
    part, part_title, number, count, last = 0, "", 0, 0, 0
    services = False
    pending: list[tuple[str, int]] = []      # a part's title, waiting for its first chapter

    def opens(key: str, label: str, title: str, page: int) -> None:
        if out:
            out[-1].end = min(last, page)
        held, held_page = "\n\n".join(t for t, _ in pending), pending[0][1] if pending else page
        heads = [t for t, _ in pending] + ([title] if title else [])
        out.append(Section(key, label, heads, heads[:], [held_page] * bool(held) + [page] * bool(title)))
        pending.clear()

    for para in read_paragraphs(data):
        text, page = para.text.strip(), int(para.page)
        count += 1
        if text == _FURNITURE:
            continue
        if slip := _SLIP.search(_NUMBERED.sub("", text)):
            raise ValueError(f"{WORK}: a slip on p. {page}: "
                             f"{text[max(0, slip.start() - 20):slip.end() + 20]!r}")
        if not services and text in JOURNEYS:
            if text != JOURNEYS[len(out)]:
                raise ValueError(f"{WORK}: {text!r} where {JOURNEYS[len(out)]!r} is due")
            opens(text, fold_ligatures(text), text, page)     # labels carry no ligature
        elif text == SERVICES:
            if len(out) != len(JOURNEYS):
                raise ValueError(f"{WORK}: {SERVICES} after {len(out)} titles, not {len(JOURNEYS)}")
            services = True
        elif services and (m := _PART.match(text)):
            if from_roman(m[1]) != part + 1 or number != (PARTS[part - 1] if part else 0):
                raise ValueError(f"{WORK}: part {m[1]} after part {part}, {number}")
            part, part_title, number = part + 1, text[m.end():], 0
            pending.append((text, page))
        elif services and (m := _NUMBERED.match(text)):
            if int(m[1]) != number + 1:
                raise ValueError(f"{WORK}: part {part}: {m[1]} where {number + 1} is due")
            number += 1
            opens(f"part-{part}/{number}", f"{part_title}: {_short(text)}", text, page)
        else:
            if pending:                       # a part whose text opens before any number
                opens(f"part-{part}", part_title, "", page)
            if not out:
                raise ValueError(f"{WORK}: text before the first title: {text[:60]!r}")
            if _LETTERED.match(text):
                out[-1].heads.append(text)
            elif not _GAP.match(text) and (text[0].islower() or not text.endswith(_ENDS)):
                raise ValueError(f"{WORK}: a paragraph cut short on p. {page}: {text[-60:]!r}")
            out[-1].paragraphs.append(text)
            out[-1].pages.append(page)
        last = ends[para.source]
        if out and not pending:
            out[-1].end = max(page, last)
    if (part, number) != (len(PARTS), PARTS[-1]):
        raise ValueError(f"{WORK}: the text ends in part {part}, {number}")
    if count != PARAGRAPHS:
        raise ValueError(f"{WORK}: {count} paragraphs, not {PARAGRAPHS}")
    if empty := [s.label for s in out if len(s.paragraphs) <= len(s.heads)]:
        raise ValueError(f"{WORK}: no text under {empty}")
    return out


def build_documents(data: dict | None = None) -> list[Document]:
    data = read_text(WORK) if data is None else data
    passages: list[Passage] = []
    for section in sections(data):
        chapter_key = make_anchor(SLUG, *fold_ligatures(section.key).split("/"))
        cut = _pieces(section.paragraphs, section.heads)
        pages = section.pages + [section.end]
        for n, (anchor, (first, body)) in enumerate(zip(piece_anchors(chapter_key, cut), cut), 1):
            after = max(cut[n][0], first + 1) if n < len(cut) else len(section.paragraphs)
            passages.append(label_passage(Passage(
                content=fold_ligatures(body),
                reference=piece_reference(f"{TITLE}, {section.label}", None, None, n, len(cut)),
                anchor=anchor, chapter_key=chapter_key, chapter_label=section.label,
                position=len(passages), unit_label=None,
                metadata={"pages": [str(x) for x in range(pages[first], pages[after] + 1)]}),
                data["metadata"]["scan_id"]))
    return [Document(
        id=resolve_document_id(SOURCE, SOURCE_KEY, (SOURCE, SCAN, SLUG)),
        collection=SOURCE, title=TITLE, author=AUTHOR, year=None,
        metadata={"source": "M. L. McClure and C. L. Feltoe's translation (London: SPCK, 1919), "
                            "A. K. M. Adam's typed text (CCEL) corrected against the Internet "
                            "Archive scan (1.2f)",
                  "source_key": SOURCE_KEY, "source_file": f"{SCAN}/",
                  "url": f"https://archive.org/details/{SCAN}",
                  "genre": "other", "anchor_scheme": ANCHOR_SCHEME},
        passages=passages)]


__all__ = ["TITLE", "WORK", "build_documents", "sections"]
