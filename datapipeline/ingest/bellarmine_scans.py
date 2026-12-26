"""St. Robert Bellarmine's spiritual works read from John Dalton's translations (London:
Richardson and Son; corpus-cleanup 5.6c): one PR per work.

Each work is read from 1.2f's frozen OCR text, `ocr/texts/<work>.json`, which its config
(`ocr/works/<work>.json`) cleans from the edition's Internet Archive scan. Dalton's address To
the Reader and his page-foot notes are left out (rule G): the clean-up keeps the notes apart,
and the marks that call them are taken off here (`strip_calls`). Every passage carries the
scanned-text label (`ocr.label`).

*The Art of Dying Well* is Bellarmine's Preface ("PREFACE OF BELLARMINE.", a level-1
heading), then sixteen chapters, each "CHAPTER I." and its title, printed in small capitals
("HE WHO DESIRES TO DIE WELL, MUST LIVE WELL"): the reader shows "Chapter I" (level 1) and the
title in title case, as Teresa's are (level 2). Scripture references in brackets in the text
("(chap. iv. 4.)") are Dalton's text and stay. A section of the reader is the Preface or a
chapter.

*The Eternal Happiness of the Saints* is Bellarmine's Preface ("PREFACE.", Dalton's English;
the Latin *Prefatio* printed before it is left out with the contents), then five Books of
chapters: the work's title over Book I ("THE KINGDOM OF GOD, OR THE ETERNAL HAPPINESS OF THE
SAINTS.") and the half-title over each later Book are left out, each "BOOK I." is a level-1
heading of its first chapter, and each chapter's "CHAPTER I." and title are level 2,
labelled "Book II, Chapter I: On the Beauty of the City of God".

A figure set off by spaces is a verse of a reference Dalton prints in the text ("(chap. iv.
4.)") and stays: `strip_calls` takes off only figures set close after a word.
"""
from __future__ import annotations

import os
import re
import sys
from dataclasses import dataclass

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from headings import mark, paragraphs, with_headings  # noqa: E402
from identity import PIECE_MARK, anchor as make_anchor  # noqa: E402
from ingest.pieces import piece_reference  # noqa: E402
from ingest.scan_text import Para, Section, close_up, pack, read_paragraphs, strip_calls  # noqa: E402
from ingest.teresa_scans import _title  # noqa: E402
from ingest.thml_doc import _clip as clip_label  # noqa: E402
from model import Document, Passage  # noqa: E402
from normalize.roman import from_roman, to_roman  # noqa: E402
from normalize.text import clean_text  # noqa: E402
from ocr.fixes import read_text  # noqa: E402
from ocr.label import label_passage  # noqa: E402
from registry import ANCHOR_SCHEME, resolve_document_id  # noqa: E402

# Registered under `medieval` until 5.1b.4 renames it; published as `theologians`.
SOURCE = "medieval"
AUTHOR = "Robert Bellarmine"


@dataclass(frozen=True)
class Work:
    work: str            # the OCR work (`ocr/works/<work>.json`)
    scan: str            # the Internet Archive item
    slug: str            # the source key's last part and the anchors' first
    title: str           # as its rights-inventory row names it
    year: int
    genre: str
    chapters: tuple[int, ...]   # the chapters of each Book (one entry: no Books)
    source: str          # the document's `source` line
    date_display: str | None = None


ART_OF_DYING_WELL = Work(
    "dalton-bellarmine-art-of-dying-well", "theartofdyingwel00belluoft", "art-of-dying-well",
    "The Art of Dying Well", 1620, "treatise", (16,),
    "John Dalton, The Art of Dying Well, by Cardinal Bellarmine (London: Richardson and Son, "
    "[1847?]), Internet Archive scan, OCR checked against the page images (1.2f)")
ETERNAL_HAPPINESS = Work(
    "dalton-bellarmine-eternal-happiness", "theeternalhappin00belluoft", "eternal-happiness",
    "The Eternal Happiness of the Saints", 1616, "treatise", (10, 12, 14, 12, 8),
    "John Dalton, The Eternal Happiness of the Saints, by Cardinal Bellarmine (London: Thomas "
    "Richardson and Son, n.d.), Internet Archive scan, OCR checked against the page images "
    "(1.2f)")
WORKS = (ART_OF_DYING_WELL, ETERNAL_HAPPINESS)

_PREFACE = re.compile(r"^PREFACE(?: OF BELLARMINE)?\.?$")
_BOOK = re.compile(r"^BOOK ([IVX]+)\.?$")
# The work's title printed over Book I ("THE KINGDOM OF GOD, OR THE ETERNAL HAPPINESS OF THE
# SAINTS.") and as a half-title over each later Book ("THE ETERNAL HAPPINESS OF THE SAINTS,"),
# left out.
_WORK_TITLE = re.compile(r"^THE (?:KINGDOM OF GOD, OR THE )?ETERNAL HAPPINESS OF THE SAINTS[.,]?$")
_CHAPTER = re.compile(r"^CHAPTER ([IVXL]+)\.?$")

# A printed row of dots marking words left out of a quotation ("gain......having", "us.
# ......What"), kept as an ellipsis: the text cleaner would take a long run of dots for a
# leader and drop it with the stop before it.
_OMISSION = re.compile(r"[ ]*\.{4,}[ ]*")
# "&c." run straight into the row ("thee, &c.......... Let") keeps its stop.
_ETC_DOTS = re.compile(r"&c\.(?=\.{4,})")


def _text(para_text: str) -> str:
    text = _OMISSION.sub(" … ", _ETC_DOTS.sub("&c. ", para_text))
    return close_up(strip_calls(text))


