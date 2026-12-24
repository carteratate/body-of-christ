"""St. Alphonsus de Liguori's ascetical works read from the Centenary Edition (ed. Eugene
Grimm; New York: Benziger Brothers, 1886 to 1897; corpus-cleanup 5.6c): one document and
one PR per volume.

Each volume is read from 1.2f's frozen OCR text, `ocr/texts/<work>.json`, which its config
(`ocr/works/<work>.json`) cleans from the volume's Internet Archive scan and its tracked
fixes settle against the page images. Left out (rule G): Grimm's Notice, the contents, the
index and every page-foot note, Alphonsus's Latin sources and the editor's "—ED." notes
alike; the clean-up keeps the notes apart, and the figures and marks that call them are
taken off here. Alphonsus's own dedications, introductions, prayers and hymns stay. Every
passage carries the scanned-text label (`ocr.label`).

A volume's headings are not guessed from their look. Each volume has an outline,
`ingest/alphonsus_outline/<work>.json`: its headings in reading order, each with the
paragraphs that print it, what it is, and how the reader shows it. An entry is

- `drop`: a heading left out (the book's title over Part I);
- `group`: a Part or a treatise, whose headings open the first section under it;
- `section`: a meditation, reflection or chapter, the reader's unit (its `key` and
  `label`); a treatise with no chapters is itself a section;
- `head`: a heading inside a section (a numbered sub-head, "HYMN." and the hymn's title,
  a prayer's title), kept in the text and marked;
- `epigraph`: the texts printed over a chapter's title (vol. VI's Practice), marked as
  epigraphs at the head of the section they open;
- `cut`: text left out whole, from the paragraph that starts with `starts` to the one that
  ends with `ends` (vol. XIII's Latin rubrics and prayers, its editor's appendix).

The build walks the text and the outline together and refuses any heading out of place,
so a fix that breaks a heading stops the build instead of mislabelling a chapter.
"""
from __future__ import annotations

import json
import os
import re
import sys
from collections.abc import Callable
from dataclasses import dataclass, field

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from headings import mark, paragraphs, with_headings  # noqa: E402
from identity import PIECE_MARK, anchor as make_anchor  # noqa: E402
from ingest.common import split_display_passage  # noqa: E402
from ingest.pieces import piece_reference  # noqa: E402
from ingest.teresa_scans import MAX_CHARS, strip_marks  # noqa: E402
from ingest.thml_doc import _clip as clip_label  # noqa: E402
from model import Document, Passage  # noqa: E402
from normalize.text import clean_text  # noqa: E402
from ocr.fixes import read_text  # noqa: E402
from ocr.label import label_passage  # noqa: E402
from registry import ANCHOR_SCHEME, resolve_document_id  # noqa: E402

# Registered under `medieval` until 5.1b.4 renames it; published as `theologians`.
SOURCE = "medieval"
AUTHOR = "Alphonsus Liguori"
EPIGRAPH = "epigraph"   # a `heads` value: the paragraph is marked as an epigraph, not a heading
OUTLINE_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "alphonsus_outline")


@dataclass(frozen=True)
class Volume:
    work: str            # the OCR work (`ocr/works/<work>.json`) and its outline's name
    scan: str            # the Internet Archive item
    slug: str            # the source key's last part and the anchors' first
    title: str
    year: int            # the year Alphonsus published the volume's first work
    genre: str
    source: str          # the document's `source` line
    date_display: str | None = None
    # Further OCR works read into the same document, in order (vol. XI after vol. X), or
    # spliced where a text holds a marker paragraph naming one (`_SPLICE`: the leaf a scan
    # lacks, or the pages a later editor replaced, read from another copy).
    parts: tuple[str, ...] = ()
    notes: str | None = None   # the document's note (`card_notes.py` says where it shows)


def _source(title: str, volume: str, year: int) -> str:
    return (f"{title}, by St. Alphonsus de Liguori, Centenary Edition, vol. {volume}, ed. "
            f"Eugene Grimm (New York: Benziger Brothers, {year}), Internet Archive scan, OCR "
            "checked against the page images (1.2f)")


