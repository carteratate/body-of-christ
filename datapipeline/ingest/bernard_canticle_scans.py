"""St. Bernard's Sermons on the Canticle of Canticles read from the Mount Melleray translation
(Dublin: Browne and Nolan, 1920; corpus-cleanup 5.6c): one document from two volumes.

Each volume is read from 1.2f's frozen OCR text, `ocr/texts/<work>.json`, which its config
(`ocr/works/<work>.json`) cleans from the volume's Internet Archive scan. The page-foot notes,
the translator's among them, are left out (rule G): the clean-up keeps them apart, and the
marks that call them (*, †, ‡ and the OCR's readings of them) are taken off here
(`teresa_scans.strip_marks`). Every passage carries the scanned-text label (`ocr.label`).

A sermon opens "SERMON IV" (some with a full stop), then its title (italic in print), then,
in most, the verse of the Canticle it treats, set apart; each sermon is one section. The
number is a level-1 heading, the title a level-2 heading, the verse an epigraph (#445).
The book's title over each volume's first sermon is left out, as is what in
the second volume is not Bernard's: the letter of Eberwin of Steinfeld that the translator
prints before Sermon LXV (as the "Preface to Sermons LXV. and LXVI."), and the appendices after the last sermon. The second
volume ends in Sermon LXXXVI, which Bernard left unfinished.

The proofread text keeps the OCR's spacing about dashes and quotation marks, which the
print sets close: a dash is closed up ("Cedar—The"), and quotation marks to the words they
enclose, where it is plain which side that is (`_close_up`).
"""
from __future__ import annotations

import os
import re
import sys
from dataclasses import dataclass, field

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from headings import mark, paragraphs, with_headings  # noqa: E402
from identity import PIECE_MARK, anchor as make_anchor  # noqa: E402
from ingest.common import split_display_passage  # noqa: E402
from ingest.pieces import piece_reference  # noqa: E402
from ingest.teresa_scans import MAX_CHARS, roman, strip_marks  # noqa: E402
from ingest.thml_doc import _clip as clip_label  # noqa: E402
from model import Document, Passage  # noqa: E402
from normalize.text import clean_text  # noqa: E402
from ocr.fixes import read_text  # noqa: E402
from ocr.label import label_passage  # noqa: E402
from registry import ANCHOR_SCHEME, resolve_document_id  # noqa: E402

# Registered under `medieval` until 5.1b.4 renames it; published as `theologians`.
SOURCE = "medieval"
AUTHOR = "Bernard of Clairvaux"
EPIGRAPH = "epigraph"   # a `heads` value: the paragraph is marked as an epigraph


def _numeral(n: int) -> str:
    """A sermon's number as the book prints it (to LXXXVI)."""
    out = ""
    for value, letters in ((100, "C"), (90, "XC"), (50, "L"), (40, "XL"), (10, "X"), (9, "IX"),
                           (5, "V"), (4, "IV"), (1, "I")):
        while n >= value:
            out += letters
            n -= value
    return out


@dataclass(frozen=True)
class Work:
    works: tuple[str, ...]     # the OCR works, one per volume, in order
    scans: tuple[str, ...]     # their Internet Archive items
    slug: str
    title: str
    year: int
    genre: str
    sermons: int               # the last sermon printed
    source: str
    date_display: str | None = None


CANTICLE = Work(
    ("melleray-bernard-canticle-1", "melleray-bernard-canticle-2"),
    ("stbernardssermon01bern", "stbernardssermon02bern"),
    "sermons-on-the-canticle", "Sermons on the Canticle of Canticles", 1135, "sermon", 86,
    "A Priest of Mount Melleray, St. Bernard's Sermons on the Canticle of Canticles, 2 vols. "
    "(Dublin: Browne and Nolan, 1920), Internet Archive scans, OCR checked against the page "
    "images (1.2f)",
    date_display="1135 to 1153")
WORKS = (CANTICLE,)

