"""NPNF2-11 (1894): Sulpicius Severus, Vincent of Lérins and John Cassian (5.6a part 2).

How the volume prints a chapter's head, read for `ingest.church_fathers` (`style="cassian"`):

- Every chapter is its own div, headed by a number line ("Chapter I.", an <h4> outside the
  text, or a paragraph in a few places) and its title ("Of the Monk's Girdle.", class
  `subh`). The titles are the chapter headings of the editions the translators followed
  (Petschenig's, and Gazet's for On the Incarnation, which Petschenig prints untitled), and
  go to the label; the number and title lines leave the text.
- The Institutes and On the Incarnation stand in books ("Book I. Of the Dress of the
  Monks."), the Conferences in conferences: a chapter is labelled with its book or
  conference ("Book IV, Chapter XXXIX", "Conference XIII, Chapter 3").
- Cassian's prefaces (to the Institutes, to each of the Conferences' three parts, to On the
  Incarnation) are his own and are kept, labelled "Preface".

The Institutes' preface stands outside the Institutes' div, and the Conferences are printed
in three parts, each its own div: `prepare` moves the preface into the Institutes and the
second and third parts into the first, so the Conferences are one document.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from xml.etree.ElementTree import Element

from ingest.common import direct_blocks

FILE = "npnf211.xml"

INSTITUTES = "iv.iii"
CONFERENCES = "iv.iv"
INCARNATION = "iv.vii"
# The Institutes' preface, to Castor (iv.ii), and the Conferences' second and third parts.
_INSTITUTES_PREFACE = "iv.ii"
_CONFERENCE_PARTS = ("iv.v", "iv.vi")
# The source divs the works are read from, before `prepare` moves them: the coverage
# check's scope (`checks.source_text.VOLUME_SCOPE`).
SOURCE_DIVS = ("ii.ii", "ii.iii", "ii.iv", "ii.v", "ii.vi", "iii",
               _INSTITUTES_PREFACE, INSTITUTES, CONFERENCES, *_CONFERENCE_PARTS,
               INCARNATION)

_CHAPTER = re.compile(r"^Chapter\s+([IVXLC]+)\.?\s*(.*?)\.?$")
_BOOK = re.compile(r"^Book\s+([IVXLC]+)\.?")
_CONFERENCE = re.compile(r"^Conference\s+([IVXLC]+)\.?")
_DIALOGUE = re.compile(r"^Dialogue\s+([IVXLC]+)\.?")
_LETTER = re.compile(r"^Letter\s+([IVXLC]+)\.\s*(.*?)\.?$")
# The classes the volume prints a chapter's number and title lines in, and a book's
# title lines (c5, c18, c19): heads the label carries, which the coverage check reads as
# headings (`checks.source_text`).
LINE_CLASSES = frozenset({"subh", "c32", "c5", "c18", "c19"})
# The divs whose only text is the translator's note standing for what the volume leaves
# untranslated ("We have thought best to omit altogether the translation of this book.",
# "Not translated.", "This Conference is omitted."): Institutes VI and Conferences XII and
# XXII. Not read (rule G).
OMITTED_DIVS = frozenset({"iv.iii.vi", "iv.v.iii", "iv.vi.vi"})


# The authors' prefaces, by div: Sulpicius's to Desiderius, over the Life of Martin;
# Cassian's to Castor, over the Institutes, to the bishops each part of the Conferences is
# addressed to, and to Leo, over On the Incarnation.
PREFACES = {"ii.ii.i": "Preface to Desiderius",
            _INSTITUTES_PREFACE: "Preface", "iv.iv.i": "Preface to Conferences I to X",
            "iv.v.i": "Preface to Conferences XI to XVII",
            "iv.vi.i": "Preface to Conferences XVIII to XXIV", "iv.vii.i": "Preface"}

# The Conferences' works (D6): each part's preface, and each conference, by its first
# chapter div; Conferences XII and XXII, which the volume does not translate, have none
# (`OMITTED_DIVS`). The titles
# are the volume's, the number joined by a colon.
_CONFERENCE_DIVS = (
    ("iv.iv.i", None, "Preface to Conferences I to X"),
    *((f"iv.iv.{d}", n, t) for d, n, t in (
        ("ii", "I", "First Conference of Abbot Moses"),
        ("iii", "II", "Second Conference of Abbot Moses"),
        ("iv", "III", "Conference of Abbot Paphnutius. On the Three Sorts of Renunciations"),
        ("v", "IV", "Conference of Abbot Daniel. On the Lust of the Flesh and of the Spirit"),
        ("vi", "V", "Conference of Abbot Serapion. On the Eight Principal Faults"),
        ("vii", "VI", "Conference of Abbot Theodore. On the Death of the Saints"),
        ("viii", "VII", "First Conference of Abbot Serenus. On Inconstancy of Mind, and "
                        "Spiritual Wickedness"),
        ("ix", "VIII", "The Second Conference of Abbot Serenus. On Principalities"),
        ("x", "IX", "The First Conference of Abbot Isaac. On Prayer"),
        ("xi", "X", "The Second Conference of Abbot Isaac. On Prayer"))),
    ("iv.v.i", None, "Preface to Conferences XI to XVII"),
    *((f"iv.v.{d}", n, t) for d, n, t in (
        ("ii", "XI", "The First Conference of Abbot Chæremon. On Perfection"),
        ("iv", "XIII", "The Third Conference of Abbot Chæremon. On the Protection of God"),
        ("v", "XIV", "The First Conference of Abbot Nesteros. On Spiritual Knowledge"),
        ("vi", "XV", "The Second Conference of Abbot Nesteros. On Divine Gifts"),
        ("vii", "XVI", "The First Conference of Abbot Joseph. On Friendship"),
        ("viii", "XVII", "The Second Conference of Abbot Joseph. On Making Promises"))),
    ("iv.vi.i", None, "Preface to Conferences XVIII to XXIV"),
    *((f"iv.vi.{d}", n, t) for d, n, t in (
        ("ii", "XVIII", "Conference of Abbot Piamun. On the Three Sorts of Monks"),
        ("iii", "XIX", "Conference of Abbot John. On the Aim of the Cœnobite and Hermit"),
        ("iv", "XX", "Conference of Abbot Pinufius. On the End of Penitence and the Marks of "
                     "Satisfaction"),
        ("v", "XXI", "The First Conference of Abbot Theonas. On the Relaxation During the "
                     "Fifty Days"),
        ("vii", "XXIII", "The Third Conference of Abbot Theonas. On Sinlessness"),
        ("viii", "XXIV", "Conference of Abbot Abraham. On Mortification"))),
)
# Sulpicius's Dialogues (ii.iv): each dialogue a work, by its first chapter div.
DIALOGUE_GROUPS = tuple((f"ii.iv.{d}.i", (f"ii.iv.{d}", f"Dialogue {n}: {t}")) for d, n, t in (
    ("i", "I", "Concerning the Virtues of the Monks of the East"),
    ("ii", "II", "Concerning the Virtues of St. Martin"),
    ("iii", "III", "The Virtues of Martin Continued")))

CONFERENCE_GROUPS = tuple(
    (div if n is None else f"{div}.i", (div, t if n is None else f"Conference {n}: {t}"))
    for div, n, t in _CONFERENCE_DIVS)


# Chapters whose title the volume prints only in Latin, with the opening it leaves
# untranslated (`church_fathers.NOT_ENGLISH`): Conference II, Chapter XXIII ("Quemadmodum
# abundantia umorum genitalium castigetur").
LATIN_TITLES = frozenset({"iv.iv.iii.xxiii"})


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


def prepare(root, parent_map) -> None:
    """Move the Institutes' preface into the Institutes, before Book I, and the
    Conferences' second and third parts into the first, so each is one work div; then make
    each quoted run a chapter of its own."""
    PARTS.clear()
    CONTINUES.clear()
    HEADS.clear()
    divs = {e.get("id"): e for e in root.iter() if e.get("id")}
    institutes = divs[INSTITUTES]
    preface = divs[_INSTITUTES_PREFACE]
    parent_map[preface].remove(preface)
    first = next(k for k, c in enumerate(institutes) if c.tag.startswith("div"))
    institutes.insert(first, preface)
    parent_map[preface] = institutes
    conferences = divs[CONFERENCES]
    for part_id in _CONFERENCE_PARTS:
        part = divs[part_id]
        parent_map[part].remove(part)
        for child in [c for c in part if c.tag.startswith("div")]:
            part.remove(child)
            conferences.append(child)
            parent_map[child] = conferences
    for q in QUOTES:
        _cut_quote(q, divs, parent_map)


def head(elem, parent_map) -> Head:
    """The number, title and head lines of a chapter of NPNF2-11."""
    if elem.get("id") in HEADS:
        return HEADS[elem.get("id")]
    title = _attr_title(elem)
    blocks = [b for b in direct_blocks(elem) if _text(b)]
    lines = []
    for b in blocks:
        if b.get("class") not in LINE_CLASSES:
            break
        lines.append(b)
    if elem.get("id") in PREFACES:
        return Head(None, PREFACES[elem.get("id")], lines)
    if (m := _LETTER.match(title)):
        # Sulpicius's letters: "Letter I. To Eusebius. Against Some Envious Assailants of
        # Martin." (the address printed as the head, the subject under it).
        return Head(f"Letter {m.group(1)}", m.group(2), lines)
    if _BOOK.match(title) or _CONFERENCE.match(title) or _DIALOGUE.match(title):
        # A book's or conference's own lines over its chapters ("Book I.", "On Sinlessness.")
        # leave the text.
        return Head(title, "", blocks)
    m = _CHAPTER.match(title)
    if m is None:
        raise ValueError(f"{elem.get('id')}: an unread chapter head {title!r}")
    # The title as the volume prints it, under the number: CCEL's div titles garble some
    # ("Moses,--Nestorius", "temptation.\u201c"). A chapter printed without one keeps the
    # div's.
    printed = next((_text(b) for b in lines if b.get("class") == "subh"), None)
    number, own = f"Chapter {m.group(1)}", (printed or m.group(2)).rstrip(" .")
    # A title the volume leaves in Latin is not given (rule E): the chapter is labelled
    # by its number.
    if elem.get("id") in LATIN_TITLES:
        own = ""
    parent = parent_map.get(elem)
    over = _attr_title(parent) if parent is not None else ""
    if (b := _BOOK.match(over)):
        number = f"Book {b.group(1)}, {number}"
    elif (c := _CONFERENCE.match(over)):
        number = f"Conference {c.group(1)}, {number}"
    elif (d := _DIALOGUE.match(over)):
        number = f"Dialogue {d.group(1)}, {number}"
    return Head(number, own, lines)


# ------------------------------------------------------------------ quoted writers

@dataclass(frozen=True)
class Quote:
    """A run of whole paragraphs of another writer's words the work quotes (first to last,
    ids without the chapter div's prefix), credited to `writer` under `title`. A paragraph
    counts when more than half of it, in characters, is the writer's quoted words,
    measured and then read (5.6a's paragraph rule, as for NPNF2-05, 2-06 and 2-09).
    Quotations inside the author's own sentences stay his, and so does Scripture. Both
    writers here were in communion when they wrote, so neither is marked."""
    div: str
    first: str
    last: str
    writer: str
    title: str


QUOTES = (
    # Commonitory, Chapter V (93.6%): Ambrose, On the Christian Faith III, quoted in
    # Vincent's support. [12.]'s quotation from Book II is 47.3% and stays Vincent's, and so
    # does Chapter XXXII's of Pope Sixtus (iii.xxxiii-p3): 55.5% inside quotation marks,
    # but 48% without Vincent's own aside within them ("—evidently the faith which has
    # obtained hitherto,—"), and closed by his comment. Celestine's (36%) and Cyril's (41%)
    # are under half, as are the Fathers in On the Incarnation VII 24 to 30 but 27.
    Quote("iii.vi", "p4", "p4", "Ambrose", "Ambrose, On the Christian Faith, Book III"),
    # On the Incarnation I.5 (86%): Leporius's recantation to the bishops of Gaul (c. 418),
    # which Cassian quotes as a model of amendment, written after his reconciliation.
    Quote("iv.vii.ii.v", "p2", "p2", "Leporius",
          "Leporius's recantation, to the bishops of Gaul"),
    # On the Incarnation VII 27 (69%): Augustine, on God born of men, and his Letter to
    # Volusianus, whose quotation runs unclosed to the paragraph's end; Rufinus's sentence
    # before them (9%) is in the same paragraph, which is never split.
    Quote("iv.vii.viii.xxvii", "p2", "p2", "Augustine",
          "Augustine, on God born of men, and his Letter to Volusianus"),
)

# The quoted runs made chapters by `prepare`, by chapter div id; the chapter each piece
# was cut from; and every cut chapter's head.
PARTS: dict[str, Quote] = {}
CONTINUES: dict[str, str] = {}
HEADS: dict[str, Head] = {}


def _cut_quote(q: Quote, divs, parent_map) -> None:
    container = divs[q.div]
    blocks = list(container)
    ids = [b.get("id") for b in blocks]
    start, end = ids.index(f"{q.div}-{q.first}"), ids.index(f"{q.div}-{q.last}")
    own = head(container, parent_map)
    HEADS[q.div] = own
    # A quotation that opens its chapter makes the chapter itself the quoted work, under
    # its number (its number heading, an <h4>, is outside the text).
    paragraphs = direct_blocks(container)
    before = paragraphs[:paragraphs.index(blocks[start])]
    opens = not any(_text(b) for b in before if b not in own.lines and b not in own.notes)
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
        HEADS[piece.get("id")] = Head(None, q.title)
    PARTS[piece.get("id")] = q
    CONTINUES[piece.get("id")] = q.div
    if any(_text(b) for b in rest):
        parent.insert(at + 1, rest)
        parent_map[rest] = parent
        CONTINUES[rest.get("id")] = q.div
        HEADS[rest.get("id")] = Head(own.number, f"{own.title}, continued")
