"""Reading order: which lines of a page are read, and in what order.

A work's config names its layout. `single-column` is one block of text read top to
bottom. `parallel-left` keeps the left of two parallel columns (Deferrari's Constantinople
IV: Anastasius's Latin on the left, the Greek on the right); `parallel-right` keeps the
right (Unam Sanctam's English beside its Latin, 1.3d); `two-column` reads running text in
two columns, the left then the right (Appletons' Annual Cyclopaedia, 1.3d); `three-column` reads
three (The Jesuit, 1.3d); `notes-in-two-columns` reads one column of text whose page-foot
notes stand in two columns (Pohle-Preuss, Koch-Preuss, 5.6c). A page in two columns of
running text, or in parallel Latin and English columns (R8: Unam Sanctam, Ubi Primum
1849), would be another `Layout` that returns the lines it keeps in reading order;
`furniture.py` works on whatever a layout returns, so adding one does not change the
clean-up. Each new layout comes with the work that needs it (5.6c's rule).
"""
from __future__ import annotations

import math
import re
import statistics
from dataclasses import replace
from typing import Protocol

from ocr.pages import Line, Page


class Layout(Protocol):
    name: str

    def reading_order(self, page: Page) -> list[Line]:
        """The page's lines in reading order, leaving out any it does not read."""


class SingleColumn:
    name = "single-column"

    def reading_order(self, page: Page) -> list[Line]:
        # djvu's PAGECOLUMN and PARAGRAPH split a single column at arbitrary points, so
        # order by position only.
        return sorted(page.lines, key=lambda ln: (ln.top, ln.x0))


class ParallelLeft:
    """The left column where a page sets two texts side by side, and every line that runs
    the full width. Deferrari prints Constantinople IV's canons in Anastasius's Latin
    (left) beside the Greek (right); where one column ends, the other runs on across the
    page, and the text layer gives each printed line as one line across both columns.

    It needs each line's words (`Line.words`, from `pdf.py`). A line whose words leave a
    gutter across the middle of the text block is cut there, and its left part kept. A
    gutter is wider than a word space, and the words right of it start where the page's
    right column starts (or a paragraph's indent later): a justified line of running
    text can have one wide space near the middle, but not there. A line that starts right
    of the middle is in the right column alone, and is left out. A page with fewer than
    `MIN_CUT_LINES` gutters has no parallel columns."""
    name = "parallel-left"

    # Fractions of the page width: how far from the text block's middle a gutter may
    # lie; how wide it is at least (Deferrari's are 0.033 to 0.065, his widest word
    # spaces 0.029); and how far the words after it may start before or after the
    # right column's usual start (an indent is about 0.03).
    GUTTER_SLACK = 0.04
    GUTTER_WIDTH = 0.031
    START_BEFORE = 0.01
    START_AFTER = 0.045
    MIN_CUT_LINES = 3

    def reading_order(self, page: Page) -> list[Line]:
        lines = sorted(page.lines, key=lambda ln: (ln.top, ln.x0))
        if any(not ln.words for ln in lines):
            raise ValueError(f"{page.ref()}: the parallel-left layout needs each line's words")
        full = [ln for ln in lines if len(ln.words) >= 6]
        if not full:
            return lines
        middle = (statistics.median(ln.x0 for ln in full) + statistics.median(ln.x1 for ln in full)) / 2
        slack, width = self.GUTTER_SLACK * page.width, self.GUTTER_WIDTH * page.width
        gaps = {id(ln): k for ln in lines
                if (k := self._gutter(ln.words, middle, slack, width)) is not None}
        if len(gaps) < self.MIN_CUT_LINES:
            return lines
        start = statistics.median(ln.words[gaps[id(ln)]][1] for ln in lines if id(ln) in gaps)
        lo, hi = start - self.START_BEFORE * page.width, start + self.START_AFTER * page.width
        out = []
        for ln in lines:
            k = gaps.get(id(ln))
            if k is not None and lo <= ln.words[k][1] <= hi:
                kept = ln.words[:k]
                out.append(replace(ln, text=" ".join(w[0] for w in kept), x1=kept[-1][2],
                                   words=kept))
            elif ln.x0 < middle - slack:
                out.append(ln)
        return out

    @staticmethod
    def _gutter(words, middle: float, slack: float, width: float) -> int | None:
        """The index of the first word right of a gutter across `middle`, if any."""
        for k in range(1, len(words)):
            end, start = words[k - 1][2], words[k][1]
            if start - end >= width and end < middle + slack and start > middle - slack:
                return k
        return None


