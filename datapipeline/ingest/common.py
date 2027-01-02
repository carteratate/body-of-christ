from __future__ import annotations
import bisect
import re
from copy import deepcopy
from xml.etree.ElementTree import tostring as et_tostring  # serialization only — no parsing
import defusedxml.ElementTree as ET  # safe parsing: blocks XXE and billion-laughs attacks

from ingest import print_wording


def _strip_tags(text: str) -> str:
    """Remove XML/HTML tags and collapse whitespace."""
    text = re.sub(r"<[^>]+>", "", text)
    text = re.sub(r"&amp;", "&", text)
    text = re.sub(r"&lt;", "<", text)
    text = re.sub(r"&gt;", ">", text)
    text = re.sub(r"&[a-zA-Z]+;", " ", text)
    return " ".join(text.split())


_NOTE_MARK = "\u2063"   # INVISIBLE SEPARATOR: where a removed note stood, while counting


def _drop_notes(elem, mark: str, texts: list[str] | None = None) -> int:
    """Remove elem's <note> descendants in place, keeping each one's tail and leaving
    `mark` where it stood. Returns how many were removed (a note's own notes are not
    counted again); `texts`, when given, gets each removed note's text in order."""
    removed = 0
    for child in list(elem):
        if child.tag != "note":
            removed += _drop_notes(child, mark, texts)
            continue
        kept = mark + (child.tail or "")
        if texts is not None:
            child.tail = None
            texts.append(_strip_tags(et_tostring(child, encoding="unicode", method="xml")))
        k = list(elem).index(child)
        if k == 0:
            elem.text = (elem.text or "") + kept
        else:
            prev = elem[k - 1]
            prev.tail = (prev.tail or "") + kept
        elem.remove(child)
        removed += 1
    return removed


def _without_notes(elem, mark: str = "", texts: list[str] | None = None):
    """A copy of elem with every <note> removed and its tail kept, so the text around a
    translator's footnote closes up. ThML prints ANF and NPNF footnotes as <note>
    elements inside the paragraph; they are editor material under rule G (1.10b),
    except the scripture references kept as footnotes (`ingest.scripture_notes`)."""
    copy = deepcopy(elem)
    _drop_notes(copy, mark, texts)
    return copy


def _block_text(elem, mark: str = "", texts: list[str] | None = None) -> str:
    """One <p> or <verse> block as read for a passage, without notes. A verse block's
    <l> lines are joined with a line break; anything else is one run of text. The removal
    registry names this rule by its old name, `common._p_text_without_notes`."""
    elem = _without_notes(elem, mark, texts)
    if elem.tag != "verse":
        return _strip_tags(et_tostring(elem, encoding="unicode", method="xml"))
    lines = [_strip_tags(et_tostring(line, encoding="unicode", method="xml"))
             for line in elem.iter("l")]
    return "\n".join(line for line in lines if line)


def _unmark(text: str) -> tuple[str, list[int]]:
    """Text read with `_NOTE_MARK`s, without them, and the offset of each. A mark between
    two spaces takes one with it, so the result is the text read with no mark."""
    out: list[str] = []
    offsets: list[int] = []
    skip_space = False
    for k, c in enumerate(text):
        if c == _NOTE_MARK:
            offsets.append(len(out))
            nxt = text[k + 1] if k + 1 < len(text) else ""
            skip_space = (not out or out[-1] in " \n") and nxt == " "
            continue
        if skip_space:
            skip_space = False
            if c == " ":
                continue
        out.append(c)
    joined = "".join(out)
    lead = len(joined) - len(joined.lstrip())
    stripped = joined.strip()
    return stripped, [min(max(0, at - lead), len(stripped)) for at in offsets]


BLOCK_TAGS = ("p", "verse")


def _blocks(elem):
    """elem's <p> and <verse> blocks at any depth, in document order, never inside a
    note (a note holds its own <p>s) and never a block inside another block."""
    for child in elem:
        if child.tag in BLOCK_TAGS:
            yield child
        elif child.tag != "note":
            yield from _blocks(child)


