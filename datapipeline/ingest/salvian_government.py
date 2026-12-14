"""Salvian of Marseilles, On the Government of God (De gubernatione Dei), in Eva M.
Sanford's translation (New York: Columbia University Press, 1930): one document
(corpus-cleanup 5.6a, the expansion sweep's section 5; Carter's expansion order of 6 Dec
2026). Built as 5.6a built Chrysostom's Discourses on Lazarus: from Roger Pearse's
transcription (tertullian.org, public domain) checked against the scan of the same
printing, `ongovernmentofgo00salv` (`ocr/typed.py`), read from the frozen text
`ocr/texts/sanford-salvian-government.json`.

The Preface, Salvian's letter to Bishop Salonius, is a section; so is each of the chapters
Sanford numbers inside the eight books ("Book IV, Chapter 3"), opening at its number
("3. "), which stays in the text as the print sets it. The printed book headings ("THE
FOURTH BOOK") are carried by the labels and left out of the text, as the Lazarus
discourses' number lines are; the Preface's own heading likewise, while Salvian's greeting
under it stays. Sanford's introduction, her page-foot notes and their calls, and the
contents' summaries of the books are left out (rule G). The printed dash, which Pearse types
as four hyphens, is set as one ("—"). Paragraphs pack into passages up to `MAX_CHARS`, as
Cyril's do. The surviving text breaks off in Book VIII (whether the rest was lost or never
written, Sanford leaves open); a document note says so.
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

WORK = "sanford-salvian-government"
SCAN = "ongovernmentofgo00salv"
SOURCE = "church-fathers"
SLUG = "on-the-government-of-god"
TITLE = "On the Government of God"
AUTHOR = "Salvian of Marseilles"
YEAR = 440      # after 440 (Quasten III, Spanish, p. 648)
# Each book's chapters, as Sanford numbers them; the build refuses a text that differs.
CHAPTERS = (12, 6, 11, 19, 11, 18, 23, 5)
ROMAN = ("I", "II", "III", "IV", "V", "VI", "VII", "VIII")
_BOOKS = ("FIRST", "SECOND", "THIRD", "FOURTH", "FIFTH", "SIXTH", "SEVENTH", "EIGHTH")
_BOOK_HEADING = re.compile(r"^THE (%s) BOOK$" % "|".join(_BOOKS))
_PREFACE_HEADING = "PREFACE"
_CHAPTER = re.compile(r"^(\d+)\.\s")
_DASH = re.compile(r"\s*-{2,}\s*")          # Pearse types the printed dash as "----"
NOTE = ("The surviving text breaks off in Book VIII.")


def _clean(paragraph: str) -> str:
    return clean_text(_DASH.sub("—", paragraph))


def source_key() -> str:
    return f"{SOURCE}/{SCAN}/{SLUG}"


def sections(data: dict) -> list[tuple[str, str, list[str], list[str]]]:
    """(key, label, paragraphs, pages) of the Preface and of each chapter, in order."""
    out: list[tuple[str, str, list[str], list[str]]] = []
    book = 0
    for para in read_paragraphs(data):
        text = para.text
        if not out:
            if text != _PREFACE_HEADING:
                raise ValueError(f"{WORK}: the text opens {text[:40]!r}, not the Preface")
            out.append(("preface", "Preface", [], []))
            continue
        heading = _BOOK_HEADING.match(text)
        if heading:
            book = _BOOKS.index(heading.group(1)) + 1
            continue
        m = _CHAPTER.match(text)
        if book and m and int(m.group(1)) == _chapters_in(out, book) + 1:
            n = int(m.group(1))
            out.append((f"book-{book}/chapter-{n}", f"Book {ROMAN[book - 1]}, Chapter {n}",
                        [], []))
        elif book and _chapters_in(out, book) == 0:
            raise ValueError(f"{WORK}: Book {ROMAN[book - 1]} opens {text[:40]!r}, not its "
                             "first chapter")
        out[-1][2].append(text)
        if para.page not in out[-1][3]:
            out[-1][3].append(para.page)
    found = tuple(_chapters_in(out, b) for b in range(1, len(ROMAN) + 1))
    if found != CHAPTERS:
        raise ValueError(f"{WORK}: chapters per book {found}, not {CHAPTERS}")
    return out


def _chapters_in(out: list, book: int) -> int:
    return sum(1 for key, *_ in out if key.startswith(f"book-{book}/"))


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
        notes=NOTE,
        metadata={"source": "Eva M. Sanford's On the Government of God (New York, 1930), "
                            "Roger Pearse's transcription checked against the Internet "
                            "Archive scan (1.2f)",
                  "source_key": source_key(), "source_file": f"{SCAN}/",
                  "url": f"https://archive.org/details/{SCAN}",
                  "genre": "treatise", "anchor_scheme": ANCHOR_SCHEME},
        passages=passages)


def build_documents() -> list[Document]:
    return [build_document()]


__all__ = ["WORK", "build_document", "build_documents", "sections"]
