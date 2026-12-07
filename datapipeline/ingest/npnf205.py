"""NPNF2-05 (1893): Gregory of Nyssa (5.6a part 2).

How the volume prints a chapter's head, read for `ingest.church_fathers` (`style="nyssa"`):

- Against Eunomius: Gregory's letter to Peter and Peter's reply, then twelve books, each cut
  by the editors into sections headed "§2." and a summary of the section's argument. The
  summaries are the editors' (rule G) and are cut; a section is labelled "Book I, Section 2".
- On the Making of Man: Gregory's chapter titles ("II. Why man appeared last, after the
  creation"), which the Greek transmits, stay in the label.
- The Great Catechism and On Virginity: "Chapter I.", "Prologue.", "Introduction.".
- The letters: "Letter II.—To the City of Sebasteia.".
- A work printed as one div (On the Holy Spirit, the orations) is one chapter, labelled by
  its title.

The title lines, rule lines and addressee lines over a work ("To Ablabius.") are head
lines, said by the label or the document's title.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from ingest.common import direct_blocks

FILE = "npnf205.xml"

# The classes the volume prints its head lines in: a work's title (c10, c48), its
# subtitle or addressee (c51, c52), a rule line (c2), a chapter or section head (c49), a
# letter's head (c63), the Summary's and Argument's heads.
_LINE_CLASSES = frozenset({"c2", "c10", "c48", "c49", "c50", "c51", "c52", "c63"})
_SECTION = re.compile(r"^§\s*(\d+)\.")
_CHAPTER = re.compile(r"^(?:Chapter\s+)?([IVXLC]+)\.\s*(.*?)\.?$")
_NAMED = re.compile(r"^(Introduction|Prologue|Preface)\.?$")
_LETTER = re.compile(r"^Letter ([IVXLC]+)\s*\.\s*—\s*(.*?)\.?$")
_BOOK = re.compile(r"^Book ([IVXLC]+)$")
_EUNOMIUS_SECTION = re.compile(r"^viii\.i\.([ivxl]+)\.([ivxl]+)$")

# Against Eunomius's two letters: their heads print only the number; the address is the
# letter's own first line, which stays in the text (`church_fathers._NPNF_CASED`).
LETTER_TITLES = {"viii.i.i": ("Letter I", "To his brother Peter, Bishop of Sebasteia"),
                 "viii.i.ii": ("Letter II", "To his brother Gregory")}
# On the Making of Man's dedication to Peter, which the volume prints without a head, and
# a title CCEL's div gives in straight quotes.
NAMED = {"x.ii.ii.i": "To his brother Peter", "viii.v": "On \u201cNot Three Gods\u201d",
         # The sermon's own title, which the volume prints under the editors' one.
         "xii.iii": "On the Baptism of Christ: A Sermon for the Day of the Lights"}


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


def _attr_title(elem) -> str:
    return " ".join((elem.get("title") or "").split()).rstrip(" .")


def head(elem, parent_map) -> Head:
    """The number, title, head lines and editors' notes over a chapter of NPNF2-05."""
    if elem.get("id") in HEADS:
        return HEADS[elem.get("id")]
    blocks = [b for b in direct_blocks(elem) if _text(b)]
    lines, notes = [], []
    for b in blocks:
        if b.get("class") not in _LINE_CLASSES:
            break
        lines.append(b)
    eid = elem.get("id") or ""
    if eid in LETTER_TITLES:
        number, title = LETTER_TITLES[eid]
        return Head(number, title, lines)
    if eid in NAMED:
        return Head(None, NAMED[eid], lines)
    m = _EUNOMIUS_SECTION.match(eid)
    if m:
        book = _BOOK.match(_attr_title(parent_map[elem]))
        if book is None:
            raise ValueError(f"{eid}: no book over the section")
        # The "§N. …" line is the editors' summary of the section (rule G).
        heads = [b for b in lines if _SECTION.match(_text(b))]
        if len(heads) != 1:
            raise ValueError(f"{eid}: {len(heads)} section heads")
        number = _SECTION.match(_text(heads[0])).group(1)
        notes = heads
        lines = [b for b in lines if b not in heads]
        return Head(f"Book {book.group(1)}, Section {number}", "", lines, notes)
    for b in lines:
        t = _text(b)
        if (m := _LETTER.match(t)):
            return Head(f"Letter {m.group(1)}", m.group(2), lines)
        # Most chapter heads are c49; On the Making of Man's XXVII and XXVIII, and the
        # Great Catechism's XXX, are printed in c50.
        if b.get("class") in ("c49", "c50"):
            if (m := _NAMED.match(t)):
                return Head(m.group(1), "", lines)
            if (m := _CHAPTER.match(t)):
                return Head(f"Chapter {m.group(1)}", m.group(2).rstrip(" ."), lines)
            raise ValueError(f"{eid}: an unread chapter head {t!r}")
    return Head(None, _attr_title(elem), lines)


# ------------------------------------------------------------------ quoted writers

