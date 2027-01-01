"""The script clean-up step: page furniture out, broken words mended, paragraphs kept.

Removed, by position and by patterns repeated across pages, and logged per page:
- running heads: the top line of a page when it carries the page's number, or when its
  letters recur as the top line of other pages;
- page numbers: a top or bottom line that is only a number;
- signature marks: a short letter-and-number mark on the bottom line ("B2", "12*"), or
  Bohn's ("VOL. II. G", "g2");
- catchwords: a single word alone at the bottom right that repeats the next page's first
  word;
- specks: a "line" with no letter or digit (a scan edge or a smudge read as "|"), and
  whatever stands above a page's running head (a pen mark read as "i re tne pee").

Notes at the foot of a page (a block that opens with a note marker after a gap, set
tighter than the body) are not deleted: they go to their own stream, so a sentence that
runs across a page break is not split by them, and the body text the gate measures does
not include them. A work whose notes the measure misses names the line that opens each
page's notes (`note_opens`), and a printed rule the OCR reads as letters by its line
(`rule_lines`).

A word broken across a line end ("ec-" / "clesiastical") is joined when the joined form
is in the word list or occurs unbroken elsewhere in the work; otherwise it keeps its
hyphen ("Anglo-Saxon"). Paragraph breaks come from indentation, a short line before a
capital, or extra space between lines. Each paragraph then goes through the shared
cleaner, `normalize.text.clean_text`.
"""
from __future__ import annotations

import re
import statistics
from collections import Counter
from dataclasses import dataclass, field, replace
from difflib import SequenceMatcher

from normalize.text import clean_text
from ocr.layout import Layout, SingleColumn
from ocr.pages import Line, Page
from ocr.words import fold, is_known, words

# Fractions of the page height that count as its top and bottom margins.
TOP_BAND = 0.07
# Some pages are scanned lower (Schroeder pp. 301–442, at up to 14%). A first line down to
# here is a running head only on firm evidence: the page's number, or letters that recur
# as a head.
HEAD_BAND = 0.18
# Lines that can stand above a running head as marks on the scan.
MARKS_ABOVE_HEAD = 3
BOTTOM_BAND = 0.80
# A running head recurs as the top line of at least this many pages.
REPEATED_HEAD_PAGES = 3
HEAD_SIMILARITY = 0.85
# Fractions of the page width: a first line indented this much opens a paragraph; a line
# ending this short of the right margin closes one.
INDENT = 0.018
SHORT_LINE = 0.12
# Fractions of the body line height.
PARAGRAPH_GAP = 0.6
NOTE_GAP = 0.35
# Note lines sit closer together than body lines.
NOTE_PITCH = 0.92
# Notes start below this fraction of the span from the page's first line to its last.
NOTE_REGION = 0.4
# A note carried over from the previous page starts in this bottom fraction of the page.
CARRIED_NOTE_BAND = 0.25

_PAGE_NUMBER = re.compile(r"^\W*(?:\d{1,4}|[ivxlcdm]{1,8})\W*$", re.IGNORECASE)
_SIGNATURE = re.compile(r"^(?=.*\w)[A-Z]{0,3}\s?\d{0,3}\s?\*?$")
# Bohn's signatures: "VOL. II. G" on a gathering's first leaf, "g2" on its third page.
_VOLUME_SIGNATURE = re.compile(r"^VOL\.?\s+[IVXL]+\.?\s+[A-Z]{1,2}\d?$|^[a-z]{1,2}\d$")
# A note opens with its number or symbol ("1 Mansi", "4Mention", "* See"); OCR often
# reads the superscript as a stray mark ("$For", "® Zorell"). Opening quotes and
# brackets are left out: body lines start with them.
_NOTE_START = re.compile(r"^(?:\d{1,2}|[^\w\s(\[“\"])\s?\S")
# A heading set apart at the foot of a page ("CANON 10") is never a note, even after a
# speck the OCR reads as a mark ("‘CANON 10", Schroeder p. 166).
_HEADING = re.compile(r"^\W{0,2}[A-Z]{4,}\s+[0-9IlO]{1,3}\W*$")
_HEAD_NUMBER = re.compile(r"^\d{1,4}\s+\D|\D\s+\d{1,4}$")
_LINE_END_BREAK = re.compile(r"([^\W\d_]+)[-¬]$")
_LINE_START_WORD = re.compile(r"^([^\W\d_]+)")
# A line ending in a word with no hyphen, and a line opening in lower case: where the OCR
# lost the printed hyphen (`lost_hyphens`), these are the two halves of one word.
# The head is a whole word of two letters or more, after a space, bracket, opening mark or
# dash: not the "s" of "God's", which an apostrophe opens.
_LINE_END_WORD = re.compile(r"(?:^|(?<=[\s(\[“‘\"—]))([^\W\d_]{2,})$")
_LINE_START_WHOLE_WORD = re.compile(r"^([^\W\d_]+)(?=[^\w]|$)")
_HAS_ALNUM = re.compile(r"[^\W_]")
# A line ending a sentence or a clause, with any closing quotation mark or bracket after it.
_CLAUSE_END = re.compile(r"[.,;:?!][\"'”’)\]]*$")


@dataclass
class Removal:
    leaf: int
    page: str | None
    kind: str        # running_head | page_number | signature | catchword | speck |
                     # margin_number | note_call (`pdf.py`, `strip_superscript_calls`) | rule | watermark | edge_strip |
                     # side_note
    text: str
    # A side note's place (`strip_side_notes`): its top and bottom in image pixels, and
    # the text line it stands beside, as kept, for an adapter that turns the margin's
    # scripture references into footnotes.
    top: int | None = None
    bottom: int | None = None
    beside: str | None = None


@dataclass
class HyphenBreak:
    leaf: int
    broken: str      # "ec-|clesiastical"
    result: str
    joined: bool
    reason: str      # word list | elsewhere in the work | kept: unknown | kept: capital
                     # | lost hyphen: a part is no word | lost hyphen: never two words
                     # | doubtful: both ways in the work


@dataclass
class Note:
    leaf: int
    page: str | None
    text: str


@dataclass
class Paragraph:
    text: str                 # script-cleaned
    raw: str                  # the OCR lines as read, one per line
    leaves: list[int]
    continues: bool = False   # cut from the paragraph before it at a sentence end


@dataclass
class CleanResult:
    paragraphs: list[Paragraph] = field(default_factory=list)
    notes: list[Note] = field(default_factory=list)
    removals: list[Removal] = field(default_factory=list)
    hyphens: list[HyphenBreak] = field(default_factory=list)


def _letters_key(text: str) -> str:
    return re.sub(r"[^A-Z]", "", text.upper())


def _first_word(text: str) -> str:
    m = _LINE_START_WORD.match(text.strip(" ‘’'\"“”"))
    return fold(m.group(1)) if m else ""


def _body_height(lines: list[Line], width: int) -> float:
    full = [ln.height for ln in lines if ln.x1 - ln.x0 > 0.6 * width] or [ln.height for ln in lines]
    return statistics.median(full) if full else 1.0


def _pitch(lines: list[Line]) -> float | None:
    steps = [b.top - a.top for a, b in zip(lines, lines[1:]) if b.top > a.top]
    return statistics.median(steps) if steps else None


