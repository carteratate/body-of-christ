"""S. Basil the Great's *Address to Young Men on the Right Use of Greek Literature*, translated
by F. M. Padelford (5.6a, the expansion sweep's section 5): *Essays on the Study and Use of
Poetry by Plutarch and Basil the Great* (Yale Studies in English 15; New York: Henry Holt, 1902),
pp. 101–120, from Roger Pearse's transcription checked against the scan
`essaysonstudyuse00plutrich` (`ocr/typed.py`, OCR work `padelford-basil-address`).

One document, its ten sections opening with the print's numerals. Left out: the translator's
outline (pp. 99–100), the title and the notes. Where a note's call stood after a full stop, the
transcription lost the space after it.
"""
from __future__ import annotations

import os
import re
import sys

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

WORK = "padelford-basil-address"
SCAN = "essaysonstudyuse00plutrich"
SOURCE = "church-fathers"
AUTHOR = "Basil"
TITLE = "Address to Young Men on the Right Use of Greek Literature"
SECTIONS = 10
PARAGRAPHS = 27      # of the frozen text
LABEL = "Sections I–X"
_SECTION = re.compile(r"^([IVX]+)\. ")


def clean(text: str) -> str:
    """A paragraph with its dashes and spacing set as one."""
    text = re.sub(r"\s*-{2,}\s*", "—", text)
    text = re.sub(r"\s+([,;:?!]|\.(?! \.))(?=[\s'\"]|$)", r"\1", text)
    text = re.sub(r"(?<=[a-z][.;?!])(?=[A-Z])|(?<=[a-z],)(?=[a-z])", " ", text)
    return re.sub(r" {2,}", " ", text).strip()


def paragraphs(data: dict) -> tuple[list[str], list[int]]:
    """The address's paragraphs, with the page each opens on and the page the last ends on."""
    paras: list[str] = []
    pages: list[int] = []
    numbers = []
    for para in read_paragraphs(data):
        if para.text.strip() == TITLE.upper():
            continue
        if m := _SECTION.match(para.text):
            numbers.append(from_roman(m[1]))
        if not numbers:
            raise ValueError(f"{WORK}: text before section I: {para.text[:60]!r}")
        paras.append(clean(para.text))
        pages.append(int(para.page))
    if numbers != list(range(1, SECTIONS + 1)):
        raise ValueError(f"{WORK}: sections missing or out of order: {numbers}")
    return paras, pages + [int(data["passages"][-1]["pages"][-1])]


def source_key() -> str:
    return f"{SOURCE}/{SCAN}/address-to-young-men"


def build_documents(data: dict | None = None) -> list[Document]:
    frozen = data is None
    data = read_text(WORK) if data is None else data
    paras, pages = paragraphs(data)
    if frozen and len(paras) != PARAGRAPHS:
        raise ValueError(f"{WORK}: {len(paras)} paragraphs, not {PARAGRAPHS}")
    chapter_key = make_anchor("address-to-young-men", "address")
    cut = _pieces(paras, ())
    passages = []
    for n, (anchor, (first, body)) in enumerate(zip(piece_anchors(chapter_key, cut), cut), 1):
        after = max(cut[n][0], first + 1) if n < len(cut) else len(paras)
        passages.append(label_passage(Passage(
            content=body, reference=piece_reference(f"{TITLE}, {LABEL}", None, None, n, len(cut)),
            anchor=anchor, chapter_key=chapter_key, chapter_label=LABEL,
            position=len(passages), unit_label=None,
            metadata={"pages": [str(x) for x in range(pages[first], pages[after] + 1)]}),
            data["metadata"]["scan_id"]))
    return [Document(
        id=resolve_document_id(SOURCE, source_key(), (SOURCE, SCAN, "address-to-young-men")),
        collection=SOURCE, title=TITLE, author=AUTHOR, year=None,
        metadata={"source": "F. M. Padelford's translation (Yale Studies in English 15, New York, "
                            "1902), Roger Pearse's transcription checked against the Internet "
                            "Archive scan (1.2f)",
                  "source_key": source_key(), "source_file": f"{SCAN}/",
                  "url": f"https://archive.org/details/{SCAN}",
                  "genre": "treatise", "anchor_scheme": ANCHOR_SCHEME},
        passages=passages)]


__all__ = ["TITLE", "WORK", "build_documents", "clean", "paragraphs", "source_key"]
