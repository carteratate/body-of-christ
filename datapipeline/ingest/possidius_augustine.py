"""Possidius's *Life of St. Augustine*, translated by Herbert T. Weiskotten (5.6a, the expansion
sweep's section 5): *Sancti Augustini Vita scripta a Possidio episcopo* (Princeton: Princeton
University Press, 1919), the English pages facing the Latin of pp. 38–144, from Roger Pearse's
transcription checked against the scan `sanctiaugustiniv00poss` (`ocr/typed.py`, OCR work
`weiskotten-possidius-life`).

One document, a section for the Preface and each of the thirty-one chapters. The chapter
headings are the labels. Left out: the Latin, the introduction, the notes and the title. Chapter
XXX is mostly Augustine's letter to Honoratus (Letter 228), which Possidius copies out: the
passages that hold only the letter carry Augustine's name.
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

WORK = "weiskotten-possidius-life"
SCAN = "sanctiaugustiniv00poss"
SOURCE = "church-fathers"
SLUG = "life-of-augustine"
TITLE = "Life of St. Augustine"
AUTHOR = "Possidius"
YEAR = 431      # between 431 and 439 (Quasten III, Spanish, p. 409)
CHAPTERS = 31
LETTER_CHAPTER = 30
# The paragraphs of the Preface and each chapter of the frozen text.
PARAGRAPHS = (1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 2, 1, 1, 1, 2, 2, 3, 1, 1, 1, 3, 1, 3, 1, 1,
               3, 3, 1, 17, 4)
_PRINT_TITLE = "LIFE OF SAINT AUGUSTINE WRITTEN BY THE BISHOP POSSIDIUS"
_CHAPTER = re.compile(r"^CHAPTER ([IVXL]+)\. (.+)$")
# Paragraphs the transcription begins at a page's head and the print runs on.
_RUNS_ON = ("His spoons only were silver", "Furthermore he said that in the life and habits")
# The second lines of the two couplets, run into the first by the transcription.
_VERSE = re.compile(r" (?=May not at this table|These words thou readest)")


@dataclass
class Section:
    key: str
    label: str
    paragraphs: list[str] = field(default_factory=list)
    pages: list[int] = field(default_factory=list)   # the page each opens on, then the last's end


def clean(text: str) -> str:
    """A paragraph with its dashes and spacing set as one."""
    text = re.sub(r"\s*-{2,}\s*|\s*—\s*", "—", _VERSE.sub("\n", text))
    text = re.sub(r"[ \t]+([,;:?!]|\.(?! \.))(?=[\s'\"]|$)", r"\1", text)
    return re.sub(r" {2,}", " ", text).strip()


def sections(data: dict) -> list[Section]:
    ends = {p["id"]: int(p["pages"][-1]) for p in data["passages"]}
    out: list[Section] = []
    end = 0

    def close(page: int) -> None:
        if out:
            out[-1].pages.append(min(end, page))

    for para in read_paragraphs(data):
        text, page = para.text.strip(), int(para.page)
        if text == _PRINT_TITLE:
            continue
        m = _CHAPTER.match(text)
        if text == "PREFACE" or m:
            close(page)
            n = from_roman(m[1]) if m else 0
            if n != len(out):
                raise ValueError(f"{WORK}: out of order: {text[:60]!r}")
            out.append(Section(f"chapter-{n}", f"Chapter {m[1]}, {m[2]}") if m
                       else Section("preface", "Preface"))
        elif not out:
            raise ValueError(f"{WORK}: text before the Preface: {text[:60]!r}")
        elif text.startswith(_RUNS_ON):
            out[-1].paragraphs[-1] += " " + clean(text)
        else:
            out[-1].paragraphs.append(clean(text))
            out[-1].pages.append(page)
        end = ends[para.source]
    close(end)
    if len(out) != CHAPTERS + 1 or not all(s.paragraphs for s in out):
        raise ValueError(f"{WORK}: {len(out) - 1} chapters, not {CHAPTERS}, or one empty")
    return out


def source_key() -> str:
    return f"{SOURCE}/{SCAN}/{SLUG}"


def build_documents(data: dict | None = None) -> list[Document]:
    frozen = data is None
    data = read_text(WORK) if data is None else data
    read = sections(data)
    found = tuple(len(s.paragraphs) for s in read)
    if frozen and found != PARAGRAPHS:
        raise ValueError(f"{WORK}: paragraphs lost or added: {found}, not {PARAGRAPHS}")
    passages: list[Passage] = []
    for section in read:
        chapter_key = make_anchor(SLUG, section.key)
        paras, pages = section.paragraphs, section.pages
        cut = _pieces(paras, ())
        for n, (anchor, (first, body)) in enumerate(zip(piece_anchors(chapter_key, cut), cut), 1):
            after = max(cut[n][0], first + 1) if n < len(cut) else len(paras)
            letter = section.key == f"chapter-{LETTER_CHAPTER}" and n > 1
            passages.append(label_passage(Passage(
                content=body, passage_author="Augustine" if letter else None,
                reference=piece_reference(f"{TITLE}, {section.label}", None, None, n, len(cut)),
                anchor=anchor, chapter_key=chapter_key, chapter_label=section.label,
                position=len(passages), unit_label=None,
                # The English is on the odd pages, facing the Latin.
                metadata={"pages": [str(x) for x in range(pages[first], pages[after] + 1, 2)]}),
                data["metadata"]["scan_id"]))
    return [Document(
        id=resolve_document_id(SOURCE, source_key(), (SOURCE, SLUG)),
        collection=SOURCE, title=TITLE, author=AUTHOR, year=YEAR,
        metadata={"source": "Herbert T. Weiskotten's Sancti Augustini Vita (Princeton, 1919), "
                            "Roger Pearse's transcription checked against the Internet Archive "
                            "scan (1.2f)",
                  "source_key": source_key(), "source_file": f"{SCAN}/",
                  "url": f"https://archive.org/details/{SCAN}",
                  "genre": "other", "anchor_scheme": ANCHOR_SCHEME},
        passages=passages)]


__all__ = ["TITLE", "WORK", "build_documents", "clean", "sections", "source_key"]