class _Head:
    """Top-of-page lines recurring across the work: running heads."""

    def __init__(self, tops: list[str]):
        keys = [k for k in (_letters_key(t) for t in tops) if len(k) >= 4]
        # A key counts every top line close to it, so OCR variants add up.
        self.keys = [k for k in set(keys)
                     if sum(_similar(k, other) for other in keys) >= REPEATED_HEAD_PAGES]

    def repeated(self, text: str) -> bool:
        key = _letters_key(text)
        return len(key) >= 4 and any(_similar(key, k) for k in self.keys)


def _similar(a: str, b: str) -> bool:
    return a == b or SequenceMatcher(None, a, b).ratio() >= HEAD_SIMILARITY


def _top_kind(line: Line, page: Page, heads: _Head) -> str | None:
    if _PAGE_NUMBER.match(line.text):
        return "page_number"
    tokens = line.text.split()
    if page.number and page.number in (tokens[0], tokens[-1]) and len(tokens) > 1:
        return "running_head"
    if heads.repeated(line.text):
        return "running_head"
    if _HEAD_NUMBER.search(line.text) and line.text == line.text.upper():
        return "running_head"
    return None


def _numbered_head(line: Line, page: Page) -> bool:
    tokens = line.text.split()
    return (line.top < HEAD_BAND * page.height and len(tokens) > 1
            and page.number in (tokens[0], tokens[-1]))


def _low_head(line: Line, page: Page, heads: _Head) -> bool:
    """A running head below the top band: the page's number at one end, or recurring."""
    return _numbered_head(line, page) or (line.top < HEAD_BAND * page.height
                                          and heads.repeated(line.text))


# A page number as the OCR may read it: figures, with "i", "l", "o", "O" or "S" for some, and
# a space inside.
_READ_NUMBER = re.compile(r"^(?=.*\d)[\dilOoS]{1,3}(?: [\dilOoS]{1,2})?$|^[ilo]?[\dilOoS]{1,3}$")


def _top_furniture(lines: list[Line], page: Page, heads: _Head) -> list[Removal]:
    """Take the running head, a page number set apart from it, and any mark above it off
    the top of `lines`."""
    out: list[Removal] = []

    def take(kind: str) -> None:
        out.append(Removal(page.leaf, page.number, kind, lines.pop(0).text))

    # Marks stand above a head only where the head is sure: it carries the page's number.
    # A council's title page has none, and its title lines stay.
    above = 0 if lines and _low_head(lines[0], page, heads) else next(
        (k for k, ln in enumerate(lines[:MARKS_ABOVE_HEAD + 1]) if _numbered_head(ln, page)), 0)
    for _ in range(above):
        take("speck")
    if not lines:
        return out
    if lines[0].top < TOP_BAND * page.height:
        kind = _top_kind(lines[0], page, heads)
        if kind:
            take(kind)
    elif _low_head(lines[0], page, heads):
        take("running_head")
    elif (page.number and _READ_NUMBER.match(lines[0].text.strip()) and len(lines) > 1
          and lines[0].top < HEAD_BAND * page.height and heads.repeated(lines[1].text)
          and lines[1].top < HEAD_BAND * page.height):
        # The page's number set apart from its head and read a little above it, often
        # misread ("i6", "4 6", "io8": Robinson's Eugippius).
        take("page_number")
        take("running_head")
        return out
    else:
        return out
    if out and out[-1].kind == "running_head" and lines and _PAGE_NUMBER.match(lines[0].text) \
            and lines[0].top < HEAD_BAND * page.height:
        take("page_number")
    return out


def _joined_head(lines: list[Line], page: Page) -> list[Line]:
    """The page's lines with a running head the scan set apart from the page number on its
    row put back as one line (`split_head`: Faber's Growth in Holiness, 5.6c)."""
    if len(lines) < 2 or max(ln.top for ln in lines[:2]) >= HEAD_BAND * page.height:
        return lines
    left, right = sorted(lines[:2], key=lambda ln: ln.x0)
    same_row = min(left.bottom, right.bottom) > max(left.top, right.top)
    if not same_row or not any(_PAGE_NUMBER.match(ln.text) for ln in (left, right)):
        return lines
    return [replace(left, text=f"{left.text} {right.text}", top=min(left.top, right.top),
                    x1=right.x1, bottom=max(left.bottom, right.bottom)), *lines[2:]]


def _bottom_kind(line: Line, page: Page, next_first: str) -> str | None:
    text = line.text.strip()
    if _PAGE_NUMBER.match(text):
        return "page_number"
    if (len(text.split()) == 1 and line.x0 > page.width / 2 and next_first
            and _first_word(text) == next_first):
        return "catchword"
    if (len(text) <= 8 and _SIGNATURE.match(text)) or _VOLUME_SIGNATURE.match(text):
        return "signature"
    return None


def _usual_gap(lines: list[Line]) -> float:
    """The usual space between lines where their boxes are tight to the letters, as in a
    PDF's text layer (its lines carry their words): a note's or a paragraph's extra space
    is measured beyond it. The djvu's line boxes leave little space, so it is 0 there."""
    if not lines or not lines[0].words:
        return 0
    return statistics.median([max(0, b.top - a.bottom) for a, b in zip(lines, lines[1:])] or [0])


def _above(lines: list[Line], i: int) -> int:
    """The line above `lines[i]`, passing over specks: marks of a character or two, except
    a figure level with the line above it (a note call the OCR split from its line)."""
    k = i - 1
    while (k > 0 and len(lines[k].text.strip()) <= 2
           and not (any(c.isdigit() for c in lines[k].text) and lines[k].top < lines[k - 1].bottom)):
        k -= 1
    return k


def _marked(line: Line, note_start: re.Pattern | None) -> bool:
    return bool(_NOTE_START.match(line.text) or (note_start and note_start.match(line.text)))


# Of the page's width: a line narrower than this is one column of notes, never a line of
# the text, which runs the page's width.
ONE_COLUMN = 0.5
# Of the page's width: a note line starting right of this is in the right column.
RIGHT_COLUMN = 0.4
# A row read across both columns of notes has a gap at the right column's edge at least
# this many times its usual gap between words (a justified line of text has none).
GUTTER_GAP = 2.5
# Of the page's width: how far left of the right column's edge that gap may end (a note
# in the right column may open indented, or the column's lines start a little apart).
GUTTER_SLACK = 0.03
# Of the page's width: a row read across both columns runs this wide.
WIDE_ROW = 0.54
# The opening of a list of readings, set in small type across the page (as the OCR reads
# it: "READINGS : —", "Reaprnes.—").
_READINGS = re.compile(r"^\W{0,2}(?:general |special )?re\w{3,7}\s?[:;.]?\s?[—-]", re.IGNORECASE)
# An enumerator or a dash opening a line of the text ("8)", "*)", "a)", "2.", "—The"; not
# a note's number the OCR read as a dash, "-'> Mahaffy").
_ENUMERATOR = re.compile(r"^\W?(?:\w{1,2}|\*)\)|^\d{1,2}\.\s|^[—-]\s?[A-Z][a-z]")
# A note's number (its 1 often read "i" or "l") and the capital or quotation mark that
# opens it.
_NUMBERED = re.compile(r"^(?:\d{1,3}|[il]\d?)\s?[A-Z“\"‘']")


