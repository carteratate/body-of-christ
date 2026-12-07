"""Project Gutenberg plain-text works (corpus cleanup 5.6b, #207), read into the element
tree `ingest.thml_doc.make_doc` builds documents from.

A Gutenberg file holds the book between its `*** START OF … ***` and `*** END OF … ***`
lines, with Project Gutenberg's header before and its licence after; both go. The text
is paragraphs separated by blank lines, a paragraph's lines wrapped, italics marked
`_thus_`. A book prints its notes in one of three ways, which a work's `NoteStyle`
names: together after the text under a heading of their own ("FOOTNOTES", "NOTES:"),
perhaps with an index after them; in a block under such a heading after each chapter
(Newman's Development); or each as a paragraph of its own just after the paragraph that
calls it (Newman's Apologia). A note may run on into a second paragraph. Each note is
matched to its caller by its label, in reading order, so numbering that restarts is
matched rightly and a bracketed or list number that calls no note is left as it is.

`read_root` returns a `<ThML>` root holding one `<div1 id="text">` of `<p id="p<k>">`
paragraphs in order (k counts the book's paragraphs from 1, its notes and their headings
not counted), each note put back as a `<note>` at its caller, as a ThML file holds them,
so rule G removes and counts it the same way. An adapter's chapter plan then moves the
paragraphs into chapter divs (`ingest.theologians`).
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from xml.etree.ElementTree import Element

START = re.compile(r"^\*\*\* ?START OF TH(?:E|IS) PROJECT GUTENBERG EBOOK.*\*\*\* *$", re.M)
END = re.compile(r"^\*\*\* ?END OF TH(?:E|IS) PROJECT GUTENBERG EBOOK.*\*\*\* *$", re.M)
CALLER = re.compile(r"\[(\d+)\]")
# "[1] Mater quidem …" (the Glories of Mary) or "[1: Gal. i, 10; …]" (Brother Lawrence).
NOTE = re.compile(r"^\[(\d+)(?:\]\s*|:\s*)(.*?)\]?$", re.S)
INDEX = re.compile(r"^INDEX\.?$")
ILLUSTRATION = re.compile(r"^\[Illustration\b.*\]$", re.S)
ITALIC = re.compile(r"_([^_]+)_")
ALL_ITALIC = re.compile(r"^_[^_]+_\.?$")


def book_text(raw: str) -> str:
    """The book: what stands between the START and END lines."""
    start, end = START.search(raw), END.search(raw)
    if not start or not end:
        raise ValueError("no Project Gutenberg START and END lines")
    return raw[start.end():end.start()]


# A line's number in the right margin ("… my brow,                10"), after its text.
LINE_NUMBER = re.compile(r"(?<=\S)\s{2,}\d+$")
# In a book read as verse after a heading, a line's number in the margin, set off by one
# space or more ("But Harry--in his hands he has flung 35"); a year ends no such line
# ("drowned between midnight and morning of Dec. 7th. 1875").
MARGIN_NUMBER = re.compile(r"(?<=[^\d\s])\s+\d{1,3}$")
VERSE_INDENT = "    "
_HYPHEN_END = re.compile(r"[^\W\d_]-$")


def _joined(block: str) -> str:
    """A paragraph's wrapped lines as one line (`paragraphs`)."""
    out = ""
    for line in (line.strip() for line in block.splitlines()):
        if line:
            out += ("" if not out or _HYPHEN_END.search(out) else " ") + line
    return out


