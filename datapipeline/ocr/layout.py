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

    Notes are set in smaller type: a note line is one at most `NOTE_HEIGHT` of the median
    height of the lines in the page's upper half, and notes are looked for only below the page's last line of text
    type that spans at least `NARROW` of the text block, so a page number, a running head or
    a mark at the scan's edge is never taken for one. There a note line that has words both
    sides of the block's middle is cut in two at its first word that starts in the right
    column. Some scans leave no gap between the columns' words, so where the right column
    starts is read from the rows: the word boundary just right of the middle that most of
    them share (the widest gaps break a tie), less the indent the left column gives a line
    that opens a note (the spread of its lines' starts, at most 1.5 `GUTTER`). Then a note
    line inside the block whose centre lies right of the middle (by more than `GUTTER`) is a
    right-column line, one whose centre lies left of it a left-column line, and one centred
    on the middle (a page number at the foot) is neither. Only when both columns have lines
    that share a printed row does the page have notes in two columns: from half a line above
    the first right-column line, the left column's lines are read, then the right's, each by
    printed row (`_rows`); every other line keeps its place. A page without them is read as
    `single-column`."""
    name = "notes-in-two-columns"

    NARROW = 0.62
    GUTTER = 0.03
    NOTE_HEIGHT = 0.75

    def reading_order(self, page: Page) -> list[Line]:
        lines = sorted(page.lines, key=lambda ln: (ln.top, ln.x0))
        if len(lines) < 3:
            return lines
        lefts = sorted(ln.x0 for ln in lines)
        rights = sorted(ln.x1 for ln in lines)
        left, right = lefts[len(lefts) // 10], rights[-1 - len(rights) // 10]
        middle, block = (left + right) / 2, right - left
        gutter = self.GUTTER * block
        upper = [ln for ln in lines if ln.top < (lines[0].top + lines[-1].top) / 2]
        small = self.NOTE_HEIGHT * statistics.median(ln.height for ln in upper or lines)
        floor = max((ln.bottom for ln in lines if ln.height > small
                     and ln.x1 - ln.x0 >= self.NARROW * block), default=0)
        foot = [ln for ln in lines if ln.top >= floor - 1 and ln.height <= small
                and ln.x0 >= left - gutter and ln.x1 <= right + gutter]
        # The notes open after the last clear space (`0.8` of a note line's height) between
        # lines below the running text, where there is one: smaller type set as text above
        # them (a "Readings" paragraph, a paragraph's last line in medium type) stays out.
        # A space before the last line alone (a page number at the foot) opens nothing.
        spaced = False
        if foot:
            clear = 0.8 * statistics.median(ln.height for ln in foot)
            reach = max((ln.bottom for ln in lines if ln.bottom <= foot[0].top + 1), default=None)
            opens = []
            for k, ln in enumerate(foot):
                if reach is not None and ln.top - reach >= clear and len(foot) - k >= 2:
                    opens.append(k)
                reach = ln.bottom if reach is None else max(reach, ln.bottom)
            if opens:
                foot, spaced = foot[opens[-1]:], True
        foot, split = self._split_rows(foot, middle, gutter, spaced)
        centre = lambda ln: (ln.x0 + ln.x1) / 2  # noqa: E731
        right_col = [ln for ln in foot if centre(ln) > middle + gutter]
        left_col = [ln for ln in foot if centre(ln) < middle - gutter]
        if not any(lft.top < rgt.bottom and rgt.top < lft.bottom
                   for rgt in right_col for lft in left_col):
            return lines
        half = statistics.median(ln.height for ln in right_col) / 2
        top = min(ln.top for ln in right_col) - half
        left_col = [ln for ln in left_col if ln.top >= top]
        ids = {id(ln) for ln in left_col + right_col}
        rest = sorted([ln for ln in lines if id(ln) not in split]
                      + [ln for ln in foot if ln not in lines], key=lambda ln: (ln.top, ln.x0))
        before = [ln for ln in rest if id(ln) not in ids and ln.top < top]
        after = [ln for ln in rest if id(ln) not in ids and ln.top >= top]
        return before + _rows(left_col) + _rows(right_col) + after

    def _split_rows(self, foot: list[Line], middle: float, gutter: float,
                    spaced: bool) -> tuple[list[Line], set[int]]:
        """Each note line with words both sides of the middle, cut where the right column
        starts; every other line as it is. And the ids of the lines cut."""
        def words(ln):
            texts = ln.text.split(" ")
            return list(zip(texts, ln.edges, ln.spans or [(ln.top, ln.bottom)] * len(texts))) \
                if len(texts) == len(ln.edges) else []
        tol = gutter / 4
        rows = [ws for ws in map(words, foot) if ws and ws[0][1][0] < middle - gutter]
        if not rows:
            return foot, set()
        # Its lines that open a note are indented, as the left column's are.
        lefts = [ln.x0 for ln in foot if ln.x0 < middle - gutter]
        indent = min(max(lefts) - min(lefts), 1.5 * gutter) if lefts else 0.0
        firsts = [next((e[0] for _, e, _ in ws[1:] if e[0] >= middle), None) for ws in rows]
        starts = [[x] for x in firsts if x is not None and x <= middle + 3 * gutter]
        # The right column's start: the leftmost of the rows' first word starts right of
        # the middle that most rows share, at the column's edge or a note's indent after it. A row with
        # words both sides of the middle is cut only on a page where it is shared so.
        need = max(1 if spaced else 2, math.ceil(0.6 * len(starts)))
        start = next((v for v in sorted({x for xs in starts for x in xs})
                      if sum(any(abs(x - v) <= tol or abs(x - v - indent) <= tol for x in xs)
                             for xs in starts) >= need), None)
        if start is None:
            return foot, set()
        cut = start - tol
        out: list[Line] = []
        split: set[int] = set()
        for ln in foot:
            ws = words(ln)
            k = None
            if ws and ws[0][1][0] < middle - gutter:
                k = next((i for i, (_, e, _) in enumerate(ws) if i and e[0] >= cut), None)
            if k is None:
                out.append(ln)
                continue
            out += [_piece(ln, ws[:k]), _piece(ln, ws[k:])]
            split.add(id(ln))
        return out, split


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
