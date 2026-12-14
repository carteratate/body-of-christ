"""Palladius, *The Lausiac History*, in W. K. Lowther Clarke's translation (Translations of
Christian Literature, Series I; London: S.P.C.K., 1918): one document (corpus-cleanup
5.6a, the expansion sweep's section 5). Built as Salvian's On the Government of God was:
from Roger Pearse's transcription (tertullian.org, public domain) checked against the scan
of the same printing, `lausiachistoryof00palluoft` (`ocr/typed.py`), read from the frozen
text `ocr/texts/clarke-palladius-lausiac.json`.

The Preface (which Butler's text prints and thinks spurious, Clarke notes), the Letter to
Lausus, the Prologue and each of the seventy-one chapters is a section. The printed
headings ("CHAPTER I. — ISIDORE", "PROLOGUE") are carried by the labels ("Chapter I,
Isidore") and left out of the text. The paragraphs Clarke prints in brackets, after
Butler, as later additions to Palladius's book stay, brackets and all. Clarke's
introduction, his notes and their calls, and the section numbers Pearse types in brackets
("[2]", which Clarke prints inline, after Butler) are left out (rule G). The printed dash, which Pearse
types as hyphens ("----", " - "), is set as one ("—"). Paragraphs pack into passages up to `MAX_CHARS`, as
Cyril's do.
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

WORK = "clarke-palladius-lausiac"
SCAN = "lausiachistoryof00palluoft"
SOURCE = "church-fathers"
SLUG = "the-lausiac-history"
TITLE = "The Lausiac History"
AUTHOR = "Palladius"
YEAR = 420      # 419–420 (Quasten II, Spanish, Palladius, p. 194)
CHAPTERS = 71
_LETTER = "COPY OF A LETTER WRITTEN BY PALLADIUS THE BISHOP TO LAUSUS THE CHAMBERLAIN."
_PROLOGUE = "PROLOGUE"
_CHAPTER = re.compile(r"^CHAPTER ([IVXL]+)\. -- (.+)$")
_SECTION_NUMBER = re.compile(r"\s*\[\d+\]\s*")   # Clarke's inline section numbers
_DASH = re.compile(r"\s*-{2,}\s*|\s+-\s+")      # "----" and " - " for the printed dash
_SMALL = {"a", "an", "and", "at", "by", "for", "in", "of", "on", "the", "to", "with", "who",
          "is"}


def _roman(s: str) -> int:
    values = {"I": 1, "V": 5, "X": 10, "L": 50}
    return sum(-values[a] if b and values[b] > values[a] else values[a]
               for a, b in zip(s, list(s[1:]) + [None]))


def _name(heading: str) -> str:
    """'THE MONKS OF NITRIA' as 'The Monks of Nitria'; 'SILVANIA (MELANIA continued)' kept
    in its words, capitals folded."""
    words = heading.split()
    out = []
    for k, w in enumerate(words):
        lead = w[0] if w[0] == "(" else ""
        core = w[len(lead):]
        low = core.lower()
        word = low if (k and low in _SMALL) or core.islower() else core.capitalize()
        out.append(lead + word)
    return " ".join(out)


def _clean(paragraph: str) -> str:
    text = _SECTION_NUMBER.sub(" ", paragraph).strip().replace("[ ", "[")
    return clean_text(_DASH.sub("—", text))


def source_key() -> str:
    return f"{SOURCE}/{SCAN}/{SLUG}"


def sections(data: dict) -> list[tuple[str, str, list[str], list[str]]]:
    """(key, label, paragraphs, pages) of the Preface, the Letter, the Prologue and each
    chapter, in order."""
    out: list[tuple[str, str, list[str], list[str]]] = [("preface", "Preface", [], [])]
    for para in read_paragraphs(data):
        text = para.text
        if text == _LETTER:
            out.append(("letter-to-lausus", "Letter to Lausus", [], []))
            continue
        if text == _PROLOGUE:
            out.append(("prologue", "Prologue", [], []))
            continue
        m = _CHAPTER.match(text)
        if m:
            n = _roman(m.group(1))
            if n != sum(1 for k, *_ in out if k.startswith("chapter-")) + 1:
                raise ValueError(f"{WORK}: Chapter {m.group(1)} out of order")
            out.append((f"chapter-{n}", f"Chapter {m.group(1)}, {_name(m.group(2))}", [], []))
            continue
        out[-1][2].append(text)
        if para.page not in out[-1][3]:
            out[-1][3].append(para.page)
    keys = [k for k, *_ in out]
    if keys[:3] != ["preface", "letter-to-lausus", "prologue"] or len(keys) != 3 + CHAPTERS:
        raise ValueError(f"{WORK}: sections {keys[:4]}…, {len(keys) - 3} chapters, not "
                         f"the Preface, Letter, Prologue and {CHAPTERS} chapters")
    empty = [label for _, label, paras, _ in out if not paras]
    if empty:
        raise ValueError(f"{WORK}: no text in {empty}")
    return out


def build_document(data: dict | None = None) -> Document:
    data = data if data is not None else read_text(WORK)
    did = resolve_document_id(SOURCE, source_key(), (SOURCE, SLUG))
    passages: list[Passage] = []
    for key, label, paras, pages in sections(data):
        chapter_key = make_anchor(SLUG, key)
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
        metadata={"source": "W. K. Lowther Clarke's The Lausiac History of Palladius "
                            "(London, 1918), Roger Pearse's transcription checked against "
                            "the Internet Archive scan (1.2f)",
                  "source_key": source_key(), "source_file": f"{SCAN}/",
                  "url": f"https://archive.org/details/{SCAN}",
                  "genre": "other", "anchor_scheme": ANCHOR_SCHEME},
        passages=passages)


def build_documents() -> list[Document]:
    return [build_document()]


__all__ = ["WORK", "build_document", "build_documents", "sections"]
