"""S. Cyril of Alexandria's Commentary on S. John in the Library of the Fathers, translated
by P. E. Pusey (vol. I, 1874) and T. Randell (vol. II, 1885), corpus-cleanup 5.6c: one
document from the two volumes (Carter, 5 Dec 2026).

The text is Roger Pearse's transcription of the two volumes, checked word by word against
the Internet Archive scans' OCR, every disagreement settled from the page images
(`ocr/typed.py`; Carter, 5 Dec 2026: "Pearse, checked"). It is read from 1.2f's frozen
texts, `ocr/texts/lof-cyril-john-1.json` and `-2.json`, in order. Left out, as the check
page says: running heads, the margin, the notes, the line closing each book, and the
translators' prefaces; here also the title the printer sets over each book ("OUR FATHER
AMONG THE SAINTS CYRIL ... GOSPEL ACCORDING TO JOHN.") and "THE END.".

Cyril's own chapters ("CHAPTER I. That Everlasting and before the ages is the
Only-Begotten.") are headings inside his books, not divisions of them: Book IX's one
chapter runs 156 pages. The reader's sections follow the Gospel instead: a Book's
commentary on one chapter of S. John (`book-9/john-13`, "Book IX: John 12:49–13:38"),
opened by the first verse set at the head of a section ("xiii. 1 Now before the feast of
the passover"), and cut at those verses where it runs past `MAX_SECTION_CHARS`
(`book-9/john-14/v12`). Which chapter a verse belongs to is printed where the Gospel's
chapter changes (vol. II), or is read from its number falling back ("4 Jesus saith unto
her" after verse 51); `GOSPEL_CHAPTERS` lists where each chapter opens, and the build
refuses a reading that disagrees with it. The book's list of chapters, Cyril's own, opens
its first section, under the book's heading.

A passage is paragraphs packed up to `MAX_CHARS`, as for John of the Cross. Every passage
carries the scanned-text label (`ocr.label`) of the volume it is printed in.
"""
from __future__ import annotations

import os
import re
import sys
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from headings import mark, paragraphs, prepend, with_headings  # noqa: E402
from identity import PIECE_MARK, anchor as make_anchor  # noqa: E402
from ingest.common import split_display_passage  # noqa: E402
from ingest.pieces import piece_reference  # noqa: E402
from model import Document, Passage  # noqa: E402
from normalize.roman import from_roman, to_roman  # noqa: E402
from normalize.text import clean_text  # noqa: E402
from ocr.fixes import read_text  # noqa: E402
from ocr.label import label_passage  # noqa: E402
from registry import ANCHOR_SCHEME, resolve_document_id  # noqa: E402

SOURCE = "church-fathers"
AUTHOR = "Cyril of Alexandria"
MAX_CHARS = 3500
MAX_SECTION_CHARS = 60_000
EPIGRAPH = "epigraph"   # a `heads` value: the paragraph is marked as an epigraph, not a heading
SHORT = 160      # a paragraph this short never ends a passage that more text follows


@dataclass(frozen=True)
class Work:
    works: tuple[str, ...]    # the OCR works, one per volume, in order
    scans: tuple[str, ...]    # their Internet Archive items
    slug: str
    title: str
    year: int
    genre: str = "commentary"


COMMENTARY_ON_JOHN = Work(
    ("lof-cyril-john-1", "lof-cyril-john-2"),
    ("commentaryongosp01cyri", "commentaryongosp02cyri"),
    "commentary-on-john", "Commentary on the Gospel according to S. John", 425)
WORKS = (COMMENTARY_ON_JOHN,)

