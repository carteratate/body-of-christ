"""St. Bonaventure's *Life of Saint Francis* read from E. Gurney Salter's translation (Temple
Classics, London: J. M. Dent, 1904; corpus-cleanup 5.6c).

The work is read from 1.2f's frozen OCR text, `ocr/texts/<work>.json`, which its config
(`ocr/works/<work>.json`) cleans from the edition's Internet Archive scan (a Google scan: its
"Digitized by Google" stamp is the config's `watermark`). Salter's side notes in the margins
are the config's `side_notes`; her page-foot notes are kept apart by the clean-up, and the
marks that call them are taken off here (`strip_calls`); her Translator's Note (p. 218) lies
outside the OCR work's pages (rule G). Every passage carries the scanned-text label
(`ocr.label`).

The *Legenda Major* is Bonaventure's Prologue, then the Life, opened by the line "HERE
BEGINNETH THE LIFE OF THE BLESSED FRANCIS" (a level-1 heading of its first chapter), in
fifteen chapters, then the Miracles wrought after his death in ten, opened by their own line
("HERE BEGINNETH THE NARRATION OF CERTAIN MIRACLES …"); the lines that close each ("HERE
ENDETH THE LIFE …") are kept as text. A chapter of the Life is "CHAPTER I" and its title,
printed in small capitals; one of the Miracles is its numeral and title on one line ("II. Of
the dead that were raised"). Either way the reader shows "Chapter I" and the title as level-2
headings (the Life's in title case, as Teresa's are), then Bonaventure's numbered sections
("1. There was a man in the city of Assisi"), kept as printed. A section of the reader is
the Prologue or a chapter.
"""
from __future__ import annotations

import os
import re
import sys
from dataclasses import dataclass

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from ingest import scan_text  # noqa: E402
from ingest.scan_text import (  # noqa: E402
    Para, Section, build_scan_document, close_up, read_paragraphs, traced_view)
from ingest.teresa_scans import _title  # noqa: E402
from model import Document  # noqa: E402
from normalize.roman import from_roman, to_roman  # noqa: E402
from ocr.fixes import read_text  # noqa: E402

# Registered under `medieval` until 5.1b.4 renames it; published as `theologians`.
SOURCE = "medieval"
AUTHOR = "Bonaventure"


@dataclass(frozen=True)
class Work:
    work: str            # the OCR work (`ocr/works/<work>.json`)
    scan: str            # the Internet Archive item
    slug: str            # the source key's last part and the anchors' first
    title: str           # as its rights-inventory row names it
    year: int
    genre: str
    parts: tuple[tuple[str, str, int], ...]   # (key, label, chapters) of the Life and Miracles
    source: str          # the document's `source` line
    date_display: str | None = None


LIFE_OF_ST_FRANCIS = Work(
    "salter-bonaventure-life-of-st-francis", "TheLifeOfSaintFrancis", "life-of-saint-francis",
    "The Life of Saint Francis", 1260, "other",
    (("life", "", 15), ("miracles", "Miracles after His Death", 10)),
    "E. Gurney Salter, The Life of Saint Francis by Saint Bonaventura, Temple Classics "
    "(London: J. M. Dent, 1904), Internet Archive scan, OCR checked against the page images "
    "(1.2f)",
    date_display="1260 to 1263")
WORKS = (LIFE_OF_ST_FRANCIS,)

_PROLOGUE = re.compile(r"^PROLOGUE\.?$")
# The lines that open the Life and the Miracles ("HERE BEGINNETH THE LIFE OF THE BLESSED
# FRANCIS"): a paragraph in capitals that names the part.
_LIFE_OPENS = re.compile(r"^HERE BEGIN\w* THE LIFE\b")
_MIRACLES_OPEN = re.compile(r"^HERE BEGIN\w* .*\bMIRACLES\b")
# The lines that close the Life and the Miracles ("HERE ENDETH THE LIFE OF THE BLESSED
# FRANCIS"), kept as text.
_ENDS = re.compile(r"^HERE ENDETH\b")
_CHAPTER = re.compile(r"^CHAPTER ([IVXL]+)\.?$")
# A chapter of the Miracles: its numeral and its title in one line ("II. Of the dead that
# were raised"); the sections inside number in figures ("1.").
_MIRACLE_CHAPTER = re.compile(r"^([IVX]+)\. (\S.{0,150})$")


