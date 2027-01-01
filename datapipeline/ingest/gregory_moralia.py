"""Gregory the Great, *Morals on the Book of Job* (Moralia in Job), in the Library of the
Fathers' translation (Oxford: John Henry Parker, 1844–1850; vols. 18, 21, 23 and 31 of the
series): one document, built a volume at a time and now whole (corpus-cleanup 5.6a, the expansion
sweep's section 5). Read from Lectionary Central's transcription of the same printing,
checked against the scan of each volume (`ocr/lectionary.py`, `ocr/typed.py`), through the
frozen texts `ocr/texts/lf-gregory-moralia-N.json`.

Volume I holds Gregory's Epistle to Leander, the Preface and Books I–X. Each is a section
("The Epistle to Leander", "Preface", "Book I"), opening at its first paragraph: the
Epistle at its address ("To the Most Devout and Holy Brother..."), a book at its first
numbered section. The printed titles ("THE EPISTLE, Wherein he explains...", "BOOK I.")
are carried by the labels and left out of the text, and so is the summary printed under
each book's title ("The first verses of the first chapter of the Book of Job are explained
first historically..."), the editors' argument of the book (rule G; provisional, 14 Dec
2026). The headings of Book IV's and Book XXVIII's own prefaces are left out too; their text
stays at the head of the book. Volume II (1845) holds Books XI–XXII, and the first part of
volume III (1847) Books XXIII–XXIX, and
the second (1850) Books XXX–XXXV, the end of the work. Paragraphs pack into passages up to `MAX_CHARS`, as Cyril's do.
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
from normalize.roman import from_roman, to_roman  # noqa: E402
from normalize.text import clean_text  # noqa: E402
from ocr.fixes import read_text  # noqa: E402
from ocr.label import label_passage  # noqa: E402
from registry import ANCHOR_SCHEME, resolve_document_id  # noqa: E402

# The printed volumes, each an OCR work and its scan; volume III is bound in two parts.
VOLUMES = (("lf-gregory-moralia-1", "moralsonbookofj01greg"),
           ("lf-gregory-moralia-2", "moralsonbookofj02greg"),
           ("lf-gregory-moralia-3", "p1moralsonbookof03greguoft"),
           ("lf-gregory-moralia-4", "p2moralsonbookof03greguoft"))
WORK, SCAN = VOLUMES[0]
SOURCE = "church-fathers"
SLUG = "morals-on-the-book-of-job"
TITLE = "Morals on the Book of Job"
AUTHOR = "Gregory the Great"
YEAR = None    # as for his other works: a Doctor, whom rule A passes whatever the date
# The books each volume holds; the build refuses a text that differs.
BOOKS = {"lf-gregory-moralia-1": tuple(range(1, 11)),
         "lf-gregory-moralia-2": tuple(range(11, 23)),
         "lf-gregory-moralia-3": tuple(range(23, 30)),
         "lf-gregory-moralia-4": tuple(range(30, 36))}
_ROMAN = re.compile(r"^BOOK ([IVXL]+)\.$")
_EPISTLE = re.compile(r"^THE EPISTLE,")
_PREFACE = re.compile(r"^THE PREFACE,")
_INNER_PREFACES = ("THE PREFACE.", "PREFACE.")
_SECTION = re.compile(r"^\d+\.")
_FIRST_SECTION = re.compile(r"^1\.")
# Books whose opening paragraph the print leaves unnumbered: VI ("SAVING the historical
# verity", vol. I p. 312, with only the margin's "i."), XVII (vol. II p. 278, the margin's
# "i.") and XVIII (p. 317), each followed by "2.", and XII (p. 45) and XV (p. 172), each
# followed by "1."; and XXXV (vol. III p. 662), followed by "2.".
_UNNUMBERED = {"book-6", "book-12", "book-15", "book-17", "book-18", "book-35"}


def source_key() -> str:
    return f"{SOURCE}/{SCAN}/{SLUG}"


def sections(data: dict, work: str = WORK) -> list[tuple[str, str, list[str], list[str]]]:
    """(key, label, paragraphs, pages) of the Epistle, the Preface and each book; `pages`
    holds the page each paragraph opens on, one per paragraph."""
    out: list[tuple[str, str, list[str], list[str]]] = []
    skip_summary = False
    prefaced: set[str] = set()      # books that open with a preface of their own (IV)
    # Checked passages whose first paragraph runs on from the passage before.
    runs_on = {p["id"] for p in data["passages"] if p.get("continues")}
    for para in read_paragraphs(data):
        text = para.text
        if para.source in runs_on:
            runs_on.remove(para.source)
            out[-1][2][-1] += " " + text
            continue
        if _EPISTLE.match(text):
            out.append(("epistle", "The Epistle to Leander", [], []))
            continue
        if _PREFACE.match(text):
            out.append(("preface", "Preface", [], []))
            continue
        m = _ROMAN.match(text)
        if m:
            n = from_roman(m.group(1))
            out.append((f"book-{n}", f"Book {to_roman(n)}", [], []))
            skip_summary = True
            continue
        if not out:
            raise ValueError(f"{work}: the text opens {text[:40]!r}, not a title")
        if not re.search(r"[^\W\d_]", text):
            continue                              # a printed rule ("_____") between pieces
        if skip_summary:
            skip_summary = False
            if not _SECTION.match(text):
                continue                          # the editors' argument of the book
        if text in _INNER_PREFACES:
            prefaced.add(out[-1][0])
            continue
        out[-1][2].append(text)
        out[-1][3].append(para.page)
    books = tuple(int(k.split("-")[1]) for k, *_ in out if k.startswith("book-"))
    if books != BOOKS[work]:
        raise ValueError(f"{work}: books {books}, not {BOOKS[work]}")
    for key, label, paras, _ in out:
        if (key.startswith("book-") and key not in prefaced | _UNNUMBERED
                and not _FIRST_SECTION.match(paras[0])):
            raise ValueError(f"{work}: {label} opens {paras[0][:40]!r}, not its section 1")
    return out


def _last_paragraph(pieces: list[tuple[int, str]], n: int, count: int) -> int:
    """The last paragraph piece `n` (from 1) holds: the one before the next piece's first,
    or its own first where the next piece goes on inside it. Its pages are the pages its
    paragraphs open on."""
    following = pieces[n][0] if n < len(pieces) else count
    return following - 1 if following > pieces[n - 1][0] else pieces[n - 1][0]


def build_document() -> Document:
    did = resolve_document_id(SOURCE, source_key(), (SOURCE, SLUG))
    passages: list[Passage] = []
    for work, _scan in VOLUMES:
        data = read_text(work)
        for key, label, paras, pages in sections(data, work):
            chapter_key = make_anchor(SLUG, key)
            pieces = _pieces(paras, ())
            anchors = piece_anchors(chapter_key, pieces)
            for n, (anchor, (first, body)) in enumerate(zip(anchors, pieces), 1):
                last = _last_paragraph(pieces, n, len(paras))
                content = "\n\n".join(clean_text(q) for q in body.split("\n\n"))
                passage = Passage(
                    content=content,
                    reference=piece_reference(f"{TITLE}, {label}", None, None, n, len(pieces)),
                    anchor=anchor, chapter_key=chapter_key, chapter_label=label,
                    position=len(passages), unit_label=None,
                    metadata={"pages": list(dict.fromkeys(pages[first:last + 1]))})
                passages.append(label_passage(passage, data["metadata"]["scan_id"]))
    return Document(
        id=did, collection=SOURCE, title=TITLE, author=AUTHOR, year=YEAR,
        metadata={"source": "The Library of the Fathers' Morals on the Book of Job (Oxford, "
                            "1844–1850), Lectionary Central's transcription checked against "
                            "the Internet Archive scans (1.2f)",
                  "source_key": source_key(), "source_file": f"{SCAN}/",
                  "url": f"https://archive.org/details/{SCAN}",
                  "genre": "commentary", "anchor_scheme": ANCHOR_SCHEME},
        passages=passages)


def build_documents() -> list[Document]:
    return [build_document()]
