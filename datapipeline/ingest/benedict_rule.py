"""The *Rule of St. Benedict*, translated by D. Oswald Hunter Blair (5.6a, the expansion
sweep's section 5): second edition (Fort-Augustus: Abbey Press, 1906), the English pages of
pp. 3–193, which face the Latin.

No one has typed this translation, so its text is the OCR of three scans of it voted word by
word (the reader `collated` of `ocr/typed.py`, OCR work `hunter-blair-benedict-rule`): two of
the second edition and one of the third (1914), and checked against the first.

The Prologue and the seventy-three chapters are the sections, cited by the number everyone uses
("The Rule of St. Benedict, Chapter 58"); a chapter's title stands first in its text. Left out:
the Latin, the dates in the margin on which each part is read, and the notes at the back.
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

WORK = "hunter-blair-benedict-rule"
SCAN = "ruleofstbenedict00bene_1"
SOURCE = "church-fathers"
SLUG, TITLE, AUTHOR = "the-rule", "The Rule of St. Benedict", "Benedict of Nursia"
SOURCE_KEY = f"{SOURCE}/{SCAN}/{SLUG}"
PROLOGUE = "PROLOGUE OF OUR MOST HOLY FATHER SAINT BENEDICT TO HIS RULE."
CHAPTERS, PARAGRAPHS = 73, 273       # in the frozen text, the titles with them
INSTRUMENTS = 72      # of Good Works, in Chapter 4; the first stands unnumbered
_ENDS = re.compile(r"[.?!:][\"')]*$")
_CHAPTER = re.compile(r"^([IVXLC]+)\. ((?:At|How|If|In|Of|That|What|Whether) .+\.)$")


@dataclass
class Section:
    key: str
    label: str
    paragraphs: list[str] = field(default_factory=list)
    pages: list[int] = field(default_factory=list)      # the page each opens on
    end: int = 0


def sections(data: dict) -> list[Section]:
    """The Prologue and the chapters; raises unless every one is there, in order."""
    ends = {p["id"]: int(p["pages"][-1]) for p in data["passages"]}
    out: list[Section] = []
    count = last = 0
    for para in read_paragraphs(data):
        text, page = para.text.strip(), int(para.page)
        if text[0].islower() or not _ENDS.search(text):
            raise ValueError(f"{WORK}: a paragraph cut short on p. {page}: {text[:60]!r}")
        chapter = _CHAPTER.match(text)
        if out and (chapter or text == PROLOGUE):
            out[-1].end = min(last, page)
        if text == PROLOGUE:
            out.append(Section("prologue", "Prologue"))
        elif chapter:
            number = from_roman(chapter[1])
            if number != len(out):
                raise ValueError(f"{WORK}: Chapter {number} where {len(out)} is due")
            out.append(Section(f"chapter-{number}", f"Chapter {number}, {chapter[2].rstrip('.')}",
                               [chapter[2]], [page]))
        elif not out:
            raise ValueError(f"{WORK}: text before the Prologue: {text[:60]!r}")
        else:
            out[-1].paragraphs.append(text)
            out[-1].pages.append(page)
        count += 1
        last = ends[para.source]
        out[-1].end = max(page, last)
    if len(out) != CHAPTERS + 1:
        raise ValueError(f"{WORK}: {len(out) - 1} chapters, not {CHAPTERS}")
    if count != PARAGRAPHS:
        raise ValueError(f"{WORK}: {count} paragraphs, not {PARAGRAPHS}")
    if empty := [s.label for s in out if len(s.paragraphs) <= (s.key != "prologue")]:
        raise ValueError(f"{WORK}: no text under {empty}")
    numbers = [int(m[1]) for p in out[4].paragraphs if (m := re.match(r"(\d+)\. ", p))]
    if numbers != list(range(2, INSTRUMENTS + 1)):
        raise ValueError(f"{WORK}: the instruments of Chapter 4 are out of order: {numbers}")
    return out


def build_documents(data: dict | None = None) -> list[Document]:
    data = read_text(WORK) if data is None else data
    passages: list[Passage] = []
    for section in sections(data):
        chapter_key = make_anchor(SLUG, section.key)
        cut = _pieces(section.paragraphs,
                      section.paragraphs[:1] if section.key != "prologue" else ())
        base = f"{TITLE}, {section.label.partition(',')[0]}"
        pages = section.pages + [section.end]
        for n, (anchor, (first, body)) in enumerate(zip(piece_anchors(chapter_key, cut), cut), 1):
            after = max(cut[n][0], first + 1) if n < len(cut) else len(section.paragraphs)
            passages.append(label_passage(Passage(
                content=body, reference=piece_reference(base, None, None, n, len(cut)),
                anchor=anchor, chapter_key=chapter_key, chapter_label=section.label,
                position=len(passages), unit_label=None,
                # The English stands on the odd pages, the Latin facing it.
                metadata={"pages": [str(x) for x in range(pages[first], pages[after] + 1, 2)]}),
                data["metadata"]["scan_id"]))
    return [Document(
        id=resolve_document_id(SOURCE, SOURCE_KEY, (SOURCE, SCAN, SLUG)),
        collection=SOURCE, title=TITLE, author=AUTHOR, year=None,
        metadata={"source": "D. Oswald Hunter Blair's translation (The Rule of St. Benedict, "
                            "second edition, Fort-Augustus: Abbey Press, 1906), from three "
                            "Internet Archive scans (1.2f)",
                  "source_key": SOURCE_KEY, "source_file": f"{SCAN}/",
                  "url": f"https://archive.org/details/{SCAN}",
                  "genre": "rule", "anchor_scheme": ANCHOR_SCHEME},
        passages=passages)]


__all__ = ["WORK", "build_documents", "sections"]
