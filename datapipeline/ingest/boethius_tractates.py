"""Boethius's five Theological Tractates in H. F. Stewart and E. K. Rand's translation
(Loeb Classical Library, 1918): five documents (corpus-cleanup 5.6a, the expansion sweep's
section 5).

The text is Project Gutenberg's eBook #13316, `boethius-tractates-pg13316.txt`, which
prints the Loeb volume's Latin and English one after the other, a chapter at a time: the
Latin flush with the margin, the English indented two spaces. Only the English is read,
from each tractate's English title to the Latin of the next; the Consolation of Philosophy
after the tractates is not read (the corpus holds Cooper's translation of it).

- Each tractate is a document. A tractate's title block (title, "A treatise by Anicius
  Manlius Severinus Boethius…") goes to its title; the dedication under it ("To his
  father-in-law, Quintus Aurelius Memmius Symmachus") labels the preface, and each
  chapter's Roman numeral its chapter ("Chapter I"). Tractates II to IV have no chapters:
  one chapter each, labelled with the title.
- Left out (rule G): the editors' notes, printed after each chapter, and their callers
  ("[8]"); the Latin; the editors' introduction and bibliography (before the text).
- Boethius's own Greek terms, which his sentences discuss ("what the Greeks call
  hupostasis"), and the two Greek sentences he quotes and translates, are kept as the
  transcription gives them, in Latin letters; only its "[Greek: …]" markup goes. Italics (`_thus_`) lose their marks, and the transcription's
  "--" is the book's dash.

A passage is paragraphs packed up to `MAX_CHARS`, as for the Library of the Fathers.
"""
from __future__ import annotations

import os
import re
import sys
from dataclasses import dataclass

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from identity import PIECE_MARK, anchor as make_anchor  # noqa: E402
from ingest.cyril_scans import MAX_CHARS, _pieces  # noqa: E402
from ingest.pieces import piece_reference  # noqa: E402
from model import Document, Passage  # noqa: E402
from normalize.text import clean_text  # noqa: E402
from registry import ANCHOR_SCHEME, resolve_document_id  # noqa: E402

SOURCE = "church-fathers"
FILE = "boethius-tractates-pg13316.txt"
AUTHOR = "Boethius"
TRANSLATION = "H. F. Stewart and E. K. Rand (1918)"
URL = "https://www.gutenberg.org/ebooks/13316"
_SRC = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                    "sources", SOURCE, FILE)

START = re.compile(r"^\*\*\* ?START OF THE PROJECT GUTENBERG EBOOK.*$", re.M)
END = re.compile(r"^\*\*\* ?END OF THE PROJECT GUTENBERG EBOOK.*$", re.M)
CALLER = re.compile(r"\[\d+\]")
NOTE = re.compile(r"^\[\d+\]")
GREEK = re.compile(r"\[Greek: ([^\]]+)\]")
NUMERAL = re.compile(r"^([IVX]+)\.$")


@dataclass(frozen=True)
class Tractate:
    slug: str
    title: str
    # The Latin line that opens it, and the English title line it starts reading at.
    latin: str
    english: str
    # The dedication under the title, labelling the preface; None where there is none.
    dedication: str | None
    year: int | None
    genre: str = "treatise"


# In the order printed. The years are Quasten's (Patrología IV, ed. Di Berardino, BAC
# 2000, p. 257): Against Eutyches and Nestorius after Pope Symmachus's Roman synod
# of 512, Tractates I to III shortly before 523 (no year), De fide catholica undated. Tractates II
# and III print an address ("To John the Deacon", "From the same to the same") but no
# preface, so it is not a label.
TRACTATES = (
    Tractate("trinity", "The Trinity Is One God Not Three Gods",
             "INCIPIT LIBER QVOMODO", "THE TRINITY IS ONE GOD NOT THREE GODS",
             "To his father-in-law, Quintus Aurelius Memmius Symmachus", None),
    Tractate("father-son-spirit",
             "Whether Father, Son, and Holy Spirit May Be Substantially Predicated of the "
             "Divinity",
             "AD IOHANNEM DIACONVM", "ANICIUS MANLIUS SEVERINUS BOETHIUS", None, None),
    Tractate("how-substances-are-good",
             "How Substances Can Be Good in Virtue of Their Existence without Being "
             "Absolute Goods",
             "ITEM EIVSDEM", "FROM THE SAME TO THE SAME", None, None),
    Tractate("catholic-faith", "On the Catholic Faith",
             "DE FIDE CATHOLICA", "ON THE CATHOLIC FAITH[43]", None, None),
    Tractate("eutyches-nestorius", "A Treatise against Eutyches and Nestorius",
             "CONTRA EVTYCHEN ET NESTORIVM", "A TREATISE AGAINST EUTYCHES AND NESTORIUS",
             "To his saintly master and reverend father John the Deacon, his son Boethius",
             512),
)
# Where the tractates end: the Consolation's first Latin line.
_AFTER = "PHILOSOPHIAE CONSOLATIONIS"