def strip_calls(text: str) -> str:
    """The note calls off, figures standing alone ("the Curia 1 and") too: the text writes its
    numbers in words, and a section's number opens its paragraph ("1. There was")."""
    return scan_text.strip_calls(text, lone=True)


def _text(para_text: str) -> str:
    return close_up(strip_calls(para_text))


def sections(work: Work, data: dict,
             trace: list[tuple[Para, str, str]] | None = None) -> list[Section]:
    """The Prologue and the chapters of the Life and the Miracles, in order. `trace`, where
    given, gets each paragraph as the build sets it: (the paragraph read, its text, its role:
    text or heading)."""
    paras = read_paragraphs(data)
    trace = trace if trace is not None else []
    out: list[Section] = []
    held: list[tuple[Para, str]] = []   # a part's opening line, waiting for its first chapter
    part = -1
    chapter = 0
    counts = [0] * len(work.parts)
    k = 0
    while k < len(paras):
        para = paras[k]
        plain = strip_calls(para.text)
        if _PROLOGUE.match(plain) and not out:
            section = Section("prologue", "Prologue", "Prologue")
            out.append(section)
            section.add(para, "Prologue", 1)
            trace.append((para, "Prologue", "heading"))
        elif ((_LIFE_OPENS.match(plain) and part == -1)
              or (_MIRACLES_OPEN.match(plain) and part == 0)):
            part, chapter = part + 1, 0
            text = _title(plain)
            held.append((para, text))
            trace.append((para, text, "heading"))
        elif (m := _CHAPTER.match(plain)) or (part == 1 and (m := _MIRACLE_CHAPTER.match(plain))):
            inline = m.re is _MIRACLE_CHAPTER
            if part < 0 or from_roman(m.group(1)) != chapter + 1 or (not inline and k + 1 >= len(paras)):
                raise ValueError(f"{work.title}: {plain!r} after chapter {chapter}")
            chapter += 1
            counts[part] = chapter
            title_para = para if inline else paras[k + 1]
            raw = m.group(2) if inline else _text(paras[k + 1].text)
            title = (_title(raw) if raw.isupper() else raw).rstrip(".")
            key, name, _ = work.parts[part]
            where = (f"{name}, " if name else "") + f"Chapter {to_roman(chapter)}"
            section = Section(f"{key}/chapter-{chapter}", f"{where}: {title}", where)
            out.append(section)
            for p, text in held:
                section.add(p, text, 1)
            held.clear()
            heading = f"Chapter {to_roman(chapter)}"
            section.add(para, heading, 2)
            section.add(title_para, title, 2)
            trace += [(para, heading, "heading"), (title_para, title, "heading")]
            if not inline:
                k += 1
        elif _ENDS.match(plain) and part >= 0 and out:
            text = _title(plain)
            out[-1].add(para, text)
            trace.append((para, text, "text"))
        else:
            if not out or held:
                raise ValueError(f"{work.title}: text outside a chapter: {para.text[:60]!r}")
            text = _text(para.text)
            out[-1].add(para, text)
            trace.append((para, text, "text"))
        k += 1
    if counts != [n for _, _, n in work.parts] or held:
        raise ValueError(f"{work.title}: chapters {counts}, the work has "
                         f"{[n for _, _, n in work.parts]}")
    if empty := [s.key for s in out if all(q in s.heads for q in s.paragraphs)]:
        raise ValueError(f"{work.title}: sections with no text: {empty}")
    return out


def source_key(work: Work) -> str:
    return f"theologians/{work.scan}/{work.slug}"


def build_document(work: Work, data: dict | None = None) -> Document:
    data = data if data is not None else read_text(work.work)
    return build_scan_document(
        sections(work, data), data, source=SOURCE, scan=work.scan, slug=work.slug,
        title=work.title, author=AUTHOR, year=work.year, source_line=work.source,
        source_key=source_key(work), genre=work.genre, date_display=work.date_display,
        # The Prologue's heading is its label.
        is_label=lambda section, text, level: section.key == "prologue")


def reader_view(data: dict, passage_id: str) -> list[tuple[str, str]]:
    """A checked passage as the build sets it, for the check page (1.2f)."""
    work = next(w for w in WORKS if w.work == data["work"])
    trace: list[tuple[Para, str, str]] = []
    sections(work, data, trace)
    return traced_view(trace, passage_id)


def build_documents() -> list[Document]:
    return [build_document(w) for w in WORKS]
