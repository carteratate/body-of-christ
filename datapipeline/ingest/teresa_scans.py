"""Teresa of Avila's works read from scanned editions (corpus-cleanup 5.6c): one PR per work.

Each work is read from 1.2f's frozen OCR text, `ocr/texts/<work>.json`, which its config
(`ocr/works/<work>.json`) cleans from the edition's Internet Archive scan. The page-foot
notes are left out (rule G): the clean-up keeps them apart, and the note calls the text
keeps (small figures after a word, "mentioned,1", "heart6") are taken off here
(`strip_calls`). Every passage carries the scanned-text label (`ocr.label`).

*The Book of the Foundations* (Lewis, 1871) is Teresa's Prologue, then 31 chapters:
"CHAPTER N." and its title in capitals, then her numbered paragraphs. Her "JESUS." or
"IHS." set over a chapter's text stays in it. The title page over the Prologue and the
"END OF THE BOOK OF THE FOUNDATIONS." line are left out. Lewis's note calls are marks (*,
†, and the OCR's readings of them, an apostrophe after a comma among them where no
quotation is open), taken off as John of the Cross's are. A word the
printer broke at the foot of a page, across two passages ("con-" / "trol"), is joined.

*The Way of Perfection* (Stanbrook, 2nd ed., 1919) is Teresa's Introduction, then 42
chapters: "CHAPTER N" and its title in capitals (one paragraph; the work's fixes set it
so), then the editors' numbered outline of the chapter ("1. Why the Convent of St. Joseph
was founded. 2. …"), which is their apparatus and is left out as the *Interior Castle*'s
is, then Teresa's numbered paragraphs from "1.". The outline runs from the title to the
chapter's first paragraph numbered "1." that is not itself an outline; the OCR breaks some
outlines into several paragraphs, so everything in between goes. The petitions of the
Lord's Prayer set in capitals within a chapter ("'GIVE US THIS DAY OUR DAILY BREAD.'") stay
in the text, title-cased and marked as level-2 headings (#445). The chapters must run 1, 2,
3 to the count the work names. The title goes into the chapter label, clipped at 140
characters as the CCEL works' are; a title the clip cuts also opens the chapter's text as
its level-1 heading. The Stanbrook colophon after the last chapter is left out.
"""
from __future__ import annotations

import os
import re
import sys
from dataclasses import dataclass, field

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from headings import Heading, mark, paragraphs, prepend, with_headings  # noqa: E402
from identity import PIECE_MARK, anchor as make_anchor  # noqa: E402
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
AUTHOR = "Teresa of Avila"
MAX_CHARS = 3500


@dataclass(frozen=True)
class Work:
    work: str            # the OCR work (`ocr/works/<work>.json`)
    scan: str            # the Internet Archive item
    slug: str            # the source key's last part and the anchors' first
    title: str           # as its rights-inventory row names it
    year: int
    genre: str
    chapters: int
    source: str          # the document's `source` line
    kind: str = "way"    # its reader: "way" (Stanbrook) or "foundations" (Lewis)


WORKS = (
    Work("stanbrook-way-of-perfection", "thewayofperfecti00tereuoft", "way-of-perfection",
         "The Way of Perfection", 1566, "treatise", 42,
         "The Benedictines of Stanbrook, The Way of Perfection, revised by Benedict "
         "Zimmerman, 2nd ed. (1919), Internet Archive scan, through the OCR tool (1.2f)"),
    Work("lewis-book-of-the-foundations", "bookfoundations00teregoog", "book-of-the-foundations",
         "The Book of the Foundations", 1573, "other", 31,
         "David Lewis, The Book of the Foundations of S. Teresa of Jesus (1871), Internet "
         "Archive scan, through the OCR tool (1.2f)", kind="foundations"),
)

_ROMAN = {"I": 1, "V": 5, "X": 10, "L": 50}


def roman(numeral: str) -> int:
    total = 0
    for k, ch in enumerate(numeral):
        value = _ROMAN[ch]
        total += -value if k + 1 < len(numeral) and _ROMAN[numeral[k + 1]] > value else value
    return total