_SERMON = re.compile(r"^SERMON ([IVXLC]+)\.?$")
# The book's title over each volume's first sermon: "ON THE CANTICLE OF CANTICLES." in vol. I,
# "ST. BERNARD'S SERMONS ON THE CANTICLE OF CANTICLES." in vol. II.
_BOOK_TITLE = re.compile(r"^(?:ST\. BERNARD'S SERMONS )?ON THE CANTICLE OF CANTICLES\.?$")
# Where a text not Bernard's opens: Eberwin of Steinfeld's letter, printed as the "PREFACE
# TO SERMONS LXV. AND LXVI.", which runs to Sermon LXV.
_OTHERS = re.compile(r"^PREFACE TO SERMONS LXV\. AND LXVI\.$")
# A verse set apart under a title: a paragraph that opens and closes with a quotation mark,
# where no closing mark (one after a stop or comma) is followed by anything but another
# quotation: one verse or several ("… doves. " Behold thou art fair, my Beloved …"; Sermons
# LXXX to LXXXIII set four).
_VERSE_EDGES = re.compile(r'^["“].*["”]$', re.S)
_CLOSED_THEN_TEXT = re.compile(r'[.,;:!?]["”]\s+[^"“\s]')


def _is_verse(text: str) -> bool:
    return (len(text) < 1000 and bool(_VERSE_EDGES.match(text))
            and not _CLOSED_THEN_TEXT.search(text))

# Words printed with a hyphen that the page broke at it ("pre-" / "eminence", vol. I p. 188;
# "co-" / "operating", vol. II p. 124; "first-" / "born", vol. II p. 50; "to-" / "morrow",
# vol. II p. 316).
_HYPHENATED = frozenset({"pre-eminence", "co-operating", "first-born", "to-morrow"})


@dataclass
class _Para:
    text: str
    volume: int
    pages: list[str]
    source: str                                    # the checked passage it opens in
    also: list[str] = field(default_factory=list)  # the passages it runs on into

    def from_passage(self, volume: int, passage_id: str) -> bool:
        return volume == self.volume and (passage_id == self.source or passage_id in self.also)


@dataclass
class _Section:
    number: int
    title: str = ""
    paragraphs: list[str] = field(default_factory=list)
    heads: dict[str, int | str] = field(default_factory=dict)
    pages: list[str] = field(default_factory=list)
    volumes: list[int] = field(default_factory=list)

    @property
    def short(self) -> str:
        return f"Sermon {_numeral(self.number)}"

    def add(self, para: _Para, text: str, head: int | str | None = None) -> None:
        self.paragraphs.append(text)
        self.volumes.append(para.volume)
        if head is not None:
            self.heads[text] = head
        for page in para.pages:
            ref = f"{_numeral(para.volume)}.{page}"
            if ref not in self.pages:
                self.pages.append(ref)


def _join(paragraph: str, rest: str) -> str:
    """A paragraph and its continuation in the next passage; a word the printer broke
    across them ("pro-" / "ceed") is joined whole."""
    m = re.search(r"(\w+)-$", paragraph)
    if m and rest[:1].islower():
        word = m.group(1) + "-" + re.match(r"\w*", rest).group()
        return paragraph + rest if word.lower() in _HYPHENATED else paragraph[:-1] + rest
    return f"{paragraph} {rest}"


def read_paragraphs(texts: list[dict]) -> list[_Para]:
    """Both volumes' paragraphs in order; a passage that opens inside the paragraph before
    it (`continues`) is joined to it. A passage left empty (a page-foot note the OCR read
    into the text, all of it) has none."""
    out: list[_Para] = []
    for volume, data in enumerate(texts, 1):
        for p in data["passages"]:
            for k, q in enumerate(t.strip() for t in p["text"].split("\n\n")):
                if not q:
                    continue
                if k == 0 and p.get("continues") and out and out[-1].volume == volume:
                    out[-1].text = _join(out[-1].text, q)
                    out[-1].also.append(p["id"])
                    out[-1].pages += [pg for pg in p["pages"] if pg not in out[-1].pages]
                    continue
                out.append(_Para(q, volume, list(p["pages"]), p["id"]))
    return out


