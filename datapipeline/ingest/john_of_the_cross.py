"""John of the Cross in David Lewis's translation, The Complete Works of Saint John of the
Cross, ed. the Oblate Fathers of St. Charles (London: Longman, Green, Longman, Roberts &
Green, 1864), corpus-cleanup 5.6c: one PR per treatise.

Each treatise is read from 1.2f's frozen OCR text, `ocr/texts/<work>.json`, which its
config (`ocr/works/<work>.json`) cleans from the 1864 volume's Internet Archive scan, its
side notes taken out as furniture (`side_notes`). Cardinal Wiseman's preface, the
editors' side notes and the page-foot notes are left out (rule G): the config reads only
the treatise's pages, and the clean-up keeps the notes apart. The note calls the text
keeps (`*`, `†`, `‡`, `§`, and the OCR's readings of them) are taken off here
(`strip_calls`).

A treatise in books (the *Ascent*) is its Argument and Prologue, then its books' chapters. Each "CHAPTER N." is
followed by Lewis's title for it, one paragraph (the work's fixes set it so), unless it opens
on a stanza (Book II, Chapter I); the title goes into the chapter label, clipped at 140
characters as the CCEL works' are, and a title the clip cuts also opens the chapter's text as
its heading (#445's marks), so the reader shows it whole. The chapters must run 1, 2, 3
within each book. A passage is a chapter, cut at paragraphs where it runs past `MAX_CHARS`. Every
passage carries the scanned-text label (`ocr.label`).

A stanza commentary (the *Living Flame*, the *Spiritual Canticle*) is its Prologue, then
the poem whole under "STANZAS." or "DIALOGUE BETWEEN THE SOUL AND CHRIST." ("The
Stanzas"), an Argument where Lewis prints one, then one chapter per stanza, opened by its
"STANZA N." heading with the stanza's verse as its first paragraph. Where Lewis does not
print Stanza I again (the *Living Flame*), its chapter opens at the "EXPLANATION." after
the poem. An "INTRODUCTION." belongs to the stanza heading after it. A heading for two
stanzas ("STANZAS XIV., XV.") opens one chapter for both, unless the second's own heading
follows. The stanzas must run 1, 2, 3 to the count the treatise names. The poem's speakers
("THE BRIDE.") stay in the text, in title case, marked as level-3 headings.
"""
from __future__ import annotations

import json
import os
import re
import sys
from dataclasses import dataclass, field
from typing import Iterable

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from identity import PIECE_MARK, anchor as make_anchor  # noqa: E402
from headings import Heading, mark, paragraphs, prepend, with_headings  # noqa: E402
from ingest.common import split_display_passage  # noqa: E402
from ingest.pieces import piece_reference  # noqa: E402
from ingest.thml_doc import _clip as clip_label  # noqa: E402
from model import Document, Passage  # noqa: E402
from normalize.caps import smart_title_case  # noqa: E402
from normalize.text import clean_text  # noqa: E402
from ocr.fixes import read_text  # noqa: E402
from ocr.label import label_passage  # noqa: E402
from registry import ANCHOR_SCHEME, resolve_document_id  # noqa: E402

# The source key 5.6b's and 5.6c's works are registered under until 5.1b.4 renames it;
# `publication` publishes them as `theologians`.
SOURCE = "medieval"
AUTHOR = "John of the Cross"
MAX_CHARS = 3500
GENRE = "treatise"


@dataclass(frozen=True)
class Treatise:
    work: str            # the OCR work (`ocr/works/<work>.json`)
    scan: str            # the Internet Archive item
    slug: str            # the source key's last part and the anchors' first
    title: str
    year: int
    books: int
    chapters: tuple[int, ...]   # chapters in each book, from the volume's contents
    stanzas: int = 0            # a stanza commentary's stanzas (then no books)
    maxims: int = 0             # a book of maxims: how many, numbered through its sections
    sections: int = 0           # and its numbered sections
    genre: str = GENRE