def _numeral(n: int) -> str:
    out = ""
    for value, letters in ((40, "XL"), (10, "X"), (9, "IX"), (5, "V"), (4, "IV"), (1, "I")):
        while n >= value:
            out += letters
            n -= value
    return out


# A note call: one or two figures set close after a word or its punctuation ("mentioned,1",
# "heart6", "CHAPTER V.1"). A number the text means stands after a space.
_CALL = re.compile(r"(?<=[A-Za-z.,;:!?’'\")\]])\d{1,2}(?=[\s.,;:!?’'\")\]]|$)")


def strip_calls(text: str) -> str:
    return re.sub(r"[ ]{2,}", " ", _CALL.sub("", text)).strip()


# Lewis's note calls: the marks themselves (and the OCR's "^", "<", "{", "|" for them), and a
# dagger read as a lone "t" or "f" after a sentence's or a quotation's end ("later on;f").
_MARKS = re.compile(r"\s?[*†‡§¶‖^<>{}|¢]+")
# A mark the OCR read as "/" swallowed the comma before it ("Friar Dominic/ who").
_SLASH_CALL = re.compile(r"(?<=[A-Za-z])/(?=\s)")
_MARK_LETTER = re.compile(r"(?<=[.,;:!?’”'\"])\s?[tf](?=\s|$|—)")
# A mark the OCR read as an apostrophe after a comma ("from Alba,' who"). One that may
# close a quotation (one is open before it in the paragraph) stays.
_COMMA_CALL = re.compile(r"(?<=,)[’'](?=[\s\"”]|$)")


def _quoting(before: str) -> bool:
    doubles = before.count('"') % 2 == 1 or before.count("“") > before.count("”")
    opened = len(re.findall(r"(?:^|(?<=[\s(—“\"]))[‘']", before))
    closed = len(re.findall(r"(?<![,])[’'](?=[\s.,;:!?)—”\"]|$)", before))
    return doubles or opened > closed


def _mark(m: re.Match) -> str:
    after = m.string[m.end():m.end() + 1]
    return " " if m.group()[:1].isspace() and after and not after.isspace() else ""


def strip_marks(text: str) -> str:
    text = _SLASH_CALL.sub(",", text)
    text = _COMMA_CALL.sub(lambda m: m.group() if _quoting(m.string[:m.start()]) else "", text)
    return re.sub(r"[ ]{2,}", " ", _MARK_LETTER.sub("", _MARKS.sub(_mark, text))).strip()


def _join(paragraph: str, rest: str) -> str:
    """A paragraph and its continuation in the next passage; a word the printer broke
    across them ("con-" / "trol") is joined whole."""
    if re.search(r"[a-z]-$", paragraph) and rest[:1].islower():
        return paragraph[:-1] + rest
    return paragraph + " " + rest


_CHAPTER = re.compile(r"^CHAPTER ([IVXL]+)\.?$")
# The editors' outline: a paragraph opening "1. …" that runs on to "2. …".
_OUTLINE = re.compile(r"^\d+\.\s.*?\s2\.\s", re.S)
_COLOPHON = re.compile(r"^(HERE ENDS THE WAY OF PERFECTION\b.*|A\.D\. [MDCLXVI]+)$")
# Teresa's closing word ("JESUS."), in capitals but text.
_CLOSING = frozenset({"JESUS."})


def _title(text: str) -> str:
    """A heading set in capitals, in title case, its first word and each sentence's and
    quotation's first word capitalized ("Of the Advantages", "'But Deliver Us")."""
    out = smart_title_case(text)
    # Roman numerals stay in capitals ("April XIX", "Chapter XL").
    numerals = {w.lower(): w for w in re.findall(r"\b[IVXLCDM]{2,}\b", text)}
    out = re.sub(r"\b[A-Za-z]+\b", lambda m: numerals.get(m.group().lower(), m.group()), out)
    return re.sub(r"(^|[.:!?]\s+|[‘'“\"]\s?)([a-z])", lambda m: m.group(1) + m.group(2).upper(), out)


def _capitals(text: str) -> bool:
    letters = re.sub(r"[^A-Za-z]", "", text)
    return bool(letters) and sum(c.isupper() for c in letters) / len(letters) > 0.8