WAY_OF_SALVATION = Volume(
    "grimm-alphonsus-way-of-salvation", "thecompleteascet02liguuoft", "way-of-salvation",
    "The Way of Salvation and of Perfection", 1767, "treatise",
    _source("The Way of Salvation and of Perfection", "II", 1886))

def _vol(work, scan, slug, title, year, genre, vol, printed, date_display=None, parts=(),
         notes=None):
    return Volume(work, scan, slug, title, year, genre, _source(title, vol, printed),
                  date_display, parts, notes)


# The volumes staged for proofreading (5.6c), each moved into `VOLUMES` by its own PR once
# its text is frozen and its outline written. Titles, years and date ranges are provisional
# until that PR checks them against the volume.
GREAT_MEANS = _vol("grimm-alphonsus-great-means", "TheCompleteAsceticalWorksOfSt.Alphonsusvolume3",
                   "great-means", "The Great Means of Salvation and of Perfection", 1759,
                   "treatise", "III", 1886, parts=("grimm-alphonsus-great-means-intro",))
INCARNATION = _vol("grimm-alphonsus-incarnation", "thecompleteascet04liguuoft", "incarnation",
                   "The Incarnation, Birth and Infancy of Jesus Christ", 1758, "treatise",
                   "IV", 1887)
PASSION = _vol("grimm-alphonsus-passion", "PassionDeathOfJesusChristV5", "passion",
               "The Passion and the Death of Jesus Christ", 1761, "treatise", "V", 1887)
HOLY_EUCHARIST = _vol("grimm-alphonsus-holy-eucharist", "alphonsusworks06alfouoft",
                      "holy-eucharist", "The Holy Eucharist", 1745, "treatise", "VI", 1887)
VICTORIES = _vol("grimm-alphonsus-victories-martyrs", "victoriesmartyrs09liguuoft",
                 "victories-of-the-martyrs", "Victories of the Martyrs", 1776, "other", "IX", 1888)
TRUE_SPOUSE = _vol("grimm-alphonsus-true-spouse-1", "thecompleteascet01grimuoft", "true-spouse",
                   "The True Spouse of Jesus Christ", 1760, "treatise", "X and XI", 1888,
                   parts=("grimm-alphonsus-true-spouse-2",
                          "grimm-alphonsus-true-spouse-communion"))
DIGNITY = _vol("grimm-alphonsus-dignity-priest", "alphonsusworks12liguuoft", "dignity-and-duties",
               "Dignity and Duties of the Priest; or, Selva", 1760, "treatise", "XII", 1888)
HOLY_MASS = _vol("grimm-alphonsus-holy-mass", "alphonsusworks13liguuoft", "holy-mass",
                 "The Holy Mass", 1761, "treatise", "XIII", 1889)
PREACHING = _vol("grimm-alphonsus-preaching", "alphonsusworks15liguuoft", "preaching",
                 "Preaching", 1761, "treatise", "XV", 1890)
DIVINE_OFFICE_NOTE = ("The psalms are numbered as in the Vulgate, for most of the Psalter one lower "
                      "than in modern Bibles. The edition also prints each psalm's own text, "
                      "which is left out here.")
DIVINE_OFFICE = _vol("grimm-alphonsus-divine-office", "alphonsusworks14liguuoft",
                     "divine-office",
                     "The Divine Office: Explanation of the Psalms and Canticles", 1774,
                     "commentary", "XIV", 1889, notes=DIVINE_OFFICE_NOTE)
MISCELLANY = _vol("grimm-alphonsus-miscellany", "alfonsusworks17liguuoft", "miscellany",
                  "Miscellany", 1749, "other", "XVII", 1890)
