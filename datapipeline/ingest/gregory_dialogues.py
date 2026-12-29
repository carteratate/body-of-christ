"""The *Dialogues* of St. Gregory the Great, the translation of 1608 by "P. W." (5.6a, the
expansion sweep's section 5): Edmund G. Gardner's edition (London: Philip Lee Warner, 1911),
pp. 3–258, from Roger Pearse's transcription checked against the scan `dialoguesofsaint00greg`
(`ocr/typed.py`, OCR work `gardner-gregory-dialogues`).

One document. A chapter is a section, cited by its book and number ("The Dialogues of St.
Gregory the Great, Book 4, Chapter 39"), its title standing first in its text; the pages before
the first chapter of Books 1 to 3 are each book's Prologue. The transcription had put the old
translation's names and some of its words into modern dress ("Benedict", "Totila", "Africa"):
the text has the print's own ("Bennet", "Totilas", "Africk"). Left out: Gardner's introduction
and notes, the plates, and the references at the foot of the page.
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

WORK = "gardner-gregory-dialogues"
SCAN = "dialoguesofsaint00greg"
SOURCE = "church-fathers"
SLUG, TITLE, AUTHOR = "dialogues", "The Dialogues of St. Gregory the Great", "Gregory the Great"
SOURCE_KEY = f"{SOURCE}/{SCAN}/{SLUG}"
CHAPTERS = (12, 38, 38, 60)          # in each book
PARAGRAPHS = 640      # in the frozen text, the headings with them
_BOOKS = {f"The {n} Book": k for k, n in enumerate(("First", "Second", "Third", "Fourth"), 1)}
# The print's titles and closing lines, which are not text.
_FURNITURE = re.compile(r"^(The Dialogues of Saint Gregory the Great, Pope of Rome|"
                        r"St\. Gregory's Dialogues\.|Of the Life and Miracles of St\. Bennet|"
                        r"The [Ee]nd of the \w+ Book|Here end the Dialogues of Saint Gregory\.)$")
_CHAPTER = re.compile(r"^Chapter ([A-Z][a-z]+(?:-[a-z]+)?): (.+)$", re.S)
# A title inside Book 4, Chapter 36.
INNER_HEAD = "Of the Punishment of the men of Sodom."
_ONES = ("One Two Three Four Five Six Seven Eight Nine Ten Eleven Twelve Thirteen Fourteen "
         "Fifteen Sixteen Seventeen Eighteen Nineteen").split()
_TENS = {"Twenty": 20, "Thirty": 30, "Forty": 40, "Fifty": 50, "Sixty": 60}
_NUMBER = {w: n for n, w in enumerate(_ONES, 1)} | _TENS | {
    f"{t}-{w.lower()}": v + n for t, v in _TENS.items() for n, w in enumerate(_ONES[:9], 1)}
_ENDS = re.compile(r"[.?!:][\"')]*$")
# Slips the transcription is prone to: no space after a stop, an apostrophe lost, a stray mark.
_SLIP = re.compile(r"[a-z][,;:.][a-z]|\b\w+ s\b|\"''|\s[\"'](?=\s)")
LABEL_CHARS = 110


@dataclass
class Section:
    book: int
    number: int                        # 0 for a Prologue
    title: str = ""
    paragraphs: list[str] = field(default_factory=list)
    pages: list[int] = field(default_factory=list)      # the page each opens on
    end: int = 0

    @property
    def name(self) -> str:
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
    """The Prologues and the chapters; raises unless every one is there, in order."""
    ends = {p["id"]: int(p["pages"][-1]) for p in data["passages"]}
    printed = _printed(data)
    out: list[Section] = []
    book = count = last = 0
    for para in read_paragraphs(data):
        text, page = para.text.strip(), int(para.page)
        count += 1
        chapter = _CHAPTER.match(text)
        if (chapter or text in _BOOKS) and out and out[-1].book == book:
            # A book closes before the title page and the list of chapters of the next.
            out[-1].end = max(x for x in printed if x < page) if text in _BOOKS else min(last, page)
        if text in _BOOKS:
            book += 1
            if _BOOKS[text] != book:
                raise ValueError(f"{WORK}: {text} where Book {book} is due")
        elif _FURNITURE.match(text):
            pass
        elif not book:
            raise ValueError(f"{WORK}: text before the first book: {text[:60]!r}")
        elif text[0].islower() or not _ENDS.search(text):
            raise ValueError(f"{WORK}: a paragraph cut short on p. {page}: {text[:60]!r}")
        elif slip := _SLIP.search(text):
            raise ValueError(f"{WORK}: a slip on p. {page}: {text[max(0, slip.start() - 20):slip.end() + 10]!r}")
        elif chapter:
            number = _NUMBER.get(chapter[1], 0)
            due = 1 + sum(s.book == book and s.number > 0 for s in out)
            if number != due:
                raise ValueError(f"{WORK}: Book {book}: Chapter {chapter[1]} where {due} is due")
            title = chapter[2][0].upper() + chapter[2][1:]
            out.append(Section(book, number, title, [title], [page]))
        else:
            if not out or out[-1].book != book:
                out.append(Section(book, 0))
            out[-1].paragraphs.append(text)
            out[-1].pages.append(page)
        last = ends[para.source]
        if out and out[-1].book == book:
            out[-1].end = max(page, last)
    if (found := tuple(sum(s.book == b and s.number > 0 for s in out) for b in range(1, 5))) != CHAPTERS:
        raise ValueError(f"{WORK}: {found} chapters, not {CHAPTERS}")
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
        chapter_key = make_anchor(SLUG, f"book-{section.book}",
                                  f"chapter-{section.number}" if section.number else "prologue")
        heads = [INNER_HEAD] + section.paragraphs[:1] * (section.number > 0)
        cut = _pieces(section.paragraphs, heads)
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
        metadata={"source": "P. W.'s translation (Paris, 1608), edited by Edmund G. Gardner "
                            "(London: Philip Lee Warner, 1911), Roger Pearse's transcription "
                            "checked against the Internet Archive scan (1.2f)",
                  "source_key": SOURCE_KEY, "source_file": f"{SCAN}/",
                  "url": f"https://archive.org/details/{SCAN}",
                  "genre": "treatise", "anchor_scheme": ANCHOR_SCHEME},
        passages=passages)]


__all__ = ["TITLE", "WORK", "build_documents", "sections"]