@dataclass
class _Chapter:
    key: str
    label: str
    title: str | None = None
    paragraphs: list[str] = field(default_factory=list)
    pages: list[str] = field(default_factory=list)
    heads: dict[str, int] = field(default_factory=dict)


_FOUNDATIONS_TITLE = frozenset({"BOOK", "OF", "THE FOUNDATIONS OF S. TERESA.", "WRITTEN BY HERSELF."})
_FOUNDATIONS_END = "END OF THE BOOK OF THE FOUNDATIONS."
# Teresa's invocations set over a chapter's text: text, "JESUS." in title case, the
# Christogram "IHS." in its capitals.
_INVOCATIONS = re.compile(r"^(JESUS|IHS)\.\W*$")


def foundations_chapters(work: Work, passages: list[dict]) -> list[_Chapter]:
    """The Book of the Foundations' chapters, in order, read off the frozen passages."""
    out: list[_Chapter] = []
    title_next = False
    for p in passages:
        for k, para in enumerate(q.strip() for q in p["text"].split("\n\n") if q.strip()):
            if k == 0 and p.get("continues"):
                if not out or not out[-1].paragraphs:
                    raise ValueError(f"{work.work}: {p['id']} continues no paragraph")
                out[-1].paragraphs[-1] = _join(out[-1].paragraphs[-1], para)
            elif para == "PROLOGUE." and not out:
                out.append(_Chapter("prologue", "Prologue"))
            elif m := _CHAPTER.match(strip_marks(para)):
                n = roman(m.group(1))
                done = sum(1 for c in out if c.key.startswith("chapter-"))
                if n != done + 1:
                    raise ValueError(f"{work.work}: {para!r} after chapter {done}")
                out.append(_Chapter(f"chapter-{n}", f"Chapter {_numeral(n)}"))
                title_next = True
            elif _INVOCATIONS.match(para) and out:
                word = strip_marks(para)            # "IHS." keeps its capitals
                out[-1].paragraphs.append(word if word.startswith("IHS") else _title(word))
            elif title_next:
                title_next = False
                title = _title(strip_marks(para)).rstrip(".,")
                out[-1].title = title + "."
                out[-1].label += f". {title}"
            elif (para in _FOUNDATIONS_TITLE and not out) or para == _FOUNDATIONS_END:
                continue
            else:
                if not out:
                    raise ValueError(f"{work.work}: text outside a chapter in {p['id']}: {para[:60]!r}")
                out[-1].paragraphs.append(para)
            if out:
                for pg in p["pages"]:
                    if pg and pg not in out[-1].pages:
                        out[-1].pages.append(pg)
    if (n := sum(1 for c in out if c.key.startswith("chapter-"))) != work.chapters:
        raise ValueError(f"{work.work}: {n} chapters, the work has {work.chapters}")
    if empty := [c.key for c in out if not c.paragraphs]:
        raise ValueError(f"{work.work}: chapters with no text: {empty}")
    return out