LETTERS = tuple(
    _vol(f"grimm-alphonsus-letters-{k}", scan, f"letters-{k}", title, year, "letter", vol,
         printed, date_display)
    for k, scan, title, year, vol, printed, date_display in (
        (1, "alphonsusworks18liguuoft",
         "Letters of St. Alphonsus, General Correspondence: Before the Episcopate", 1730,
         "XVIII", 1891, "1730 to 1762"),
        (2, "alphonsusworks19liguuoft",
         "Letters of St. Alphonsus, General Correspondence: During the Episcopate", 1762,
         "XIX", 1892, "1762 to 1773"),
        (3, "thecompleteascet20liguuoft",
         "Letters of St. Alphonsus, General Correspondence: Last Years", 1774, "XX", 1894,
         "1774 to 1787"),
        (4, "thecompleteascet21liguuoft",
         "Letters of St. Alphonsus, Special Correspondence: Scientific Letters, I", 1746,
         "XXI", 1896, "1746 to 1770"),
        (5, "thecompleteascet22liguuoft",
         "Letters of St. Alphonsus, Special Correspondence: Scientific Letters, II, "
         "and Pastoral Letters", 1744,
         "XXII", 1897, "1744 to 1781")))

VOLUMES = (WAY_OF_SALVATION, GREAT_MEANS, INCARNATION, PASSION, HOLY_EUCHARIST,
           VICTORIES, TRUE_SPOUSE, DIGNITY, HOLY_MASS,
           DIVINE_OFFICE, PREACHING, MISCELLANY, LETTERS[0], LETTERS[1],
           LETTERS[2], LETTERS[3], LETTERS[4])

# A note call: one or two figures set close after a word or its punctuation ("bread.2",
# "Lord?1"). A figure the text means stands after a space ("chap. 1", "1. Our most"), save
# two figures after a figure and a stop: minutes or money ("at 3.30", "25.75").
_CALL = re.compile(r"(?!(?<=\d\.)\d\d)(?<=[A-Za-zÀ-ÖØ-öø-ÿ.…,;:!?'’\")\]])\d{1,2}(?=[\s.,;:!?'’\")\]—*]|$)")
# A call the OCR set off by a space ("kindled? 1 And", "Sales 3 set"): figures between
# spaces, or before a dash or bracket. Alphonsus's own counts stand before a comma ("acts:
# 1, Of the presence") or a stop ("1. The avoidance") and stay. Each volume's test pins
# every figure this takes off, so a new volume's PR shows them.
_SPACED_CALL = re.compile(r"(?<=[A-Za-zÀ-ÖØ-öø-ÿ.,;:!?'’\")\]]) \d{1,2}(?=[ —)]|$)")
# A figure after a reference's book, chapter or abbreviation is a number the text means:
# "(Cant. v. 2)", "—Serm. 83", "(iv. 12, 13)" (the second of a range), "chap. 8".
# A chapter's numeral, as references print it ("v.", "xii.", "cxviii."): up to c, and not the
# pronoun "I".
_ROMAN = re.compile(r"(?i)^(?=[ivxlc]+$)c{0,3}(?:xc|xl|l?x{0,3})(?:ix|iv|v?i{0,3})$")
# Books and works are cited capitalized ("Cant.", "Serm.", "Is."); a lowercase word with a
# stop ends a sentence ("it is. 2"), save the reference's own markers ("v.", "chap.", "p.").
_BOOKS = frozenset("""
    Art Book Cap Chap Dist Ep Epist Hom Ib Ibid Lib Op Sect Serm St Tom Tract Ver Vol Gen Ex
    Exod Lev Num Deut Jos Judg Kings Ps Psalm Prov Eccles Eccl Cant Wis Ecclus Is Isa Jer
    Prop Sess Lam Ezech Ezek Dan Os Joel Am Jon Mich Nah Hab Soph Agg Zach Mal Mach Matt
    Mark Luke John Act Acts Rom Cor Gal Eph Phil Col Thess Tim Tit Heb Jas Pet Apoc Rev
""".split())
_MARKERS = frozenset("""v ver chap cap ch c l lect lib n p pp q qu quæst a art d dist sec sect sess
    tom can hom resp s apol""".split())
