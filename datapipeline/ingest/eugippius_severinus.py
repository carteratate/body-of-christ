"""Eugippius, The Life of Saint Severinus, translated by George W. Robinson (Cambridge:
Harvard University Press, 1914): one document (corpus-cleanup 5.6a, the expansion sweep's
section 5; the bridge session for Carter approved the download on 14 Dec 2026).

The text is the Internet Archive scan `saintseverinus00eugiuoft`, cleaned under 1.2f and
proofread against the page images (`ocr/works/robinson-eugippius-severinus.json` and its
fixes), read from the frozen text `ocr/texts/robinson-eugippius-severinus.json`.

Its sections, in the order printed:
- "Letter to Paschasius": Eugippius's letter sending the work;
- "Table of Chapters": his summary of the 46 chapters, one paragraph each;
- "Chapter I" to "Chapter XLVI": the Life (the *Commemoratorium*);
- "Letter of Paschasius": the deacon Paschasius's reply, a work of its own in the document
  (D6), credited to him.

Each section's printed heading ("LETTER OF EUGIPPIUS TO PASCHASIUS", "CHAPTER I") goes to
its label; the book's title over Chapter I is left out with it. Running heads, page
numbers, Robinson's notes and their calls, his introduction, the appendix and the indexes
are left out in the clean-up (rule G). A passage is paragraphs packed up to `MAX_CHARS`, as
for Cyril's scans; every passage carries the scanned-text label (`ocr.label`).
"""
from __future__ import annotations

import os
import re
import sys
from dataclasses import dataclass, field

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from identity import PIECE_MARK, anchor as make_anchor  # noqa: E402
from ingest.cyril_scans import _pieces  # noqa: E402
from ingest.pieces import piece_reference  # noqa: E402
from ingest.scanned_books import curl_quotes  # noqa: E402
from model import Document, Passage, Work  # noqa: E402
from normalize.text import clean_text  # noqa: E402
from ocr.fixes import read_text  # noqa: E402
from ocr.label import label_passage  # noqa: E402
from registry import ANCHOR_SCHEME, resolve_document_id  # noqa: E402

WORK = "robinson-eugippius-severinus"
SCAN = "saintseverinus00eugiuoft"
SOURCE = "church-fathers"
SLUG = "life-of-saint-severinus"
TITLE = "The Life of Saint Severinus"
AUTHOR = "Eugippius"
TRANSLATION = "George W. Robinson (1914)"
YEAR = 511          # `document_facts.py` holds the date and its source
CHAPTERS = 46
PASCHASIUS = "Paschasius the Deacon"
PASCHASIUS_KEY = "letter-of-paschasius"
# Gregory the Great, Dialogues IV 40 (42 in the Latin editions): he kept to Laurentius until he died.
PASCHASIUS_NOTE = ("The writer supported Laurentius against Pope Symmachus in the disputed papal "
                   "election of 498, and did so until his death; Gregory the Great says that he "
                   "erred through ignorance, not malice.")

_ROMAN = {"I": 1, "V": 5, "X": 10, "L": 50}
_CHAPTER = re.compile(r"^CHAPTER ([IVXL]+)\.?$")
_LETTER_EUGIPPIUS = re.compile(r"^LETTER OF EUGIPPIUS TO(?: PASCHASIUS)?$")
_LETTER_PASCHASIUS = re.compile(r"^LETTER OF PASCHASIUS TO(?: EUGIPPIUS)?$")
_TABLE = re.compile(r"^TABLE OF CHAPTERS$")
# The book's title over Chapter I, in one heading paragraph or two.
_TITLE_LINES = frozenset({"THE", "THE LIFE OF SAINT SEVERINUS", "LIFE OF SAINT SEVERINUS",
                          "PASCHASIUS", "EUGIPPIUS"})


def _roman(numeral: str) -> int:
    total = 0
    for a, b in zip(numeral, numeral[1:] + " "):
        v = _ROMAN[a]
        total += -v if b != " " and _ROMAN[b] > v else v
    return total


@dataclass
class _Para:
    text: str
    pages: list[str]


@dataclass
class Section:
    key: str
    label: str
    paras: list[_Para] = field(default_factory=list)
    work: str | None = None


def read_paragraphs(data: dict) -> list[_Para]:
    out: list[_Para] = []
    for p in data["passages"]:
        for k, q in enumerate(p["text"].split("\n\n")):
            if not q.strip():
                continue
            # A passage whose first paragraph runs on from the passage before (`continues`).
            if k == 0 and p.get("continues") and out:
                out[-1].text = f"{out[-1].text} {q.strip()}"
                out[-1].pages = sorted(set(out[-1].pages) | set(p["pages"]), key=int)
                continue
            out.append(_Para(q.strip(), list(p["pages"])))
    return out