@dataclass(frozen=True)
class Quote:
    """A run of whole paragraphs of another writer's words Gregory quotes (first to last,
    ids without the div's prefix), in one section, credited to `writer` under `title`.
    A paragraph counts when more than half of it, in characters, is the writer's quoted
    words, measured and then read (5.6a's paragraph rule, measured in characters as for
    NPNF2-06 and NPNF2-09): Book II §5, Eunomius's creed with Gregory's criticism, is 48.8%
    and stays his. Quotations inside Gregory's own sentences stay his.
    `rejected` labels the words of Eunomius, condemned by name (Constantinople II, 553,
    anathema 11), which Gregory quotes to refute (Carter's rule for Jerome's opponents,
    5 Dec 2026)."""
    div: str
    first: str
    last: str
    writer: str
    title: str
    rejected: str | None = None


_EUNOMIUS = "Eunomius's teaching, which Gregory refutes"
QUOTES = (
    Quote("viii.i.iii.xiii", "p2", "p2", "Eunomius", "Eunomius's summary of his teaching",
          rejected=_EUNOMIUS),
    Quote("viii.i.iii.xxiv", "p2", "p2", "Eunomius", "Eunomius on degrees of energy and work",
          rejected=_EUNOMIUS),
    Quote("viii.i.iii.xxxiii", "p10", "p10", "Eunomius",
          "Eunomius against Basil's method of proof", rejected=_EUNOMIUS),
    Quote("viii.i.vi.iv", "p11", "p11", "Eunomius",
          "Eunomius on the Son as ‘product of generation’", rejected=_EUNOMIUS),
    Quote("viii.i.vii.ii", "p7", "p13", "Eunomius",
          "Eunomius against Basil on ‘Him God made Lord and Christ’",
          rejected=_EUNOMIUS),
    Quote("viii.i.ix.iii", "p2", "p2", "Eunomius", "Eunomius's stronger argument",
          rejected=_EUNOMIUS),
    # Basil, quoted in Gregory's support: credited to him, unmarked.
    Quote("viii.i.ix.i", "p26", "p26", "Basil", "Basil, Against Eunomius II"),
    Quote("viii.ii.ii", "p273", "p273", "Basil", "Basil on the meaning of ‘ungenerate’"),
)

# The quoted runs made chapters by `prepare`, by chapter div id; the chapter each piece
# was cut from; and every cut chapter's head.
PARTS: dict[str, Quote] = {}
CONTINUES: dict[str, str] = {}
HEADS: dict[str, Head] = {}


def prepare(root, parent_map) -> None:
    """Make each quoted run a chapter of its own, between the parts of the section it
    stands in."""
    PARTS.clear()
    CONTINUES.clear()
    HEADS.clear()
    divs = {e.get("id"): e for e in root.iter() if e.get("id")}
    _split_greeting(divs, parent_map)
    for q in QUOTES:
        _cut_quote(q, divs, parent_map)


# Letter XVII prints its greeting, Gregory's own words, in the head line after the
# addressee: it becomes the letter's first paragraph, as the other letters' greetings are.
GREETINGS = {"xiii.xviii-p1": "To the most discreet and devout Sisters"}


def _split_greeting(divs, parent_map) -> None:
    from xml.etree.ElementTree import Element
    for pid, start in GREETINGS.items():
        line = divs[pid]
        greeting = next(i for i in line if i.tag == "i"
                        and " ".join((i.text or "").split()).startswith(start))
        line.remove(greeting)
        greeting.tail = None
        para = Element("p", {"class": "c14", "id": f"{pid}-greeting"})
        para.append(greeting)
        parent = parent_map[line]
        parent.insert(list(parent).index(line) + 1, para)
        parent_map[para] = parent


def _cut_quote(q: Quote, divs, parent_map) -> None:
    from xml.etree.ElementTree import Element
    container = divs[q.div]
    blocks = list(container)
    ids = [b.get("id") for b in blocks]
    start, end = ids.index(f"{q.div}-{q.first}"), ids.index(f"{q.div}-{q.last}")
    own = head(container, parent_map)
    # A quotation that opens its section (after the editors' summary) makes the section
    # itself the quoted work, under its number.
    opens = not any(_text(b) for b in blocks[:start]
                    if b not in own.lines and b not in own.notes)
    piece = container if opens else Element(container.tag, {"id": f"{q.div}/q-{q.first}"})
    rest = Element(container.tag, {"id": f"{q.div}/after-{q.last}"})
    if not opens:
        for b in blocks[start:end + 1]:
            container.remove(b)
            piece.append(b)
    for b in blocks[end + 1:]:
        container.remove(b)
        rest.append(b)
    parent = parent_map[container]
    at = list(parent).index(container)
    if not opens:
        parent.insert(at + 1, piece)
        parent_map[piece] = parent
        at += 1
    PARTS[piece.get("id")] = q
    CONTINUES[piece.get("id")] = q.div
    HEADS[piece.get("id")] = Head(own.number, q.title, own.lines if opens else [],
                                  own.notes if opens else [])
    if any(_text(b) for b in rest):
        parent.insert(at + 1, rest)
        parent_map[rest] = parent
        CONTINUES[rest.get("id")] = q.div
        HEADS[rest.get("id")] = Head(f"{own.number}, continued" if own.number else None,
                                     f"{own.title}, continued" if not own.number else "")