# A day stands after its month ("September 2 or 10").
_MONTHS = frozenset("""January February March April May June July August September October
    November December""".split())
# Words the text numbers or counts with a figure ("chapter 10 of the Foundations", "page 8 of
# my work", "folios Aa 2 and LI 2", "deducting 43 carlini", "In all, 17 volumes", "about 80
# priests", "art. 2 ad 1", "see verse 7", "l. 2. c 8").
_NUMBERED = frozenset(("year", "chapter", "decision", "§", "page", "pages", "number",
                       "numbers", "No.", "Aa", "LI", "deducting", "all,", "about", "ad",
                       "verse", "verses", "verses,", "c"))


def _keeps(text: str, at: int) -> bool:
    """Whether the spaced figure at `at` is a number the text means: after a Roman numeral,
    a book or a reference's marker with its stop, after another figure and a comma, after
    a month, a word that numbers ("the year 33", "chapter 10") or "§", or closing a range or a pair ("5 to 7", "§ 2 and 3"); or before "sent.",
    a book of the Sentences ("In 4 sent."), an hour ("at 13 o'clock"),
    "per cent", a Latin month ("die 23 Septembris"), a commandment ("de 2 præcept") or a
    decretal's title ("cap. Constitutis 10 de Appell."), "1 Paral." or "5 et seq.", or opening a range ("26 to 31"); or
    ending a paragraph after a colon ("Lady pies: 4")."""
    if re.match(r" \d{1,2}(?=\n|$)", text[at:]) and text[:at].endswith(":"):
        return True
    if re.match(r" \d{1,2} to \d| \d sent\.| \d{1,2}(?: or at \d\.\d\d)? o'clock"
                r"| \d{1,2} (?:per cent|Januarii|Februarii|Martii|Aprilis|Maii|Junii|Julii"
                r"|Augusti|Septembris|Octobris|Novembris|Decembris|præcept|de [A-Z]\w*"
                r"|Paral|et seq)\b", text[at:]):
        return True
    before = re.split(r"[\s(—\[\"']", text[:at].rstrip())
    word = before[-1]
    if re.fullmatch(r"\d+,", word) or word in _NUMBERED or word in _MONTHS:
        return True
    if word in ("to", "and") and len(before) > 1 and before[-2].rstrip(",").isdigit():
        return True
    if word.endswith(".") and (bare := word[:-1]):
        # A saint's name ending a sentence ("says St. John. 3 And") is no citation.
        if bare in _BOOKS and len(before) > 1 and before[-2] == "St.":
            return False
        return ((bare != "I" and bool(_ROMAN.match(bare))) or bare in _BOOKS
                or bare in _MARKERS)
    return False


# The volumes' texts write quotation marks and apostrophes straight; a proofreader's curly ones
# (vol. III's introduction, V and XI) are folded to them, so one rule reads them all.
_STRAIGHT = str.maketrans("“”‘’", "\"\"''")


def strip_calls(text: str) -> str:
    text = text.translate(_STRAIGHT)
    text = _CALL.sub("", text)
    text = _SPACED_CALL.sub(lambda m: m.group() if _keeps(text, m.start()) else "", text)
    # A section's sign before its number is the print's ("Chapter VII., § 2", "§ iv."), not a
    # stray mark.
    text = re.sub(r"§ ?(?=[\dIVX]|[ivxl]+\b|ult\.)", "\ue000", re.sub(r"[ ]{2,}", " ", text))
    return strip_marks(text).replace("\ue000", "§ ")