# Where each chapter of S. John after the first opens: the words of the verse Cyril first
# sets out from it. The first volume gives the chapter only in the margin ("Chap. iii."),
# so the chapter is known by these words, not by a number. He passes over some verses,
# and Books VII and VIII are fragments.
GOSPEL_CHAPTERS = (
    (2, "And the third day there was a marriage"), (3, "There was a man of the Pharisees"),
    (4, "When therefore the Lord knew"), (5, "After this was the feast"),
    (6, "And after these things Jesus departed"), (7, "And after these things Jesus used"),
    (8, "Again therefore spake Jesus unto them"), (9, "And passing by He saw a man"),
    (10, "Verily, verily, I say unto you, He that entereth"),
    (11, "Now a certain man was sick"), (12, "Jesus therefore six days before"),
    (13, "Now before the feast of the passover"), (14, "Let not your heart be troubled"),
    (15, "I am the true Vine"), (16, "These things have I spoken unto you, that ye should"),
    (17, "These things spake Jesus"), (18, "When Jesus had spoken these words"),
    (19, "Then Pilate therefore took"), (20, "Now on the first day of the week"),
    (21, "After these things Jesus manifested"),
)
# A verse's chapter and numbers, where the text carries them, before its words.
_VERSE_HEAD = re.compile(r"^(?:(?:S\. John|Chap\.|ch\.) ?)?(?:[ivxl]+[.,] ?)?(?:\d[\d, –-]*\.? ?)?")

# A verse set at the head of a section: its numbers, with the Gospel's chapter where the
# page prints it ("Chap. ii.2,3 And", "Chap. vi. And", "S. John ix. 2, 3 And", "ch. x. 18.
# No man", "xiii. 1 Now", "16, 17 And"). A number with a stop after it and no chapter is a
# list's ("1. That in nothing").
_OPENS = r"(?=[A-Z“\"‘'(\[])"
_CHAPTER_VERSE = re.compile(r"^(?:(?:S\. John|Chap\.|ch\.) ?)?([ivxl]+)[.,] ?"
                            r"(?:(\d+(?:[-–]\d+)?(?:, ?\d+)*)\.? )?" + _OPENS)
_BARE_VERSE = re.compile(r"^(\d+(?:[-–]\d+)?(?:, ?\d+)*) " + _OPENS)
_PREFIXED = re.compile(r"^(?:S\. John|Chap\.|ch\.)")
_BOOK = re.compile(r"^BOOK ([IVX]+)\.\*?$")
_FRAGMENTS = re.compile(r"^THE FRAGMENTS WHICH ARE EXTANT OF BOOK ([IVX]+)\.$")
_CHAPTER = re.compile(r"^CHAPTER ([IVXL]+)\. (.+)$")
_TABLE = re.compile(r"^CHAPTERS? (IN|TREATED MORE AT LARGE IN) ")
# The title over each book, and over the second volume's first page.
_TITLE = re.compile(r"^\[?(?:S\. )?(OUR FATHER AMONG THE SAINTS,?|CYRIL,?|ARCHBISHOP OF "
                    r"ALEXANDRIA\.?|Archbishop of Alexandria\.?|ON THE|COMMENT ON THE|"
                    r"INTERPRETATION OR COMMENT ON THE|GOSPEL ACCORDING TO JOHN\.|"
                    r"EXEGETIC COMMENTARY GOSPEL ACCORDING TO JOHN OF OUR HOLY FATHER CYRIL)\]?$")
_DROPPED = re.compile(r"^THE END\.$")
# The editors' lines over a fragment in Books VII and VIII, in capitals ("IN THE SEVENTH
# BOOK OF THE COMMENTARY ON THE GOSPEL OF JOHN, CYRIL [WRITES] AS FOLLOWS.").
_CAPITALS = re.compile(r"^[A-Z(][A-Z0-9 ,.;:'’\[\]()–—-]*(?:'s [A-Z0-9 ,.;:'’\[\]()–—-]+)?$")


@dataclass
class _Para:
    text: str
    volume: int
    pages: list[str]
    italics: list[tuple[int, int]] = field(default_factory=list)   # (start, end) in `text`
    source: str = ""    # the id of the checked passage it comes from

    @property
    def all_italic(self) -> bool:
        """Set wholly in italics, but for a verse's numbers: a verse Cyril sets out."""
        letters = len(re.findall(r"[^\W\d_]", self.text))
        italic = sum(len(re.findall(r"[^\W\d_]", self.text[s:e])) for s, e in self.italics)
        return bool(letters) and italic >= 0.9 * letters