# Single quotation marks the OCR spaced, closed up only where the way a mark faces is plain:
# an opening mark at the head, or after a comma, colon, bracket, dash or quotation mark and
# a space, before a capital (", ' I will"); a closing mark after a stop or comma, at the end
# or before a bracket, dash or double mark ("lips. '"). Elsewhere ("these ' babbling", "I
# am, ' saith he, ' a man") it may face either way, and is left as the OCR set it.
_SINGLE_OPEN = re.compile(r"""(^|[,;:(—"'] )' (?=[A-Z])""")
_SINGLE_CLOSE = re.compile(r"""([.,;:!?]) '(?=$|[)"—])""")


def _close_up(text: str) -> str:
    """The print's spacing: dashes closed up, and quotation marks closed up to what they
    enclose. Double marks: where the paragraph's marks pair up, each opening mark is closed
    up to the word after it (with a space before it, where the OCR set the space on the
    wrong side: `and" hateth`) and each closing mark to the word before it; where they do
    not pair, a mark that plainly opens (at the head, or after a space and before a
    capital) or plainly closes (after a stop, at the end or before a small letter) is.
    Single marks:
    `_SINGLE_OPEN` and `_SINGLE_CLOSE`."""
    text = re.sub(r"[ ]*—[ ]*", "—", text)
    text = _SINGLE_CLOSE.sub(r"\1'", _SINGLE_OPEN.sub(r"\1'", text))
    marks = [m.start() for m in re.finditer(r'"', text)]
    if len(marks) % 2:
        # Unpaired (a quotation run on from the paragraph before, a verse without its
        # closing mark, a stray mark the print has).
        text = re.sub(r'(^|(?<= ))" (?=[A-Z])', r'\1"', text)
        text = re.sub(r'([.,;:!?]) "$', r'\1"', text)
        return re.sub(r'([.!?]) "(?=\s+[a-z])', r'\1"', text)
    out, last = [], 0
    for n, at in enumerate(marks):
        if n % 2 == 0:      # opening: the space after it goes, one before it stays
            before = text[last:at]
            out.append(before + (" " if re.search(r"[\w,;:]$", before) else "") + '"')
            last = at + 1
            while last < len(text) and text[last] == " ":
                last += 1
        else:               # closing: the space before it goes
            out.append(text[last:at].rstrip(" ") + '"')
            last = at + 1
    out.append(text[last:])
    return "".join(out)


def _text(para_text: str) -> str:
    return _close_up(strip_marks(para_text))


def sections(work: Work, texts: list[dict],
             trace: list[tuple[_Para, str, str]] | None = None) -> list[_Section]:
    """The sermons, in order. `trace`, where given, gets each paragraph as the build sets
    it: (the paragraph read, its text, its role: text, heading, epigraph or dropped)."""
    paras = read_paragraphs(texts)
    trace = trace if trace is not None else []
    out: list[_Section] = []
    others = False       # inside a text not Bernard's, until the next sermon
    k = 0
    while k < len(paras):
        para = paras[k]
        plain = strip_marks(para.text)
        if _BOOK_TITLE.match(plain) and (not out or para.volume != out[-1].volumes[-1]):
            trace.append((para, para.text, "dropped"))
        elif _OTHERS.match(plain) and out:
            others = True
            trace.append((para, para.text, "dropped"))
        elif others and not _SERMON.match(plain):
            trace.append((para, para.text, "dropped"))
        elif m := _SERMON.match(plain):
            others = False
            n = roman(m.group(1))
            if n != len(out) + 1:
                raise ValueError(f"{work.title}: {plain!r} after sermon {len(out)}")
            if k + 1 >= len(paras):
                raise ValueError(f"{work.title}: {plain!r} has no title")
            section = _Section(n)
            out.append(section)
            section.add(para, plain, 1)
            trace.append((para, plain, "heading"))
            k += 1
            title = _text(paras[k].text)
            section.title = title.rstrip(".")
            section.add(paras[k], title, 2)
            trace.append((paras[k], title, "heading"))
            if k + 1 < len(paras) and _is_verse(verse := _text(paras[k + 1].text)):
                k += 1
                section.add(paras[k], verse, EPIGRAPH)
                trace.append((paras[k], verse, EPIGRAPH))
        else:
            if not out:
                raise ValueError(f"{work.title}: text before Sermon I: {para.text[:60]!r}")
            text = _text(para.text)
            out[-1].add(para, text)
            trace.append((para, text, "text"))
        k += 1
    if len(out) != work.sermons:
        raise ValueError(f"{work.title}: {len(out)} sermons, the work has {work.sermons}")
    if empty := [s.number for s in out if all(q in s.heads for q in s.paragraphs)]:
        raise ValueError(f"{work.title}: sermons with no text: {empty}")
    return out