def _close_marks(text: str, quote: str) -> str:
    """One kind of quotation mark closed up to the words it encloses, read in order through the
    paragraph (`bellarmine_scans._close_marks`, copied while neither has merged; TODO:
    share one copy once both have). A mark glued to the word after it opens; one glued to
    the word before it, or standing before a stop, closes; one inside a word is an
    apostrophe; one the OCR set off by spaces opens after a colon or where no quotation is
    open, and otherwise closes."""
    out: list[str] = []
    open_ = False
    i = 0
    while i < len(text):
        ch = text[i]
        if ch != quote:
            out.append(ch)
            i += 1
            continue
        before = text[i - 1] if i else " "
        after = text[i + 1] if i + 1 < len(text) else " "
        loose_before = before in " —([\n" or i == 0
        loose_after = after in " —)\n" or i + 1 == len(text)
        if not loose_before and not loose_after:
            opens = None
        elif loose_before and not loose_after:
            opens = after not in ",.;:?!)"
        elif not loose_before:
            opens = False
        else:
            prev = "".join(out).rstrip(" ")[-1:]
            nxt = text[i + 1:].lstrip(" ")[:1]
            opens = ((prev == ":" and (not open_ or not nxt.islower())) or not open_
                     or (prev in ",;" and nxt.isupper()))
        if opens is None:
            out.append(ch)
        elif opens:
            out.append(ch)
            while i + 1 < len(text) and text[i + 1] == " ":
                i += 1
            open_ = True
        else:
            if before == " ":
                while out and out[-1] == " ":
                    out.pop()
            out.append(ch)
            open_ = False
        i += 1
    return "".join(out)


def _text(para: str, calls: Callable[[str], str] | None = None) -> str:
    """A paragraph as the reader shows it: note calls off (`calls`, by default this
    adapter's rule), dashes and quotation marks closed up, and a printed row of dots kept as
    an ellipsis."""
    text = re.sub(r"[ ]*\.{4,}[ ]*", " … ", (calls or strip_calls)(para))
    # "etc." before a printed row of spaced dots keeps its stop ("etc. . . . Arise").
    text = re.sub(r"\b(etc|&c)\.\s*(?:\.\s*){3,}", r"\1. … ", text)
    # Two single quotation marks the print sets for a double one ("''Listen").
    text = text.replace("''", '"')
    text = re.sub(r"[ ]*—[ ]*", "—", text)
    return _close_marks(_close_marks(text, '"'), "'")


@dataclass
class _Para:
    text: str
    pages: list[str]
    source: str
    also: list[str] = field(default_factory=list)
    scan: str = ""

    def from_passage(self, passage_id: str) -> bool:
        return passage_id == self.source or passage_id in self.also


def _join(paragraph: str, rest: str) -> str:
    """A paragraph and its continuation in the next passage: verse goes on line by line, and
    a word the printer broke across them is joined whole."""
    if "\n" in paragraph or "\n" in rest:
        return f"{paragraph}\n{rest}"
    if re.search(r"[a-z]-$", paragraph) and rest[:1].islower():
        return paragraph[:-1] + rest
    return f"{paragraph} {rest}"


def read_paragraphs(data: dict) -> list[_Para]:
    """The volume's paragraphs in order; a passage that opens inside the paragraph before it
    (`continues`) is joined to it. A passage left empty (only page-foot notes) has none."""
    out: list[_Para] = []
    for p in data["passages"]:
        for k, q in enumerate(t.strip() for t in p["text"].split("\n\n")):
            if not q:
                continue
            if k == 0 and p.get("continues") and out:
                out[-1].text = _join(out[-1].text, q)
                out[-1].also.append(p["id"])
                out[-1].pages += [pg for pg in p["pages"] if pg not in out[-1].pages]
                continue
            out.append(_Para(q, list(p["pages"]), p["id"], scan=p.get("scan", "")))
    return out


# A paragraph a tracked fix sets where another OCR work's text goes ("⟦<work>⟧").
_SPLICE = re.compile(r"^⟦([a-z0-9-]+)⟧$")