@dataclass
class _Section:
    book: int
    chapter: int
    paragraphs: list[str] = field(default_factory=list)
    heads: dict[str, int] = field(default_factory=dict)
    volumes: list[int] = field(default_factory=list)   # each paragraph's volume
    verses: list[int] = field(default_factory=list)   # the verses set out, in order
    pages: list[str] = field(default_factory=list)
    first_verse: int | None = None

    @property
    def key(self) -> str:
        if self.book == 0:
            return "introduction"
        key = f"book-{self.book}/john-{self.chapter}"
        return key + (f"/v{self.first_verse}" if self.first_verse else "")

    @property
    def label(self) -> str:
        if self.book == 0:
            return "Introduction"
        if not self.verses:
            return f"Book {to_roman(self.book)}: John {self.chapter}"
        lo, hi = self.verses[0], self.verses[-1]
        span = f"{lo}" if lo == hi else f"{lo}–{hi}"
        return f"Book {to_roman(self.book)}: John {self.chapter}:{span}"


def read_paragraphs(work: Work, texts: list[dict] | None = None) -> list[_Para]:
    texts = texts if texts is not None else [read_text(w) for w in work.works]
    out: list[_Para] = []
    for volume, data in enumerate(texts, 1):
        for p in data["passages"]:
            spans = [tuple(span) for span in p.get("italics", [])]
            at = 0
            for q in p["text"].split("\n\n"):
                lead = len(q) - len(q.lstrip())
                body = q.strip()
                start = at + lead
                mine = [(max(s, start) - start, min(e, start + len(body)) - start)
                        for s, e in spans if s < start + len(body) and e > start]
                if body:
                    out.append(_Para(body, volume, p["pages"], [m for m in mine if m[1] > m[0]],
                                     p["id"]))
                at += len(q) + 2
    return out


def split_verse(para: _Para) -> list[_Para]:
    """A verse Cyril sets out and his commentary after it in one paragraph (as Pearse
    sometimes joins them): the verse, to the end of its italic run, and the commentary."""
    if not para.italics or verse_of(para.text) is None:
        return [para]
    s, e = para.italics[0]
    # A verse runs on across a word the transcription sets upright ("69 And we believe"):
    # to the end of the last italic run that follows with no sentence's end between.
    for s2, e2 in para.italics[1:]:
        gap = para.text[e:s2]
        if len(gap) > 12 or re.search(r"[.?!]", gap) or re.search(r"[.?!][”’\"')]*$", para.text[s:e]):
            break
        e = e2
    m = re.match(r"[\s.,;:?!”’\"')]*", para.text[e:])
    cut = e + (m.end() if m else 0)
    rest = para.text[cut:]
    # Commentary opens a sentence of its own.
    if s > 20 or len(re.findall(r"[^\W\d_]", rest)) < 40 or not rest.lstrip()[:1].isupper():
        return [para]
    lead = len(rest) - len(rest.lstrip())
    shift = cut + lead
    return [_Para(para.text[:cut].rstrip(), para.volume, para.pages, [(s, e)], para.source),
            _Para(rest.strip(), para.volume, para.pages,
                  [(a - shift, b - shift) for a, b in para.italics if a >= shift], para.source)]


# Quotation marks for Scripture the translators set in italics (Carter, 6 Dec 2026): a
# run of two words or more, in Latin letters, not already quoted. A comma, semicolon or
# colon the run ends with stays outside the marks.
_TRAILING = re.compile(r"[,;:]+$")
_QUOTES = "\"“‘'”’"


def _enclosed(text: str, s: int, e: int) -> bool:
    """Whether the text already quotes the run: a quotation mark at its edges, or next to
    them past any spaces and the run's closing punctuation."""
    run = text[s:e].strip()
    if run[:1] in _QUOTES or run[-1:] in _QUOTES:
        return True
    # A mark touching either edge: the run begins or ends a quotation the text already
    # has ('"From above" means', '"We know," say they, "that God has spoken"').
    touching = text[:s][-1:] + text[e:].lstrip(",;:.?!")[:1]
    if any(ch in _QUOTES for ch in touching):
        return True
    # A pair of marks around it, past any spaces and its closing punctuation.
    before = text[:s].rstrip()[-1:]
    after = text[e:].lstrip(" ,;:.?!")[:1]
    return bool(before) and before in "\"“‘'" and bool(after) and after in "\"”’'"