def _across_columns(line: Line, right: int, width: int) -> bool:
    """Whether `line` is a row of notes the OCR read across both columns: between two of its
    words, one ending left of `right` (the right column's edge) and the next starting at
    it, is a gap far wider than its others."""
    edges = sorted(line.edges)
    gaps = [b[0] - a[1] for a, b in zip(edges, edges[1:])]
    if len(gaps) < 3 or max(gaps) <= 0:
        # No word boxes (some scans' text layers give a line's words one box): a row read
        # across both columns runs nearly the page's width and opens with a note's number.
        return line.x1 - line.x0 > WIDE_ROW * width and bool(_NUMBERED.match(line.text))
    usual = statistics.median(gaps)
    return any(a[1] < right <= b[0] + GUTTER_SLACK * width and g >= GUTTER_GAP * max(usual, 1)
               for a, b, g in zip(edges, edges[1:], gaps))


def _numbered(line: Line, note_start: re.Pattern | None) -> bool:
    """Whether `line` opens with a note's number, the way a note opens: the figures (or the
    work's own reading of them, `note_start`) and a capital or a quotation mark, not an
    enumerator of the text ("8)", "2.") or the figures of a reference ("49 sqq.")."""
    return bool(_NUMBERED.match(line.text) or (note_start and note_start.match(line.text)))


# Pixels by which a line's top may differ from the top of the note line it is in the
# clean-up (a line cut in two, a row read from its other column).
ROW_SLACK = 2
# An unmarked first row of notes is set in the notes' type: its height at most this
# times theirs (a line of text in the body's type opens a paragraph instead).
NOTE_TYPE = 1.25
# ... or, for a line the layout itself read as a note, this many.
NOTE_LINE_TYPE = 1.5
# Where the layout sets notes in smaller type (`small_notes`), a note carried over from
# the previous page is in it: its first line at most this times the body's height.
SMALL_NOTE = 0.85
# Or this, where that line is the page's last: a line alone is less sure.
ONE_SMALL_LINE = 0.8


def _split_notes(lines: list[Line], page: Page, after_note: bool,
                 note_start: re.Pattern | None = None,
                 note_tops: frozenset[int] | None = None,
                 small_notes: bool = False) -> tuple[list[Line], list[Line]]:
    """(body, notes): the block at the foot of the page that opens with a note marker
    after a gap and is set tighter than the body, or that continues a note from the
    previous page. `note_start` is a work's own marker, beside the usual ones.
    `note_tops`, from a layout that found the page's notes by their type
    (`notes-in-two-columns`), are the tops of the lines it read as notes: the block opens
    at one of them (or at the first row of notes just above one), never at a paragraph of
    text above them, however tight a foot of notes makes the block look. With
    `small_notes` (such a layout), a note carried over from the previous page must be set
    in smaller type than the body."""
    if len(lines) < 2:
        return lines, []
    height = _body_height(lines, page.width)
    # Notes sit in the lower part of the printed text, which on a short last page can be
    # well above the middle of the image.
    floor = lines[0].top + NOTE_REGION * (lines[-1].bottom - lines[0].top)
    usual = _usual_gap(lines)
    for i in range(1, len(lines)):
        line, prev = lines[i], lines[i - 1]
        if line.top < floor:
            continue
        if note_tops is not None:
            # The layout found the notes by their type. They open at the line just above
            # one of its note lines that it did not take, after a gap: a first row of notes
            # that opens with a note's number (`_numbered`; the OCR may have read it across
            # both columns, a little tall), or that the OCR read across both columns, in the
            # notes' type, its words parted at the right column's edge by the gutter
            # (`_across_columns`) or running nearly the page's width (`WIDE_ROW`) where it
            # continues a note or opens with a mark, not an enumerator. Failing that, at
            # the note line itself, if it opens with a marker or follows a gap (a note
            # carried over can fill half the page), or at the top of the run of one-column
            # lines in the notes' type it ends (`ONE_COLUMN`). A speck in the gap does not
            # close it, and goes with the notes (`_above`).
            if any(abs(line.top - t) <= ROW_SLACK for t in note_tops):
                notes = [ln for ln in lines if any(abs(ln.top - t) <= ROW_SLACK for t in note_tops)]
                note_type = statistics.median(ln.bottom - ln.top for ln in notes)
                right = [ln.x0 for ln in notes if ln.x0 > RIGHT_COLUMN * page.width] or [page.width]

                def first_row(r: int) -> bool:
                    row = lines[r]
                    return (r > 0 and row.top >= floor and not _HEADING.match(row.text)
                            and (_numbered(row, note_start)
                                 or (row.bottom - row.top <= NOTE_TYPE * note_type
                                     and (_across_columns(row, min(right), page.width)
                                          or (row.x1 - row.x0 > WIDE_ROW * page.width
                                              and not _ENUMERATOR.match(row.text)))))
                            and row.top - lines[_above(lines, r)].bottom > NOTE_GAP * height)

                k = _above(lines, i)
                # Rows of notes the OCR read across both columns may run to several lines,
                # each in the notes' type and close under the one before: the first of them
                # opens the notes.
                top = k
                while (top > 1 and lines[top - 1].top >= floor
                       and lines[top - 1].bottom - lines[top - 1].top <= NOTE_TYPE * note_type
                       and lines[top].top - lines[top - 1].bottom <= NOTE_GAP * height):
                    top -= 1
                # A list of readings, in small type across the page, is text: rows in its
                # block (its paragraphs, above the notes' region too) open nothing.
                head = top
                while (head > 0
                       and lines[head - 1].bottom - lines[head - 1].top <= NOTE_TYPE * note_type
                       and lines[head].top - lines[head - 1].bottom <= 2 * NOTE_GAP * height):
                    head -= 1
                rows = () if any(_READINGS.match(ln.text) for ln in lines[head:k + 1]) else (top, k)
                for r in dict.fromkeys(rows):
                    if first_row(r):
                        return lines[:_above(lines, r) + 1], lines[_above(lines, r) + 1:]
                if line.top - lines[k].bottom > NOTE_GAP * height or _marked(line, note_start):
                    return lines[:k + 1], lines[k + 1:]

                def column(ln: Line) -> bool:
                    # A line the layout read as a note may be a little taller (Greek, a
                    # garbled call); a line of the text in the body's type is not.
                    loose = any(abs(ln.top - t) <= ROW_SLACK for t in note_tops)
                    return (ln.x1 - ln.x0 < ONE_COLUMN * page.width
                            and ln.bottom - ln.top
                            <= (NOTE_LINE_TYPE if loose else NOTE_TYPE) * note_type)

                if column(line):
                    # A note carried over can fill a whole column, its head above the
                    # notes' region: the notes open at the top of its run of one-column
                    # lines in the notes' type (or at a numbered first row just above),
                    # unless it ends a list of readings: its lines, however tall the OCR
                    # read them, run on with no gap from the list's opener (or from a
                    # paragraph of the list above, across the page).
                    m = k + 1
                    # Up through lines set as close as notes' lines (not across the space
                    # between the text and the notes).
                    while (m > 1 and column(lines[m - 1])
                           and lines[m].top - lines[m - 1].bottom <= note_type):
                        m -= 1
                    if (_numbered(lines[m - 1], note_start)
                            and lines[m - 1].bottom - lines[m - 1].top <= NOTE_TYPE * note_type):
                        m -= 1
                    head = m
                    while head > 0:
                        space = lines[head].top - lines[head - 1].bottom
                        wide = lines[head].x1 - lines[head].x0 > ONE_COLUMN * page.width
                        if space > (2 if wide else 1) * NOTE_GAP * height:
                            break
                        head -= 1
                    # One such line straight under a line across the page, and running past
                    # that line's middle (no left column does), is that paragraph's last
                    # line (a list of readings run over from the page before).
                    above = lines[m - 1]
                    last = (i == m and m > 0 and above.x1 - above.x0 > ONE_COLUMN * page.width
                            and lines[m].top - above.bottom <= NOTE_GAP * height
                            and lines[m].x1 > (above.x0 + above.x1) / 2)
                    if not last and not any(_READINGS.match(ln.text) for ln in lines[head:i + 1]):
                        return lines[:m], lines[m:]
            continue
        gap = line.top - prev.bottom
        block, body = lines[i:], lines[:i]
        block_pitch, body_pitch = _pitch(block), _pitch(body)
        tighter = (block_pitch is not None and body_pitch is not None
                   and block_pitch < NOTE_PITCH * body_pitch)
        if len(block) == 1:
            tighter = gap - usual > NOTE_GAP * height
        # A note carried over from the previous page has no marker; it must then be the
        # foot of the page and start at the left margin, not a centred heading.
        carried = (after_note and line.top > page.height * (1 - CARRIED_NOTE_BAND)
                   and line.x0 - min(ln.x0 for ln in body[-3:]) < INDENT * page.width
                   and (not small_notes or line.bottom - line.top
                        <= (SMALL_NOTE if i < len(lines) - 1 else ONE_SMALL_LINE)
                        * statistics.median(ln.bottom - ln.top for ln in body)))
        marked = _marked(line, note_start)
        opens = (bool(marked) or carried) and not _HEADING.match(line.text)
        if opens and gap > NOTE_GAP * height and tighter:
            return body, block
    return lines, []