def _pieces(paragraphs: list[str], heads: frozenset[str]) -> list[tuple[int, str]]:
    """Paragraphs packed up to `MAX_CHARS`, a longer one cut on its own; headings and the
    verse never stand alone: those ending a piece go on with the text under them."""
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


def source_key(work: Work) -> str:
    return f"theologians/{work.scans[0]}/{work.slug}"


def build_document(work: Work, texts: list[dict] | None = None) -> Document:
    texts = texts if texts is not None else [read_text(w) for w in work.works]
    did = resolve_document_id(SOURCE, source_key(work), (SOURCE, work.slug))
    passages: list[Passage] = []
    for section in sections(work, texts):
        chapter_key = make_anchor(work.slug, f"sermon-{section.number}")
        label = clip_label(f"{section.short}. {section.title}")
        heads = {clean_text(t).strip(): v for t, v in section.heads.items()}
        pieces = _pieces(section.paragraphs, frozenset(section.heads))
        seen: dict[int, int] = {}
        for k, (first, body) in enumerate(pieces, 1):
            seen[first] = seen.get(first, 0) + 1
            anchor = chapter_key if k == 1 else (
                f"{chapter_key}{PIECE_MARK}p{first + 1}"
                + (f"-{seen[first]}" if seen[first] > 1 else ""))
            content = "\n\n".join(clean_text(q) for q in body.split("\n\n"))
            marks = [mark(a, b, role=EPIGRAPH) if heads[content[a:b]] == EPIGRAPH
                     else mark(a, b, level=heads[content[a:b]])
                     for a, b in paragraphs(content) if content[a:b] in heads]
            scan = texts[section.volumes[first] - 1]["metadata"]["scan_id"]
            passage = Passage(
                content=content,
                reference=piece_reference(f"{work.title}, {section.short}",
                                          None, None, k, len(pieces)),
                anchor=anchor, chapter_key=chapter_key, chapter_label=label,
                position=len(passages), unit_label=None,
                metadata=with_headings({"pages": section.pages}, marks))
            passages.append(label_passage(passage, scan))
    return Document(
        id=did, collection=SOURCE, title=work.title, author=AUTHOR, year=work.year,
        metadata={"source": work.source, "source_key": source_key(work),
                  # The scans lie in `sources/theologians/`, beside this source key's folder.
                  "source_file": f"../theologians/{work.scans[0]}/",
                  "url": f"https://archive.org/details/{work.scans[0]}",
                  "genre": work.genre, "anchor_scheme": ANCHOR_SCHEME},
        passages=passages, date_display=work.date_display)


def reader_view(data: dict, passage_id: str) -> list[tuple[str, str]]:
    """A checked passage as the build sets it, for the check page (1.2f): `data` is one
    volume in the frozen form, the other volume read from its frozen text."""
    work = next(w for w in WORKS if data["work"] in w.works)
    volume = work.works.index(data["work"]) + 1
    # The page asks for each of its passages with the same `data`: trace the work once.
    if _traced[0] is not data:
        texts = [data if w == data["work"] else read_text(w) for w in work.works]
        trace: list[tuple[_Para, str, str]] = []
        sections(work, texts, trace)
        _traced[:] = [data, trace]
    return [(clean_text(text), role) for para, text, role in _traced[1]
            if para.from_passage(volume, passage_id)]


_traced: list = [None, []]


def build_documents() -> list[Document]:
    return [build_document(w) for w in WORKS]