def book_lines(raw: str) -> list[str]:
    start, end = START.search(raw), END.search(raw)
    if not start or not end:
        raise ValueError("no Project Gutenberg START and END lines")
    return raw[start.end():end.start()].replace("\r", "").split("\n")


def _index(lines: list[str], text: str, after: int = 0) -> int:
    for i in range(after, len(lines)):
        if lines[i].strip() == text:
            return i
    raise ValueError(f"line not found: {text!r}")


def _blocks(lines: list[str]) -> list[list[str]]:
    out, cur = [], []
    for line in lines + [""]:
        if line.strip():
            cur.append(line)
        elif cur:
            out.append(cur)
            cur = []
    return out


def _text(block: list[str]) -> str:
    """A paragraph's wrapped lines as one, its marks read."""
    s = ""
    for line in (line.strip() for line in block):
        # A compound or a dash broken at the line end joins without a space.
        s += ("" if not s or s.endswith("-") else " ") + line
    s = GREEK.sub(r"\1", CALLER.sub("", s))
    s = re.sub(r"_([^_]+)_", r"\1", s).replace("--", "—")
    return clean_text(re.sub(r"\s+", " ", s)).strip()


@dataclass
class Section:
    key: str
    label: str
    paras: list[str]


def sections(t: Tractate, lines: list[str]) -> list[Section]:
    """The tractate's English, by chapter: indented paragraphs from its English title to
    the Latin of the next work, without the title block and the notes."""
    first = _index(lines, t.latin)
    k = TRACTATES.index(t)
    end = (_index(lines, TRACTATES[k + 1].latin, first + 1) if k + 1 < len(TRACTATES)
           else _index(lines, _AFTER, first + 1))
    start = _index(lines, t.english, first)
    out: list[Section] = []
    head = True
    for block in _blocks(lines[start:end]):
        if not all(line.startswith("  ") for line in block):
            continue                                     # the Latin, and its notes
        text = " ".join(line.strip() for line in block)
        if NOTE.match(text):
            continue                                     # the editors' notes (rule G)
        numeral = NUMERAL.match(text)
        if numeral:
            out.append(Section(numeral.group(1), f"Chapter {numeral.group(1)}", []))
            head = False
            continue
        if head and text == text.upper():
            continue                                     # the title block
        head = False
        if not out:
            label = f"Preface: {t.dedication}" if t.dedication else t.title
            out.append(Section("preface" if t.dedication else "text", label, []))
        out[-1].paras.append(_text(block))
    if any(not s.paras for s in out):
        raise ValueError(f"{t.slug}: an empty chapter")
    return out


def source_key(t: Tractate) -> str:
    return f"{SOURCE}/{FILE}#{t.slug}"


def build_document(t: Tractate, lines: list[str]) -> Document:
    did = resolve_document_id(SOURCE, source_key(t), (SOURCE, FILE, t.slug))
    passages: list[Passage] = []
    for section in sections(t, lines):
        chapter_key = make_anchor(t.slug, section.key)
        pieces = _pieces(section.paras, ())
        seen: dict[int, int] = {}
        for k, (first, body) in enumerate(pieces, 1):
            seen[first] = seen.get(first, 0) + 1
            anchor = chapter_key if k == 1 else (
                f"{chapter_key}{PIECE_MARK}p{first + 1}"
                + (f"-{seen[first]}" if seen[first] > 1 else ""))
            passages.append(Passage(
                content=body, anchor=anchor, chapter_key=chapter_key,
                chapter_label=section.label, position=len(passages), unit_label=None,
                metadata={"source_file": FILE},
                reference=piece_reference(f"{t.title}, {section.label}", None, None,
                                          k, len(pieces))))
    return Document(
        id=did, collection=SOURCE, title=t.title, author=AUTHOR, year=t.year,
        translation=TRANSLATION,
        metadata={"source": "Boethius, The Theological Tractates, translated by H. F. "
                            "Stewart and E. K. Rand (Loeb Classical Library, 1918), from "
                            "Project Gutenberg's eBook #13316",
                  "source_key": source_key(t), "source_file": FILE, "url": URL,
                  "genre": t.genre, "anchor_scheme": ANCHOR_SCHEME},
        passages=passages)


def build_documents(path: str = _SRC) -> list[Document]:
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8") as f:
        lines = book_lines(f.read())
    return [build_document(t, lines) for t in TRACTATES]


__all__ = ["MAX_CHARS", "TRACTATES", "build_document", "build_documents", "sections"]
