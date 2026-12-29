"""The *History of the Franks* of St. Gregory of Tours, translated by O. M. Dalton (5.6a, the
expansion sweep's section 5): volume II, Text (Oxford: Clarendon Press, 1927), pp. 2–478.

No one has typed this translation, so its text is the OCR of three scans of it voted word by
word (the reader `collated` of `ocr/typed.py`, OCR work `dalton-gregory-tours`), and checked
against the first, `historyoffranks0002greg`.

One document of ten books. A chapter is a section, cited by book and number ("The History of
the Franks, Book 2, Chapter 31"). The print numbers a chapter twice where the shorter
manuscripts lack some chapters, "22 (31)": the second is the usual one, and ours. The print's
chapters have no titles of their own; each title is taken from Gregory's list before the book
and stands first in the chapter's text. Gregory's Preface opens the work, and Books 1, 2, 3 and 5
have a Prologue. Left out: Dalton's notes, his other numbering, the lists of chapters, and the
lines that open and close a book. Volume I (his introduction) is not in the corpus.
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
from ocr.fixes import read_text  # noqa: E402
from ocr.label import label_passage  # noqa: E402
from registry import ANCHOR_SCHEME, resolve_document_id  # noqa: E402

WORK = "dalton-gregory-tours"
SCAN = "historyoffranks0002greg"
SOURCE = "church-fathers"
SLUG, TITLE, AUTHOR = "history-of-the-franks", "The History of the Franks", "Gregory of Tours"
SOURCE_KEY = f"{SOURCE}/{SCAN}/{SLUG}"
CHAPTERS = (48, 43, 37, 51, 50, 46, 47, 46, 44, 31)          # in each book
PROLOGUES = (1, 2, 3, 5)
PARAGRAPHS = 1156      # in the frozen text, the headings with them
_BOOK = re.compile(r"^BOOK (\d+)$")
_CHAPTER = re.compile(r"^(\d+)\. ([A-Z][^.]+\.(?: And of all that Antestius did\.)?)$")
# Titles inside a chapter: of the documents it copies, and of a list.
INNER_HEADS = ("Copy of the Pact.", "Copy of the Letter.", "[Address of Gregory to the People.]",
               "Copy of the Judgement.", "Fasts.", "Vigils.")
_ENDS = re.compile(r"[.?!:][\"')\]]*$")
# Slips the collation is prone to: no space after a stop, an apostrophe lost, a quotation closed
# without its stop, a note's number read as a mark.
_SLIP = re.compile(r"[a-z][,;:.][a-z]|\b\w+ s\b|\w[\"']+ (?=[A-Z])|\s[\"'](?=\s)|[?!][a-z]")
LABEL_CHARS = 110


@dataclass
class Section:
    book: int                          # 0 for Gregory's Preface
    number: int                        # 0 for a Preface or Prologue
    title: str = ""
    paragraphs: list[str] = field(default_factory=list)
    pages: list[int] = field(default_factory=list)      # the page each opens on
    end: int = 0

    @property
    def name(self) -> str:
        if not self.book:
            return "Preface"
        return f"Book {self.book}, " + (f"Chapter {self.number}" if self.number else "Prologue")

    @property
    def label(self) -> str:
        """The section's name with its title, cut at a clause where it is long."""
        title = self.title.rstrip(".")
        if len(title) > LABEL_CHARS:
            cut = [m.start() for m in re.finditer(r"[,;:]", title) if 30 <= m.start() <= LABEL_CHARS]
            title = title[:cut[-1] if cut else title.rfind(" ", 0, LABEL_CHARS)] + " …"
        return f"{self.name}, {title}" if title else self.name


def _printed(data: dict) -> set[int]:
    """The pages the text stands on: the print has plates and blank pages between the books."""
    return {int(x) for p in data["passages"] for x in p["pages"]}


