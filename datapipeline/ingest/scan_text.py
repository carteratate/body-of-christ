"""What the adapters of single scanned books share (corpus-cleanup 5.6c): reading a frozen
OCR text's paragraphs, taking its note calls off, closing up its spacing, packing a
section into passages, and building the document."""
from __future__ import annotations

import re
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field

from headings import EPIGRAPH, mark, paragraphs, with_headings
from identity import anchor as make_anchor
from ingest.common import split_display_passage
from ingest.pieces import piece_anchors, piece_reference
from ingest.thml_doc import _clip as clip_label
from model import Document, Passage
from normalize.text import clean_text
from ocr.label import label_passage
from registry import ANCHOR_SCHEME, resolve_document_id

MAX_CHARS = 3500

# Note calls printed as marks (and the OCR's "^", "<", "{", "|" for them).
MARKS = re.compile(r"\s?[*†‡§¶‖^<>{}|¢]+")
# A note call: figures set close after a word or its punctuation ("world,1").
_CALL = re.compile(r"(?<=[A-Za-z.,;:!?'’\"”)\]])\d{1,2}(?=[\s.,;:!?'’\"”)\]]|$)")
# One set off by spaces after a word, as the OCR leaves them ("the Curia 1 and"). A figure
# before a comma and a figure is a number: "more than 5,000 Brethren".
LONE_CALL = re.compile(r"(?<=\S) \d{1,2}(?=[\s.;:!?]|,(?!\d)|$)")


def drop_mark(m: re.Match) -> str:
    """A call mark goes; one standing between a space and the next word leaves the space
    ("him.’ ††‘Be not afraid")."""
    after = m.string[m.end():m.end() + 1]
    return " " if m.group()[:1].isspace() and after and not after.isspace() else ""


def strip_calls(text: str, lone: bool = False) -> str:
    """The note calls off, figures and marks. `lone` also takes a figure standing alone after
    a word, for a book whose text writes its numbers in words."""
    text = _CALL.sub("", text)
    if lone:
        text = LONE_CALL.sub("", text)
    return re.sub(r"[ ]{2,}", " ", MARKS.sub(drop_mark, text)).strip()


def close_marks(text: str, quote: str, nested: bool = False) -> str:
    """One kind of quotation mark closed up to the words it encloses, read in order through
    the paragraph. A mark glued to the word after it (or after a dash or bracket) opens; one
    glued to the word before it (or before a dash or closing bracket), or standing before a
    stop, closes; a mark inside a word is an apostrophe. A mark the OCR set off by spaces on
    both sides opens after a colon or when no quotation is open, and otherwise closes. Pairing
    marks in turn would flip them where one quotation sits inside another. `nested` counts a
    mark of the other kind beside it as a space ('utter.'" , ' "eye')."""
    other = ("'" if quote == '"' else '"') if nested else ""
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
        loose_before = before in " —([\n" + other or i == 0
        loose_after = after in " —)\n" + other or i + 1 == len(text)
        if not loose_before and not loose_after:
            opens = None                                  # inside a word: an apostrophe
        elif loose_before and not loose_after:
            opens = after not in ",.;:?!)"
        elif not loose_before:
            opens = False
        else:                                             # set off by spaces on both sides
            prev = "".join(out).rstrip(" ")[-1:]
            nxt = text[i + 1:].lstrip(" ")[:1]
            # After a colon (unless it closes an open quotation before a small letter: "unto
            # him: " of which faith"), or a comma or semicolon before a capital ("the
            # apostle; " If I should"), it opens, as it does where no quotation is open.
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


def close_up(text: str) -> str:
    """The print's spacing: a dash closed up, and double then single straight quotation marks
    closed up to the words they enclose (`close_marks`)."""
    text = re.sub(r"[ ]*—[ ]*", "—", text)
    return close_marks(close_marks(text, '"'), "'")


def close_up_curly(text: str) -> str:
    """The print's spacing: a dash closed up, and each curly quotation mark closed up to the
    words it encloses."""
    text = re.sub(r"[ ]*—[ ]*", "—", text)
    text = re.sub(r"([“‘])[ ]+", r"\1", text)
    text = re.sub(r"[ ]+”", "”", text)
    # A closing single mark before punctuation or a space; an apostrophe opening a word
    # ("’tis") keeps its space.
    return re.sub(r"[ ]+’(?=[\s;,.:!?”]|$)", "’", text)


@dataclass
class Para:
    text: str
    pages: list[str]
    source: str                                    # the checked passage it opens in
    also: list[str] = field(default_factory=list)  # the passages it runs on into

    def from_passage(self, passage_id: str) -> bool:
        return passage_id == self.source or passage_id in self.also