def quoted(text: str, spans: list[tuple[int, int]]) -> str:
    out, at = [], 0
    # A quotation the transcription interrupts with a word of one or two letters ("but I and
    # the Father", its "I" set roman) is one run.
    merged: list[tuple[int, int]] = []
    for s, e in spans:
        # Only where the first run does not end a clause ("above all, if from above" is
        # two quotations).
        if merged and re.fullmatch(r"\s*[A-Za-z]{1,2}\s*", text[merged[-1][1]:s]) \
                and not re.search(r"[,.;:?!]\s*$", text[merged[-1][0]:merged[-1][1]]):
            merged[-1] = (merged[-1][0], e)
        else:
            merged.append((s, e))
    for s, e in merged:
        run = text[s:e]
        # Not a run that crosses a quotation mark the text already has ('that "the Son
        # of Man" is glorified' set in italics whole).
        if s < at or len(run.split()) < 2 or not re.search(r"[A-Za-z]", run) \
                or _enclosed(text, s, e) or re.search(r'["“”]', run.strip()[1:-1]):
            continue
        trail = _TRAILING.search(run)
        inner = run[:trail.start()] if trail else run
        out += [text[at:s], "“", inner.rstrip(), "”", trail.group() if trail else ""]
        at = e
    return "".join(out) + text[at:]


def verse_of(text: str) -> tuple[int | None, list[int]] | None:
    """(the chapter the page prints, the first and other verses) of a verse set at a
    section's head; a printed chapter with no verse opens at verse 1."""
    m = _CHAPTER_VERSE.match(text)
    if m and (m.group(2) or _PREFIXED.match(text)):
        return from_roman(m.group(1)), [int(x) for x in re.findall(r"\d+", m.group(2) or "1")]
    m = _BARE_VERSE.match(text)
    return (None, [int(x) for x in re.findall(r"\d+", m.group(1))]) if m else None


def sections(work: Work, texts: list[dict] | None = None,
             trace: list[tuple[_Para, str, str]] | None = None) -> list[_Section]:
    """The work's sections. `trace`, where given, gets each paragraph as the build sets it:
    (the paragraph read, its text, its role: text, heading, epigraph or dropped)."""
    paras = read_paragraphs(work, texts)
    trace = trace if trace is not None else []
    out: list[_Section] = [_Section(0, 0)]
    book, chapter = 0, 1
    opened: list[tuple[int, str]] = []
    pending: list[tuple[str, int, _Para]] = []   # a book's list of chapters, before its heading
    for para in (q for p in paras for q in split_verse(p)):
        text = para.text
        if _TITLE.match(text) or _DROPPED.match(text):
            trace.append((para, text, "dropped"))
            continue
        m = _BOOK.match(text) or _FRAGMENTS.match(text)
        if m:
            number = from_roman(m.group(1))
            if number != book:
                book = number
                # Book I opens on the Gospel's first verse, which Cyril sets out unnumbered.
                out.append(_Section(book, chapter, verses=[1] if book == 1 else []))
            # The second volume opens Book VI again, under its title: the same section.
            out[-1].paragraphs.append(text)
            out[-1].volumes.append(para.volume)
            out[-1].heads[text] = 1
            trace.append((para, text, "heading"))
            for t, level, listed in pending:
                out[-1].paragraphs.append(t)
                out[-1].volumes.append(para.volume)
                if level:
                    out[-1].heads[t] = level
                trace.append((listed, t, "heading" if level else "text"))
            pending = []
            continue
        if _TABLE.match(text) or pending:
            pending.append((text, 2 if _TABLE.match(text) else 0, para))
            continue
        verse = verse_of(text)
        # A verse Cyril sets out is an epigraph (#445), as the homilies' readings are: in
        # italics as printed, so not quoted. Scripture quoted in the commentary is.
        lemma = bool(book) and (verse is not None or para.all_italic) and not _CHAPTER.match(text)
        if not lemma and not _CAPITALS.match(text):
            text = quoted(text, para.italics)
        section = out[-1]
        body = _VERSE_HEAD.sub("", text)
        opens = next((c for c, words in GOSPEL_CHAPTERS if c == chapter + 1
                      and body.startswith(words)), None)
        if opens and not verse:
            verse = (None, [1])
        if verse and book:
            _, verses = verse
            if opens:
                chapter = opens
                opened.append((chapter, text))
                section = _opened_by_verse(out, _Section(book, chapter))
            elif len("\n\n".join(section.paragraphs)) > MAX_SECTION_CHARS:
                section = _opened_by_verse(out, _Section(book, chapter,
                                                         first_verse=verses[0]))
            section.verses += [v for v in verses if not section.verses or v > section.verses[-1]]
        if lemma:
            section.heads[text] = EPIGRAPH
        elif _CHAPTER.match(text):
            section.heads[text] = 2
        elif _CAPITALS.match(text) and book:
            section.heads[text] = 3
        section.paragraphs.append(text)
        section.volumes.append(para.volume)
        head = section.heads.get(text)
        trace.append((para, text, "epigraph" if head == EPIGRAPH else "heading" if head else "text"))
        for page in para.pages:
            ref = f"{to_roman(para.volume)}.{page}"
            if ref not in section.pages:
                section.pages.append(ref)
    if pending:
        raise ValueError(f"{work.title}: a list of chapters with no book after it")
    if [c for c, _ in opened] != [c for c, _ in GOSPEL_CHAPTERS]:
        raise ValueError(f"{work.title}: S. John's chapters open at "
                         f"{[(c, t[:40]) for c, t in opened]}, not at every GOSPEL_CHAPTERS verse")
    return [s for s in out if s.paragraphs]


