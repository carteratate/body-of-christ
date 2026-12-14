"""NPNF2-03 (1892): Jerome's and Gennadius's Lives of Illustrious Men, Jerome's Apology against
Rufinus, and Pope Anastasius's letter on Rufinus (5.6a, the expansion sweep's section 5;
Carter, 8 Dec 2026).

Rufinus's works are read too, those written before 401 (`RUFINUS`): R1's method, his
communion ending with Pope Anastasius I's letter of 401 (Carter, 9 Dec 2026; Decision log
"Rule A: Rufinus, Socrates, Sozomen and Theodoret (5.6a)"). Each opens with the editor's
account of its date and occasion, which goes (`EDITOR_BLOCKS`), as does the editor's
preface to the Creed, with the Creed of Aquileia he sets out in Latin and English. The works
are read through `ingest.church_fathers.NPNF_WORKS` with `style="npnf203"`.

How the volume prints a chapter's head: in the Lives, a "Chapter I." line over the entry
(the writer's name opens its first sentence and stays); over a work, its number and title
lines and a rule line. In the Apology, each chapter's title is the editor's summary (the
label carries it, as in ANF III), and the editor's matter opening each book goes
(`SKIP`): Book I's date line, account of the documents and chapter summaries, Book II's
"Summary of the Chapters", Book III's preface and summaries. Over the letter, the editor's
paragraph on its date and occasion goes (`EDITOR_BLOCKS`; rule G).
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from ingest.common import direct_blocks

FILE = "npnf203.xml"

# The works read, by div: (title, author).
WORKS = (
    ("v.iii", "Lives of Illustrious Men", "Jerome"),
    # Gennadius's continuation, titled so the two works do not share a title.
    ("v.iv", "Lives of Illustrious Men, Continued from Jerome", "Gennadius of Marseilles"),
    ("vi.x", "Letter to John of Jerusalem concerning Rufinus", "Pope Anastasius I"),
    ("vi.xii", "Apology against Rufinus", "Jerome"),
)
# Rufinus's works before 401 (Quasten, Patrología III, pp. 294-298): (div, title, year).
RUFINUS = (
    ("vi.v", "Preface to the Translation of Pamphilus's Defence of Origen", 397),
    ("vi.vi", "On the Adulteration of the Works of Origen", 397),
    ("vi.vii", "Preface to the Translation of Origen's First Principles", 398),
    ("vi.viii", "Preface to Book III of Origen's First Principles", 398),
    ("vi.ix", "Apology to Anastasius", 400),
    ("vi.xiii", "A Commentary on the Apostles' Creed", 400),
    ("vi.xv", "Preface to the Translation of the Sayings of Xystus", 400),
)
# Left out under rule A, written after 401 (Quasten): the preface to the Benedictions of
# the Patriarchs (vi.iii, vi.iv; 408), the Apology against Jerome (vi.xi; 401), the preface
# to the Recognitions (vi.xiv; 406), the two books added to Eusebius's History (vi.xvi;
# 402-403), the prefaces to Origen on Psalms 36 to 38 (vi.xvii; 401), on Romans (vi.xviii,
# vi.xix; about 406) and on Numbers (vi.xx; about 410).
# The editor's matter opening each book of the Apology, and the list of authors over
# Gennadius's work, which the volume says is "in a few mss. only" (not his).
SKIP = frozenset({"vi.xii.i.i", "vi.xii.ii.i", "vi.xii.iii.i", "v.iv.i",
                  # The editor's preface to the Creed, with the Creed of Aquileia.
                  "vi.xiii.i"})
# The editor's paragraph over Anastasius's letter (its date and occasion).
EDITOR_BLOCKS = frozenset({"vi.x-p4",
                           # Over each of Rufinus's works, the editor's account of it.
                           "vi.v-p3", "vi.v-p6", "vi.vi-p7", "vi.vii-p5", "vi.viii-p3",
                           "vi.ix-p5", "vi.xv-p3"})
# Head lines: a work's number, title and rule lines, a "Preface." or "Chapter I." line.
LINE_CLASSES = frozenset({"c27", "c45", "c23", "c46", "c65", "c8", "c2",
                          # Over Rufinus's works: title, "otherwise", rule and date lines.
                          "c49", "c68", "c41", "c56", "c69"})
_CHAPTER = re.compile(r"^Chapter\s+([IVXLC]+|\d+)\.?$")


@dataclass
class Head:
    number: str | None
    title: str
    lines: list = field(default_factory=list)
    notes: list = field(default_factory=list)


def _texts(e):
    if e.tag == "note":
        return
    if e.text:
        yield e.text
    for c in e:
        yield from _texts(c)
        if c.tail:
            yield c.tail


def _text(block) -> str:
    return " ".join("".join(_texts(block)).split())


def _carried(elem, parent) -> int:
    count = 0
    for c in (parent if parent is not None else [elem]):
        if c.get("type") != elem.get("type"):
            continue
        n = (c.get("n") or "").strip()
        count = int(n) if n.isdigit() else count + 1
        if c is elem:
            break
    return count


_REPEATED_NUMBER = re.compile(r"^Secti?(?:on|no)\s+\d+\.?\s*")
_RUFINUS_TITLES = {div: title for div, title, _ in RUFINUS if div != "vi.xiii"}


def head(elem, parent_map) -> Head:
    """The number, title and head lines of a chapter of NPNF2-03's works read here."""
    blocks = [b for b in direct_blocks(elem) if _text(b)]
    lines, notes = [], [b for b in blocks if b.get("id") in EDITOR_BLOCKS]
    for b in blocks:
        if b.get("id") in EDITOR_BLOCKS:
            continue
        if b.get("class") not in LINE_CLASSES:
            break
        lines.append(b)
    title = " ".join((elem.get("title") or "").split()).rstrip(" .")
    number = None
    n = (elem.get("n") or "").strip()
    parent = parent_map.get(elem)
    if elem.get("type") in ("Chapter", "Section"):
        # The Apology's chapters and the Creed's sections carry a number only here and
        # there: each without one follows the last numbered before it (Book II prints its
        # chapters 26 to 32 only as an editor's note, so the div after them is numbered 33).
        number = f"{elem.get('type')} {n or _carried(elem, parent)}"
        # Many of the Creed's div titles repeat the number ("Section 4. I Believe…", once
        # misspelt "Sectino 27"); the label prints it once.
        title = _REPEATED_NUMBER.sub("", title)
    if elem.get("id") in _RUFINUS_TITLES:
        # A short work of Rufinus's is one passage or a few under one head: the label is
        # the work's title, not the volume's heading ("Translation of Pamphilus' Defence
        # of Origen", which reads as Pamphilus's own text).
        title = _RUFINUS_TITLES[elem.get("id")]
    for b in lines:
        if (m := _CHAPTER.match(_text(b))):
            number = f"Chapter {m.group(1)}"
    over = " ".join((parent.get("title") or "").split()).rstrip(" .") if parent is not None else ""
    if number and over.startswith("Book "):
        number = f"{over}, {number}"
    return Head(number, title, lines, notes)