@dataclass
class Section:
    key: str
    label: str
    short: str
    paragraphs: list[str] = field(default_factory=list)
    heads: dict[str, int | str] = field(default_factory=dict)   # a heading's text: its level
    pages: list[str] = field(default_factory=list)

    def add(self, para: Para, text: str, level: int | str | None = None) -> None:
        self.paragraphs.append(text)
        if level:
            self.heads[text] = level
        for page in para.pages:
            if page and page not in self.pages:
                self.pages.append(page)


def join(paragraph: str, rest: str, hyphenated: frozenset[str] = frozenset()) -> str:
    """A paragraph and its continuation in the next passage; a word the printer broke across
    them ("con-" / "descension") is joined whole, unless it is one of `hyphenated`, the words
    a book prints with a hyphen ("death-bed", in small letters)."""
    m = re.search(r"([^\W\d_]+)-$", paragraph)
    if m and (rest[:1].islower() or m.group(1)[-1].isupper() and rest[:2].isupper()):
        word = m.group() + re.match(r"\w*", rest).group()
        return paragraph + rest if word.lower() in hyphenated else paragraph[:-1] + rest
    return f"{paragraph} {rest}"


def read_paragraphs(data: dict, hyphenated: frozenset[str] = frozenset()) -> list[Para]:
    """The work's paragraphs in order; a passage that opens inside the paragraph before it
    (`continues`) is joined to it. A passage left empty has none."""
    out: list[Para] = []
    for p in data["passages"]:
        for k, q in enumerate(t.strip() for t in p["text"].split("\n\n")):
            if not q:
                continue
            if k == 0 and p.get("continues") and out:
                out[-1].text = join(out[-1].text, q, hyphenated)
                out[-1].also.append(p["id"])
                out[-1].pages += [pg for pg in p["pages"] if pg not in out[-1].pages]
                continue
            out.append(Para(q, list(p["pages"]), p["id"]))
    return out


def pack(paragraphs: list[str], heads: frozenset[str] = frozenset()) -> list[tuple[int, str]]:
    """(first paragraph, text) of each piece: paragraphs packed up to `MAX_CHARS`, a longer
    one cut on its own; headings never stand alone: those ending a piece go on with the text
    under them."""
    out: list[tuple[int, str]] = []
    current: list[str] = []
    first = 0
    for i, para in enumerate(paragraphs):
        if current and len("\n\n".join(current + [para])) > MAX_CHARS:
            held = []
            while current and current[-1] in heads:
                held.insert(0, current.pop())
            if current:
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


def build_scan_document(sections: Iterable[Section], data: dict, *, source: str, scan: str,
                        slug: str, title: str, author: str, year: int, source_line: str,
                        source_key: str, genre: str, date_display: str | None = None,
                        is_label: Callable[[Section, str, int], bool] = lambda *_: False,
                        ) -> Document:
    """The document of a book read into `sections` from the frozen text `data`. `is_label`
    says whether a section's heading, given its text and level, repeats the chapter label
    (H8)."""
    did = resolve_document_id(source, source_key, (source, slug))
    passages: list[Passage] = []
    for section in sections:
        chapter_key = make_anchor(slug, *section.key.split("/"))
        heads = {clean_text(t).strip(): level for t, level in section.heads.items()}
        pieces = pack(section.paragraphs, frozenset(section.heads))
        anchors = piece_anchors(chapter_key, pieces)
        label = clip_label(section.label)
        for k, (anchor, (_, body)) in enumerate(zip(anchors, pieces), 1):
            content = "\n\n".join(clean_text(q) for q in body.split("\n\n"))
            marks = [mark(a, b, role=EPIGRAPH) if heads[content[a:b]] == EPIGRAPH
                     else mark(a, b, level=heads[content[a:b]],
                               chapter_title=is_label(section, content[a:b],
                                                      heads[content[a:b]]))
                     for a, b in paragraphs(content) if content[a:b] in heads]
            passage = Passage(
                content=content,
                reference=piece_reference(f"{title}, {section.short}", None, None, k,
                                          len(pieces)),
                anchor=anchor, chapter_key=chapter_key, chapter_label=label,
                position=len(passages), unit_label=None,
                metadata=with_headings({"pages": section.pages}, marks))
            passages.append(label_passage(passage, data["metadata"]["scan_id"]))
    return Document(
        id=did, collection=source, title=title, author=author, year=year,
        metadata={"source": source_line, "source_key": source_key,
                  # The scan lies in `sources/theologians/`, beside this source key's folder.
                  "source_file": f"../theologians/{scan}/",
                  "url": f"https://archive.org/details/{scan}",
                  "genre": genre, "anchor_scheme": ANCHOR_SCHEME},
        passages=passages, date_display=date_display)


def traced_view(trace: list[tuple[Para, str, str]], passage_id: str) -> list[tuple[str, str]]:
    """A checked passage as the build sets it, for the check page (1.2f): what an adapter's
    `sections` made of its paragraphs."""
    return [(clean_text(text), role) for para, text, role in trace
            if para.from_passage(passage_id)]
