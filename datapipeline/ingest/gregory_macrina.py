"""St. Gregory of Nyssa's *Life of St. Macrina* (5.6a, the expansion sweep's section 5): W. K.
Lowther Clarke's translation (Early Church Classics; London: SPCK, 1916), pp. 17–79, from Roger
Pearse's transcription checked against the scan `ldpd_11899093_000` (`ocr/typed.py`, OCR work
`clarke-gregory-macrina`).

One document. Each of the translator's titles opens a section, cited by its title ("The Life of
St. Macrina, Macrina's Dying Prayer"). Left out: Clarke's introduction and notes, and the columns
of Migne's Greek in the margin.
"""
from __future__ import annotations

import os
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

WORK = "clarke-gregory-macrina"
SCAN = "ldpd_11899093_000"
SOURCE = "church-fathers"
SLUG, TITLE, AUTHOR = "life-of-st-macrina", "The Life of St. Macrina", "Gregory of Nyssa"
SOURCE_KEY = f"{SOURCE}/{SCAN}/{SLUG}"
PARAGRAPHS = 139      # in the frozen text, the titles with them
TITLES = (
    "Introduction",
    "Macrina's Parents",
    "The Birth of Macrina",
    "Macrina's Childhood",
    "Her Betrothal",
    "Death of the Young Man",
    "Macrina Resolves Never to Leave Her Mother",
    "Basil Returns from the University",
    "The Story of Naucratius",
    "The Tragic Death of Naucratius",
    "Macrina the One Support of Her Mother",
    "Mother and Daughter Make Further Progress in the Ascetic Life",
    "Peter, the Youngest Brother",
    "Death of the Mother",
    "Basil Dies after a Noble Career",
    "Gregory Resolves to Visit His Sister",
    "Gregory Comes to the Monastery and Finds Macrina on Her Death Bed",
    "She Sends Gregory Away to Rest Himself",
    "Gregory Returns to Macrina, Who Recalls the Events of Her Childhood",
    "The Events of the Next Day: Macrina's Last Hours",
    "Macrina's Dying Prayer",
    "Gregory Performs the Last Offices",
    "The Sisters' Lament for Their Abbess",
    "Vestiana Comes to Help Gregory",
    "They Find on the Body Marks of Macrina's Sanctity",
    "The Story of a Scar",
    "The All-Night Vigil: A Crowd of Visitors Arrives",
    "Gregory Makes the Funeral Arrangements",
    "Arrival at the Church: The Burial Service",
    "The Family Grave Is Opened",
    "The Funeral Over, Gregory Returns Home",
    "The Soldier's Story",
    "Conclusion",
)
# The print's address, over the first title, and its last line.
_FURNITURE = ("[TO THE MONK OLYMPIUS]", "THE END")
_ENDS = ('.', '?', '!', '"', "'", "—", ":")


@dataclass
class Section:
    title: str
    paragraphs: list[str] = field(default_factory=list)
    pages: list[int] = field(default_factory=list)      # the page each opens on
    end: int = 0


def sections(data: dict) -> list[Section]:
    """The Life's sections; raises unless every title is there, in order, over its text."""
    ends = {p["id"]: int(p["pages"][-1]) for p in data["passages"]}
    out: list[Section] = []
    count = last = 0
    for para in read_paragraphs(data):
        text, page = para.text.strip(), int(para.page)
        count += 1
        if text in _FURNITURE:
            continue
        if text in TITLES:
            if text != TITLES[len(out)]:
                raise ValueError(f"{WORK}: {text!r} where {TITLES[len(out)]!r} is due")
            if out:
                out[-1].end = min(last, page)
            out.append(Section(text))
        elif not out:
            raise ValueError(f"{WORK}: text before the first title: {text[:60]!r}")
        elif text[0].islower() or not text.endswith(_ENDS):
            raise ValueError(f"{WORK}: a paragraph cut short on p. {page}: {text[:60]!r}")
        out[-1].paragraphs.append(text)
        out[-1].pages.append(page)
        last = ends[para.source]
        out[-1].end = max(page, last)
    if len(out) != len(TITLES):
        raise ValueError(f"{WORK}: {len(out)} titles, not {len(TITLES)}")
    if count != PARAGRAPHS:
        raise ValueError(f"{WORK}: {count} paragraphs, not {PARAGRAPHS}")
    if empty := [s.title for s in out if len(s.paragraphs) < 2]:
        raise ValueError(f"{WORK}: no text under {empty}")
    return out


def build_documents(data: dict | None = None) -> list[Document]:
    data = read_text(WORK) if data is None else data
    passages: list[Passage] = []
    for section in sections(data):
        chapter_key = make_anchor(SLUG, section.title)
        cut = _pieces(section.paragraphs, section.paragraphs[:1])
        pages = section.pages + [section.end]
        for n, (anchor, (first, body)) in enumerate(zip(piece_anchors(chapter_key, cut), cut), 1):
            after = max(cut[n][0], first + 1) if n < len(cut) else len(section.paragraphs)
            passages.append(label_passage(Passage(
                content=body,
                reference=piece_reference(f"{TITLE}, {section.title}", None, None, n, len(cut)),
                anchor=anchor, chapter_key=chapter_key, chapter_label=section.title,
                position=len(passages), unit_label=None,
                metadata={"pages": [str(x) for x in range(pages[first], pages[after] + 1)]}),
                data["metadata"]["scan_id"]))
    return [Document(
        id=resolve_document_id(SOURCE, SOURCE_KEY, (SOURCE, SCAN, SLUG)),
        collection=SOURCE, title=TITLE, author=AUTHOR, year=None,
        metadata={"source": "W. K. Lowther Clarke's translation (London: SPCK, 1916), Roger "
                            "Pearse's transcription checked against the Internet Archive scan "
                            "(1.2f)",
                  "source_key": SOURCE_KEY, "source_file": f"{SCAN}/",
                  "url": f"https://archive.org/details/{SCAN}",
                  "genre": "other", "anchor_scheme": ANCHOR_SCHEME},
        passages=passages)]


__all__ = ["WORK", "build_documents", "sections"]