def _opened_by_verse(out: list[_Section], section: _Section) -> _Section:
    """A new section, opened by a verse: the headings standing just before the verse (a
    chapter's title, the second volume's "BOOK VI.") move into it."""
    before = out[-1]
    while before.paragraphs and before.paragraphs[-1] in before.heads:
        text = before.paragraphs.pop()
        section.paragraphs.insert(0, text)
        section.volumes.insert(0, before.volumes.pop())
        section.heads[text] = before.heads[text]
        if text not in before.paragraphs:
            del before.heads[text]
    out.append(section)
    return section


def _volume_runs(volumes: list[int]) -> list[tuple[int, int]]:
    """(start, end) of each run of paragraphs printed in one volume."""
    runs, start = [], 0
    for k in range(1, len(volumes) + 1):
        if k == len(volumes) or volumes[k] != volumes[start]:
            runs.append((start, k))
            start = k
    return runs


def _quote_spans(text: str) -> list[tuple[int, int]]:
    """The quotations the adapter set, as spans no cut may fall inside."""
    out = []
    for m in re.finditer(r"“[^“”]*”", text):
        if m.end() - m.start() < MAX_CHARS:
            out.append((m.start(), m.end()))
    return out


def section_passages(sections: Iterable[tuple[str, str, list[str], list[str]]], title: str,
                     slug: str, scan_id: str, clean: Callable[[str], str]) -> list[Passage]:
    """The passages of a scanned work's sections, each (key, label, paragraphs, pages) a
    chapter; `clean` sets one paragraph's text. The works whose checked text is a
    transcription (Salvian, Palladius, Chrysostom on Lazarus) are built so."""
    passages: list[Passage] = []
    for key, label, paras, pages in sections:
        chapter_key = make_anchor(slug, key)
        pieces = _pieces(paras, ())
        seen: dict[int, int] = {}
        for n, (first, body) in enumerate(pieces, 1):
            seen[first] = seen.get(first, 0) + 1
            anchor = chapter_key if n == 1 else (
                f"{chapter_key}{PIECE_MARK}p{first + 1}"
                + (f"-{seen[first]}" if seen[first] > 1 else ""))
            content = "\n\n".join(clean(q) for q in body.split("\n\n"))
            passage = Passage(
                content=content,
                reference=piece_reference(f"{title}, {label}", None, None, n, len(pieces)),
                anchor=anchor, chapter_key=chapter_key, chapter_label=label,
                position=len(passages), unit_label=None, metadata={"pages": pages})
            passages.append(label_passage(passage, scan_id))
    return passages