def paragraphs(text: str, verse: bool | str = False) -> list[tuple[str, bool]]:
    """The text's paragraphs, each on one line (its wrapped lines joined by a space, or
    with none after a line that ends in a word's hyphen: a transcriber wraps a compound
    there, "self-" over "knowledge"), italic marks and illustrations' captions out, each
    with whether it was set in italics throughout. With `verse` (a poem: 5.6b's Dream of
    Gerontius), the line numbers printed in the margin go, and a block whose every line is
    indented is verse: its lines are kept, joined by a line break. With `verse` the text of
    a heading (a book of short poems set flush or barely indented: 5.6b's Hopkins), every
    block after that heading of two lines or more that is not in italics (a poem's title)
    is verse, however it is indented."""
    out = []
    from_here = False
    for block in re.split(r"\n[ \t]*\n", text):
        lines = [line for line in block.splitlines() if line.strip()]
        if isinstance(verse, str):
            joined = _joined("\n".join(lines))
            # A title's italics may run on into the next block ("_12" "The Windhover:"
            # over "to Christ our Lord_"): a block with an italic mark unpaired is no verse.
            if from_here and len(lines) > 1 and joined.count("_") % 2 == 0 \
                    and not ALL_ITALIC.match(joined):
                # A row of dots marking a gap in a fragment is no line of the poem.
                # Spaced dots in a line (". . . when the cry within", "voluminous, . .")
                # are an ellipsis, which the cleaner would otherwise join to the line
                # before or close up into two stops.
                para = "\n".join(re.sub(r"\.(?: \.)+", "…",
                                         MARGIN_NUMBER.sub("", line.strip()))
                                  for line in lines if not re.fullmatch(r"[.\s]+", line))
                out.append((ITALIC.sub(r"\1", para), False))
                continue
            from_here = from_here or ITALIC.sub(r"\1", joined) == verse
        if verse is True:
            lines = [LINE_NUMBER.sub("", line) for line in lines]
        if verse is True and lines and all(line.startswith(VERSE_INDENT) for line in lines):
            para = "\n".join(line.strip() for line in lines)
            out.append((ITALIC.sub(r"\1", para), False))
            continue
        para = _joined("\n".join(lines))
        if not para or ILLUSTRATION.match(para):
            continue
        # An italic mark left alone at a paragraph's edge: the transcriber's italics run
        # across a blank line (Hopkins's "_36 The Leaden Echo …" over "(Maidens' song …)_").
        out.append((re.sub(r"^_(?=\S)|(?<=\S)_$", "", ITALIC.sub(r"\1", para)),
                    bool(ALL_ITALIC.match(para))))
    return out


@dataclass(frozen=True)
class NoteStyle:
    """How a book prints its notes. `caller` finds a call in the text and `note` a note
    paragraph, each with the label as group 1 (`note` has the text as group 2). With
    `heading`, the notes stand under that heading: once after the text (ended by `end`,
    the rest of the book left out) or, with `repeated`, after each chapter, each block
    ended by a heading in capitals. With `inline`, any paragraph `note` matches is one.
    `marks` finds a transcriber's mark the book does not print, which leaves each of the
    book's paragraphs (Balmes's "[n]" pointing to his notes, which are chapters)."""
    caller: re.Pattern = CALLER
    note: re.Pattern = NOTE
    heading: str | None = None
    repeated: bool = False
    inline: bool = False
    end: re.Pattern = INDEX
    # The paragraph where the work read ends, the rest of the book unread: a volume of
    # several works of which one is built (5.6b's Turks, before Historical Sketches I's
    # Cicero).
    stop: str | None = None
    marks: re.Pattern | None = None


def _caps_line(text: str) -> bool:
    letters = [c for c in text if c.isalpha()]
    return bool(letters) and all(c.isupper() for c in letters)


def split_notes(paras: list[tuple[str, bool]], style: NoteStyle | str | None
                ) -> tuple[list[tuple[str, bool]], list[tuple[str, str, int]]]:
    """The book's own paragraphs, and its notes as (label, text, place), place being the
    number of the book's paragraphs before the note. Without a style, all paragraphs
    and no notes."""
    if isinstance(style, str):
        style = NoteStyle(heading=style)
    if style is None:
        return paras, []
    body: list[tuple[str, bool]] = []
    notes: list[tuple[str, str, int]] = []
    if style.stop is not None:
        paras = paras[:[text for text, _ in paras].index(style.stop)]
    texts = [text for text, _ in paras]
    k = 0
    while k < len(paras):
        text = texts[k]
        if style.inline and (m := style.note.match(text)):
            notes.append((m.group(1), m.group(2).strip(), len(body)))
            k += 1
            continue
        if style.heading is not None and text == style.heading:
            k += 1
            while k < len(paras):
                text = texts[k]
                if style.end.match(text) or (style.repeated and _caps_line(text)):
                    break
                m = style.note.match(text)
                if m:
                    notes.append((m.group(1), m.group(2).strip(), len(body)))
                elif notes:
                    label, prior, place = notes[-1]
                    notes[-1] = (label, prior + " " + text, place)  # its second paragraph
                k += 1
            if not style.repeated:
                break                     # the rest (an index) is left out
            continue
        body.append((style.marks.sub("", text), paras[k][1]) if style.marks else paras[k])
        k += 1
    return body, notes


def match_notes(texts: list[str], notes: list[tuple[str, str, int]], style: NoteStyle
                ) -> dict[tuple[int, int], tuple[str, int, str]]:
    """Each note's caller, as (paragraph index, offset of the call) -> (the note's text,
    the call's end, its label):
    for each note in order, the first call with its label after the last one matched and
    in a paragraph before the note. A note with no caller is an error."""
    calls = [(k, m.start(), m.end(), m.group(1)) for k, text in enumerate(texts)
             for m in style.caller.finditer(text)]
    out: dict[tuple[int, int], tuple[str, int, str]] = {}
    i = 0
    for label, text, place in notes:
        j = next((j for j in range(i, len(calls))
                  if calls[j][3] == label and calls[j][0] < place), None)
        if j is None:
            raise ValueError(f"note {label!r} ({text[:40]!r}) has no caller")
        k, start, end, _ = calls[j]
        out[(k, start)] = (text, end, label)
        i = j + 1
    return out