# A number printed in the margin beside a line (Denzinger's numbers in Deferrari: "336",
# "2147a"). An article's own number ("6.") stands inside the text block and stays.
_MARGIN_NUMBER = re.compile(r"^\d{3,4}[a-z]?$")
# How far outside the text block a margin number stands at least, as a fraction of the
# page width.
MARGIN_SLACK = 0.004


def _strip_margin_numbers(lines: list[Line], page: Page) -> tuple[list[Line], list[Removal]]:
    """`lines` without the numbers standing outside the text block, which needs each
    line's words (`pdf.py`). A line left with no words goes."""
    # The text block's edges, measured without the numbers: on a page of a numbered list
    # most full lines open with one (Wyclif's articles, p. 210).
    full = [words for words in (tuple(w for w in ln.words if not _MARGIN_NUMBER.match(w[0]))
                                for ln in lines) if len(words) >= 6]
    if not full:
        return lines, []
    left = statistics.median(words[0][1] for words in full) - MARGIN_SLACK * page.width
    right = statistics.median(words[-1][2] for words in full) + MARGIN_SLACK * page.width
    kept, removed = [], []
    for ln in lines:
        margin = [w for w in ln.words if _MARGIN_NUMBER.match(w[0]) and (w[2] < left or w[1] > right)]
        if not margin:
            kept.append(ln)
            continue
        removed.extend(Removal(page.leaf, page.number, "margin_number", w[0]) for w in margin)
        rest = tuple(w for w in ln.words if w not in margin)
        if rest:
            kept.append(replace(ln, text=" ".join(w[0] for w in rest), x0=rest[0][1],
                                x1=rest[-1][2], words=rest, numbered=True))
    return kept, removed


def _continues_word(prev: Line, line: Line) -> bool:
    return bool(_LINE_END_BREAK.search(prev.text) and _LINE_START_WORD.match(line.text))


def _paragraph_starts(lines: list[Line], width: int, page_start: list[bool],
                      broken_words_continue: bool = False,
                      capital_opens: bool = False) -> list[bool]:
    """For each line, whether it opens a paragraph. `page_start[i]` marks a line that is
    the first body line of its page. With `broken_words_continue`, the rest of a word
    broken at the line end never opens one: some scans misplace its box (Giles: "ration"
    read as indented after "delibe-"). With `capital_opens` (a dirty scan, `strip_specks`),
    neither does a line that opens in lower case."""
    starts = []
    height = statistics.median([ln.height for ln in lines]) if lines else 1
    usual = _usual_gap(lines)
    for i, line in enumerate(lines):
        if i == 0:
            starts.append(True)
            continue
        prev = lines[i - 1]
        near = lines[max(0, i - 3):i] + lines[i + 1:i + 4]
        left = statistics.median([ln.x0 for ln in near]) if near else line.x0
        right = statistics.median([ln.x1 for ln in near]) if near else prev.x1
        if (broken_words_continue and _continues_word(prev, line)) or (
                capital_opens and line.text[:1].islower()):
            starts.append(False)
            continue
        indented = line.x0 - left > INDENT * width
        prev_short = prev.x1 < right - SHORT_LINE * width
        capital = line.text[:1].isupper() or line.text[:1].isdigit()
        gap = (not page_start[i]) and line.top - prev.bottom - usual > PARAGRAPH_GAP * height
        starts.append(indented or gap or (prev_short and capital))
    return starts