def way_chapters(work: Work, passages: list[dict]) -> list[_Chapter]:
    """The Way of Perfection's chapters, in order, read off the frozen passages' paragraphs."""
    out: list[_Chapter] = []
    title_next = in_outline = False
    for p in passages:
        for k, para in enumerate(q.strip() for q in p["text"].split("\n\n") if q.strip()):
            continued = k == 0 and p.get("continues")
            if continued and not in_outline:
                if not out or not out[-1].paragraphs:
                    raise ValueError(f"{work.work}: {p['id']} continues no paragraph")
                out[-1].paragraphs[-1] += " " + para
            elif para == "INTRODUCTION" and not out:
                out.append(_Chapter("introduction", "Introduction"))
                title_next = True
            elif m := _CHAPTER.match(strip_calls(para)):
                n = roman(m.group(1))
                done = sum(1 for c in out if c.key.startswith("chapter-"))
                if n != done + 1:
                    raise ValueError(f"{work.work}: {para!r} after chapter {done}")
                out.append(_Chapter(f"chapter-{n}", f"Chapter {_numeral(n)}"))
                title_next = True
            elif title_next:
                title_next = False
                in_outline = out[-1].key != "introduction"
                title = _title(strip_calls(para)).rstrip(".,")
                out[-1].title = title + "."
                out[-1].label += f". {title}"
            elif in_outline:
                # The editors' outline, whole or in pieces, until Teresa's paragraph 1.
                # (an outline's first item can stand alone: "1. All perfection … Noster.")
                if re.match(r"^1\.\s", para) and not _OUTLINE.match(para) and len(para) > 120:
                    in_outline = False
                    out[-1].paragraphs.append(para)
                elif _capitals(para) and not continued:
                    head = _title(para)
                    out[-1].paragraphs.append(head)
                    out[-1].heads[head] = 2
            elif _COLOPHON.match(para):
                continue
            elif para in _CLOSING and out:
                out[-1].paragraphs.append(_title(para))
            elif _capitals(para) and len(para) < 160 and out:
                head = _title(para)                 # a petition of the Lord's Prayer
                out[-1].paragraphs.append(head)
                out[-1].heads[head] = 2
            else:
                if not out:
                    raise ValueError(f"{work.work}: text outside a chapter in {p['id']}: {para[:60]!r}")
                out[-1].paragraphs.append(para)
            if out:
                for pg in p["pages"]:
                    if pg and pg not in out[-1].pages:
                        out[-1].pages.append(pg)
    if (n := sum(1 for c in out if c.key.startswith("chapter-"))) != work.chapters:
        raise ValueError(f"{work.work}: {n} chapters, the work has {work.chapters}")
    if empty := [c.key for c in out if not [q for q in c.paragraphs if q not in c.heads]]:
        raise ValueError(f"{work.work}: chapters with no text: {empty}")
    return out


def _pieces(paragraphs: list[str], heads: frozenset[str]) -> list[tuple[int, str]]:
    """(first paragraph, text) of each piece: paragraphs packed up to `MAX_CHARS`, a longer
    paragraph cut on its own; a heading goes on with the paragraph under it."""
    out: list[tuple[int, str]] = []
    current: list[str] = []
    first = 0
    for i, para in enumerate(paragraphs):
        if current and len("\n\n".join(current + [para])) > MAX_CHARS:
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
        pieces += [(first, t) for t in split_display_passage(text, MAX_CHARS)]
    return pieces


def source_key(work: Work) -> str:
    return f"theologians/{work.scan}/{work.slug}"


def build_document(work: Work, text: dict | None = None) -> Document:
    data = text if text is not None else read_text(work.work)
    did = resolve_document_id(SOURCE, source_key(work), (SOURCE, work.slug))
    passages: list[Passage] = []
    reader, strip = ((foundations_chapters, strip_marks) if work.kind == "foundations"
                     else (way_chapters, strip_calls))
    for chapter in reader(work, data["passages"]):
        chapter_key = make_anchor(work.slug, *chapter.key.split("/"))
        pieces = _pieces([strip(q) for q in chapter.paragraphs], frozenset(chapter.heads))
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
            marks = sorted([*marks, *(mark(a, b, level=chapter.heads[content[a:b]])
                                      for a, b in paragraphs(content)
                                      if content[a:b] in chapter.heads)],
                           key=lambda m: m["at"])
            passage = Passage(
                content=content,
                reference=piece_reference(f"{work.title}, {short}", None, None, k, len(pieces)),
                anchor=anchor, chapter_key=chapter_key, chapter_label=label,
                position=len(passages), unit_label=None,
                metadata=with_headings({"pages": chapter.pages}, marks))
            passages.append(label_passage(passage, data["metadata"]["scan_id"]))
    return Document(
        id=did, collection=SOURCE, title=work.title, author=AUTHOR, year=work.year,
        metadata={"source": work.source, "source_key": source_key(work),
                  # The scan lies in `sources/theologians/`, beside this source key's folder.
                  "source_file": f"../theologians/{work.scan}/",
                  "url": f"https://archive.org/details/{work.scan}",
                  "genre": work.genre, "anchor_scheme": ANCHOR_SCHEME},
        passages=passages)


def build_documents() -> list[Document]:
    return [build_document(w) for w in WORKS]