def read_volume(volume: "Volume", texts: dict[str, dict] | None = None) -> dict:
    """The volume's text as one frozen text: its main work's passages, each part's spliced in
    at its marker paragraph or, where no text holds one, appended after it. Passage
    IDs carry their work's name where there is more than one; each passage carries its
    scan, for its label."""
    names = (volume.work, *volume.parts)
    texts = texts if texts is not None else {w: read_text(w) for w in names}

    def passages(work: str) -> list[dict]:
        scan = texts[work]["metadata"]["scan_id"]
        return [{**p, "id": f"{work}/{p['id']}" if volume.parts else p["id"], "scan": scan}
                for p in texts[work]["passages"]]

    out: list[dict] = []
    spliced: set[str] = set()

    def read(work: str) -> None:
        for p in passages(work):
            paras = p["text"].split("\n\n")
            marks = [k for k, q in enumerate(paras) if _SPLICE.match(q.strip())]
            if not marks:
                out.append(p)
                continue
            if len(marks) > 1:
                raise ValueError(f"{volume.title}: passage {p['id']} holds {len(marks)} markers")
            k = marks[0]
            part = _SPLICE.match(paras[k].strip()).group(1)
            if part not in volume.parts or part in spliced:
                raise ValueError(f"{volume.title}: {paras[k]!r} names no part of the volume")
            out.append({**p, "text": "\n\n".join(paras[:k])})
            spliced.add(part)
            read(part)
            # The text after the marker carries on the spliced leaf's last sentence when it
            # opens in lower case ("favors. Prayer…"): a paragraph never does.
            rest = "\n\n".join(paras[k + 1:])
            out.append({**p, "id": p["id"] + "+", "text": rest,
                        "continues": rest[:1].islower()})

    # A part named by a marker, in the main text or in another part, goes there; the rest
    # follow in order.
    marked = {m.group(1) for w in names for p in texts[w]["passages"]
              for q in p["text"].split("\n\n") if (m := _SPLICE.match(q.strip()))}
    for work in (volume.work, *(w for w in volume.parts if w not in marked)):
        read(work)
    return {"work": volume.work, "passages": out,
            "metadata": texts[volume.work]["metadata"]}


def load_outline(work: str) -> list[dict]:
    with open(os.path.join(OUTLINE_DIR, f"{work}.json"), encoding="utf-8") as f:
        return json.load(f)


@dataclass
class _Section:
    key: str
    label: str
    short: str
    paragraphs: list[str] = field(default_factory=list)
    heads: dict[int, int | str] = field(default_factory=dict)   # paragraph index → level, or EPIGRAPH
    pages: list[str] = field(default_factory=list)
    scans: list[str] = field(default_factory=list)       # each paragraph's scan

    def add(self, para: _Para, text: str, level: int | str | None = None) -> None:
        if level:
            self.heads[len(self.paragraphs)] = level
        self.paragraphs.append(text)
        self.scans.append(para.scan)
        for page in para.pages:
            if page and page not in self.pages:
                self.pages.append(page)