def clean_pages(pages: list[Page], layout: Layout | None = None,
                broken_words_continue: bool = False,
                max_paragraph_words: int | None = None,
                margin_numbers: bool = False,
                paragraph_opens: tuple[str, ...] = (),
                rule_lines: tuple[str, ...] = (),
                note_opens: tuple[str, ...] = (),
                watermark: str | None = None,
                note_start: str | None = None,
                lost_hyphens: bool = False, split_head: bool = False,
                capital_opens: bool = False) -> CleanResult:
    """The pages' body paragraphs, notes and removals. With `max_paragraph_words`, a
    paragraph is cut at the first line ending a sentence or a clause once it holds that
    many words, and the part after the cut `continues` it: a page-long paragraph is too
    much for one correction call or one check against the page images.

    `paragraph_opens` are patterns, each matching the start of exactly one line, that
    open a paragraph the clean-up would join to the one before: a decree whose heading
    the OCR lost and whose first line opens a page (Basel's decree 3, p. 475). One that
    matches no line, or more than one, raises.

    `note_start` is a pattern for a work's own note marker, which the usual marks miss:
    McHugh and Callan's lettered notes ("a The term"), and a call the OCR read as an
    opening quotation mark ("“7 Pet. i. 18", 5.5).

    `watermark` is a pattern for a stamp the scanner put on the pages, not the printer
    ("Digitized by Google" on a Google scan, 1.3d): each match is taken out of the line it
    was read into, and a line left with no letters goes, each logged as a `watermark`.

    `rule_lines` and `note_opens` take patterns the same way (a `note_opens` one can name
    its scan leaf, "@37 1 by", where the same note is printed on several pages). A rule line is a printed rule
    the OCR reads as letters ("ee SS ---ς-ς---", Chrystal), removed as furniture. A
    `note_opens` line opens its page's notes, which then run to the page's end, in place
    of the measure of gaps and line spacing: Chrystal sets his notes almost the size of
    his text, and a note carried over from the page before opens with no marker."""
    layout = layout or SingleColumn()
    # A layout that measures the whole scan first (`notes-in-two-columns`) does so here.
    fit = getattr(layout, "fit", None)
    if fit is not None:
        layout = fit(pages)
    result = CleanResult()
    ordered = [layout.reading_order(p) for p in pages]
    # A layout that finds the page's notes by their type says which lines it read as notes.
    note_lines = getattr(layout, "note_tops", None)
    note_tops = [note_lines(p) if note_lines else None for p in pages]
    # The long s is a letter form of s, not a letter: a printing set before about 1800
    # (Diu Satis, 1.3d) is read with it written out, as the ligatures are.
    ordered = [[replace(ln, text=ln.text.replace("ſ", "s"), source=ln.reading)
                if "ſ" in ln.text else ln for ln in lines] for lines in ordered]
    if watermark:
        stamp = re.compile(watermark)
        for k, page in enumerate(pages):
            kept_lines = []
            for ln in ordered[k]:
                if stamp.search(ln.text):
                    result.removals.append(Removal(page.leaf, page.number, "watermark", ln.text))
                    text = re.sub(r"\s{2,}", " ", stamp.sub(" ", ln.text)).strip()
                    if not _HAS_ALNUM.search(text):
                        continue
                    ln = replace(ln, text=text)
                kept_lines.append(ln)
            ordered[k] = kept_lines
    if margin_numbers:
        for k, page in enumerate(pages):
            ordered[k], removed = _strip_margin_numbers(ordered[k], page)
            result.removals.extend(removed)

    if split_head:
        ordered = [_joined_head(lines, page) for page, lines in zip(pages, ordered)]

    tops = [lines[0].text for p, lines in zip(pages, ordered)
            if lines and lines[0].top < HEAD_BAND * p.height]
    heads = _Head(tops)

    # Top furniture first, so each page's first body word is known for catchwords.
    rules = _one_line_each(rule_lines, ordered, "rule_lines")
    opens = _one_line_each(note_opens, ordered, "note_opens", [p.leaf for p in pages])
    kept: list[list[Line]] = []
    for page, lines in zip(pages, ordered):
        lines = list(lines)
        for line in [ln for ln in lines if not _HAS_ALNUM.search(ln.text)]:
            result.removals.append(Removal(page.leaf, page.number, "speck", line.text))
            lines.remove(line)
        for line in [ln for ln in lines if id(ln) in rules]:
            result.removals.append(Removal(page.leaf, page.number, "rule", line.text))
            lines.remove(line)
        for removal in _top_furniture(lines, page, heads):
            result.removals.append(removal)
        kept.append(lines)

    bodies: list[list[Line]] = []
    after_note = False
    for i, (page, lines) in enumerate(zip(pages, kept)):
        next_first = _first_word(kept[i + 1][0].text) if i + 1 < len(kept) and kept[i + 1] else ""
        while lines and lines[-1].bottom > BOTTOM_BAND * page.height:
            kind = _bottom_kind(lines[-1], page, next_first)
            if not kind:
                break
            result.removals.append(Removal(page.leaf, page.number, kind, lines.pop().text))
        if note_opens:
            k = next((k for k, ln in enumerate(lines) if id(ln) in opens), len(lines))
            body, notes = lines[:k], lines[k:]
        else:
            body, notes = _split_notes(lines, page, after_note,
                                       re.compile(note_start) if note_start else None,
                                       note_tops[i], note_lines is not None)
        if notes:
            result.notes.append(Note(page.leaf, page.number, "\n".join(ln.text for ln in notes)))
        after_note = bool(notes)
        bodies.append(body)

    # Words that occur unbroken anywhere in the body: evidence for joining a break.
    seen = Counter(fold(w) for body in bodies for ln in body for w in words(ln.text))
    # And word pairs printed side by side within a line, against which a lost-hyphen join
    # of two real words is weighed ("to|me" stays two words; "good|ness" is one).
    pairs: Counter | None = None
    if lost_hyphens:
        pairs = Counter()
        for body in bodies:
            for ln in body:
                ws = [fold(w) for w in words(ln.text)]
                pairs.update(zip(ws, ws[1:]))

    flat: list[tuple[Page, Line]] = []
    starts: list[bool] = []
    for page, body in zip(pages, bodies):
        if not body:
            continue
        page_starts = _paragraph_starts(body, page.width, [j == 0 for j in range(len(body))],
                                        broken_words_continue, capital_opens)
        if flat:
            # A page's first line continues the previous page's paragraph unless indented.
            near = body[1:4]
            left = statistics.median([ln.x0 for ln in near]) if near else body[0].x0
            page_starts[0] = body[0].x0 - left > INDENT * page.width and not (
                broken_words_continue and _continues_word(flat[-1][1], body[0])) and not (
                capital_opens and body[0].text[:1].islower())
        # Denzinger's margin number stands beside the first line of the text it numbers,
        # so that line opens a paragraph: in a list, item after item (Wyclif's articles).
        page_starts = [s or ln.numbered for s, ln in zip(page_starts, body)]
        flat.extend((page, ln) for ln in body)
        starts.extend(page_starts)

    opened = _one_line_each(paragraph_opens, [[ln for _, ln in flat]], "paragraph_opens")
    starts = [s or id(ln) in opened for s, (_, ln) in zip(starts, flat)]

    current: list[tuple[Page, Line]] = []
    continues = False
    for k, (page, line) in enumerate(flat):
        if starts[k] and current:
            result.paragraphs.append(_paragraph(current, seen, result.hyphens, continues, pairs))
            current, continues = [], False
        current.append((page, line))
        if (max_paragraph_words and k + 1 < len(flat) and not starts[k + 1]
                and _CLAUSE_END.search(line.text)
                and sum(len(ln.text.split()) for _, ln in current) >= max_paragraph_words):
            result.paragraphs.append(_paragraph(current, seen, result.hyphens, continues, pairs))
            current, continues = [], True
    if current:
        result.paragraphs.append(_paragraph(current, seen, result.hyphens, continues, pairs))
    return result


_ON_LEAF = re.compile(r"^@(\d+) ")


def _one_line_each(patterns: tuple[str, ...], pages: list[list[Line]], what: str,
                   leaves: list[int] | None = None) -> set[int]:
    """The ids of the lines `patterns` name, each pattern matching the start of exactly
    one line of `pages`; one that matches none, or more than one, raises. "@37 1 by" looks
    on scan leaf 37 alone (with `leaves`), for a note printed alike on several pages."""
    out: set[int] = set()
    for pattern in patterns:
        at = _ON_LEAF.match(pattern) if leaves else None
        where = pages if at is None else [
            lines for leaf, lines in zip(leaves, pages) if leaf == int(at[1])]
        hits = [ln for lines in where for ln in lines
                if re.match(pattern[at.end():] if at else pattern, ln.text)]
        if len(hits) != 1:
            raise ValueError(f"{what} {pattern!r} matches {len(hits)} lines, not one")
        out.add(id(hits[0]))
    return out


def _lost_hyphen(text: str, piece: str, seen: Counter,
                 pairs: Counter) -> tuple[re.Match, re.Match, bool, str] | None:
    """A line ending in a word (`text`) and the next opening in a lower-case one (`piece`),
    which the print may have set with a hyphen the OCR lost: (the two matches, whether
    they are one word, why), or None when there is nothing to weigh. They are one word when
    the joined form is a word (the list, or unbroken in the work) and either part alone is
    none ("de|spised"). When both are words, the joined form must be in the word list, not
    only in the work (an OCR run-together, "dooragainst", is no evidence), and the work must
    print it and never the two side by side within a line ("good|ness"; not "to|me"). A
    break printed both ways ("be|loved") stays two words, logged as doubtful for the
    proofreader."""
    end = _LINE_END_WORD.search(text)
    low = _LINE_START_WHOLE_WORD.match(piece)
    if not end or not low or not low.group(1)[0].islower():
        return None
    head, tail = end.group(1), low.group(1)
    joined = fold(head + tail)
    if not is_known(head) or not is_known(tail):
        if is_known(joined) or seen.get(joined):
            return end, low, True, "lost hyphen: a part is no word"
        return None
    if not (is_known(joined) and seen.get(joined)):
        return None
    if not pairs.get((fold(head), fold(tail))):
        return end, low, True, "lost hyphen: never two words"
    return end, low, False, "doubtful: both ways in the work"