TREATISES = (
    Treatise("lewis-ascent-of-mount-carmel", "completeworksofs01johnuoft",
             "ascent-of-mount-carmel", "The Ascent of Mount Carmel", 1585, 3, (15, 32, 44)),
    Treatise("lewis-living-flame-of-love", "completeworksofs02johnuoft",
             "living-flame-of-love", "The Living Flame of Love", 1585, 0, (), stanzas=4),
    Treatise("lewis-spiritual-canticle", "completeworksofs02johnuoft",
             "spiritual-canticle", "A Spiritual Canticle of the Soul", 1584, 0, (), stanzas=40),
    Treatise("lewis-spiritual-maxims", "completeworksofs02johnuoft", "spiritual-maxims",
             "Spiritual Maxims", 1591, 0, (), maxims=363, sections=12, genre="other"),
    # Lewis titles it "The Obscure Night of the Soul"; the rights row and R6 name it so.
    Treatise("lewis-dark-night-of-the-soul", "completeworksofs01johnuoft",
             "dark-night-of-the-soul", "The Dark Night of the Soul", 1585, 2, (14, 25)),
)

_ROMAN = {"I": 1, "V": 5, "X": 10, "L": 50}


def roman(numeral: str) -> int:
    total = 0
    for k, ch in enumerate(numeral):
        value = _ROMAN[ch]
        total += -value if k + 1 < len(numeral) and _ROMAN[numeral[k + 1]] > value else value
    return total


_CHAPTER = re.compile(r"^CHAPTER ([IVXL]+)\.$")
_STANZA = re.compile(r"^STANZA [IVX]+\.$")
_BOOK = re.compile(r"^BOOK ([IVX]+)\.$")
_SECTION = re.compile(r"^(ARGUMENT|PROLOGUE)\.$")
# The treatise's own title at its head, the stanzas' heading and numerals, and a stanza's
# heading inside a chapter ("STANZA II."): headings, never text.
_DROPPED = re.compile(r"^(THE|[A-Z ]+ OF [A-Z ]+\.|STANZAS\.?|[IVX]+\.?|STANZA [IVX]+\.|EXPLANATION\.)$")
# A heading in capitals inside the Argument, over the prose after the poem; the treatise's
# own title ("THE OBSCURE NIGHT OF THE SOUL.") stands before the Argument.
_ARGUMENT_HEAD = re.compile(r"^OBJECT OF [A-Z ]+\.$")
# A book's title in capitals under its heading.
_CAPITALS = re.compile(r"^[^a-z]{12,}$")

# The note calls: the marks themselves (the OCR reads a dagger as "{", "|" or "¢" too), a
# dagger read as a lone "t" or "f" after a sentence's or a quotation's end ("disciple’ f
# of Christ", "fatness.’f", "His power,t—then"), and a figure read for one ("defiled with
# it.’1 He"). Lewis's own section mark before a number ("iii. § 1.") is text and stays.
_CALL_MARKS = re.compile(r"\s?(?:§(?!\s?\d)|[*†‡¶‖|{}¢®©+])+")
_READ_CALL = re.compile(r"(?<=[.,;:!?’”'])\s?[tf](?=\s|$|—)")
_FIGURE_CALL = re.compile(r"(?<=[.,;:!?][’”])\d(?=\s[A-Z])")


def _call_mark(m: re.Match) -> str:
    """A call mark goes; one standing between a space and the next word leaves the space
    ("him.’ ††‘Be not afraid")."""
    after = m.string[m.end():m.end() + 1]
    return " " if m.group()[:1].isspace() and after and not after.isspace() else ""


def _open_quotes(text: str) -> str:
    """Lewis's printer sets a thin space after an opening quote ("‘ How narrow"); the OCR
    reads it as a space, here and there. Closed up throughout."""
    return re.sub(r"‘ (?=\S)", "‘", text)


def strip_calls(text: str) -> str:
    text = _FIGURE_CALL.sub("", _READ_CALL.sub("", _CALL_MARKS.sub(_call_mark, text)))
    # The page's specks the OCR read as "~" or "_" (Lewis prints neither).
    return re.sub(r"[ ]{2,}", " ", re.sub(r"\s*_+\s*", " ", text.replace("~", " "))).strip()