def wikisource_page(raw: str) -> list[tuple[str, bool]]:
    """A Wikisource "Page:" transcription of a page of verse, as `paragraphs` gives a book:
    a poem's number alone is a paragraph, a stanza is verse (its lines joined by a line
    break). The page's header and footer (`<noinclude>`), images, the editor's row of dots
    (`{{separator}}`) and layout templates go; small capitals (`{{sc|Thee}}`) are set in
    capitals, as the Gutenberg texts set an opening word."""
    text = re.sub(r"<noinclude>.*?</noinclude>", "", raw, flags=re.S)
    text = re.sub(r"\{\{center\|1=\[\[Image:[^\]]*\]\]\}\}|\{\{separator\|\d+\}\}|\{\{nop\}\}",
                  "", text)
    text = re.sub(r"\{\{center\|\{\{larger\|([^}]*)\}\}\}\}", r"\1", text)
    text = re.sub(r"\{\{sc\|([^}]*)\}\}", lambda m: m.group(1).upper(), text)
    text = text.replace("{{block center|", "").replace("}}", "").replace("<br />", "")
    out = []
    for block in re.split(r"\n[ \t]*\n", text):
        lines = [line.strip() for line in block.splitlines() if line.strip()]
        if lines:
            out.append(("\n".join(lines), False))
    return out


def supplemented(paras: list[tuple[str, bool]],
                 supplement: tuple[tuple[str, ...], str] | None) -> list[tuple[str, bool]]:
    """`paras` with a supplement's paragraphs put in before the paragraph `before`, for
    `supplement` = (pages, before): text the transcription lacks, from Wikisource's
    proofread transcription of the same edition's scan, a page a file (5.6b's Hopkins
    Nos. 73 and 74; `wikisource_page`)."""
    if supplement is None:
        return paras
    pages, before = supplement
    added = []
    for page in pages:
        with open(page, encoding="utf-8") as f:
            added += wikisource_page(f.read())
    k = [text for text, _ in paras].index(before)
    return paras[:k] + added + paras[k:]


def read_root(path: str, style: NoteStyle | str | None, verse: bool | str = False,
              supplement: tuple[tuple[str, ...], str] | None = None) -> Element:
    with open(path, encoding="utf-8", newline="") as f:
        raw = f.read().replace("\r\n", "\n")
    if isinstance(style, str):
        style = NoteStyle(heading=style)
    paras, notes = split_notes(supplemented(paragraphs(book_text(raw), verse), supplement),
                               style)
    called = match_notes([text for text, _ in paras], notes, style) if style else {}
    root = Element("ThML")
    div = Element("div1", {"id": "text"})
    root.append(div)
    for k, (para, italic) in enumerate(paras):
        calls = sorted((start, end, text, label) for (pk, start), (text, end, label)
                       in called.items() if pk == k)
        if "\n" in para:
            # A verse block (`paragraphs(verse=True)`): one `<l>` a line, as ThML's.
            block = Element("verse", {"id": f"p{k + 1}"})
            at = 0
            for line in para.split("\n"):
                l_elem = Element("l")
                _fill(l_elem, line, [(s - at, e - at, t, n) for s, e, t, n in calls
                                     if at <= s < at + len(line)])
                block.append(l_elem)
                at += len(line) + 1
            div.append(block)
            continue
        # A paragraph set in italics throughout (a discourse's argument, a prayer's
        # subtitle) carries the class `italic`.
        p = Element("p", {"id": f"p{k + 1}", **({"class": "italic"} if italic else {})})
        _fill(p, para, calls)
        div.append(p)
    return root


def _fill(p: Element, text: str, calls: list[tuple[int, int, str, str]]) -> None:
    """Set the paragraph's text with each called note, (start, end, note text, label) of
    its call, as a `<note n="label">` there."""
    last = None
    pos = 0
    for start, end, note, label in calls:
        before = text[pos:start]
        if last is None:
            p.text = (p.text or "") + before
        else:
            last.tail = (last.tail or "") + before
        last = Element("note", {"n": label})
        last.text = note
        p.append(last)
        pos = end
    if last is None:
        p.text = text
    else:
        last.tail = text[pos:]
