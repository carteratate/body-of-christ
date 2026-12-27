"""St. Louis-Marie Grignion de Montfort's *A Treatise on the True Devotion to the Blessed
Virgin*, read from Frederick William Faber's translation, second edition (London: Burns and
Lambert, 1863; corpus-cleanup 5.6c).

The work is read from 1.2f's frozen OCR text, `ocr/texts/<work>.json`, which its config
(`ocr/works/<work>.json`) cleans from the edition's Internet Archive scan (a Google scan).
Faber's Translator's Preface, the Preface to the French Edition, the contents, the page-foot
notes, the printer's line and the publisher's catalogue are left out (rule G): the first and
last lie outside the pages read, the notes are kept apart by the clean-up, and the marks that
call them are taken off here. Every passage carries the scanned-text label (`ocr.label`).

The book is Montfort's Introduction ("INTRODUCTION."), then two Parts ("PART I." and its
title, a level-1 heading pair on the Part's first section). The book's title over Part I
("TRUE DEVOTION TO THE BLESSED VIRGIN.") and the closing "THE END." are left out. A chapter is
printed as a Roman numeral and its title in capitals ("I. EXCELLENCE AND NECESSITY OF
DEVOTION TO OUR BLESSED LADY."): the reader shows "I. Excellence and Necessity of Devotion to
Our Blessed Lady" (level 2). Heads inside a chapter (the numbered italic heads such as "1. On False
Devotions to our Lady." and "1. Before Communion.", Part II's "MANNER OF PRACTISING THIS
DEVOTION …" and the Formula of Consecration, "CONSECRATION OF OURSELVES TO JESUS CHRIST …")
are level 3. Part II opens with Montfort's preliminary observations, printed under the Part's
title with no head of their own; they are a section labelled "Part II: Preliminary
Observations", as the contents name them. A section of the reader is the Introduction, Part
II's preliminary observations, or a chapter.
"""
from __future__ import annotations

import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from ingest.scan_text import (  # noqa: E402
    Para, Section, build_scan_document, close_up_curly, read_paragraphs, strip_calls,
    traced_view)
from ingest.teresa_scans import _title  # noqa: E402
from model import Document  # noqa: E402
from normalize.roman import from_roman, to_roman  # noqa: E402
from ocr.fixes import read_text  # noqa: E402

# Registered under `medieval` until 5.1b.4 renames it; published as `theologians`.
SOURCE = "medieval"
AUTHOR = "Louis de Montfort"

WORK = "faber-montfort-true-devotion"
SCAN = "TreatiseTrueDevotionBlessedVirgin"
SLUG = "true-devotion"
TITLE = "A Treatise on the True Devotion to the Blessed Virgin"
YEAR = 1712
GENRE = "treatise"
CHAPTERS = (2, 4)    # the chapters of each Part
SOURCE_LINE = ("A Treatise on the True Devotion to the Blessed Virgin, by Louis-Marie Grignon de "
               "Montfort, translated from the original French by Frederick William Faber, 2nd "
               "edition (London: Burns and Lambert, 1863), Internet Archive scan, OCR checked "
               "against the page images (1.2f)")

_INTRODUCTION = re.compile(r"^INTRODUCTION\.?$")
_BOOK_TITLE = re.compile(r"^TRUE DEVOTION TO THE BLESSED VIRGIN\.?$")
_END = re.compile(r"^THE END\.?$")
_PART = re.compile(r"^PART ([IVX]+)\.?$")
# A chapter: a numeral and its title in capitals.
_CHAPTER = re.compile(r"^([IVX]+)\. ([^a-z]+?)\.?$")
# A head inside a chapter: the numbered italic heads ("1. On False Devotions to our Lady.",
# "1. External Practices.", "1. Before Communion."), and Part II's heads in capitals (the
# manner of practising this devotion at Communion, and the Formula of Consecration).
_INNER = re.compile(r"^(?:\d\. (?:On [^.]+|External Practices|Particular and Interior Practices "
                    r"[^.]+|Before Communion|At Communion|After Holy Communion)"
                    r"|MANNER OF PRACTISING [^a-z]+|CONSECRATION OF OURSELVES TO JESUS CHRIST[^a-z]+)"
                    r"\.?$")


def _text(para_text: str) -> str:
    return close_up_curly(strip_calls(para_text))