@dataclass
class _Chapter:
    key: str
    label: str
    title: str | None = None   # Lewis's title for the chapter, as printed
    paragraphs: list[str] = field(default_factory=list)
    pages: list[str] = field(default_factory=list)
    # Headings the chapter's text holds (a speaker, a sub-head), by their text: its level.
    heads: dict[str, int] = field(default_factory=dict)


_STANZA_HEAD = re.compile(r"^STANZA ([IVXL]+)\.$")
_STANZAS_HEAD = re.compile(r"^STANZAS ([IVXL]+)\., ([IVXL]+)\.$")
_POEM = frozenset({"STANZAS.", "DIALOGUE BETWEEN THE SOUL AND CHRIST."})
SPEAKERS = {"THE BRIDE.": "The Bride.", "THE BRIDEGROOM.": "The Bridegroom.",
            "ANSWER OF THE CREATURES.": "Answer of the Creatures."}
# The title over the treatise ("LIVING FLAME OF LOVE."; also "EXPLANATION OF THE
# STANZAS."), the stanzas' numerals and the "EXPLANATION." headings: headings, never text.
_STANZA_DROPPED = re.compile(r"^([A-Z ]+ OF [A-Z ]+\.|[IVXL]+|EXPLANATION\.)$")


def stanza_chapters(treatise: Treatise, passages: list[dict]) -> list[_Chapter]:
    """A stanza commentary's chapters, in order: Prologue, the stanzas, then one per stanza."""
    out: list[_Chapter] = []
    done = 0                  # the last stanza a chapter covers
    pair: int | None = None   # the second stanza of a "STANZAS N., M." chapter, until M's own
    intro: _Chapter | None = None   # an "INTRODUCTION." waiting for its stanza's heading

    def open_stanza(key: str, label: str) -> None:
        nonlocal intro
        chapter = _Chapter(key, label)
        if intro is not None:
            chapter.paragraphs, chapter.pages, chapter.heads = intro.paragraphs, intro.pages, intro.heads
            intro = None
        out.append(chapter)

    for p in passages:
        for k, para in enumerate(q.strip() for q in p["text"].split("\n\n") if q.strip()):
            if k == 0 and p.get("continues"):
                target = intro or (out[-1] if out else None)
                if target is None or not target.paragraphs:
                    raise ValueError(f"{treatise.work}: {p['id']} continues no paragraph")
                target.paragraphs[-1] += " " + para
                for pg in p["pages"]:     # the paragraph runs onto this passage's pages
                    if pg and pg not in target.pages:
                        target.pages.append(pg)
                continue
            if para == "PROLOGUE." and not out:
                out.append(_Chapter("prologue", "Prologue"))
            elif para in _POEM and [c.key for c in out] == ["prologue"]:
                out.append(_Chapter("stanzas", "The Stanzas"))
            elif para == "ARGUMENT." and out and out[-1].key == "stanzas":
                out.append(_Chapter("argument", "Argument"))
            elif para == "EXPLANATION." and out and out[-1].key == "stanzas":
                done = 1
                open_stanza("stanza-1", "Stanza I")
            elif para == "INTRODUCTION.":
                if intro is not None:
                    raise ValueError(f"{treatise.work}: two introductions in {p['id']}")
                intro = _Chapter("", "")
            elif m := _STANZA_HEAD.match(para):
                n = roman(m.group(1))
                if n == pair:
                    pair = None     # the second stanza's own commentary
                elif n == done + 1:
                    done, pair = n, None   # a pair with no heading for its second ends
                else:
                    raise ValueError(f"{treatise.work}: {para!r} after stanza {done}")
                open_stanza(f"stanza-{n}", f"Stanza {m.group(1)}")
            elif m := _STANZAS_HEAD.match(para):
                a, b = roman(m.group(1)), roman(m.group(2))
                if a != done + 1 or b != a + 1 or pair is not None:
                    raise ValueError(f"{treatise.work}: {para!r} after stanza {done}")
                done, pair = b, b
                open_stanza(f"stanza-{a}", f"Stanzas {m.group(1)} and {m.group(2)}")
            elif para in SPEAKERS and out:
                (intro or out[-1]).paragraphs.append(SPEAKERS[para])
                (intro or out[-1]).heads[SPEAKERS[para]] = 3
            elif _STANZA_DROPPED.match(para) or para.upper() == para and not out:
                continue
            else:
                target = intro or (out[-1] if out else None)
                if target is None:
                    raise ValueError(f"{treatise.work}: text outside a chapter in {p['id']}: {para[:60]!r}")
                target.paragraphs.append(para)
            target = intro or (out[-1] if out else None)
            if target is not None:
                for pg in p["pages"]:
                    if pg and pg not in target.pages:
                        target.pages.append(pg)
    if intro is not None:
        raise ValueError(f"{treatise.work}: an introduction with no stanza after it")
    if done != treatise.stanzas:
        raise ValueError(f"{treatise.work}: {done} stanzas, the treatise has {treatise.stanzas}")
    if empty := [c.key for c in out if not c.paragraphs]:
        raise ValueError(f"{treatise.work}: chapters with no text: {empty}")
    return out