def _extract_p_text(elem) -> str:
    """Concatenate text from all <p> and <verse> blocks of elem (recursive), without
    notes."""
    parts = [t for t in (_block_text(b) for b in _blocks(elem)) if t]
    return "\n\n".join(parts)


def direct_blocks(elem) -> list:
    """elem's DIRECT <p> and <verse> children, in document order."""
    return [child for child in elem if child.tag in BLOCK_TAGS]


def paragraph_locator(pid: str, div: str) -> str:
    """A paragraph's id without its div's id in front (`ii.iii-p5` in div `ii.iii` is `p5`)."""
    return pid[len(div) + 1:] if div and pid.startswith(div + "-") else pid


def block_locator(block, div: str, k: int) -> str:
    """A block's name in its div: its id's locator, or `n<k>`, its ordinal among the div's
    blocks. Anchors and the editors' marks both name blocks so."""
    return paragraph_locator(block.get("id") or "", div) or f"n{k}"


def direct_blocks_text(elem, edit=None) -> tuple[str, list[tuple[int, str]]]:
    """The text of elem's direct <p> and <verse> children only, without notes (a book div
    with paragraphs of its own must not repeat its chapters' text), and each removed note
    as (the offset in that text where it stood, its text), so a passage cut from it can
    count the notes it lost (`editor_note_count`) and keep the scripture references as
    footnotes.

    `edit(block, text, notes)`, when given, edits each block's text as read with its
    note marks and returns it with the notes it keeps; an empty text drops the block
    (rule G, `ingest.editorial.ChapterEdit`)."""
    parts: list[str] = []
    notes: list[tuple[int, str]] = []
    at = 0
    for block in direct_blocks(elem):
        texts: list[str] = []
        marked = _block_text(block, _NOTE_MARK, texts)
        if edit is not None:
            marked, texts = edit(block, marked, texts)
        text, marks = _unmark(marked)
        if len(marks) != len(texts):
            raise ValueError(f"{block.get('id')}: a note outside the block's text lines")
        if not text:
            continue
        if parts:
            at += 2
        notes += [(at + m, t) for m, t in zip(marks, texts)]
        parts.append(text)
        at += len(text)
    return "\n\n".join(parts), notes


def direct_text_with_notes(elem) -> str:
    """The DIRECT <p> children's text with their notes left in: what the adapters read
    before 1.10b. Only the minimum chapter length is measured on it, so the same divs
    are chapters as before, and stripping notes never drops a short chapter."""
    parts = [_strip_tags(et_tostring(c, encoding="unicode", method="xml"))
             for c in elem if c.tag == "p"]
    return "\n\n".join(t for t in parts if t)


_DISPLAY_TRAILING_CLOSERS = frozenset('"\'\u2019\u201d')
DISPLAY_PASSAGE_MAX_OVERSHOOT = 500


def _display_terminal_char(text: str, position: int) -> str:
    """Return the punctuation before any closing quote or numeric footnote."""
    cursor = position - 1
    while cursor >= 0:
        char = text[cursor]
        if char.isspace():
            cursor -= 1
            continue
        if char in _DISPLAY_TRAILING_CLOSERS:
            cursor -= 1
            continue
        if char in ")]":
            opener = "(" if char == ")" else "["
            note_cursor = cursor - 1
            while note_cursor >= 0 and text[note_cursor].isdigit():
                note_cursor -= 1
            if note_cursor < cursor - 1 and note_cursor >= 0 and text[note_cursor] == opener:
                cursor = note_cursor - 1
                continue
            cursor -= 1
            continue
        return char
    return ""


def _display_starts_sentence(text: str, position: int, separator: str) -> bool:
    """Distinguish a sentence break from a period inside a citation or abbreviation."""
    cursor = position + len(separator)
    opening = frozenset('"\'([\u2018\u201c')
    while cursor < len(text) and text[cursor] in opening:
        cursor += 1
    return cursor >= len(text) or text[cursor].isupper() or text[cursor].isdigit()