def sections(data: dict | None = None) -> list[Section]:
    """The document's sections in order. Raises when the text's headings are not the
    book's: a letter, the table, Chapters I to XLVI in order, Paschasius's letter."""
    data = data if data is not None else read_text(WORK)
    out: list[Section] = []
    for p in read_paragraphs(data):
        if _LETTER_EUGIPPIUS.match(p.text):
            out.append(Section("letter-to-paschasius", "Letter to Paschasius"))
        elif _TABLE.match(p.text):
            out.append(Section("table-of-chapters", "Table of Chapters"))
        elif (m := _CHAPTER.match(p.text)):
            n = _roman(m.group(1))
            out.append(Section(f"chapter-{n}", f"Chapter {m.group(1)}"))
        elif _LETTER_PASCHASIUS.match(p.text):
            out.append(Section(PASCHASIUS_KEY, "Letter of Paschasius", work=PASCHASIUS_KEY))
        elif p.text in _TITLE_LINES and (not out or not out[-1].paras):
            continue      # the rest of a heading the print sets over two lines
        elif p.text == "THE LIFE OF SAINT SEVERINUS":
            continue      # the title the print repeats over Chapter I, after the Table
        elif not out:
            raise ValueError(f"{WORK}: text before the first heading: {p.text[:60]!r}")
        else:
            out[-1].paras.append(p)
    keys = [s.key for s in out]
    expected = (["letter-to-paschasius", "table-of-chapters"]
                + [f"chapter-{n}" for n in range(1, CHAPTERS + 1)] + [PASCHASIUS_KEY])
    if keys != expected:
        raise ValueError(f"{WORK}: sections {keys} are not the book's")
    if empty := [s.label for s in out if not s.paras]:
        raise ValueError(f"{WORK}: empty sections {empty}")
    return out


def source_key() -> str:
    return f"{SOURCE}/{SCAN}/{SLUG}"


def build_document(data: dict | None = None) -> Document:
    data = data if data is not None else read_text(WORK)
    did = resolve_document_id(SOURCE, source_key(), (SOURCE, SLUG))
    passages: list[Passage] = []
    for section in sections(data):
        chapter_key = make_anchor(SLUG, section.key)
        texts = [p.text for p in section.paras]
        pieces = _pieces(texts, ())
        seen: dict[int, int] = {}
        for k, (first, body) in enumerate(pieces, 1):
            seen[first] = seen.get(first, 0) + 1
            anchor = chapter_key if k == 1 else (
                f"{chapter_key}{PIECE_MARK}p{first + 1}"
                + (f"-{seen[first]}" if seen[first] > 1 else ""))
            content = "\n\n".join(curl_quotes(clean_text(q)) for q in body.split("\n\n"))
            n = len(body.split("\n\n"))
            pages = sorted({pg for p in section.paras[first:first + n] for pg in p.pages},
                           key=int)
            passage = Passage(
                content=content,
                reference=piece_reference(f"{TITLE}, {section.label}", None, None,
                                          k, len(pieces)),
                anchor=anchor, chapter_key=chapter_key, chapter_label=section.label,
                position=len(passages), unit_label=None, metadata={"pages": pages},
                work_key=section.work)
            passages.append(label_passage(passage, data["metadata"]["scan_id"]))
    works = [Work(work_key=PASCHASIUS_KEY, ordinal=1,
                  title="Letter of Paschasius to Eugippius", author=PASCHASIUS,
                  certainty="genuine", notes=PASCHASIUS_NOTE)]
    return Document(
        id=did, collection=SOURCE, title=TITLE, author=AUTHOR, year=YEAR,
        translation=TRANSLATION,
        metadata={"source": "Eugippius, The Life of Saint Severinus, translated by George W. "
                            "Robinson (Cambridge, Mass., 1914), from the Internet Archive scan "
                            "(1.2f)",
                  "source_key": source_key(), "source_file": f"{SCAN}/",
                  "url": f"https://archive.org/details/{SCAN}",
                  "genre": "other", "anchor_scheme": ANCHOR_SCHEME},
        passages=passages, works=works)


def build_documents() -> list[Document]:
    return [build_document()]


__all__ = ["WORK", "build_document", "build_documents", "sections"]