_SECTION_NUMERAL = re.compile(r"^([IVXL]+)\.$")
_MAXIM = re.compile(r"^(\d+)\. ")


def maxim_chapters(treatise: Treatise, passages: list[dict]) -> list[_Chapter]:
    """A book of maxims' chapters: the Prologue, then one per numbered section ("IV." and
    its title in capitals under it), whose sub-heads in capitals ("FEAR OF GOD.") stay in
    its text, in title case, marked as level-2 headings. The maxims must run 1, 2, 3
    through the book, and the sections too."""
    out: list[_Chapter] = []
    section = maxim = 0
    title_next = False
    for p in passages:
        for k, para in enumerate(q.strip() for q in p["text"].split("\n\n") if q.strip()):
            if k == 0 and p.get("continues"):
                if not out or not out[-1].paragraphs:
                    raise ValueError(f"{treatise.work}: {p['id']} continues no paragraph")
                out[-1].paragraphs[-1] += " " + para
            elif para == "PROLOGUE." and not out:
                out.append(_Chapter("prologue", "Prologue"))
            elif m := _SECTION_NUMERAL.match(para):
                if roman(m.group(1)) != section + 1:
                    raise ValueError(f"{treatise.work}: section {para!r} after {section}")
                section += 1
                out.append(_Chapter(f"section-{section}", f"Section {m.group(1)}"))
                title_next = True
            elif title_next:
                title_next = False
                title = smart_title_case(para).rstrip(".,")
                out[-1].label += f". {title}"
                out[-1].title = title + "."
            elif para.upper() == para and not _MAXIM.match(para):
                if not out:
                    continue        # the book's title over its Prologue
                head = smart_title_case(para)
                out[-1].paragraphs.append(head)
                out[-1].heads[head] = 2
            else:
                if not out:
                    raise ValueError(f"{treatise.work}: text outside a chapter in {p['id']}: {para[:60]!r}")
                if m := _MAXIM.match(para):
                    if int(m.group(1)) != maxim + 1:
                        raise ValueError(f"{treatise.work}: maxim {m.group(1)} after {maxim}")
                    maxim += 1
                out[-1].paragraphs.append(para)
            if out:
                for pg in p["pages"]:
                    if pg and pg not in out[-1].pages:
                        out[-1].pages.append(pg)
    if (section, maxim) != (treatise.sections, treatise.maxims):
        raise ValueError(f"{treatise.work}: {section} sections and {maxim} maxims, the book "
                         f"has {treatise.sections} and {treatise.maxims}")
    if empty := [c.key for c in out if not c.paragraphs]:
        raise ValueError(f"{treatise.work}: chapters with no text: {empty}")
    return out