def sections(work: Work, data: dict,
             trace: list[tuple[Para, str, str]] | None = None) -> list[Section]:
    """The Preface and the chapters, in order. `trace`, where given, gets each paragraph as
    the build sets it: (the paragraph read, its text, its role: text or heading)."""
    paras = read_paragraphs(data)
    trace = trace if trace is not None else []
    out: list[Section] = []
    held: list[tuple[Para, str]] = []   # a Book's heading, waiting for its first chapter
    book = 0 if len(work.chapters) > 1 else 1
    counts = [0] * len(work.chapters)
    chapter = 0
    k = 0
    while k < len(paras):
        para = paras[k]
        plain = strip_calls(para.text)
        if _PREFACE.match(plain) and not out:
            section = Section("preface", "Preface", "Preface")
            out.append(section)
            section.add(para, "Preface", 1)
            trace.append((para, "Preface", "heading"))
        elif (_WORK_TITLE.match(plain) and len(work.chapters) > 1
              and (book == 0 or (k + 1 < len(paras)
                                 and _BOOK.match(strip_calls(paras[k + 1].text))))):
            trace.append((para, para.text, "dropped"))
        elif (m := _BOOK.match(plain)) and len(work.chapters) > 1:
            if from_roman(m.group(1)) != book + 1:
                raise ValueError(f"{work.title}: {plain!r} after Book {book}")
            book, chapter = book + 1, 0
            text = f"Book {to_roman(book)}"
            held.append((para, text))
            trace.append((para, text, "heading"))
        elif m := _CHAPTER.match(plain):
            if not book or from_roman(m.group(1)) != chapter + 1 or k + 1 >= len(paras):
                where = f"Book {book}, chapter {chapter}" if len(work.chapters) > 1 else f"chapter {chapter}"
                raise ValueError(f"{work.title}: {plain!r} after {where}")
            chapter += 1
            counts[book - 1] = chapter
            raw = _text(paras[k + 1].text)
            title = (_title(raw) if raw.isupper() else raw).rstrip(".")
            where = f"Chapter {to_roman(chapter)}"
            key = f"chapter-{chapter}"
            if len(work.chapters) > 1:
                where, key = f"Book {to_roman(book)}, {where}", f"book-{book}/{key}"
            section = Section(key, f"{where}: {title}", where)
            out.append(section)
            for p, text in held:
                section.add(p, text, 1)
            held.clear()
            level = 2 if len(work.chapters) > 1 else 1
            heading = f"Chapter {to_roman(chapter)}"
            section.add(para, heading, level)
            section.add(paras[k + 1], title, 2)
            trace += [(para, heading, "heading"), (paras[k + 1], title, "heading")]
            k += 1
        else:
            if not out or held:
                raise ValueError(f"{work.title}: text outside a chapter: {para.text[:60]!r}")
            text = _text(para.text)
            out[-1].add(para, text)
            trace.append((para, text, "text"))
        k += 1
    if counts != list(work.chapters) or held:
        raise ValueError(f"{work.title}: chapters {counts}, the work has {list(work.chapters)}")
    if empty := [s.key for s in out if all(q in s.heads for q in s.paragraphs)]:
        raise ValueError(f"{work.title}: sections with no text: {empty}")
    return out


def source_key(work: Work) -> str:
    return f"theologians/{work.scan}/{work.slug}"


def build_document(work: Work, data: dict | None = None) -> Document:
    data = data if data is not None else read_text(work.work)
    did = resolve_document_id(SOURCE, source_key(work), (SOURCE, work.slug))
    passages: list[Passage] = []
    for section in sections(work, data):
        chapter_key = make_anchor(work.slug, *section.key.split("/"))
        heads = {clean_text(t).strip(): v for t, v in section.heads.items()}
        pieces = pack(section.paragraphs, frozenset(section.heads))
        label = clip_label(section.label)
        seen: dict[int, int] = {}
        for k, (first, body) in enumerate(pieces, 1):
            seen[first] = seen.get(first, 0) + 1
            anchor = chapter_key if k == 1 else (
                f"{chapter_key}{PIECE_MARK}p{first + 1}"
                + (f"-{seen[first]}" if seen[first] > 1 else ""))
            content = "\n\n".join(clean_text(q) for q in body.split("\n\n"))
            # The Preface's heading is its label (H8).
            marks = [mark(a, b, level=heads[content[a:b]],
                          chapter_title=section.key == "preface")
                     for a, b in paragraphs(content) if content[a:b] in heads]
            passage = Passage(
                content=content,
                reference=piece_reference(f"{work.title}, {section.short}",
                                          None, None, k, len(pieces)),
                anchor=anchor, chapter_key=chapter_key, chapter_label=label,
                position=len(passages), unit_label=None,
                metadata=with_headings({"pages": section.pages}, marks))
            passages.append(label_passage(passage, data["metadata"]["scan_id"]))
    return Document(
        id=did, collection=SOURCE, title=work.title, author=AUTHOR, year=work.year,
        metadata={"source": work.source, "source_key": source_key(work),
                  # The scan lies in `sources/theologians/`, beside this source key's folder.
                  "source_file": f"../theologians/{work.scan}/",
                  "url": f"https://archive.org/details/{work.scan}",
                  "genre": work.genre, "anchor_scheme": ANCHOR_SCHEME},
        passages=passages, date_display=work.date_display)


def reader_view(data: dict, passage_id: str) -> list[tuple[str, str]]:
    """A checked passage as the build sets it, for the check page (1.2f)."""
    work = next(w for w in WORKS if w.work == data["work"])
    trace: list[tuple[Para, str, str]] = []
    sections(work, data, trace)
    return [(clean_text(text), role) for para, text, role in trace
            if para.from_passage(passage_id)]


def build_documents() -> list[Document]:
    return [build_document(w) for w in WORKS]