def _pieces(paragraphs_: list[str], heads) -> list[tuple[int, str]]:
    """(first paragraph, text) of each piece: paragraphs packed up to `MAX_CHARS`, a
    longer one cut on its own; a heading goes with the paragraph under it."""
    heads = frozenset(heads)
    out: list[tuple[int, str]] = []
    current: list[str] = []
    first = 0
    for i, para in enumerate(paragraphs_):
        # A piece holding only headings and verses set out waits for the paragraph under
        # them, and is cut inside it if need be.
        if current and len("\n\n".join(current + [para])) > MAX_CHARS \
                and not all(q in heads for q in current):
            held = []
            while len(current) > 1 and current[-1] in heads:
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
        cut = split_display_passage(text, MAX_CHARS, keep=_quote_spans(text))
        # A cut that leaves headings and verses on their own puts them back on the text
        # under them.
        while len(cut) > 1 and all(q in heads for q in cut[0].split("\n\n")):
            cut[:2] = [cut[0] + "\n\n" + cut[1]]
        pieces += [(first, t) for t in cut]
    return pieces


def source_key(work: Work) -> str:
    return f"{SOURCE}/{work.scans[0]}/{work.slug}"


def build_document(work: Work, texts: list[dict] | None = None) -> Document:
    texts = texts if texts is not None else [read_text(w) for w in work.works]
    did = resolve_document_id(SOURCE, source_key(work), (SOURCE, work.slug))
    passages: list[Passage] = []
    for section in sections(work, texts):
        chapter_key = make_anchor(work.slug, *section.key.split("/"))
        # A heading, a verse set out (numbered or not: a short paragraph), go with the
        # paragraph under them.
        held = set(section.heads) \
            | {q for q in section.paragraphs if len(q) < SHORT}
        # A passage is printed in one volume: a section that runs from the first into the
        # second (Book VI on John 9) is packed in two runs, one per volume.
        pieces = []
        for lo, hi in _volume_runs(section.volumes):
            pieces += [(lo + first, text)
                       for first, text in _pieces(section.paragraphs[lo:hi], held)]
        seen: dict[int, int] = {}
        for k, (first, body) in enumerate(pieces, 1):
            scan = texts[section.volumes[first] - 1]["metadata"]["scan_id"]
            seen[first] = seen.get(first, 0) + 1
            anchor = chapter_key if k == 1 else (
                f"{chapter_key}{PIECE_MARK}p{first + 1}"
                + (f"-{seen[first]}" if seen[first] > 1 else ""))
            content, _ = prepend([], clean_text(body))
            # The heads as the text cleaner leaves them ("God ," becomes "God,").
            heads = {clean_text(k).strip(): v for k, v in section.heads.items()}
            marks = [mark(a, b, role="epigraph") if heads[content[a:b]] == EPIGRAPH
                     else mark(a, b, level=heads[content[a:b]])
                     for a, b in paragraphs(content) if content[a:b] in heads]
            reference = piece_reference(f"{work.title}, {section.label}", None, None,
                                        k, len(pieces))
            passage = Passage(
                content=content, reference=reference, anchor=anchor,
                chapter_key=chapter_key, chapter_label=section.label,
                position=len(passages), unit_label=None,
                metadata=with_headings({"pages": section.pages}, marks))
            passages.append(label_passage(passage, scan))
    return Document(
        id=did, collection=SOURCE, title=work.title, author=AUTHOR, year=work.year,
        metadata={"source": "Library of the Fathers 43 and 48 (Oxford, 1874 and 1885), "
                            "Roger Pearse's transcription checked against the Internet "
                            "Archive scans (1.2f)",
                  "source_key": source_key(work),
                  "source_file": f"{work.scans[0]}/",
                  "url": f"https://archive.org/details/{work.scans[0]}",
                  "genre": work.genre, "anchor_scheme": ANCHOR_SCHEME},
        passages=passages)


def reader_view(data: dict, passage_id: str) -> list[tuple[str, str]]:
    """A checked passage as the build sets it, for the check page (1.2f): `data` is one
    volume in the frozen form, the work's other volume read from its frozen text."""
    work = next(w for w in WORKS if data["work"] in w.works)
    volume = work.works.index(data["work"]) + 1
    # The page asks for each of its passages with the same `data`: trace the work once.
    if _traced[0] is not data:
        texts = [data if w == data["work"] else read_text(w) for w in work.works]
        trace: list[tuple[_Para, str, str]] = []
        sections(work, texts, trace)
        _traced[:] = [data, trace]
    return [(clean_text(text), role) for para, text, role in _traced[1]
            if para.volume == volume and para.source == passage_id]


_traced: list = [None, []]


def build_documents() -> list[Document]:
    return [build_document(w) for w in WORKS]