def chapters(treatise: Treatise, passages: list[dict]) -> list[_Chapter]:
    """The treatise's chapters, in order, read off the frozen passages' paragraphs."""
    if treatise.stanzas:
        return stanza_chapters(treatise, passages)
    if treatise.maxims:
        return maxim_chapters(treatise, passages)
    out: list[_Chapter] = []
    book = 0
    title_next = False
    for p in passages:
        for k, para in enumerate(q.strip() for q in p["text"].split("\n\n") if q.strip()):
            if k == 0 and p.get("continues"):
                if not out or not out[-1].paragraphs:
                    raise ValueError(f"{treatise.work}: {p['id']} continues no paragraph")
                # A stanza's lines go on as lines (Book II, Chapter XXV's opening stanza).
                joint = "\n" if "\n" in out[-1].paragraphs[-1] else " "
                out[-1].paragraphs[-1] += joint + para
            elif title_next:
                title_next = False
                if _STANZA.match(para):
                    continue    # no title of its own: the chapter opens on its stanza
                if _is_verse(para, out):
                    # No title either: the chapter opens on the lines of the poem it
                    # explains (the Dark Night's Book II, Chapter XIV), which are text.
                    out[-1].paragraphs.append(para)
                    continue
                # The OCR reads the small type's closing full stop as a comma at times.
                title = _open_quotes(strip_calls(para)).rstrip('.,')
                out[-1].title = title + "."
                out[-1].label += f". {title}"
            elif m := _SECTION.match(para):
                name = m.group(1).title()
                key = name.lower() if not book else f"book-{book}/{name.lower()}"
                out.append(_Chapter(key, name if not book else f"Book {_numeral(book)}, {name}"))
            elif m := _BOOK.match(para):
                if roman(m.group(1)) != book + 1:
                    raise ValueError(f"{treatise.work}: {para!r} after book {book}")
                book += 1
                # A placeholder holding the book's title, until a chapter opens or text
                # comes first (the Dark Night's Book I opens on its stanza, unheaded).
                out.append(_Chapter("", f"Book {_numeral(book)}"))
            elif m := _CHAPTER.match(para):
                n = roman(m.group(1))
                done = sum(1 for c in out if c.key.startswith(f"book-{book}/chapter-"))
                if not book or n != done + 1:
                    raise ValueError(f"{treatise.work}: {para!r} in book {book} after chapter {done}")
                out.append(_Chapter(f"book-{book}/chapter-{n}",
                                    f"Book {_numeral(book)}, Chapter {_numeral(n)}"))
                title_next = True
            elif out and not out[-1].key and _CAPITALS.match(para):
                if not out[-1].title:   # the book's title, under its heading
                    out[-1].title = smart_title_case(para.rstrip("."))
            elif _DROPPED.match(para) and out and out[-1].key == "argument" \
                    and _ARGUMENT_HEAD.match(para):
                head = smart_title_case(para.rstrip("."))
                out[-1].paragraphs.append(head)      # the Argument's own heading over its
                out[-1].heads[head] = 2              # prose ("Object of the Preceding Stanzas")
            elif _DROPPED.match(para):
                continue
            else:
                if out and not out[-1].key and book:
                    placeholder = out[-1]
                    placeholder.key = f"book-{book}/opening"
                    if placeholder.title:
                        placeholder.label += f". {placeholder.title}"
                    placeholder.title = None
                if not out or not out[-1].key:
                    raise ValueError(f"{treatise.work}: text outside a chapter in {p['id']}: {para[:60]!r}")
                out[-1].paragraphs.append(para)
            if out:
                for pg in p["pages"]:
                    if pg and pg not in out[-1].pages:
                        out[-1].pages.append(pg)
    out = [c for c in out if c.key]
    counts = tuple(sum(1 for c in out if c.key.startswith(f"book-{b}/chapter-"))
                   for b in range(1, treatise.books + 1))
    if counts != treatise.chapters:
        raise ValueError(f"{treatise.work}: chapters per book {counts}, the contents print "
                         f"{treatise.chapters}")
    if empty := [c.key for c in out if not c.paragraphs]:
        raise ValueError(f"{treatise.work}: chapters with no text: {empty}")
    return out


def _words(text: str) -> str:
    return " ".join(re.findall(r"[a-z]+", text.lower()))


def _is_verse(para: str, out: list[_Chapter]) -> bool:
    """Whether `para` is a run of the poem's lines, as the treatise's Argument prints them."""
    poem = next((" ".join(c.paragraphs) for c in out if c.key == "argument"), "")
    return bool(_words(para)) and _words(para) in _words(poem)


