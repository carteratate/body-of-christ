"""St. Bernard's treatises read from scanned English editions (corpus-cleanup 5.6c): one PR
per work.

Each work is read from 1.2f's frozen OCR text, `ocr/texts/<work>.json`, which its config
(`ocr/works/<work>.json`) cleans from the edition's Internet Archive scan. The page-foot
notes are left out (rule G): the clean-up keeps them apart, and the marks that call them
(figures, *, †, and the OCR's readings of them) are taken off here (`strip_calls`). Every
passage carries the scanned-text label (`ocr.label`).

*On Consideration* (tr. George Lewis, Oxford: Clarendon Press, 1908) is Bernard's Prologue,
then five Books, each in chapters: "BOOK I" (a level-1 heading), the translator's bracketed
summary of the Book ("[St. Bernard shows how unhappy a Pope must be …]", his apparatus, with
the essays on the Schoolmen and on Mysticism he sets inside Book V's; left out), then
"CHAPTER I" and the chapter's title (level-2 headings), then Bernard's numbered sections
("1. Well, then, where shall I begin?"), kept as printed. A section of the reader is
the Prologue or a chapter; a Book's heading goes into its first chapter. Lewis's Historical
Introduction, Chronology and Additional Notes lie outside the OCR work's pages.

The proofread text keeps the OCR's spacing about dashes and quotation marks, which the
print sets close: a dash is closed up, and a quotation mark wherever it is plain which way it
faces (`_close_up`).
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
from ingest import scan_text  # noqa: E402
from ingest.scan_text import Para, Section, pack, read_paragraphs  # noqa: E402
from ingest.thml_doc import _clip as clip_label  # noqa: E402
from model import Document, Passage  # noqa: E402
from normalize.roman import from_roman, to_roman  # noqa: E402
from normalize.text import clean_text  # noqa: E402
from ocr.fixes import read_text  # noqa: E402
from ocr.label import label_passage  # noqa: E402
from registry import ANCHOR_SCHEME, resolve_document_id  # noqa: E402

# Registered under `medieval` until 5.1b.4 renames it; published as `theologians`.
SOURCE = "medieval"
AUTHOR = "Bernard of Clairvaux"


@dataclass(frozen=True)
class Work:
    work: str            # the OCR work (`ocr/works/<work>.json`)
    scan: str            # the Internet Archive item
    slug: str            # the source key's last part and the anchors' first
    title: str           # as its rights-inventory row names it
    year: int
    genre: str
    books: int           # its Books ("on-consideration"), or its chapters ("grace")
    source: str          # the document's `source` line
    date_display: str | None = None
    kind: str = "on-consideration"   # its reader: "on-consideration" or "grace"


ON_CONSIDERATION = Work(
    "lewis-bernard-on-consideration", "bernarddeclirvau00bernuoft", "on-consideration",
    "On Consideration", 1148, "treatise", 5,
    "George Lewis, Saint Bernard On Consideration (Oxford: Clarendon Press, 1908), Internet "
    "Archive scan, OCR checked against the page images (1.2f)",
    date_display="1148 to 1153")
GRACE_AND_FREE_WILL = Work(
    "williams-bernard-grace-and-free-will", "treatiseofstber00bern", "grace-and-free-will",
    "Concerning Grace and Free Will", 1128, "treatise", 14,
    "Watkin W. Williams, The Treatise of St. Bernard concerning Grace and Free Will (London: "
    "SPCK; New York: Macmillan, 1920), Internet Archive scan, OCR checked against the page "
    "images (1.2f)",
    kind="grace")
WORKS = (ON_CONSIDERATION, GRACE_AND_FREE_WILL)

_PROLOGUE = re.compile(r"^PROLOGUE\.?$")
_BOOK = re.compile(r"^BOOK ([IVX]+)\.?$")
_CHAPTER = re.compile(r"^CHAPTER ([IVXL]+)\.?$")


def strip_calls(text: str) -> str:
    """The note calls off, figures standing alone ("cut you down? 2 'The children") too: the
    text writes its numbers in words, and a section's number opens its paragraph ("1. Well").
    Only the marks themselves (*, †, ‡, …) are taken as Teresa's adapter takes them: Lewis
    quotes in single marks, so her rules for a mark read as an apostrophe or a letter would
    eat his closing quotation marks."""
    return scan_text.strip_calls(text, lone=True)


def _close_quotes(text: str) -> str:
    """Lewis's single quotation marks closed up to what they enclose, read in order through
    the paragraph. A mark inside a word ("Peter's") is an apostrophe. A mark with a space, a
    dash or a bracket before it and a word after it ("said 'I", "—' Give") opens; one after
    a stop or comma ("sorrow.'") closes. One set off by spaces, the OCR's ("said ' I sorrow
    ',"), closes before a stop or a dash, and otherwise opens if no quotation is open and
    closes if one is. A mark after a word
    with a space after it ("the Saints' lives") closes an open quotation and is otherwise an
    apostrophe."""
    out: list[str] = []
    open_ = False
    i = 0
    while i < len(text):
        ch = text[i]
        if ch != "'":
            out.append(ch)
            i += 1
            continue
        before = text[i - 1] if i else " "
        after = text[i + 1] if i + 1 < len(text) else " "
        if before.isalnum() and after.isalnum():
            out.append(ch)                                    # an apostrophe
        elif before == " " and after in " .,;:!?)—":
            if open_ or after != " ":                         # closes: the space before goes
                while out and out[-1] == " ":
                    out.pop()
                out.append(ch)
                open_ = False
            else:                                             # opens: the space after goes
                out.append(ch)
                while i + 1 < len(text) and text[i + 1] == " ":
                    i += 1
                open_ = True
        elif before in " —([" or i == 0:
            out.append(ch)                                    # opens: the space after goes
            while i + 1 < len(text) and text[i + 1] == " ":
                i += 1
            open_ = True
        else:
            if before in ".,;:!?" or open_:
                open_ = False                                 # closes, already closed up
            out.append(ch)
        i += 1
    return "".join(out)


def _close_up(text: str) -> str:
    text = re.sub(r"[ ]*—[ ]*", "—", text)
    # Double marks, set inside Lewis's single ones: where they pair, closed up to the words
    # they enclose ('reduced to " forms ", for').
    if text.count('"') % 2 == 0:
        parts = text.split('"')
        for n in range(1, len(parts), 2):
            parts[n] = parts[n].strip(" ")
        text = '"'.join(parts)
    return _close_quotes(text)


def _text(para_text: str) -> str:
    return _close_up(strip_calls(para_text))


def sections(work: Work, data: dict,
             trace: list[tuple[Para, str, str]] | None = None) -> list[Section]:
    """The Prologue and the chapters, in order. `trace`, where given, gets each paragraph as
    the build sets it: (the paragraph read, its text, its role: text, heading or dropped)."""
    paras = read_paragraphs(data)
    trace = trace if trace is not None else []
    if work.kind == "grace":
        return grace_sections(work, paras, trace)
    out: list[Section] = []
    held: list[tuple[Para, str]] = []   # a Book's heading, waiting for its first chapter
    book = chapter = 0
    k = 0
    while k < len(paras):
        para = paras[k]
        plain = strip_calls(para.text)
        if _PROLOGUE.match(plain) and not out:
            section = Section("prologue", "Prologue", "Prologue")
            out.append(section)
            section.add(para, "Prologue", 1)
            trace.append((para, "Prologue", "heading"))
        elif m := _BOOK.match(plain):
            if from_roman(m.group(1)) != book + 1:
                raise ValueError(f"{work.title}: {plain!r} after Book {book}")
            book, chapter = book + 1, 0
            text = f"BOOK {to_roman(book)}"
            held.append((para, text))
            trace.append((para, text, "heading"))
        elif plain.startswith("[") and held and chapter == 0:
            # The translator's summary, to its closing bracket (one paragraph, or several).
            trace.append((para, para.text, "dropped"))
            while not strip_calls(paras[k].text).endswith("]"):
                k += 1
                if k >= len(paras) or _CHAPTER.match(strip_calls(paras[k].text)):
                    raise ValueError(f"{work.title}: Book {book}'s summary does not close")
                trace.append((paras[k], paras[k].text, "dropped"))
        elif m := _CHAPTER.match(plain):
            if not book or from_roman(m.group(1)) != chapter + 1:
                raise ValueError(f"{work.title}: {plain!r} after Book {book}, chapter {chapter}")
            if k + 1 >= len(paras):
                raise ValueError(f"{work.title}: {plain!r} has no title")
            chapter += 1
            title = _text(paras[k + 1].text)
            where = f"Book {to_roman(book)}, Chapter {to_roman(chapter)}"
            # The label drops the title's stop, but not the one of "&c.".
            short_title = title[:-1] if title.endswith(".") and not title.endswith("&c.") else title
            section = Section(f"book-{book}/chapter-{chapter}", f"{where}: {short_title}", where)
            out.append(section)
            for p, text in held:
                section.add(p, text, 1)
            held.clear()
            section.add(para, plain, 2)
            section.add(paras[k + 1], title, 2)
            trace += [(para, plain, "heading"), (paras[k + 1], title, "heading")]
            k += 1
        else:
            if not out or held:
                raise ValueError(f"{work.title}: text outside a chapter: {para.text[:60]!r}")
            text = _text(para.text)
            out[-1].add(para, text)
            trace.append((para, text, "text"))
        k += 1
    if book != work.books or held:
        raise ValueError(f"{work.title}: {book} Books, the work has {work.books}")
    if empty := [s.key for s in out if all(q in s.heads for q in s.paragraphs)]:
        raise ValueError(f"{work.title}: sections with no text: {empty}")
    return out


# The title Williams sets over the Preface.
_GRACE_TITLE = re.compile(r"^THE TREATISE OF ST\. BERNARD CONCERNING GRACE AND FREE WILL\.?$")
_PREFACE = re.compile(r"^PREFACE\.?$")


def grace_sections(work: Work, paras: list[Para],
                   trace: list[tuple[Para, str, str]]) -> list[Section]:
    """*Concerning Grace and Free Will*: Bernard's Preface (his letter to William of St.
    Thierry, its greeting and text kept), then fourteen chapters, each "CHAPTER I" and its
    title (level-1 and level-2 headings, as the Canticle sermons' are) over the text. The
    book's title over the Preface is left out."""
    out: list[Section] = []
    k = 0
    while k < len(paras):
        para = paras[k]
        plain = strip_calls(para.text)
        if _GRACE_TITLE.match(plain) and not out:
            trace.append((para, para.text, "dropped"))
        elif _PREFACE.match(plain) and not out:
            section = Section("preface", "Preface", "Preface")
            out.append(section)
            section.add(para, "Preface", 1)
            trace.append((para, "Preface", "heading"))
        elif m := _CHAPTER.match(plain):
            n = from_roman(m.group(1))
            if n != len(out) or k + 1 >= len(paras):
                raise ValueError(f"{work.title}: {plain!r} after chapter {len(out) - 1}")
            title = _text(paras[k + 1].text)
            where = f"Chapter {to_roman(n)}"
            section = Section(f"chapter-{n}", f"{where}: {title.rstrip('.')}", where)
            out.append(section)
            section.add(para, plain, 1)
            section.add(paras[k + 1], title, 2)
            trace += [(para, plain, "heading"), (paras[k + 1], title, "heading")]
            k += 1
        else:
            if not out:
                raise ValueError(f"{work.title}: text before the Preface: {para.text[:60]!r}")
            text = _text(para.text)
            out[-1].add(para, text)
            trace.append((para, text, "text"))
        k += 1
    if len(out) - 1 != work.books:
        raise ValueError(f"{work.title}: {len(out) - 1} chapters, the work has {work.books}")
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
            # The Prologue's and the Preface's headings are their labels (H8).
            marks = [mark(a, b, level=heads[content[a:b]],
                          chapter_title=section.key in ("prologue", "preface"))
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