def _paragraph(lines: list[tuple[Page, Line]], seen: Counter, log: list[HyphenBreak],
               continues: bool = False, pairs: Counter | None = None) -> Paragraph:
    text = ""
    for k, (page, line) in enumerate(lines):
        piece = line.text.strip()
        if not text:
            text = piece
            continue
        broken = _LINE_END_BREAK.search(text)
        start = _LINE_START_WORD.match(piece)
        if broken and start:
            head, tail = broken.group(1), start.group(1)
            joined = head + tail
            if tail[0].isupper():
                ok, reason = False, "kept: capital"
            elif is_known(joined):
                ok, reason = True, "word list"
            elif seen.get(fold(joined)):
                ok, reason = True, "elsewhere in the work"
            else:
                ok, reason = False, "kept: unknown"
            stem = text[:broken.start(1)]
            result = (joined if ok else f"{head}-{tail}")
            log.append(HyphenBreak(page.leaf, f"{head}-|{tail}", result, ok, reason))
            text = stem + result + piece[start.end(1):]
        elif pairs is not None and (weighed := _lost_hyphen(text, piece, seen, pairs)):
            end, low, one, reason = weighed
            head, tail = end.group(1), low.group(1)
            if one:
                log.append(HyphenBreak(page.leaf, f"{head}|{tail}", head + tail, True, reason))
                text = text[:end.start(1)] + head + tail + piece[low.end(1):]
            else:
                log.append(HyphenBreak(page.leaf, f"{head}|{tail}", f"{head} {tail}", False,
                                       reason))
                text = f"{text} {piece}"
        else:
            text = f"{text} {piece}"
    leaves = sorted({page.leaf for page, _ in lines})
    raw = "\n".join(line.reading for _, line in lines)
    return Paragraph(clean_text(text), raw, leaves, continues)


def _joined(parts: list[tuple[str, bool]]) -> str:
    """Paragraphs joined by a blank line, and a part cut at a sentence end back onto the
    one before it."""
    out = ""
    for k, (text, continues) in enumerate(parts):
        out += ("" if not k else " " if continues else "\n\n") + text
    return out


def page_map_agreement(removals: list[Removal]) -> tuple[int, int]:
    """(agree, read): of the running heads and page numbers removed that hold a number,
    how many hold the number the page map gives their page. The page map is keyed by
    leaf, so a scan whose djvu pages and leaves are out of step shows up here."""
    agree = read = 0
    for r in removals:
        nums = re.findall(r"\b\d{1,4}\b", r.text) if r.kind in ("running_head", "page_number") else []
        if nums:
            read += 1
            agree += r.page in nums
    return agree, read


def strip_edge(page: Page, fraction: float,
               words_only: bool = False) -> tuple[list[Line], list[Removal]]:
    """The page's lines without the cut-off lines of the page before, which the frame
    caught at its left edge (the Archbishop of Quebec's pastoral on microfiche, 1.3d): a
    line that starts within `fraction` of the image's width goes. With `words_only`, only
    the words that start there go: the OCR read the facing page's spilt edge into the
    page's own lines (Menti Nostrae in The Catholic Mind)."""
    edge = fraction * page.width
    kept: list[Line] = []
    removed: list[Removal] = []
    for ln in page.lines:
        if ln.x0 >= edge:
            kept.append(ln)
            continue
        words = ln.text.split(" ")
        inside = [k for k, (left, _) in enumerate(ln.edges) if left < edge]
        rest = [k for k in range(len(ln.edges)) if k not in inside]
        if not words_only or not rest or len(words) != len(ln.edges):
            removed.append(Removal(page.leaf, page.number, "edge_strip", ln.text))
            continue
        removed.append(Removal(page.leaf, page.number, "edge_strip",
                               " ".join(words[k] for k in inside)))
        kept.append(replace(ln, text=" ".join(words[k] for k in rest),
                            x0=ln.edges[rest[0]][0], edges=tuple(ln.edges[k] for k in rest),
                            spans=tuple(ln.spans[k] for k in rest)
                            if len(ln.spans) == len(ln.edges) else ln.spans))
    return kept, removed


# How far right a word starts, as a fraction of the page's width, to be the scan's edge.
SPECK_EDGE = 0.965
# Marks alone, no letter or figure; a dash on its own is kept.
_MARKS = re.compile(r"^(?![—–]$)[^\w&]+$")
_MARKED_HYPHEN = re.compile(r"(?<=[A-Za-z])(?:-[—–~.-]+|~)$")
_STOPPED_BREAK = re.compile(r"(?<=[a-z])\.$")


def strip_specks(page: Page) -> tuple[list[Line], list[Removal]]:
    """The page's lines without the specks of a dirty scan edge that the OCR read as words
    or marks (Dornin's Spiritual Combat, 5.6c): marks alone at either end of a line, and a
    short word that starts at the image's right edge. A line-end hyphen read with a second
    mark ("be-—", "de~") is a hyphen, and one read as a full stop ("com." before
    "placency") is dropped, for `lost_hyphens` to weigh."""
    kept: list[Line] = []
    removed: list[Removal] = []
    for ln in page.lines:
        words = ln.text.split(" ")
        if len(words) != len(ln.edges):
            kept.append(ln)
            continue
        a, b = 0, len(words)
        while b > a and (_MARKS.match(words[b - 1]) or (
                ln.edges[b - 1][0] > SPECK_EDGE * page.width and len(words[b - 1]) <= 2)):
            b -= 1
        while a < b and _MARKS.match(words[a]):
            a += 1
        if a or b < len(words):
            removed.append(Removal(page.leaf, page.number, "speck",
                                   " ".join(words[:a] + words[b:])))
        if a == b:
            continue
        inner = [w for w in words[a:b] if not re.fullmatch(r"[_|~=*°]+", w)]
        text = _MARKED_HYPHEN.sub("-", " ".join(inner))
        text = re.sub(r"^[‘’'](?=[a-z])", "", text)
        kept.append(replace(ln, text=text, x0=ln.edges[a][0], x1=ln.edges[b - 1][1],
                            edges=ln.edges[a:b], spans=ln.spans[a:b]))
    for k, (ln, after) in enumerate(zip(kept, kept[1:])):
        if after.text[:1].islower() and _STOPPED_BREAK.search(ln.text):
            kept[k] = replace(ln, text=ln.text[:-1])
    return kept, removed


# A page needs this many lines of six words or more for its text block to be measured;
# with fewer (a title page, a page of verse) its side notes stay for the fixes.
SIDE_NOTE_FULL_LINES = 3


# A note call printed as a superior figure: a word of figures this much shorter than the
# line's other words and raised this far above their baseline (`superscript_calls`).
CALL_HEIGHT = 0.75
CALL_RAISE = 0.2
_CALL_FIGURES = re.compile(r"^\d{1,2}$")