def _numeral(n: int) -> str:
    out = ""
    for value, letters in ((40, "XL"), (10, "X"), (9, "IX"), (5, "V"), (4, "IV"), (1, "I")):
        while n >= value:
            out += letters
            n -= value
    return out


def _pieces(paragraphs: list[str], heads: Iterable[str] = ()) -> list[tuple[int, str]]:
    """(first paragraph, text) of each piece: paragraphs packed up to `MAX_CHARS`, and a
    longer paragraph cut on its own. A heading the text holds (`heads`) goes with the
    paragraph under it, never ends a piece."""
    heads = frozenset(heads)
    out: list[tuple[int, str]] = []
    current: list[str] = []
    first = 0
    for i, para in enumerate(paragraphs):
        if current and len("\n\n".join(current + [para])) > MAX_CHARS:
            held = []
            while len(current) > 1 and current[-1] in heads:   # a numeral and its speaker
                held.insert(0, current.pop())
            out.append((first, "\n\n".join(current)))
            current, first = held, i - len(held)
        if not current:
            first = i
        current.append(para)
    if current:
        out.append((first, "\n\n".join(current)))
    pieces: list[tuple[int, str]] = []
    for first, text in out:
        pieces += [(first, t) for t in split_display_passage(text, MAX_CHARS)]
    return pieces


# Each poem's stanzas as Lewis prints them, line by line, with their numerals and, in the
# Canticle, the speaker set over a stanza or inside it: read from the page images, since
# the frozen texts join a stanza's lines into one paragraph.
VERSE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "john_of_the_cross_verse.json")
# The chapters that hold a poem whole, where each stanza shows its numeral.
_POEM_KEYS = frozenset({"argument", "stanzas"})


def _norm(word: str) -> str:
    return "".join(re.findall(r"[a-z]+", word.lower()))


def load_verse(work: str) -> list[dict]:
    with open(VERSE_PATH, encoding="utf-8") as f:
        return json.load(f).get(work, [])


def _stanza_lines(stanzas: list[dict]) -> list[tuple[str | None, list[list[str]]]]:
    """(numeral, the stanza's parts' lines as normalized words) for each stanza, then (None,
    lines) for each of its `variants`: the stanza as a chapter reprints it, in other words
    ("In darkness, and in safety," for "In darkness and obscurity,")."""
    def words(lines: list[str]) -> list[list[str]]:
        return [[_norm(w) for w in line.split() if _norm(w)] for line in lines]
    out: list[tuple[str | None, list[list[str]]]] = []
    for s in stanzas:
        out.append((s["numeral"], words([line for part in s["parts"] for line in part["lines"]])))
        out += [(None, words(variant)) for variant in s.get("variants", [])]
    return out


def _as_verse(para: str, stanzas) -> tuple[str, str | None]:
    """The paragraph with a stanza's printed line breaks where its words are a run of that
    stanza's whole lines (a stanza, a part of one, or lines of one quoted on their own), and
    the stanza's numeral when it opens the stanza; else the paragraph unchanged."""
    words = para.split()
    norm = [_norm(w) for w in words]
    keep = [i for i, n in enumerate(norm) if n]
    seq = [norm[i] for i in keep]
    if not seq:
        return para, None
    for numeral, lines in stanzas:
        flat = [w for line in lines for w in line]
        starts = [sum(len(line) for line in lines[:k]) for k in range(len(lines) + 1)]
        for a in starts[:-1]:
            if flat[a:a + len(seq)] != seq or a + len(seq) not in starts:
                continue
            if len(seq) == len(lines[starts.index(a)]):
                return para, None          # one line alone: nothing to break
            cuts = {keep[b - a] for b in starts if a < b < a + len(seq)}
            out = ""
            for i, word in enumerate(words):
                out += ("" if i == 0 else "\n" if i in cuts else " ") + word
            return out, numeral if a == 0 else None
    return para, None