def _caps_title(text: str) -> str:
    text = _text(text).rstrip(".")
    return _title(text) if text.isupper() else text


def sections(data: dict, trace: list[tuple[Para, str, str]] | None = None,
             chapters: tuple[int, ...] = CHAPTERS) -> list[Section]:
    """The Introduction, Part II's preliminary observations and the chapters, in order.
    `trace`, where given, gets each paragraph as the build sets it: (the paragraph read, its
    text, its role: text, heading or dropped)."""
    paras = read_paragraphs(data)
    trace = trace if trace is not None else []
    out: list[Section] = []
    held: list[tuple[Para, str]] = []   # a Part's heading pair, waiting for its first section
    part = chapter = 0
    counts = [0] * len(chapters)
    k = 0
    while k < len(paras):
        para = paras[k]
        plain = strip_calls(para.text)
        if _INTRODUCTION.match(plain) and not out:
            section = Section("introduction", "Introduction", "Introduction")
            out.append(section)
            section.add(para, "Introduction", 1)
            trace.append((para, "Introduction", "heading"))
        elif (_BOOK_TITLE.match(plain) and not part) or _END.match(plain):
            trace.append((para, para.text, "dropped"))
        elif m := _PART.match(plain):
            if from_roman(m.group(1)) != part + 1 or k + 1 >= len(paras):
                raise ValueError(f"{TITLE}: {plain!r} after Part {part}")
            part, chapter = part + 1, 0
            title = _caps_title(paras[k + 1].text)
            heading = f"Part {to_roman(part)}"
            held += [(para, heading), (paras[k + 1], title)]
            trace += [(para, heading, "heading"), (paras[k + 1], title, "heading")]
            k += 1
        elif (m := _CHAPTER.match(plain)) and part and not _INNER.match(plain):
            if from_roman(m.group(1)) != chapter + 1:
                raise ValueError(f"{TITLE}: {plain!r} after Part {part}, chapter {chapter}")
            chapter += 1
            counts[part - 1] = chapter
            title = f"{m.group(1)}. {_caps_title(m.group(2))}"
            short = f"Part {to_roman(part)}, Chapter {m.group(1)}"
            section = Section(f"part-{part}/chapter-{chapter}",
                               f"{short}: {_caps_title(m.group(2))}", short)
            out.append(section)
            for p, text in held:
                section.add(p, text, 1)
            held.clear()
            section.add(para, title, 2)
            trace.append((para, title, "heading"))
        elif _INNER.match(plain) and chapter:
            text = _caps_title(para.text)
            out[-1].add(para, text, 3)
            trace.append((para, text, "heading"))
        else:
            if held:
                # Text under a Part's title before its first chapter: Part II's preliminary
                # observations.
                where = f"Part {to_roman(part)}"
                section = Section(f"part-{part}/preliminary",
                                   f"{where}: Preliminary Observations",
                                   f"{where}, Preliminary Observations")
                out.append(section)
                for p, text in held:
                    section.add(p, text, 1)
                held.clear()
            if not out:
                raise ValueError(f"{TITLE}: text before the Introduction: {para.text[:60]!r}")
            text = _text(para.text)
            out[-1].add(para, text)
            trace.append((para, text, "text"))
        k += 1
    if counts != list(chapters) or held:
        raise ValueError(f"{TITLE}: chapters {counts}, the book has {list(chapters)}")
    if empty := [s.key for s in out if all(q in s.heads for q in s.paragraphs)]:
        raise ValueError(f"{TITLE}: sections with no text: {empty}")
    return out


def source_key() -> str:
    return f"theologians/{SCAN}/{SLUG}"


def build_document(data: dict | None = None) -> Document:
    data = data if data is not None else read_text(WORK)
    return build_scan_document(
        sections(data), data, source=SOURCE, scan=SCAN, slug=SLUG, title=TITLE, author=AUTHOR,
        year=YEAR, source_line=SOURCE_LINE, source_key=source_key(), genre=GENRE,
        # The Introduction's heading is its label.
        is_label=lambda section, text, level: text == section.label == "Introduction")


def reader_view(data: dict, passage_id: str) -> list[tuple[str, str]]:
    """A checked passage as the build sets it, for the check page (1.2f)."""
    trace: list[tuple[Para, str, str]] = []
    sections(data, trace)
    return traced_view(trace, passage_id)


def build_documents() -> list[Document]:
    return [build_document()]