def sections(volume: Volume, data: dict, outline: list[dict] | None = None,
             trace: list[tuple[_Para, str, str]] | None = None,
             paras: list[_Para] | None = None,
             calls: Callable[[str], str] | None = None) -> list[_Section]:
    """The volume's sections in order. `trace`, where given, gets each paragraph as the
    build sets it: (the paragraph read, its text, its role: text, heading or dropped).
    `paras`, where given, are the paragraphs read from `data` with some left out (the
    Preuss volumes' "Readings" lists, `preuss_scans`); `calls`, a rule taking note calls
    off in place of this adapter's (`_text`)."""
    outline = outline if outline is not None else load_outline(volume.work)
    paras = paras if paras is not None else read_paragraphs(data)
    trace = trace if trace is not None else []
    out: list[_Section] = []
    held: list[tuple[_Para, str, int | str]] = []   # a group's headings and the epigraphs
    # printed over a section's title, for the section they open
    i = k = 0
    while k < len(paras):
        entry = outline[i] if i < len(outline) else None
        if entry and entry["kind"] == "cut":
            # Text left out whole, named by how its first paragraph starts and how its last
            # one ends: the Latin rubrics and prayers (rule E), an editor's appendix (rule G).
            if paras[k].text.startswith(entry["starts"]):
                last = next((j for j in range(k, len(paras))
                             if paras[j].text.endswith(entry["ends"])), None)
                if last is None:
                    raise ValueError(f"{volume.title}: no end to the cut at "
                                     f"{entry['starts']!r}")
                trace += [(p, p.text, "dropped") for p in paras[k:last + 1]]
                k = last + 1
                i += 1
                continue
            printed = [entry["starts"]]
        else:
            printed = entry["paras"] if entry else []
        if entry and not printed:
            # A section the print gives no heading (the Dedication's inscription): its
            # `show` is the heading supplied, set on the section's first paragraph's page.
            if entry["kind"] != "section" or not entry.get("show"):
                raise ValueError(f"{volume.title}: outline entry {i} prints nothing")
            out.append(_Section(entry["key"], entry["label"],
                                entry.get("short", entry["label"])))
            for p, t, lv in held:
                out[-1].add(p, t, lv)
            held.clear()
            for text in entry["show"]:
                out[-1].add(paras[k], text, entry.get("level", 1))
            i += 1
            continue
        if entry and entry["kind"] != "cut" and (
                [p.text for p in paras[k:k + len(printed)]] == printed):
            shown = entry.get("show", printed)
            kind, level = entry["kind"], entry.get("level", 1)
            for para, text in zip(paras[k:k + len(printed)], [*shown, *[None] * len(printed)]):
                if kind == "drop" or text is None:
                    trace.append((para, para.text, "dropped"))
                elif kind == "group":
                    held.append((para, text, level))
                    trace.append((para, text, "heading"))
                elif kind == EPIGRAPH:
                    held.append((para, _text(text), EPIGRAPH))
                    trace.append((para, _text(text), EPIGRAPH))
                elif kind == "section":
                    if para is paras[k]:
                        out.append(_Section(entry["key"], entry["label"],
                                            entry.get("short", entry["label"])))
                        for p, t, lv in held:
                            out[-1].add(p, t, lv)
                        held.clear()
                    out[-1].add(para, text, level)
                    trace.append((para, text, "heading"))
                else:                                  # head
                    if not out or held:
                        raise ValueError(f"{volume.title}: {text!r} outside a section")
                    out[-1].add(para, text, level)
                    trace.append((para, text, "heading"))
            k += len(printed)
            i += 1
            continue
        if not out or held:
            raise ValueError(f"{volume.title}: text outside a section, or a heading out of "
                             f"place: {paras[k].text[:80]!r} (next heading {printed!r})")
        text = _text(paras[k].text, calls)
        out[-1].add(paras[k], text)
        trace.append((paras[k], text, "text"))
        k += 1
    if i != len(outline) or held:
        raise ValueError(f"{volume.title}: outline entry {i} of {len(outline)} not found: "
                         f"{outline[i] if i < len(outline) else held!r}")
    if empty := [s.key for s in out if len(s.heads) == len(s.paragraphs)]:
        raise ValueError(f"{volume.title}: sections with no text: {empty}")
    return out


def _pieces(paragraphs: list[str], heads: frozenset[int],
            whole: re.Pattern | None = None) -> list[tuple[int, str]]:
    """Paragraphs packed up to `MAX_CHARS`, a longer one cut on its own; headings never end a
    piece: they go on with the text under them. No cut falls inside a match of `whole`."""
    out: list[tuple[int, list[int]]] = []
    current: list[int] = []
    for i, para in enumerate(paragraphs):
        size = len("\n\n".join(paragraphs[j] for j in current + [i]))
        if current and size > MAX_CHARS:
            held = []
            while current and current[-1] in heads:
                held.insert(0, current.pop())
            if current:
                out.append((current[0], current))
            current = held
        current.append(i)
    if current:
        out.append((current[0], current))
    pieces: list[tuple[int, str]] = []
    for first, idx in out:
        text = "\n\n".join(paragraphs[j] for j in idx).strip()
        keep = [m.span() for m in whole.finditer(text)] if whole else None
        pieces += [(first, t) for t in split_display_passage(text, MAX_CHARS, keep)]
    return pieces