def verse(paragraphs: list[str], key: str, stanzas) -> tuple[list[str], dict[str, int]]:
    """The chapter's paragraphs with verse set in its printed lines and, in a chapter that
    holds the poem whole, each stanza's numeral before it (before its speaker, if one is set
    over it) as a level-2 heading."""
    out: list[str] = []
    heads: dict[str, int] = {}
    for para in paragraphs:
        text, numeral = _as_verse(para, stanzas)
        if numeral and key in _POEM_KEYS:
            at = len(out) - 1 if out and out[-1] in SPEAKERS.values() else len(out)
            out.insert(at, numeral)
            heads[numeral] = 2
        out.append(text)
    return out, heads


def _head_marks(content: str, heads: dict[str, int]) -> list[dict]:
    """A mark for each of the chapter's headings the passage holds, at its level."""
    return [mark(a, b, level=heads[content[a:b]]) for a, b in paragraphs(content)
            if content[a:b] in heads]


def _maxim_range(body: str) -> str | None:
    numbers = [int(m.group(1)) for m in (_MAXIM.match(q) for q in body.split("\n\n")) if m]
    if not numbers:
        return None
    return f"maxim {numbers[0]}" if len(numbers) == 1 else f"maxims {numbers[0]}–{numbers[-1]}"


def source_key(treatise: Treatise) -> str:
    return f"theologians/{treatise.scan}/{treatise.slug}"


def build_document(treatise: Treatise, text: dict | None = None) -> Document:
    data = text if text is not None else read_text(treatise.work)
    did = resolve_document_id(SOURCE, source_key(treatise), (SOURCE, treatise.slug))
    stanzas = _stanza_lines(load_verse(treatise.work))
    passages: list[Passage] = []
    for chapter in chapters(treatise, data["passages"]):
        chapter_key = make_anchor(treatise.slug, *chapter.key.split("/"))
        paras, numerals = verse([_open_quotes(strip_calls(q)) for q in chapter.paragraphs],
                                chapter.key, stanzas)
        chapter.heads.update(numerals)
        pieces = _pieces(paras, chapter.heads)
        # A label is clipped as the CCEL works' are (`thml_doc`); a title it cuts opens the
        # chapter's text as its heading, so the reader still shows it whole.
        label = clip_label(chapter.label)
        held = [Heading(chapter.title, level=1)] if label != chapter.label else []
        seen: dict[int, int] = {}
        for k, (first, body) in enumerate(pieces, 1):
            seen[first] = seen.get(first, 0) + 1
            anchor = chapter_key if k == 1 else (
                f"{chapter_key}{PIECE_MARK}p{first + 1}"
                + (f"-{seen[first]}" if seen[first] > 1 else ""))
            short = chapter.label.split(". ", 1)[0]
            content, marks = prepend(held if k == 1 else [], clean_text(body))
            marks = sorted([*marks, *_head_marks(content, chapter.heads)], key=lambda m: m["at"])
            # A book of maxims is cited by number ("Spiritual Maxims, Section IV, maxims
            # 105–131"); its passages are whole maxims.
            numbers = _maxim_range(body) if treatise.maxims else None
            reference = (f"{treatise.title}, {short}, {numbers}" if numbers else
                         piece_reference(f"{treatise.title}, {short}", None, None, k, len(pieces)))
            passage = Passage(
                content=content,
                reference=reference,
                anchor=anchor, chapter_key=chapter_key, chapter_label=label,
                position=len(passages), unit_label=None,
                metadata=with_headings({"pages": chapter.pages}, marks))
            passages.append(label_passage(passage, data["metadata"]["scan_id"]))
    return Document(
        id=did, collection=SOURCE, title=treatise.title, author=AUTHOR, year=treatise.year,
        metadata={"source": "David Lewis, The Complete Works of Saint John of the Cross "
                            "(1864), Internet Archive scan, through the OCR tool (1.2f)",
                  "source_key": source_key(treatise),
                  # The scan lies in `sources/theologians/`, beside this source key's folder.
                  "source_file": f"../theologians/{treatise.scan}/",
                  "url": f"https://archive.org/details/{treatise.scan}",
                  "genre": treatise.genre, "anchor_scheme": ANCHOR_SCHEME},
        passages=passages)


def build_documents() -> list[Document]:
    return [build_document(t) for t in TREATISES]