def strip_superscript_calls(page: Page) -> tuple[list[Line], list[Removal]]:
    """Take the note calls out of the page's lines where the OCR read a superior figure
    as a word of its own ("Huns, 1 confusion"): figures only, set smaller than the line's
    other words and raised above their baseline. A line's first word is kept, since a note
    at the foot of the page opens with its figure (Robinson's Eugippius, 1914)."""
    lines, removed = [], []
    for line in page.lines:
        parts = line.text.split(" ")
        if not line.spans or len(parts) != len(line.spans) or len(parts) < 2:
            lines.append(line)
            continue
        heights = sorted(b - t for t, b in line.spans)
        bottoms = sorted(b for _, b in line.spans)
        height, base = heights[len(heights) // 2], bottoms[len(bottoms) // 2]
        keep = [k for k, (word, (top, bottom)) in enumerate(zip(parts, line.spans))
                if k == 0 or not (_CALL_FIGURES.match(word)
                                  and bottom - top < CALL_HEIGHT * height
                                  and base - bottom > CALL_RAISE * height)]
        if len(keep) == len(parts):
            lines.append(line)
            continue
        for k in sorted(set(range(len(parts))) - set(keep)):
            removed.append(Removal(page.leaf, page.number, "note_call",
                                   f"{parts[k - 1]}|{parts[k]}"))
        lines.append(replace(line, text=" ".join(parts[k] for k in keep),
                             edges=tuple(line.edges[k] for k in keep) if line.edges else (),
                             spans=tuple(line.spans[k] for k in keep)))
    return lines, removed


# Where the text starts beside an inset note, as a share of the block's width from its left edge;
# how far the rows' starts there may part (pixels); and the tallest note, in shares of the width.
INSET_BAND = (0.26, 0.36)
INSET_SLACK = 20
INSET_HEIGHT = 0.45


def strip_inset_notes(page: Page) -> tuple[list[Line], list[Removal]]:
    """The page's lines without the notes an editor set into the text's left side, in an open
    square the text runs round (the Walmer *Life* of Margaret Mary, 1930: "53. She rests upon the
    Breast of Our Lord"). The square's first and last rows are text alone and start at its right
    edge; so a line starting there opens the square, and the next one that does, no further down
    than the tallest note, closes it. Between them the words left of the edge go. The text beside
    the note is set back to the block's left edge, so that it is not taken for indented."""
    full = [ln for ln in page.lines if len(ln.edges) >= 6]
    if len(full) < SIDE_NOTE_FULL_LINES:
        return page.lines, []
    left = statistics.median(ln.x0 for ln in full)
    width = statistics.median(ln.x1 for ln in full) - left
    # By their words' bottoms: a tall word of the note, read into a line, would lift its middle.
    lines = sorted(page.lines, key=lambda ln: ln.bottom)
    starts = [k for k, ln in enumerate(lines)
              if left + INSET_BAND[0] * width <= ln.x0 <= left + INSET_BAND[1] * width
              and ln.x1 > left + 0.8 * width]

    def beside(first: int, last: int) -> float:
        """The share of the rows between two that the edge parts: a word starts at it, or the
        row lies wholly left of it."""
        edge = lines[first].x0
        rows = lines[first + 1:last]
        return sum(ln.x1 < edge + INSET_SLACK or any(abs(x0 - edge) <= INSET_SLACK
                                                     for x0, _ in ln.edges) for ln in rows) / len(rows)

    out: dict[int, Line | None] = {}
    removed: list[Removal] = []
    while len(starts) > 1:
        first, last = starts[0], starts[1]
        edge = lines[first].x0

        def closes(k: int) -> bool:
            return abs(lines[k].x0 - edge) <= INSET_SLACK \
                and lines[k].top - lines[first].top <= INSET_HEIGHT * width

        if last - first < 2 or not closes(last) or beside(first, last) < 0.5:
            starts.pop(0)
            continue
        # A row inside the square can be text alone, where the note leaves a line short.
        while len(starts) > 2 and closes(starts[2]) \
                and (starts[2] - last == 1 or beside(last, starts[2]) == 1):
            last = starts[2]
            starts.pop(1)
        note: list[str] = []
        for k in range(first, last + 1):
            ln = lines[k]
            words = ln.text.split(" ")
            n = sum(x0 < edge - INSET_SLACK for x0, _ in ln.edges)
            note += words[:n]
            if n == len(ln.edges):
                out[id(ln)] = None
            else:
                out[id(ln)] = replace(ln, text=" ".join(words[n:]), x0=int(left),
                                      edges=ln.edges[n:], spans=ln.spans[n:])
        removed.append(Removal(page.leaf, page.number, "side_note", " ".join(note),
                               lines[first].top, lines[last].bottom, lines[first].text))
        starts = [k for k in starts if k > last]
    kept = [out.get(id(ln), ln) for ln in page.lines]
    return [ln for ln in kept if ln is not None], removed


def strip_side_notes(page: Page) -> tuple[list[Line], list[Removal]]:
    """The page's lines without the words standing wholly outside its text block: the
    notes an editor set in the outer margin beside the text ("Example of Samson", Lewis's
    John of the Cross, 5.6c) and running heads set there ("CHAP. VI."). The block's edges
    are the medians of its full lines' ends. A margin word the OCR read into a body line
    goes from it; a line left with no words goes. Each removal records where the note
    stands and the kept line beside it (`Removal.beside`)."""
    full = [ln for ln in page.lines if len(ln.edges) >= 6]
    if len(full) < SIDE_NOTE_FULL_LINES:
        return page.lines, []
    slack = MARGIN_SLACK * page.width
    left = statistics.median(ln.x0 for ln in full) - slack
    right = statistics.median(ln.x1 for ln in full) + slack
    kept: list[Line] = []
    # text, top, bottom, the body line it was read into, in the left margin, its OCR block
    notes: list[tuple[str, int, int, str | None, bool, int | None]] = []
    for ln in page.lines:
        words = ln.text.split(" ")
        if len(words) != len(ln.edges):
            if ln.x1 < left or ln.x0 > right:
                notes.append((ln.text, ln.top, ln.bottom, None, ln.x1 < left, ln.block))
            else:
                kept.append(ln)
            continue
        outside = [k for k, (x0, x1) in enumerate(ln.edges) if x1 < left or x0 > right]
        if not outside:
            kept.append(ln)
            continue
        rest = [k for k in range(len(words)) if k not in outside]
        own = " ".join(words[k] for k in rest) or None
        # A note the OCR read into a body line stands beside that line; its place is its
        # own words' box, where the reader gives their heights. Words in each margin are
        # a note of their own.
        for side in (True, False):
            mine = [k for k in outside if (ln.edges[k][1] < left) == side]
            if not mine:
                continue
            spans = [ln.spans[k] for k in mine] if len(ln.spans) == len(words) else []
            top = min((t for t, _ in spans), default=ln.top)
            bottom = max((b for _, b in spans), default=ln.bottom)
            notes.append((" ".join(words[k] for k in mine), top, bottom, own, side,
                          None if own else ln.block))
        if rest:
            kept.append(replace(ln, text=" ".join(words[k] for k in rest),
                                x0=ln.edges[rest[0]][0], x1=ln.edges[rest[-1]][1],
                                edges=tuple(ln.edges[k] for k in rest),
                                spans=tuple(ln.spans[k] for k in rest)
                                if len(ln.spans) == len(words) else ln.spans))
    # A note printed over several lines is one note: its lines, in one margin, follow with
    # no more than half a line between them, or a quarter of one where the OCR put them in
    # different blocks (Ascent, leaf 203: "Examples of / Jeremias and / Jonas," in three);
    # a line opening with a number ("1. God is the Guide.") opens a note of its own. It
    # stands beside the line its first line was read into, else the kept line its first
    # line overlaps most.
    height = statistics.median(ln.bottom - ln.top for ln in full)
    removed: list[Removal] = []
    last: dict[bool, tuple[Removal, int | None]] = {}
    for text, top, bottom, own, on_left, block in sorted(notes, key=lambda n: (n[4], n[1])):
        prev, prev_block = last.get(on_left, (None, None))
        same = block is None or prev_block is None or block == prev_block
        if prev and prev.bottom is not None and not _NOTE_NUMBER.match(text) \
                and top - prev.bottom <= height / (2 if same else 4):
            prev.text += " " + text
            prev.bottom = max(prev.bottom, bottom)
            continue
        note = Removal(page.leaf, page.number, "side_note", text, top, bottom,
                       own or _beside(kept, top, bottom))
        removed.append(note)
        last[on_left] = (note, block)
    return kept, removed


_NOTE_NUMBER = re.compile(r"^\d+\.\s")


def _beside(lines: list[Line], top: int, bottom: int) -> str | None:
    """The kept line a margin note's line stands beside: the one it overlaps most, else
    the nearest by its middle."""
    if not lines:
        return None

    def bounds(ln: Line) -> tuple[int, int]:
        """The line's own words' top and bottom, where the reader gives them: a line a
        margin word was taken from keeps its first box for the clean-up."""
        if ln.spans and len(ln.spans) == len(ln.edges):
            return min(t for t, _ in ln.spans), max(b for _, b in ln.spans)
        return ln.top, ln.bottom

    def overlap(ln: Line) -> int:
        t, b = bounds(ln)
        return min(b, bottom) - max(t, top)
    best = max(lines, key=overlap)
    if overlap(best) > 0:
        return best.text
    mid = (top + bottom) / 2
    return min(lines, key=lambda ln: abs(sum(bounds(ln)) / 2 - mid)).text


def clean_work(workdir, sources=None, force: bool = False,
               passage_words: int | None = None) -> CleanResult:
    """Read the work's pages, clean them, and write its passages and clean-up log.
    Cleaning again replaces the passages, so it refuses once any has been corrected,
    unless `force`."""
    from dataclasses import asdict

    from ocr.layout import get_layout
    from ocr.pages import leaves_for_pages, load_pages, read_page_numbers
    from ocr.units import get_units
    from ocr.work import PASSAGE_WORDS, SOURCES, OcrPassage, group_passages

    config = workdir.config
    sources = sources or SOURCES
    if not force and any(p.correction.status != "pending" for p in workdir.passages()):
        raise RuntimeError(f"{config.work}: passages already corrected; clean again with force")
    note_calls = []
    if config.pdf:
        from ocr.pdf import read_pdf
        first, last = (int(n) + config.pdf_page_offset for n in config.pages)
        pages = read_pdf(sources / config.pdf, range(first, last + 1), config.pdf_page_offset,
                         note_calls)
    elif config.leaf_pages:
        # A scan with no page map, or one that leaves out a page the work needs: the
        # work names each leaf's printed page itself (1.3d).
        numbers = {int(leaf): page for leaf, page in config.leaf_pages.items()}
        leaves = leaves_for_pages(numbers, *config.pages)
        pages = load_pages(sources / config.djvu_xml, None, leaves)
        for page in pages:
            page.number = numbers.get(page.leaf)
    else:
        numbers_path = sources / config.page_numbers
        leaves = leaves_for_pages(read_page_numbers(numbers_path, config.leaf_offset), *config.pages)
        pages = load_pages(sources / config.djvu_xml, numbers_path, leaves, config.leaf_offset)
    if config.only_pages:
        # A printing that sets a translation on the pages facing its original (the
        # Dublin Review's Latin and English, 1.3d) reads only the translation's pages.
        missing = set(config.only_pages) - {p.number for p in pages}
        if missing:
            raise ValueError(f"{config.work}: only_pages {sorted(missing)} are not in its pages")
        pages = [p for p in pages if p.number in config.only_pages]
    strips: list[Removal] = []
    if config.edge_strip:
        for page in pages:
            page.lines, removed = strip_edge(page, config.edge_strip, config.edge_strip_words)
            strips += removed
    if config.superscript_calls:
        for page in pages:
            page.lines, removed = strip_superscript_calls(page)
            strips += removed
    if config.edge_specks:
        for page in pages:
            page.lines, removed = strip_specks(page)
            strips += removed
    if config.inset_notes:
        for page in pages:
            page.lines, removed = strip_inset_notes(page)
            strips += removed
    if config.side_notes:
        for page in pages:
            page.lines, removed = strip_side_notes(page)
            strips += removed
    result = clean_pages(pages, get_layout(config.layout), config.broken_words_continue,
                         config.max_paragraph_words, config.margin_numbers,
                         config.paragraph_opens, config.rule_lines, config.note_opens,
                         config.watermark, config.note_start, config.lost_hyphens,
                         config.split_head, config.edge_specks)
    result.removals.extend(strips)
    number = {p.leaf: p.number for p in pages}
    result.removals.extend(Removal(c.leaf, number[c.leaf], "note_call", f"{c.after}|{c.text}")
                           for c in note_calls)
    agree, read = page_map_agreement(result.removals)
    # A work that names its leaves' pages itself (`leaf_pages`) was set from the images;
    # small page numbers in parentheses the OCR misreads do not overrule it (Diu Satis).
    if read and agree * 2 < read and not config.leaf_pages:
        raise RuntimeError(
            f"{config.work}: the page numbers printed on the pages agree with "
            f"{config.page_numbers} on only {agree} of {read} pages; the scan's images and "
            "its page map are out of step")
    if config.units:
        units = get_units(config.units).split(result.paragraphs, config.unit_series,
                                                config.unit_closes, config.unit_bounds)
        if config.unit_count is not None and len(units) != config.unit_count:
            raise RuntimeError(f"{config.work}: {len(units)} units read, the work prints "
                               f"{config.unit_count}")
        groups = [(u.id, u.paragraphs) for u in units]
    else:
        groups = [(f"{i:04d}", group) for i, group in enumerate(
            group_passages(result.paragraphs, passage_words or PASSAGE_WORDS), 1)]
    passages = []
    for passage_id, group in groups:
        leaves_ = sorted({leaf for para in group for leaf in para.leaves})
        passages.append(OcrPassage(
            id=passage_id, leaves=leaves_, pages=[number[x] for x in leaves_],
            raw_ocr=_joined([(para.raw, para.continues) for para in group]),
            cleaned=_joined([(para.text, para.continues) for para in group]),
            continues=group[0].continues, cut=group[0].continues))
    workdir.save_passages(passages)
    workdir.save_cleanup({
        "pages": [{"leaf": p.leaf, "page": p.number} for p in pages],
        "page_map": {"agree": agree, "read": read},
        "removals": [asdict(r) for r in result.removals],
        "hyphens": [asdict(h) for h in result.hyphens],
        "notes": [asdict(n) for n in result.notes],
    })
    return result