def _display_break_kind(text: str, position: int, separator: str) -> int:
    """Rank a whitespace boundary by how natural it is to a reader."""
    terminal = _display_terminal_char(text, position)
    starts_sentence = _display_starts_sentence(text, position, separator)
    if (separator.count("\n") >= 2 and starts_sentence
            and terminal in ".!?;:"):
        return 0
    if terminal in ".!?" and starts_sentence:
        return 1
    if terminal in ";:":
        return 2
    if terminal == ",":
        return 3
    return 4


def _choose_display_break(text: str, start: int, lower: int,
                          hard_upper: int, soft_upper: int) -> int:
    """Choose the strongest readable break without creating a small piece."""
    boundaries = []
    for match in re.finditer(r"\s+", text[start:soft_upper + 1]):
        position = start + match.start()
        if lower <= position <= soft_upper:
            boundaries.append(
                (position, _display_break_kind(text, position, match.group(0)))
            )
    if not boundaries:
        # Only an individual token longer than the cap reaches this path.
        return hard_upper

    # A nearby paragraph, sentence, or semicolon may exceed the target slightly because
    # preserving that structure reads better than an arbitrary cut. Weak comma and
    # whitespace fallbacks remain inside the configured target.
    structural = [boundary for boundary in boundaries if boundary[1] <= 2]
    if structural:
        return min(structural, key=lambda boundary: (boundary[1], -boundary[0]))[0]
    fallback = [boundary for boundary in boundaries if boundary[0] <= hard_upper]
    if fallback:
        return min(fallback, key=lambda boundary: (boundary[1], -boundary[0]))[0]
    return hard_upper


