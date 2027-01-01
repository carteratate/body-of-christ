"""The Baltimore Catechism No. 3, Thomas L. Kinkead's edition (New York: Benziger, 1921).

The edition is 1921's, its last copyright; the copy scanned was printed after February 1922, for
its answer on the number of Popes counts to Pius XI.

Read from the frozen OCR text, `ocr/texts/kinkead-baltimore-catechism-3.json`, which the
work's config cleans from the Internet Archive scan `baltimore-catechism-no.-3-kinkead-1921`,
pp. 5-311. Project Gutenberg's typed copy (14553) follows a later reprint whose rules on
fasting were changed, so it was used only to check the OCR, never as the text.

The book opens with the prayers, then asks 1,400 questions numbered through: on each of the
prayers, on lay baptism and the word "Catechism", and then in 37 lessons. Those are the
chapters (`LESSONS` counts the last). A passage holds whole questions, each with its full
answer: consecutive ones of a chapter, up to about `FULL` characters. No question is ever cut
from its answer. Each question is marked as a heading, as the Compendium's are.

The print sets the questions Kinkead added in another type than the Council's own. The scan's
text does not carry the difference, so neither does ours.
"""
from __future__ import annotations

import os
import re
import sys
from dataclasses import dataclass, field

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import headings  # noqa: E402
from identity import anchor as make_anchor  # noqa: E402
from ingest.catechism import _title  # noqa: E402
from ingest.scan_text import Para, read_paragraphs  # noqa: E402
from model import Document, Passage  # noqa: E402
from normalize.text import clean_text  # noqa: E402
from ocr.fixes import read_text  # noqa: E402
from ocr.label import label_passage  # noqa: E402
from registry import ANCHOR_SCHEME, resolve_document_id  # noqa: E402

WORK = "kinkead-baltimore-catechism-3"
SCAN = "baltimore-catechism-no.-3-kinkead-1921"
SOURCE_KEY = "catechism/baltimore-catechism-3"
TITLE = "Baltimore Catechism No. 3"
YEAR = 1921
QUESTIONS = 1400
LESSONS = 37
NOTE = ("Baltimore Catechism No. 3, a historical catechism (1921 text); for current teaching "
        "and Church law see the Catechism of the Catholic Church")

# A passage is closed once it holds this much, and takes no question that carries it past
# `FULL`; a single longer question stands alone. A chapter's last questions, where they come
# to less than `SHORT`, join the passage before them.
ENOUGH = 1200
FULL = 2000
SHORT = 400

_TITLE_LINES = ("Catechism of Christian Doctrine", "CATECHISM")
# The prayers' titles, as printed.
PRAYERS = ("The Lord’s Prayer.", "The Angelical Salutation.", "The Apostles’ Creed.",
           "The Confiteor.", "An Act of Faith.", "An Act of Hope.", "An Act of Love.",
           "An Act of Contrition.", "The Blessing before Meals.", "Grace after Meals.",
           "The Manner in which a Lay Person is to Baptize in Case of Necessity:")
_QUESTION = re.compile(r"^Q\. (\d{1,4})\. \S")
_LESSON = re.compile(r"^LESSON ([A-Z-]+)\. (.+)$")
_HEADING = re.compile(r"^[A-Z][A-Z ,’]+\.?$")
# The lessons' printed numbers, in order.
_UNITS = ("FIRST SECOND THIRD FOURTH FIFTH SIXTH SEVENTH EIGHTH NINTH").split()
_TEENS = ("TENTH ELEVENTH TWELFTH THIRTEENTH FOURTEENTH FIFTEENTH SIXTEENTH SEVENTEENTH "
          "EIGHTEENTH NINETEENTH").split()
ORDINALS = [*_UNITS, *_TEENS, "TWENTIETH", *(f"TWENTY-{u}" for u in _UNITS),
            "THIRTIETH", *(f"THIRTY-{u}" for u in _UNITS)]


@dataclass
class Unit:
    """What a passage may not cut: a question with its answer, or a prayer with its title."""
    number: int | None
    paragraphs: list[str]
    pages: list[str]

    def __len__(self) -> int:
        return len("\n\n".join(self.paragraphs))


@dataclass
class Chapter:
    key: str
    label: str                                     # the reader's chapter label
    short: str                                     # what a reference names
    units: list[Unit] = field(default_factory=list)


def _lesson(number: int, title: str) -> Chapter:
    return Chapter(f"lesson-{number}", f"Lesson {number}, {_title(title.rstrip('.'))}",
                   f"Lesson {number}")


def _heading(text: str) -> Chapter:
    title = _title(text.rstrip("."))
    return Chapter(make_anchor(title), title, title)


