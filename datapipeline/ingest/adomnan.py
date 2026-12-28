"""Adomnán's *Life of St. Columba* (5.6a, the expansion sweep's section 5): the English
translation in William Reeves's *Life of Saint Columba, Founder of Hy, written by Adamnan* (The
Historians of Scotland, vol. VI; Edinburgh: Edmonston and Douglas, 1874), pp. 1–102, collated from
three scans of that printing; the comparison runs against `lifesaintcolumb00adamgoog`
(`ocr/typed.py`, OCR work `reeves-adomnan`).

One document: the two prefaces and three books. A chapter is a section, cited by its book and
number ("The Life of St. Columba, Book 2, Chapter 27"); its title, and a book's title over the
first chapter, stand in its text. The titles without a number inside Chapters 7, 8, 29 and 35 of
Book 1 and Chapter 8 of Book 2 stay in the text too. Five chapters have no title in the print.
Left out: Reeves's introduction, the Latin text and his notes.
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

WORK = "reeves-adomnan"
SCAN = "lifesaintcolumb00adamgoog"
SOURCE = "church-fathers"
SLUG, TITLE, AUTHOR = "life-of-columba", "The Life of St. Columba", "Adomnán"
SOURCE_KEY = f"{SOURCE}/{SCAN}/{SLUG}"
CHAPTERS = (35, 47, 24)                   # the last number in each book
UNTITLED = {(1, 11), (2, 19), (2, 21), (3, 1), (3, 2)}
PARAGRAPHS = 330      # in the frozen text, the titles with them
PREFACES = {"In the Name of Jesus Christ.—The Preface beginneth.": "Preface",
            "In the Name of Jesus Christ.—The Second Preface.": "Second Preface"}
_BOOK = re.compile(r"^BOOK (I{1,3})\. [A-Z .]+\.$")
_CHAPTER = re.compile(r"^CHAPTER ([IVXL]+)\.(?: (.+\.))?$")
_SUBTITLE = re.compile(r"^(?:Of |On the |(?:A |The )?(?:Saint's )?[Pp]rophecy |The (?:Saint's|blessed man's) "
                       r"foreknowledge |How the Saint )[^\"]+\.$")
SUBTITLE_CHARS = 200
SUBTITLES = 17
_ENDS = (".", "?", "!", '"', ":—", ":", "'")
# Slips of the scans: figures and stray marks, a stray space, a quotation mark on the wrong side.
_FIGURES = re.compile(r"\(fought A\.D\. 561\)|\(Magh Rath, fought 637\)|44th Psalm|33d Psalm \(Eng\. Vers\. Ps\. 34\)")
_SLIP = re.compile(r"\d| —|— |  |\.\.|\w [,;:?!.]|[a-z][,;:.][a-z]|[?!.,] \"(?= |$)|[a-z]\"[a-z]|\w \"(?= )|\w- |[{}*/\\^•_|<>\[\]]"
                   r"|\)[,;:.]\w|,' (?=th)|\w '(?=[?!.,;:])|[a-z] (?:Soon|Then)\b|\bto(?:day|morrow)\b")
LABEL_CHARS = 110
SHORT_TAIL = 200


def _misquoted(text: str) -> bool:
    """Whether a double quotation mark is lost, or stands on the wrong side of a space."""
    marks = [m.start() for m in re.finditer('"', text)]
    padded = f"{text} "
    return len(marks) % 2 > 0 or any(
        (at and text[at - 1] not in " (—'") or padded[at + 1] == " " if n % 2 == 0
        else text[at - 1] == " " or padded[at + 1].isalnum() for n, at in enumerate(marks))


@dataclass
class Section:
    key: tuple[str, ...]
    name: str                                           # "Book 1, Chapter 8"
    title: str
    heads: list[str]                                    # its titles, as the text prints them
    paragraphs: list[str] = field(default_factory=list)
    pages: list[int] = field(default_factory=list)      # the page each opens on
    end: int = 0

    @property
    def label(self) -> str:
        """The section's name with its title, cut at a clause where it is long."""
        title = self.title.rstrip(".")
        if len(title) > LABEL_CHARS:
            cut = [m.start() for m in re.finditer(r"[,;:]", title) if 30 <= m.start() <= LABEL_CHARS]
            title = title[:cut[-1] if cut else title.rfind(" ", 0, LABEL_CHARS)] + " …"
        return f"{self.name}, {title}" if title else self.name