def sections(data: dict) -> list[Section]:
    """The Preface, the Prologues and the chapters; raises unless every one is there, in order."""
    ends = {p["id"]: int(p["pages"][-1]) for p in data["passages"]}
    printed = _printed(data)
    out: list[Section] = []
    book = count = last = 0
    for para in read_paragraphs(data):
        text, page = para.text.strip(), int(para.page)
        count += 1
        opens, chapter = _BOOK.match(text), _CHAPTER.match(text)
        if (opens or chapter or text == "PROLOGUE") and out and out[-1].book == book:
            # A book closes before the title page and the list of chapters of the next.
            out[-1].end = max(x for x in printed if x < page) if opens else min(last, page)
        if opens:
            book += 1
            if int(opens[1]) != book:
                raise ValueError(f"{WORK}: {text} where Book {book} is due")
        elif text in ("PREFACE", "PROLOGUE"):
            out.append(Section(book, 0))
        elif text[0].islower() or not _ENDS.search(text):
            raise ValueError(f"{WORK}: a paragraph cut short on p. {page}: {text[:60]!r}")
        elif slip := _SLIP.search(text):
            raise ValueError(f"{WORK}: a slip on p. {page}: {text[max(0, slip.start() - 20):slip.end() + 10]!r}")
        elif chapter:
            due = 1 + sum(s.book == book and s.number > 0 for s in out)
            if int(chapter[1]) != due:
                raise ValueError(f"{WORK}: Book {book}: Chapter {chapter[1]} where {due} is due")
            out.append(Section(book, due, chapter[2], [chapter[2]], [page]))
        elif not out or out[-1].book != book:
            raise ValueError(f"{WORK}: text under no heading on p. {page}: {text[:60]!r}")
        else:
            out[-1].paragraphs.append(text)
            out[-1].pages.append(page)
        last = ends[para.source]
        if out and out[-1].book == book:
            out[-1].end = max(page, last)
    found = tuple(sum(s.book == b and s.number > 0 for s in out) for b in range(1, 11))
    if found != CHAPTERS:
        raise ValueError(f"{WORK}: {found} chapters, not {CHAPTERS}")
    if (prologues := tuple(s.book for s in out if not s.number)) != (0, *PROLOGUES):
        raise ValueError(f"{WORK}: a Preface and Prologues to Books {prologues}")
    if count != PARAGRAPHS:
        raise ValueError(f"{WORK}: {count} paragraphs, not {PARAGRAPHS}")
    if empty := [s.name for s in out if len(s.paragraphs) <= (s.number > 0)]:
        raise ValueError(f"{WORK}: no text under {empty}")
    return out


def build_documents(data: dict | None = None) -> list[Document]:
    data = read_text(WORK) if data is None else data
    passages: list[Passage] = []
    printed = _printed(data)
    for section in sections(data):
        place = [f"book-{section.book}"] if section.book else []
        place.append(f"chapter-{section.number}" if section.number
                     else "prologue" if section.book else "preface")
        chapter_key = make_anchor(SLUG, *place)
        cut = _pieces(section.paragraphs,
                      [*INNER_HEADS, *(section.paragraphs[:1] if section.number else ())])
        pages = section.pages + [section.end]
        for n, (anchor, (first, body)) in enumerate(zip(piece_anchors(chapter_key, cut), cut), 1):
            after = max(cut[n][0], first + 1) if n < len(cut) else len(section.paragraphs)
            passages.append(label_passage(Passage(
                content=body,
                reference=piece_reference(f"{TITLE}, {section.name}", None, None, n, len(cut)),
                anchor=anchor, chapter_key=chapter_key, chapter_label=section.label,
                position=len(passages), unit_label=None,
                metadata={"pages": [str(x) for x in range(pages[first], pages[after] + 1)
                                    if x in printed]}),
                data["metadata"]["scan_id"]))
    return [Document(
        id=resolve_document_id(SOURCE, SOURCE_KEY, (SOURCE, SCAN, SLUG)),
        collection=SOURCE, title=TITLE, author=AUTHOR, year=None,
        metadata={"source": "O. M. Dalton's translation (The History of the Franks by Gregory of "
                            "Tours, vol. II, Oxford: Clarendon Press, 1927), from three Internet "
                            "Archive scans (1.2f)",
                  "source_key": SOURCE_KEY, "source_file": f"{SCAN}/",
                  "url": f"https://archive.org/details/{SCAN}",
                  "genre": "other", "anchor_scheme": ANCHOR_SCHEME},
        passages=passages)]


__all__ = ["TITLE", "WORK", "build_documents", "sections"]