def chapters(paras: list[Para]) -> list[Chapter]:
    """The prayers, the questions on them, and the lessons, each with its questions. Refuses
    a question out of its number, one with no answer, and text under no question."""
    out: list[Chapter] = []
    prayers = False
    lessons = questions = 0
    for para in paras:
        text = para.text
        if text in _TITLE_LINES:
            prayers = False
            continue
        if text == "PRAYERS":
            out.append(Chapter("prayers", "Prayers", "Prayers"))
            prayers = True
        elif prayers:
            if text in PRAYERS:
                out[-1].units.append(Unit(None, [text], list(para.pages)))
            else:
                _add(out[-1].units[-1], para)
        elif m := _LESSON.match(text):
            lessons += 1
            if m[1] != ORDINALS[lessons - 1]:
                raise ValueError(f"baltimore: lesson {m[1]} where {ORDINALS[lessons - 1]} belongs")
            out.append(_lesson(lessons, m[2]))
        elif _HEADING.match(text):
            out.append(_heading(text))
        elif m := _QUESTION.match(text):
            questions += 1
            if int(m[1]) != questions:
                raise ValueError(f"baltimore: question {m[1]} where {questions} belongs")
            out[-1].units.append(Unit(questions, [text], list(para.pages)))
        else:
            unit = out[-1].units[-1]
            if len(unit.paragraphs) == 1 and not text.startswith("A. "):
                raise ValueError(f"baltimore: question {unit.number} has no answer: {text[:60]!r}")
            _add(unit, para)
    for chapter in out:
        for unit in chapter.units:
            if len(unit.paragraphs) < 2:
                raise ValueError(f"baltimore: nothing under {unit.paragraphs[0]!r}")
    return out


def _add(unit: Unit, para: Para) -> None:
    unit.paragraphs.append(para.text)
    unit.pages += [page for page in para.pages if page not in unit.pages]


def pack(units: list[Unit]) -> list[list[Unit]]:
    """Consecutive units to a passage, each whole."""
    out: list[list[Unit]] = []
    size = 0
    for unit in units:
        if not out or size >= ENOUGH or size + len(unit) > FULL:
            out.append([])
            size = 0
        out[-1].append(unit)
        size += len(unit) + 2
    if len(out) > 1 and size < SHORT:
        last = out.pop()
        out[-1] += last
    return out


def _numbers(units: list[Unit]) -> str:
    first, last = units[0].number, units[-1].number
    return f"Q. {first}" if first == last else f"QQ. {first}–{last}"


def build_document(text: dict | None = None) -> Document:
    data = text if text is not None else read_text(WORK)
    did = resolve_document_id("catechism", SOURCE_KEY, ("catechism", "baltimore-catechism-3"))
    passages: list[Passage] = []
    for chapter in chapters(read_paragraphs(data)):
        groups = pack(chapter.units)
        for n, units in enumerate(groups, 1):
            content = "\n\n".join(clean_text(q) for unit in units for q in unit.paragraphs)
            titles = {clean_text(unit.paragraphs[0]) for unit in units}
            marks = [headings.mark(a, b, level=3) for a, b in headings.paragraphs(content)
                     if content[a:b] in titles]
            asked = units[0].number is not None
            name = _numbers(units) if asked else None
            part = name or (f"{n} of {len(groups)}" if len(groups) > 1 else None)
            passage = Passage(
                content=content,
                reference=", ".join(p for p in (TITLE, chapter.short, part) if p),
                anchor=(make_anchor("q", units[0].number) if asked
                        else make_anchor(chapter.key, n)),
                chapter_key=make_anchor("baltimore-catechism-3", chapter.key),
                chapter_label=chapter.label, position=len(passages), unit_label=name,
                metadata=headings.with_headings(
                    {"pages": list(dict.fromkeys(pg for u in units for pg in u.pages))}, marks))
            passages.append(label_passage(passage, data["metadata"]["scan_id"]))
    return Document(
        id=did, collection="catechism", title=TITLE, author=None, year=YEAR, notes=NOTE,
        metadata={"source": "A Catechism of Christian Doctrine, No. 3, Third Plenary Council of "
                            "Baltimore, supplemented by Thomas L. Kinkead (New York: Benziger "
                            "Brothers, 1921), Internet Archive scan, OCR checked against the page images (5.6c)",
                  "issuer": "third-plenary-council-of-baltimore",
                  "issuer_label": "Third Plenary Council of Baltimore",
                  "source_key": SOURCE_KEY, "source_file": f"{SCAN}/",
                  "url": f"https://archive.org/details/{SCAN}",
                  "anchor_scheme": ANCHOR_SCHEME},
        passages=passages)