class ParallelRight:
    """The right column where a page sets an original and its translation side by side,
    each column its own lines (a djvu scan: the Catholic Historical Review prints Unam
    Sanctam's Latin on the left and Curley's English on the right, 1.3d), and every line
    that runs across both columns, read top to bottom.

    The text block runs from the left edge of most lines to the right edge of most
    lines; a line lies in the right column when it starts right of the block's middle,
    and runs across when it starts left of the middle and ends right of it by more than
    `ACROSS` of the page width. Lines of the left column are left out."""
    name = "parallel-right"

    ACROSS = 0.1

    def reading_order(self, page: Page) -> list[Line]:
        lines = sorted(page.lines, key=lambda ln: (ln.top, ln.x0))
        if not lines:
            return lines
        lefts = sorted(ln.x0 for ln in lines)
        rights = sorted(ln.x1 for ln in lines)
        middle = (lefts[len(lefts) // 10] + rights[-1 - len(rights) // 10]) / 2
        across = self.ACROSS * page.width
        return [ln for ln in lines
                if ln.x0 >= middle or (ln.x0 < middle and ln.x1 > middle + across)]


def _rows(lines: list[Line]) -> list[Line]:
    """A column's lines by printed row, each row left to right: the OCR can cut one
    printed line into pieces whose tops differ by a few pixels, and sorting by top alone
    would put a later piece first. A line is in a row when its middle lies within half
    the column's usual line height of the row's first line's middle."""
    if not lines:
        return []
    half = statistics.median(ln.height for ln in lines) / 2
    rows: list[list[Line]] = []
    for ln in sorted(lines, key=lambda ln: (ln.top + ln.bottom) / 2):
        mid = (ln.top + ln.bottom) / 2
        if rows and abs(mid - (rows[-1][0].top + rows[-1][0].bottom) / 2) <= half:
            rows[-1].append(ln)
        else:
            rows.append([ln])
    return [ln for row in rows for ln in sorted(row, key=lambda ln: ln.x0)]


class TwoColumn:
    """Running text in two columns (Appletons' Annual Cyclopaedia, 1.3d): the left column
    top to bottom, then the right. A line across both columns (a heading) divides the
    page into bands, each read the same way, so text before a heading comes before it.

    The text block runs from the left edge of most lines to the right edge of most
    lines; a line is in the right column when its centre is right of the block's middle, and
    across the page when it starts and ends more than `ACROSS` of the page width either
    side of the middle (a stray mark before a right-column line does not make it one). Each column is read by printed row (`_rows`). What stands
    above the first line of running text (the running head and page number) is read
    first, so the clean-up finds it at the top."""
    name = "two-column"

    ACROSS = 0.1
    TEXT_WORDS = 6

    def reading_order(self, page: Page) -> list[Line]:
        lines = sorted(page.lines, key=lambda ln: (ln.top, ln.x0))
        if not lines:
            return lines
        lefts = sorted(ln.x0 for ln in lines)
        rights = sorted(ln.x1 for ln in lines)
        middle = (lefts[len(lefts) // 10] + rights[-1 - len(rights) // 10]) / 2
        across = self.ACROSS * page.width
        # The page's head (running head, page number) stands above the first line of
        # running text, a line of several words; it is read first.
        text_top = min((ln.top for ln in lines if len(ln.text.split()) >= self.TEXT_WORDS),
                       default=0)
        out: list[Line] = [ln for ln in lines if ln.bottom <= text_top]
        lines = [ln for ln in lines if ln.bottom > text_top]
        band: list[Line] = []

        def flush() -> None:
            out.extend(_rows([ln for ln in band if (ln.x0 + ln.x1) / 2 < middle]))
            out.extend(_rows([ln for ln in band if (ln.x0 + ln.x1) / 2 >= middle]))
            band.clear()

        for ln in lines:
            if ln.x0 < middle - across and ln.x1 > middle + across:
                flush()
                out.append(ln)
            else:
                band.append(ln)
        flush()
        return out


class TwoColumnNotes(TwoColumn):
    """Running text in two columns with each column's footnotes at its foot, under a
    running head of three parts (page number, title, the homily's name): the Nicene and
    Post-Nicene Fathers (NPNF1-10's four homilies CCEL lacks, 5.6a part 3). Read as
    `TwoColumn`, leaving out:

    - the running head: lines above the first line of running text and within the top
      `HEAD_TOP` of the page (a homily's heading set at a page's top stands lower, and
      stays);
    - the footnotes: in each column of each band, the lines at its foot after a gap
      wider than `NOTE_GAP` of the text's median line height (text lines follow each
      other closer than that), when every one of them is set smaller than the text (under
      `NOTE_HEIGHT` of it), and the first opens with its number, which the OCR reads as a
      digit, a mark or a single letter ("1 Exod.", "i[R. v.", "S Matt."), never a word. A
      paragraph's short last line can be nearly as small as a note's, but no gap sets it
      off from the text above; a homily's reference under its heading ("Matt. XIV.") is
      set off and small, but opens with a word."""
    name = "two-column-notes"

    HEAD_TOP = 0.1
    NOTE_HEIGHT = 0.9
    NOTE_GAP = 1.2
    SPECK = 2
    _NOT_A_NOTE = re.compile(r"^[A-Za-z]{2}")

    def reading_order(self, page: Page) -> list[Line]:
        lines = [ln for ln in page.lines if ln.bottom > ln.top]
        if not lines:
            return []
        text = [ln for ln in lines if len(ln.text.split()) >= self.TEXT_WORDS]
        text_top = min((ln.top for ln in text), default=0)
        lines = [ln for ln in lines
                 if not (ln.bottom <= text_top and ln.top < self.HEAD_TOP * page.height)]
        height = statistics.median(ln.bottom - ln.top for ln in text) if text else 0
        order = super().reading_order(replace(page, lines=lines))
        return [ln for ln in order if id(ln) not in self._notes(order, page, height)]

    def _notes(self, order: list[Line], page: Page, height: float) -> set[int]:
        """The ids of the footnote lines: each column's trailing run of small lines, the
        columns being the runs `TwoColumn` reads one after another."""
        out: set[int] = set()
        middle = page.width / 2
        runs: list[list[Line]] = []
        for ln in order:
            side = (ln.x0 + ln.x1) / 2 >= middle
            # Notes set side by side on one row are read left to right, a few pixels apart.
            if runs and ((runs[-1][-1].x0 + runs[-1][-1].x1) / 2 >= middle) == side \
                    and ln.top >= runs[-1][-1].top - height / 2:
                runs[-1].append(ln)
            else:
                runs.append([ln])
        for run in runs:
            # A speck of a mark or two (a stray "<", an "i" at the page's edge) neither
            # sets off a gap nor counts as type; one inside the notes goes with them.
            real = [ln for ln in run if len(ln.text.strip()) > self.SPECK]
            gaps = [k for k in range(1, len(real))
                    if real[k].top - real[k - 1].top > self.NOTE_GAP * height]
            if gaps and not self._NOT_A_NOTE.match(real[gaps[-1]].text) \
                    and all(ln.bottom - ln.top < self.NOTE_HEIGHT * height
                            for ln in real[gaps[-1]:]):
                out.update(id(ln) for ln in run[run.index(real[gaps[-1]]):])
        return out


class ThreeColumn:
    """Running text in three columns (The Jesuit, Boston 1829, 1.3d): each column top to
    bottom, left to right, after what stands above the running text, as `TwoColumn`.
    A line's column is the third of the text block its centre falls in; a line wider than
    one and a half columns runs across them (a heading) and divides the page into bands."""
    name = "three-column"

    TEXT_WORDS = 6

    def reading_order(self, page: Page) -> list[Line]:
        lines = sorted(page.lines, key=lambda ln: (ln.top, ln.x0))
        if not lines:
            return lines
        lefts = sorted(ln.x0 for ln in lines)
        rights = sorted(ln.x1 for ln in lines)
        left, right = lefts[len(lefts) // 10], rights[-1 - len(rights) // 10]
        third = (right - left) / 3
        text_top = min((ln.top for ln in lines if len(ln.text.split()) >= self.TEXT_WORDS),
                       default=0)
        out: list[Line] = [ln for ln in lines if ln.bottom <= text_top]
        band: list[Line] = []

        def column(ln: Line) -> int:
            return min(2, max(0, int(((ln.x0 + ln.x1) / 2 - left) // third)))

        def flush() -> None:
            for k in range(3):
                out.extend(_rows([ln for ln in band if column(ln) == k]))
            band.clear()

        for ln in lines:
            if ln.bottom <= text_top:
                continue
            if ln.x1 - ln.x0 > 1.5 * third:
                flush()
                out.append(ln)
            else:
                band.append(ln)
        flush()
        return out


class StackedLower:
    """The lower block where a page sets an original above its translation (Cardinal
    Mercier's Retreat prints Haerent Animo's Latin over the Official English Version,
    each with its own notes, 1.3d): the page's head, then every line below the widest
    gap between lines in the middle of the page (`BAND` of its height either side of
    the centre), read top to bottom."""
    name = "stacked-lower"

    BAND = 0.2
    TEXT_WORDS = 6

    def reading_order(self, page: Page) -> list[Line]:
        lines = sorted(page.lines, key=lambda ln: (ln.top, ln.x0))
        if not lines:
            return lines
        text_top = min((ln.top for ln in lines if len(ln.text.split()) >= self.TEXT_WORDS),
                       default=0)
        head = [ln for ln in lines if ln.bottom <= text_top]
        body = [ln for ln in lines if ln.bottom > text_top]
        low, high = (0.5 - self.BAND) * page.height, (0.5 + self.BAND) * page.height
        gaps = [(body[i + 1].top - body[i].bottom, body[i + 1].top)
                for i in range(len(body) - 1) if low <= body[i + 1].top <= high]
        if not gaps:
            raise ValueError(f"leaf {page.leaf}: no gap between the two texts")
        split = max(gaps)[1]
        return head + _rows([ln for ln in body if ln.top >= split])


class NotesInTwoColumns:
    """One column of text whose page-foot notes are set in two narrow columns (Pohle's and
    Koch's manuals in Preuss's English, B. Herder, 1911 to 1928). Read top to bottom by
    position, as `single-column`, the two note columns interleave line by line, and where
    the right column's first line stands a pixel above the left's first note ("20 De
    Mendacio"), the clean-up sees no note opening after a gap and reads the notes as text.
    Often the OCR also reads a row of both columns as one line ("19 Cfr. Tixeront, History
    of Dog- orum Libris, Braunsberg 1849").

    Type is told by its pitch, the distance from a line's baseline to the next line's above
    or below it (the closer of the two), which a tall Greek word or a loose box does not
    change as it changes a line's height. The notes' pitch is measured once for the scan
    (`fit`): the pitch of the lines half the text block wide that are set closer than
    `BELOW_TEXT` of the wide lines' pitch. A note line is one set no wider apart than
    `NOTE_PITCH` of it: the text's medium type (a "Readings" paragraph, a small-print
    passage) is wider set. The notes are looked for only below the page's last line of
    wider-set type that spans at least `NARROW` of the text block, so a page number, a
    running head or a mark at the scan's edge is never taken for one, and a page filled
    with notes is measured by the scan's notes, not by its own lines. Below it, a line
    joins the notes by its place unless it is set nearer the text's pitch than the notes'
    (a paragraph's last line).

    There a note line that has words both sides of the block's middle (a row the OCR read
    across both columns) is cut in two at its first word that starts where the right
    column starts, or a note's indent after it. Where the right column starts is read from
    the page's own right-column lines, where two of them start together, else from the
    scan's. A row is cut only on a page where most such rows (`SHARED`) have a word
    starting there, so a paragraph's justified lines that line up by chance are not cut.
    Then a note line inside the block whose centre lies right of the middle (by more than
    `GUTTER`) is a right-column line, one whose centre lies left of it a left-column line,
    and one centred on the middle (a page number at the foot) is neither. Only when both
    columns have lines that share a printed row does the page have notes in two columns:
    from half a line above the first right-column line, the left column's lines are read,
    then the right's, each by printed row (`_rows`); every other line keeps its place. A
    page without them is read as `single-column`."""
    name = "notes-in-two-columns"

    NARROW = 0.62
    GUTTER = 0.03
    NOTE_PITCH = 1.15
    BELOW_TEXT = 0.8
    SHARED = 0.6
    INDENT = 1.5
    SOLID = 1.6

    def __init__(self, note_pitch: float | None = None, right_start: float | None = None,
                 text_pitch: float | None = None):
        # The scan's note pitch and text pitch (pixels) and where its right note column
        # starts (a fraction of the text block from its left edge), from `fit`.
        self.note_pitch = note_pitch
        self.right_start = right_start
        self.text_pitch = text_pitch

    def fit(self, pages: list[Page]) -> NotesInTwoColumns:
        """This layout measured on a scan's pages: its notes' pitch and right column."""
        wide, half, other, starts = [], [], [], []
        for page in pages:
            lines = sorted(page.lines, key=lambda ln: (ln.top, ln.x0))
            if len(lines) < 3:
                continue
            left, right = _block(lines)
            pitch = _pitches(lines)
            for ln in lines:
                share = (ln.x1 - ln.x0) / (right - left)
                if id(ln) not in pitch:
                    continue
                if share >= self.NARROW:
                    wide.append(pitch[id(ln)])
                (half if 0.3 < share < 0.5 else other).append((pitch[id(ln)], ln, left, right))
        if not wide:
            return self
        text = statistics.median(wide)
        # Note lines are half the block wide; a page whose notes the OCR read only as rows
        # across both columns has none, and is measured by its rows.
        notes = [(p, ln, left, right) for p, ln, left, right in half if p < self.BELOW_TEXT * text]
        if not notes:
            # Those are the closest set of its lines (medium type is set closer than the
            # text, but not as close).
            close = [p for p, _, _, _ in other if p < self.BELOW_TEXT * text]
            notes = [(p, ln, left, right) for p, ln, left, right in other
                     if close and p <= self.NOTE_PITCH * min(close)]
        if not notes:
            return self
        note_pitch = statistics.median(p for p, _, _, _ in notes)
        # The right column's start: the commonest left edge of note lines right of the middle.
        for _, ln, left, right in notes:
            if ln.x0 > (left + right) / 2:
                starts.append(round(100 * (ln.x0 - left) / (right - left)))
        right_start = None
        if starts:
            common = statistics.mode(starts)
            right_start = min(s for s in starts if abs(s - common) <= 1) / 100
        return NotesInTwoColumns(note_pitch, right_start, text)

    def reading_order(self, page: Page) -> list[Line]:
        return self._arrange(page)[0]

    def note_tops(self, page: Page) -> frozenset[int] | None:
        """The tops of the lines read as the page's notes, where it has two columns of
        them; the clean-up opens the notes only at one of these (`furniture._split_notes`)."""
        return self._arrange(page)[1]

    def _arrange(self, page: Page) -> tuple[list[Line], frozenset[int] | None]:
        # The clean-up asks for a page's reading order and then its note lines: arrange
        # it once.
        last = getattr(self, "_last", None)
        if last is not None and last[0] is page:
            return last[1]
        result = self._arrange_page(page)
        object.__setattr__(self, "_last", (page, result))
        return result

    def _arrange_page(self, page: Page) -> tuple[list[Line], frozenset[int] | None]:
        lines = sorted(page.lines, key=lambda ln: (ln.top, ln.x0))
        if len(lines) < 3:
            return lines, None
        left, right = _block(lines)
        middle, block = (left + right) / 2, right - left
        gutter = self.GUTTER * block
        pitch = _pitches(lines)
        fitted = self if self.note_pitch else self.fit([page])
        if fitted.note_pitch is None or fitted.text_pitch is None:
            return lines, None
        small = self.NOTE_PITCH * fitted.note_pitch
        # Below the text a line is a note unless it is set as widely as the text (a
        # paragraph's last line): the last line of a note column has a neighbour on one
        # side only, and its pitch can stand a little above the notes'.
        below = max(small, (fitted.note_pitch + fitted.text_pitch) / 2)

        def note_type(ln: Line) -> bool:
            return id(ln) in pitch and pitch[id(ln)] <= small

        floor = max((ln.bottom for ln in lines if not note_type(ln)
                     and ln.x1 - ln.x0 >= self.NARROW * block), default=0)
        foot = [ln for ln in lines if ln.top >= floor - 1 and id(ln) in pitch
                and pitch[id(ln)] <= below and ln.x0 >= left - gutter and ln.x1 <= right + gutter]
        foot = self._solid(foot, fitted.note_pitch, small, pitch)
        foot, split = fitted._split_rows(foot, left, middle, block, gutter)
        centre = lambda ln: (ln.x0 + ln.x1) / 2  # noqa: E731
        right_col = [ln for ln in foot if centre(ln) > middle + gutter]
        left_col = [ln for ln in foot if centre(ln) < middle - gutter]
        if not any(lft.top < rgt.bottom and rgt.top < lft.bottom
                   for rgt in right_col for lft in left_col):
            return lines, None
        half = statistics.median(ln.height for ln in right_col) / 2
        top = min(ln.top for ln in right_col) - half
        left_col = [ln for ln in left_col if ln.top >= top]
        ids = {id(ln) for ln in left_col + right_col}
        kept = {id(ln) for ln in lines}
        rest = sorted([ln for ln in lines if id(ln) not in split]
                      + [ln for ln in foot if id(ln) not in kept], key=lambda ln: (ln.top, ln.x0))
        before = [ln for ln in rest if id(ln) not in ids and ln.top < top]
        after = [ln for ln in rest if id(ln) not in ids and ln.top >= top]
        return (before + _rows(left_col) + _rows(right_col) + after,
                frozenset(ln.top for ln in foot))

    def _solid(self, foot: list[Line], note_pitch: float, small: float,
               pitch: dict[int, float]) -> list[Line]:
        """The notes are set solid: the foot is the run of rows up from its lowest note line
        with no gap wider than `SOLID` note lines between one row and the next. A line set
        wider than the notes above a wider gap (the last lines of a "Readings" list, a
        paragraph's last line) is text."""
        notes = [ln for ln in foot if pitch[id(ln)] <= small]
        if not notes:
            return foot
        lowest = max(_baseline(ln) for ln in notes)
        kept, edge = set(), lowest
        for ln in sorted(foot, key=_baseline, reverse=True):
            # A gap inside the notes (a line the OCR dropped) is passed over: only a line
            # set wider than the notes ends the foot above a gap.
            if (_baseline(ln) > lowest or edge - _baseline(ln) <= self.SOLID * note_pitch
                    or pitch[id(ln)] <= small):
                kept.add(id(ln))
                edge = min(edge, _baseline(ln))
            else:
                break
        return [ln for ln in foot if id(ln) in kept]

    def _split_rows(self, foot: list[Line], left: float, middle: float, block: float,
                    gutter: float) -> tuple[list[Line], set[int]]:
        """Each note line with words both sides of the middle, cut where the right column
        starts; every other line as it is. And the ids of the lines cut."""
        def words(ln):
            texts = ln.text.split(" ")
            return list(zip(texts, ln.edges, ln.spans or [(ln.top, ln.bottom)] * len(texts))) \
                if len(texts) == len(ln.edges) else []
        tol = gutter / 4
        across = [ln for ln in foot if ln.x0 < middle - gutter and ln.x1 > middle + gutter]
        if not across:
            return foot, set()
        # Where the right column starts: two of the page's right-column lines starting
        # together (the leftmost such pair: a note's first line is indented), else the scan's.
        own = sorted(ln.x0 for ln in foot if ln.x0 > middle)
        start = next((a for a, b in zip(own, own[1:]) if b - a <= tol), None)
        if start is None and self.right_start is not None:
            start = left + self.right_start * block
        indent = self.INDENT * gutter
        if start is None:
            # Unmeasured (a page read alone): the leftmost word start just right of the
            # middle that most of the rows share, at it or a note's indent after it.
            firsts = [[e[0] for _, e, _ in words(ln)[1:] if middle - tol <= e[0] <= middle + 3 * gutter]
                      for ln in across]
            start = next((v for v in sorted({x for xs in firsts for x in xs})
                          if sum(any(v - tol <= x <= v + indent + tol for x in xs) for xs in firsts)
                          >= max(2, self.SHARED * len(across))), None)
        if start is None:
            return foot, set()
        lo, hi = start - tol, start + indent + tol
        cuts = {}
        for ln in across:
            ws = words(ln)
            k = next((i for i, (_, e, _) in enumerate(ws) if i and lo <= e[0] <= hi), None)
            if k is not None and ws[k - 1][1][0] < middle - gutter:
                cuts[id(ln)] = (ln, ws, k)
        if len(cuts) < self.SHARED * len(across):
            return foot, set()
        out: list[Line] = []
        for ln in foot:
            if id(ln) in cuts:
                _, ws, k = cuts[id(ln)]
                out += [_piece(ln, ws[:k]), _piece(ln, ws[k:])]
            else:
                out.append(ln)
        return out, set(cuts)


def _block(lines: list[Line]) -> tuple[float, float]:
    """The text block's left and right edge: those of most lines."""
    lefts = sorted(ln.x0 for ln in lines)
    rights = sorted(ln.x1 for ln in lines)
    return lefts[len(lefts) // 10], rights[-1 - len(rights) // 10]


def _baseline(ln: Line) -> float:
    """Where a line's words stand: the median of their bottoms (a descender or a loose box
    moves one word's bottom, not the median's)."""
    return statistics.median(b for _, b in ln.spans) if ln.spans else ln.bottom


def _pitches(lines: list[Line]) -> dict[int, float]:
    """Each line's pitch (by id): from its baseline to the nearest baseline above or below
    of a line it overlaps across the page, in another printed row (more than half the
    shorter line's height away), or of a line beside it in its row where that is closer.
    A line with neither has no pitch, nor has a speck of two marks or fewer."""
    # A speck of a mark or two (a stray ":" or a tall "Ξ" at the scan's edge) is no type.
    lines = [ln for ln in lines if len(ln.text.strip()) > 2]
    base = {id(ln): _baseline(ln) for ln in lines}
    out: dict[int, float] = {}
    row_pitch: dict[int, float] = {}
    for ln in lines:
        gaps = [abs(base[id(m)] - base[id(ln)]) for m in lines
                if m is not ln and min(ln.x1, m.x1) > max(ln.x0, m.x0)
                and abs(base[id(m)] - base[id(ln)]) > 0.5 * min(ln.height, m.height)]
        if gaps:
            out[id(ln)] = min(gaps)
    # A line beside others in its printed row (a right note column of one line) is set as
    # closely as they are.
    for ln in lines:
        mates = [out[id(m)] for m in lines if m is not ln and id(m) in out
                 and (m.x1 <= ln.x0 or ln.x1 <= m.x0)
                 and abs(base[id(m)] - base[id(ln)]) <= 0.5 * min(ln.height, m.height)]
        if mates and min(mates) < out.get(id(ln), math.inf):
            row_pitch[id(ln)] = min(mates)
    out.update(row_pitch)
    return out


def _piece(line: Line, ws: list) -> Line:
    """The part of `line` made of the words `ws` (text, edges, span)."""
    return replace(line, text=" ".join(t for t, _, _ in ws), x0=min(e[0] for _, e, _ in ws),
                   top=min(sp[0] for _, _, sp in ws), x1=max(e[1] for _, e, _ in ws),
                   bottom=max(sp[1] for _, _, sp in ws), words=(),
                   edges=tuple(e for _, e, _ in ws), spans=tuple(sp for _, _, sp in ws))


LAYOUTS: dict[str, Layout] = {SingleColumn.name: SingleColumn(), ParallelLeft.name: ParallelLeft(),
                              ParallelRight.name: ParallelRight(), TwoColumn.name: TwoColumn(),
                              StackedLower.name: StackedLower(),
                              TwoColumnNotes.name: TwoColumnNotes(),
                              ThreeColumn.name: ThreeColumn(),
                              NotesInTwoColumns.name: NotesInTwoColumns()}


def get_layout(name: str) -> Layout:
    try:
        return LAYOUTS[name]
    except KeyError:
        raise ValueError(f"no OCR layout {name!r}; known: {', '.join(sorted(LAYOUTS))}. "
                         "A new layout is added in its own PR with the work that needs it.")