def source_key(volume: Volume) -> str:
    return f"theologians/{volume.scan}/{volume.slug}"


def _next_level(levels: list[int | str]) -> int | str:
    """The level of a heading text's next occurrence (the last one repeats)."""
    return levels.pop(0) if len(levels) > 1 else levels[0]


def build_document(volume: Volume, data: dict | None = None,
                   outline: list[dict] | None = None) -> Document:
    data = data if data is not None else read_volume(volume)
    did = resolve_document_id(SOURCE, source_key(volume), (SOURCE, volume.slug))
    passages: list[Passage] = []
    for section in sections(volume, data, outline):
        chapter_key = make_anchor(volume.slug, *section.key.split("/"))
        # A heading's level by its text, in reading order: the same text can head at two
        # levels in one section (vol. XIII: a part's "I." and its prayers' "I.").
        heads: dict[str, list[int | str]] = {}
        for j in sorted(section.heads):
            heads.setdefault(clean_text(section.paragraphs[j]), []).append(section.heads[j])
        pieces = _pieces(section.paragraphs, frozenset(section.heads))
        # A letter's last line or two of signature stay with the letter ("Bishop of Sant'
        # Agata, …"): alone they would be a search result that says nothing. So does a
        # commentary's last sentence.
        if volume.genre in ("letter", "commentary") and len(pieces) > 1 and len(pieces[-1][1]) < 110:
            (first, body), (_, tail) = pieces[-2:]
            pieces[-2:] = [(first, f"{body}\n\n{tail}")]
        label = clip_label(section.label)
        seen: dict[int, int] = {}
        for n, (first, body) in enumerate(pieces, 1):
            seen[first] = seen.get(first, 0) + 1
            anchor = chapter_key if n == 1 else (
                f"{chapter_key}{PIECE_MARK}p{first + 1}"
                + (f"-{seen[first]}" if seen[first] > 1 else ""))
            content = "\n\n".join(clean_text(q) for q in body.split("\n\n"))
            levels = [(a, b, _next_level(heads[content[a:b]]))
                      for a, b in paragraphs(content) if content[a:b] in heads]
            marks = [mark(a, b, role=EPIGRAPH) if level == EPIGRAPH else mark(a, b, level=level)
                     for a, b, level in levels]
            passage = Passage(
                content=content,
                reference=piece_reference(f"{volume.title}, {section.short}",
                                          None, None, n, len(pieces)),
                anchor=anchor, chapter_key=chapter_key, chapter_label=label,
                position=len(passages), unit_label=None,
                metadata=with_headings({"pages": section.pages}, marks))
            scan = section.scans[first] or data["metadata"]["scan_id"]
            passages.append(label_passage(passage, scan))
    return Document(
        id=did, collection=SOURCE, title=volume.title, author=AUTHOR, year=volume.year,
        metadata={"source": volume.source, "source_key": source_key(volume),
                  # The scan lies in `sources/theologians/`, beside this source key's folder.
                  "source_file": f"../theologians/{volume.scan}/",
                  "url": f"https://archive.org/details/{volume.scan}",
                  "genre": volume.genre, "anchor_scheme": ANCHOR_SCHEME},
        passages=passages, date_display=volume.date_display, notes=volume.notes)


def reader_view(data: dict, passage_id: str) -> list[tuple[str, str]]:
    """A checked passage as the build sets it, for the check page (1.2f). A part of a volume
    is shown as the whole volume builds it."""
    volume = next(v for v in VOLUMES if data["work"] in (v.work, *v.parts))
    whole = read_volume(volume) if volume.parts else data
    pid = f"{data['work']}/{passage_id}" if volume.parts else passage_id
    trace: list[tuple[_Para, str, str]] = []
    sections(volume, whole, trace=trace)
    return [(clean_text(text), role) for para, text, role in trace
            if para.from_passage(pid) or para.from_passage(pid + "+")]


def build_documents() -> list[Document]:
    return [build_document(v) for v in VOLUMES]
