"""ANF III (1885): Tertullian's works of his Catholic years, and the Passion of Perpetua and
Felicitas (5.6a, the expansion sweep's section 5; Carter, 8 Dec 2026).

The volume groups Tertullian's works by kind ("Apologetic", "Anti-Marcion", "Ethical"), not
by author, so it is read through `ingest.church_fathers.NPNF_WORKS`, one work at a time,
with `style="anf03"`. Only the works Quasten dates before Tertullian's turn to Montanism,
about 207, are read (`WORKS`; R1's precedent for Tertullian): the others, and the two he
does not date, are not (R1 addendum).

How the volume prints a chapter's head: the work's number line, title and translator line
over its first chapter ("III.", "On Prayer.", "[Translated by the Rev. S. Thelwall.]", a
rule line), and over every chapter a "Chapter I.—General Introduction." line. The chapter
subjects are the editors' (as in ANF IX's 1 Clement) and go to the label; every head line
leaves the text. The editors' introductions and "Elucidations" are not read (`SKIP`).
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from ingest.common import direct_blocks

FILE = "anf03.xml"

# The works read, by div: (title, author). Dates: Quasten vol. II (Spanish I), Tertullian.
WORKS = (
    ("iv.iii", "The Apology", "Tertullian"),                       # 197
    ("iv.v", "The Shows, or De Spectaculis", "Tertullian"),          # 197 (or 202)
    ("iv.viii", "Ad Nationes", "Tertullian"),                        # 197
    ("iv.x", "The Soul's Testimony", "Tertullian"),                  # 197
    ("v.iii", "The Prescription Against Heretics", "Tertullian"),    # c. 200
    ("v.v", "Against Hermogenes", "Tertullian"),                     # 200
    # Not Tertullian's: the catalogue of heresies appended to the Prescription, generally
    # taken as a summary of Hippolytus's Syntagma (Quasten), kept as Pseudo-Tertullian.
    ("v.xi", "Against All Heresies", "Pseudo-Tertullian"),
    ("vi.ii", "On Repentance", "Tertullian"),                        # 203
    ("vi.iii", "On Baptism", "Tertullian"),                          # 198 to 200
    ("vi.iv", "On Prayer", "Tertullian"),                            # 198 to 200
    ("vi.v", "Ad Martyras", "Tertullian"),                           # 197 (or 202)
    ("vi.vi", "The Passion of the Holy Martyrs Perpetua and Felicitas", "Anonymous"),  # 203
    ("vi.vii", "Of Patience", "Tertullian"),                         # 200 to 203
)
# Ad Nationes's appendix, a fragment not Tertullian's (Quasten: "La diferencia de estilo no
# permite atribuirlo a Tertuliano"): a work of its own in the document, Pseudo-Tertullian.
GROUPS = {"iv.viii": (("iv.viii.iii", ("iv.viii.iii",
                                       "A Fragment Concerning the Execrable Gods of the Heathen")),)}
GROUP_AUTHORS = {"iv.viii.iii": "Pseudo-Tertullian"}
# The editors' divs inside the works: Elucidations and the Passion's introductory notice.
SKIP = frozenset({"iv.iii.li", "iv.viii.iv", "iv.x.vii", "v.iii.xlv", "vi.ii.xiii",
                  "vi.iii.xxi", "vi.vi.i", "vi.vi.ix", "vi.vii.xvii"})

# Head lines: the work's number (c18), title and translator lines (c28), a rule line
# (Centered), the work's title again (c27), and the chapter line (c30).
# (and once, over the Prescription's chapter XVI, c46).
LINE_CLASSES = frozenset({"c18", "c28", "Centered", "c27", "c30", "c46"})
# The editors' summary printed over a book (Ad Nationes II: "In this part of his work the
# author reviews…"): a note, cut (rule G).
EDITOR_CLASSES = frozenset({"c11"})
_CHAPTER = re.compile(r"^Chapter\s+([IVXLC]+)\.?\s*(?:[—–-]+\s*(.*?))?\.?$")
_BOOK = re.compile(r"^Book\s+([IVXLC]+)\.?")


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


def head(elem, parent_map) -> Head:
    """The number, title and head lines of a chapter of ANF III."""
    blocks = [b for b in direct_blocks(elem) if _text(b)]
    lines, notes = [], []
    for b in blocks:
        if b.get("class") in EDITOR_CLASSES:
            notes.append(b)
            continue
        if b.get("class") not in LINE_CLASSES:
            break
        lines.append(b)
    attr = " ".join((elem.get("title") or "").split()).rstrip(" .")
    number, title = None, attr
    for b in lines:
        if b.get("class") in ("c30", "c46") and (m := _CHAPTER.match(_text(b))):
            number = f"Chapter {m.group(1)}"
            break
    if (m := _CHAPTER.match(attr)):
        number, title = number or f"Chapter {m.group(1)}", ""
    # The Passion's chapters are headed by the editors' "Argument" (their summary): the
    # label gives the chapter's number alone.
    if title.startswith("Argument"):
        title = ""
    parent = parent_map.get(elem)
    over = " ".join((parent.get("title") or "").split()) if parent is not None else ""
    if number and (b := _BOOK.match(over)):
        number = f"Book {b.group(1)}, {number}"
    return Head(number, title, lines, notes)
