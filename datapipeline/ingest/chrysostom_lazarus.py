"""John Chrysostom's Four Discourses, chiefly on the Parable of the Rich Man and Lazarus, in
F. Allen's translation (London, 1869): one document (corpus-cleanup 5.6a, part 3; Carter,
5 Dec 2026), CCC 2446's source ("not to share our own riches with the poor is a robbery
of the poor", Discourse II). Built as 5.6c built Cyril: from Roger Pearse's transcription
(tertullian.org, public domain) checked against the scan of the same printing,
`fourdiscoursesc00johngoog` (`ocr/typed.py`), read from the frozen text
`ocr/texts/chrysostom-lazarus.json`.

Each discourse is a chapter, "Discourse I" to "Discourse IV", opening at its first section
("1. Yesterday, on the festival of Satan…"); its number, the line "A homily delivered at
Antioch…" and the summary under it are left out with the transcription's headings (rule
G), and so are Allen's preface and notes, and the printer's "THE END.". The printed dash,
which Pearse types as four hyphens, is set as one ("—"). The sections keep the numbers Pearse sets
("2."). Its paragraphs are packed into passages up to `MAX_CHARS`, as Cyril's are.
"""
from __future__ import annotations

import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from identity import PIECE_MARK, anchor as make_anchor  # noqa: E402
from ingest.cyril_scans import _pieces  # noqa: E402
from ingest.cyril_vol47 import read_paragraphs  # noqa: E402
from ingest.pieces import piece_reference  # noqa: E402
from model import Document, Passage  # noqa: E402
from normalize.text import clean_text  # noqa: E402
from ocr.fixes import read_text  # noqa: E402
from ocr.label import label_passage  # noqa: E402
from registry import ANCHOR_SCHEME, resolve_document_id  # noqa: E402

WORK = "chrysostom-lazarus"
SCAN = "fourdiscoursesc00johngoog"
SOURCE = "church-fathers"
SLUG = "four-discourses-on-lazarus"
TITLE = "Four Discourses, Chiefly on the Parable of the Rich Man and Lazarus"
AUTHOR = "John Chrysostom"
YEAR = 386          # preached at Antioch, 386 to 398 (Quasten II, Spanish, p. 502)
ROMAN = ("I", "II", "III", "IV")
_PRINTER = frozenset({"THE END."})          # the printer's closing line (rule G)
_DASH = re.compile(r"\s*-{2,}\s*")          # Pearse types the printed dash as "----"


def _clean(paragraph: str) -> str:
    return clean_text(_DASH.sub("\u2014", paragraph))


def source_key() -> str:
    return f"{SOURCE}/{SCAN}/{SLUG}"


def discourses(data: dict) -> list[tuple[str, list[str], list[str]]]:
    """(label, paragraphs, pages) of each discourse, in order: a discourse opens at its
    first section, "1. "."""
    out: list[tuple[str, list[str], list[str]]] = []
    for para in read_paragraphs(data):
        if para.text in _PRINTER:
            continue
        if para.text.startswith("1. ") or not out:
            out.append((f"Discourse {ROMAN[len(out)]}", [], []))
        label, paras, pages = out[-1]
        paras.append(para.text)
        if para.page not in pages:
            pages.append(para.page)
    if len(out) != len(ROMAN):
        raise ValueError(f"{WORK}: {len(out)} discourses, not {len(ROMAN)}")
    return out


def build_document(data: dict | None = None) -> Document:
    data = data if data is not None else read_text(WORK)
    did = resolve_document_id(SOURCE, source_key(), (SOURCE, SLUG))
    passages: list[Passage] = []
    for k, (label, paras, pages) in enumerate(discourses(data), 1):
        chapter_key = make_anchor(SLUG, f"discourse-{k}")
        pieces = _pieces(paras, ())
        seen: dict[int, int] = {}
        for n, (first, body) in enumerate(pieces, 1):
            seen[first] = seen.get(first, 0) + 1
            anchor = chapter_key if n == 1 else (
                f"{chapter_key}{PIECE_MARK}p{first + 1}"
                + (f"-{seen[first]}" if seen[first] > 1 else ""))
            content = "\n\n".join(_clean(q) for q in body.split("\n\n"))
            passage = Passage(
                content=content,
                reference=piece_reference(f"{TITLE}, {label}", None, None, n, len(pieces)),
                anchor=anchor, chapter_key=chapter_key, chapter_label=label,
                position=len(passages), unit_label=None, metadata={"pages": pages})
            passages.append(label_passage(passage, data["metadata"]["scan_id"]))
    return Document(
        id=did, collection=SOURCE, title=TITLE, author=AUTHOR, year=YEAR,
        metadata={"source": "F. Allen's Four Discourses of Chrysostom (London, 1869), Roger "
                            "Pearse's transcription checked against the Internet Archive "
                            "scan (1.2f)",
                  "source_key": source_key(), "source_file": f"{SCAN}/",
                  "url": f"https://archive.org/details/{SCAN}",
                  "genre": "sermon", "anchor_scheme": ANCHOR_SCHEME},
        passages=passages)


def build_documents() -> list[Document]:
    return [build_document()]


__all__ = ["WORK", "build_document", "build_documents", "discourses"]