def split_display_passage(text: str, max_chars: int,
                          keep: list[tuple[int, int]] | None = None) -> list[str]:
    """Split one meaningful source passage into complete, readable display pieces.

    The caller supplies a passage chosen from source structure, such as a canon,
    pericope, numbered paragraph, chapter, or Summa article role. This function owns
    only the size cap. It keeps every word exactly once, reserves enough text for a
    useful final piece, prefers paragraph and sentence boundaries, and falls back
    through clause punctuation to whitespace.

    A structural boundary may exceed ``max_chars`` by at most 500 characters. A single
    token longer than ``max_chars`` is the sole case where a word can be cut.

    ``keep`` lists ``(start, end)`` spans of the stripped text that no cut may fall
    inside, in order and none longer than ``max_chars`` (the whole verses or paragraphs
    of ``ingest.pieces.pack_units``, 1.10c). A cut chosen inside one moves to the
    span's start, or, where the piece opens with the span, to its end.
    """
    if max_chars <= 0:
        raise ValueError("max_chars must be positive")
    text = text.strip()
    if not text or len(text) <= max_chars:
        return [text] if text else []
    kept = sorted(keep or [])

    pieces: list[str] = []
    start = 0
    min_split_piece = max(1, max_chars // 4)
    while len(text) - start > max_chars:
        lower = start + min_split_piece
        # Leave enough text for a useful final display passage. Because the minimum is
        # one quarter of the maximum, any larger remainder can also be partitioned into
        # pieces within the same range.
        hard_upper = min(start + max_chars, len(text) - min_split_piece)
        soft_upper = min(
            start + max_chars + DISPLAY_PASSAGE_MAX_OVERSHOOT,
            len(text) - min_split_piece,
        )
        end = _choose_display_break(text, start, lower, hard_upper, soft_upper)
        k = bisect.bisect_right(kept, (end, len(text))) - 1
        if k >= 0 and kept[k][0] < end < kept[k][1]:
            end = kept[k][0] if kept[k][0] > start else kept[k][1]
        piece = text[start:end].strip()
        if piece:
            pieces.append(piece)
        start = end
        while start < len(text) and text[start].isspace():
            start += 1

    tail = text[start:].strip()
    if tail:
        pieces.append(tail)
    return pieces


_SKIP_TITLES: frozenset[str] = frozenset({
    "title page", "contents", "table of contents", "preface",
    "editor's preface", "introductory notice", "introductory note",
    "elucidations", "indexes",
})


def _build_parent_map(root) -> dict:
    """Return {child: parent} for every element in the tree."""
    parent_map: dict = {}
    for parent in root.iter():
        for child in parent:
            parent_map[child] = parent
    return parent_map


_SKIP_WORK_TITLES = _SKIP_TITLES | frozenset({
    "introductory notice", "introductory notice.", "title pages", "title pages.",
    "subject index", "subject indexes", "appendix", "indexes.", "errata",
})


def _cf_skippable(title: str) -> bool:
    """True for ThML div titles that are front-matter, not a work/father/chapter."""
    t = (title or "").strip().lower()
    if t in _SKIP_WORK_TITLES:
        return True
    return t.startswith("introductory note") or t.startswith("introductory notice")


# "Book I", "Book 3", and the ordinals Cur Deus Homo spells out ("Book First", 1.9).
_BOOK_RE = re.compile(r"^\s*Book\s+([IVXLCDM0-9]+|First|Second|Third|Fourth|Fifth|Sixth"
                      r"|Seventh|Eighth|Ninth|Tenth)\b", re.IGNORECASE)


def _has_direct_p(elem) -> bool:
    return any(child.tag == "p" for child in elem)


def _book_label(elem) -> str | None:
    """Return a clean book label ('Book I') if elem is a book division, else None.

    ThML marks books via type="Book" and carries the readable label in shorttitle
    ('Book I'); the title attribute is a long descriptive sentence.
    """
    if (elem.get("type") or "").strip().lower() == "book":
        st = (elem.get("shorttitle") or "").strip()
        if st:
            return st
        n = (elem.get("n") or "").strip()
        return f"Book {n.upper()}" if n else "Book"
    for attr in ("shorttitle", "title"):
        v = (elem.get(attr) or "").strip()
        if _BOOK_RE.match(v):
            return v
    return None


def iter_chapters(work_root, parent_map, skip=None, front_matter=_cf_skippable):
    """Yield (book_label|None, chapter_elem) for the content-bearing divs under
    work_root, at whatever depth they occur (work→chapter or work→book→chapter).
    A chapter is any div with direct <p> children; its book is the nearest ancestor
    book division. Chapters under skippable front-matter ancestors (`front_matter`, by
    title) are omitted, and so are chapters `skip(div)` accepts, or under a div it
    accepts (rule G's editorial divs, `ingest.editorial.Editor.skip`).
    """
    def skippable(div) -> bool:
        return front_matter(div.get("title") or "") or (skip is not None and skip(div))

    for elem in work_root.iter():
        tag = elem.tag
        if elem is work_root or not (isinstance(tag, str) and tag.startswith("div")):
            continue
        if not _has_direct_p(elem):
            continue
        skipped = skippable(elem)
        book = None
        cur = parent_map.get(elem)
        while not skipped and cur is not None and cur is not work_root:
            if skippable(cur):
                skipped = True
                break
            if book is None:
                book = _book_label(cur)
            cur = parent_map.get(cur)
        if skipped:
            continue
        yield book, elem


def read_thml(path: str, errors: str = "replace"):
    """A ThML file's root element, without its DOCTYPE. `errors` says what a byte that is
    not UTF-8 does: "replace" reads on, "strict" stops the build. The slips of a website's copy
    are put right from the printed edition here (`print_wording`)."""
    with open(path, encoding="utf-8", errors=errors) as f:
        text = print_wording.correct(f.read(), print_wording.fixes_for(path), path)
    return ET.fromstring(re.sub(r"<!DOCTYPE[^>]*(?:>|\[.*?\]>)", "", text, flags=re.DOTALL))