def sections(data: dict) -> list[Section]:
    """The prefaces and chapters; raises unless every one is there, in order."""
    ends = {p["id"]: int(p["pages"][-1]) for p in data["passages"]}
    prefaces = list(PREFACES)
    out: list[Section] = []
    book = number = count = last = subtitles = 0
    book_title: list[tuple[str, int]] = []

    def opens(key: tuple[str, ...], name: str, title: str, heads: list[tuple[str, int]], page: int) -> None:
        if out:
            out[-1].end = min(last, page)
        texts = [t for t, _ in heads]
        out.append(Section(key, name, title, texts, texts[:], [p for _, p in heads]))

    for para in read_paragraphs(data):
        text, page = para.text.strip(), int(para.page)
        count += 1
        if slip := _SLIP.search(_FIGURES.sub("x", text)):
            raise ValueError(f"{WORK}: a slip on p. {page}: {text[max(0, slip.start() - 20):slip.end() + 20]!r}")
        if _misquoted(text):
            raise ValueError(f"{WORK}: a quotation mark lost or misplaced on p. {page}: {text[:60]!r}")
        if text in PREFACES:
            if text != prefaces[len(out)]:
                raise ValueError(f"{WORK}: {text!r} out of its place")
            name = PREFACES[text]
            opens((name.lower().replace(" ", "-"),), name, "", [(text, page)], page)
        elif m := _BOOK.match(text):
            if from_roman(m[1]) != book + 1 or number != (CHAPTERS[book - 1] if book else 0) or len(out) < 2:
                raise ValueError(f"{WORK}: Book {m[1]} after Book {book}, Chapter {number}")
            book, number, book_title = book + 1, 0, [(text, page)]
        elif m := _CHAPTER.match(text):
            number += 1
            if from_roman(m[1]) != number or bool(m[2]) == ((book, number) in UNTITLED):
                raise ValueError(f"{WORK}: Book {book}: {text[:60]!r} where Chapter {number} is due")
            opens((f"book-{book}", f"chapter-{number}"), f"Book {book}, Chapter {number}", m[2] or "",
                  book_title + ([(m[2], page)] if m[2] else []), page)
            book_title = []
        else:
            if not out or book_title:
                raise ValueError(f"{WORK}: text before a chapter: {text[:60]!r}")
            if _SUBTITLE.match(text) and len(text) < SUBTITLE_CHARS:
                out[-1].heads.append(text)
                subtitles += 1
            elif text[0].islower() or not text.endswith(_ENDS):
                raise ValueError(f"{WORK}: a paragraph cut short on p. {page}: {text[-60:]!r}")
            out[-1].paragraphs.append(text)
            out[-1].pages.append(page)
        last = ends[para.source]
        if out and not book_title:
            out[-1].end = max(page, last)
    if (book, number) != (len(CHAPTERS), CHAPTERS[-1]):
        raise ValueError(f"{WORK}: the text ends in Book {book}, Chapter {number}")
    if (count, subtitles) != (PARAGRAPHS, SUBTITLES):
        raise ValueError(f"{WORK}: {count} paragraphs and {subtitles} inner titles, not {PARAGRAPHS} and {SUBTITLES}")
    if empty := [s.name for s in out if len(s.paragraphs) <= len(s.heads)]:
        raise ValueError(f"{WORK}: no text under {empty}")
    return out


def build_documents(data: dict | None = None) -> list[Document]:
    data = read_text(WORK) if data is None else data
    passages: list[Passage] = []
    for section in sections(data):
        chapter_key = make_anchor(SLUG, *section.key)
        cut = _pieces(section.paragraphs, section.heads)
        if len(cut) > 1 and len(cut[-1][1]) < SHORT_TAIL:      # a line or two is no passage
            (first, body), (_, tail) = cut[-2:]
            cut[-2:] = [(first, f"{body}\n\n{tail}")]
        pages = section.pages + [section.end]
        for n, (anchor, (first, body)) in enumerate(zip(piece_anchors(chapter_key, cut), cut), 1):
            after = max(cut[n][0], first + 1) if n < len(cut) else len(section.paragraphs)
            passages.append(label_passage(Passage(
                content=body,
                reference=piece_reference(f"{TITLE}, {section.name}", None, None, n, len(cut)),
                anchor=anchor, chapter_key=chapter_key, chapter_label=section.label,
                position=len(passages), unit_label=None,
                metadata={"pages": [str(x) for x in range(pages[first], pages[after] + 1)]}),
                data["metadata"]["scan_id"]))
    return [Document(
        id=resolve_document_id(SOURCE, SOURCE_KEY, (SOURCE, SCAN, SLUG)),
        collection=SOURCE, title=TITLE, author=AUTHOR, year=None,
        metadata={"source": "The translation in William Reeves's Life of Saint Columba (The "
                            "Historians of Scotland VI, Edinburgh: Edmonston and Douglas, 1874), "
                            "collated from three Internet Archive scans (1.2f)",
                  "source_key": SOURCE_KEY, "source_file": f"{SCAN}/",
                  "url": f"https://archive.org/details/{SCAN}",
                  "genre": "other", "anchor_scheme": ANCHOR_SCHEME},
        passages=passages)]


__all__ = ["TITLE", "WORK", "build_documents", "sections"]
