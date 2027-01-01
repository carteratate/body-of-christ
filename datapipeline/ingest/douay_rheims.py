"""The Douay-Rheims Bible (Challoner's revision, American edition of 1899), the second
Bible readers can choose beside WEB-C (Carter, 31 Dec 2026).

Source: eBible.org's `engDRA` USFM, public domain. Its text comes from a scan and carries
about 2,600 misread, dropped or misprinted words and marks, 43 missing Psalm titles and
three missing openings (Sirach's prologue, the preface to Lamentations and the heading of
Jeremiah's letter). `bible_douay_corrections.csv` mends them: each row was confirmed
against Project Gutenberg's text and scans of the printed editions, and must match its
verse exactly once, or the build stops.

Passages: the Douay-Rheims has no headings of its own, and its vectors are not made. Each
passage holds the verses that one WEB-C passage holds, and names it in `parallel` (a list
of WEB-C anchors), so vector search over WEB-C can hand over the Douay-Rheims text.
`bible_douay_verses.csv` says which WEB-C verse each Douay-Rheims verse renders, for every
verse of both.
  - A verse goes to the passage of its WEB-C verse (`goes_with` says which where its verses
    fall in two passages); a verse only the Douay-Rheims has goes with the one before it.
  - A passage never crosses a Douay-Rheims chapter. Where that leaves a scrap of a WEB-C
    passage that stands mainly elsewhere, the scrap joins its neighbour.
  - A passage longer than one card is split, as in WEB-C.

Numbering: the Douay-Rheims's own, with WEB-C's in brackets where the chapter or the first
verse differs: "Psalms 22:1–6 (23:1–6)". Its anchors open with `dra`.
"""
from __future__ import annotations

import csv
import glob
import os
import re
from collections import Counter, defaultdict
from dataclasses import dataclass

from identity import anchor as make_anchor
from ingest import bible
from ingest.bible import BookVerses, Verse
from ingest.pieces import piece_reference
from model import Document, Passage
from normalize.text import clean_text
from registry import ANCHOR_SCHEME, anchor_slug, resolve_document_id

TRANSLATION = "DRA"
ANCHOR_PREFIX = "dra"
_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
USFM_DIR = os.path.join(_ROOT, "sources", "bible", "engDRA_usfm")
CORRECTIONS_PATH = os.path.join(_ROOT, "bible_douay_corrections.csv")
VERSES_PATH = os.path.join(_ROOT, "bible_douay_verses.csv")
# eBible files the Douay-Rheims's Esther and Daniel under the Hebrew books' codes.
CODE_TO_BOOK = {**{c: b for c, b in bible._USFM_CODE_TO_BOOK.items() if c not in ("ESG", "DAG")},
                "EST": "Esther", "DAN": "Daniel"}
# A run this short, of a WEB-C passage that stands mainly elsewhere, joins its neighbour.
SCRAP_VERSES, SCRAP_CHARS = 2, 300
# A passage is linked to a WEB-C passage when it renders at least this much of it.
LINK_SHARE = 0.25
# A chapter label names a WEB-C chapter that renders at least this much of the chapter.
CHAPTER_SHARE = 0.15

Ref = tuple[int, int]


# --------------------------------------------------------------------------- the text

def load_corrections(path: str = CORRECTIONS_PATH) -> dict[str, dict[str, list[tuple[str, str, str]]]]:
    """(source text, corrected text, kind) by book and verse label."""
    out: dict[str, dict[str, list]] = defaultdict(lambda: defaultdict(list))
    with open(path, encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            out[r["book"]][r["verse"]].append((r["printed_in_source"], r["corrected"], r["kind"]))
    return out


def correct_verse(where: str, text: str, rows: list[tuple[str, str, str]]) -> str:
    """`text` with each row's words put right; every row is read against the source text,
    so their order is of no matter. A `title` row opens the verse."""
    padded, cuts, titles = f" {text} ", [], []
    for old, new, kind in rows:
        if kind == "title":
            titles.append(new)
            continue
        at = [m.start() + 1 for m in re.finditer(f"(?= {re.escape(old)} )", padded)]
        if not old or len(at) != 1:
            raise ValueError(f"{where}: correction {old!r} matches {len(at)} times")
        cuts.append((at[0], at[0] + len(old), new))
    cuts.sort()
    if any(a[1] > b[0] for a, b in zip(cuts, cuts[1:])):
        raise ValueError(f"{where}: corrections overlap")
    for start, end, new in reversed(cuts):
        padded = padded[:start] + new + padded[end:]
    return " ".join([*titles, *padded.split()])


def load_books(usfm_dir: str = USFM_DIR, corrections_path: str = CORRECTIONS_PATH
               ) -> dict[str, BookVerses]:
    """Each book's corrected verses, in the source's order."""
    corrections = load_corrections(corrections_path)
    books: dict[str, BookVerses] = {}
    for path in sorted(glob.glob(os.path.join(usfm_dir, "*.usfm"))):
        code = bible._book_code_from_usfm(path)
        name = CODE_TO_BOOK.get(code)
        if name is None:
            raise ValueError(f"{path}: unknown book code {code!r}")
        rows = corrections.pop(name, {})
        prologue = " ".join(new for _, new, _ in rows.pop("prologue", []))
        verses = [Verse(name, ch, v, correct_verse(f"{name} {ch}:{v}", text,
                                                   rows.pop(f"{ch}:{v}", [])))
                  for (ch, v), text in sorted(bible.parse_usfm_file(path).items())]
        if rows:
            raise ValueError(f"{name}: corrections to verses it lacks: {sorted(rows)}")
        books[name] = BookVerses(name=name, book_code=code, testament=bible._BOOK_TESTAMENT[name],
                                 verses=verses, usfm_path=path, prologue=prologue)
    if corrections:
        raise ValueError(f"corrections to books the source lacks: {sorted(corrections)}")
    return books


# --------------------------------------------------------------------------- the verse table

@dataclass(frozen=True)
class VerseRow:
    douay: tuple[Ref, ...]
    web: tuple[Ref, ...]
    goes_with: Ref | None


def _refs(text: str, verses: list[Ref], where: str) -> tuple[Ref, ...]:
    """The verses of a cell ("3:1", "3:1-3:5"), read off the book's own verse list."""
    if not text:
        return ()
    first, _, last = text.partition("-")
    a, b = (tuple(int(x) for x in t.split(":")) for t in (first, last or first))
    if a not in verses or b not in verses or verses.index(b) < verses.index(a):
        raise ValueError(f"{where}: {text} is not a run of verses")
    return tuple(verses[verses.index(a):verses.index(b) + 1])


def load_verse_table(douay: dict[str, list[Ref]], web: dict[str, list[Ref]],
                     path: str = VERSES_PATH) -> dict[str, list[VerseRow]]:
    """The table's rows by book. Raises unless every verse of the Douay-Rheims stands in
    exactly one row and every WEB-C verse in at least one."""
    table: dict[str, list[VerseRow]] = defaultdict(list)
    with open(path, encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            name = r["book"]
            goes = _refs(r["goes_with"], web[name], name)
            table[name].append(VerseRow(_refs(r["douay"], douay[name], name),
                                        _refs(r["world_english"], web[name], name),
                                        goes[0] if goes else None))
    for name in douay:
        held = Counter(v for row in table[name] for v in row.douay)
        wrong = sorted(set(douay[name]) ^ set(held)) + sorted(v for v, n in held.items() if n > 1)
        lost = sorted(set(web[name]) - {v for row in table[name] for v in row.web})
        if wrong or lost:
            raise ValueError(f"{name}: the verse table misplaces Douay-Rheims {wrong[:5]} "
                             f"and omits WEB-C {lost[:5]}")
    return table


def web_verse_of(rows: list[VerseRow]) -> dict[Ref, tuple[tuple[Ref, ...], Ref | None]]:
    """Each Douay-Rheims verse's WEB-C verses, and the one whose passage it goes to. A row
    of equal length on both sides pairs its verses one to one."""
    out: dict[Ref, tuple[tuple[Ref, ...], Ref | None]] = {}
    for row in rows:
        paired = len(row.douay) == len(row.web)
        for i, v in enumerate(row.douay):
            web = (row.web[i],) if paired else row.web
            out[v] = (web, row.goes_with or (web[0] if web else None))
    return out


# --------------------------------------------------------------------------- grouping

@dataclass
class WebPassage:
    anchor: str
    title: str | None
    verses: dict[Ref, int]      # its verses, with how many characters it holds of each


def web_passages(doc: Document) -> list[WebPassage]:
    out = []
    for p in doc.passages:
        if p.unit_label is None:
            continue                                    # Sirach's prologue
        chapter = int(p.chapter_label.rsplit(" ", 1)[1])
        out.append(WebPassage(p.anchor, p.metadata.get("pericope"), {
            (chapter, int(label.split(":")[1])): len(text)
            for label, raw in bible._verse_units(p.content, chapter, int(p.unit_label))
            if (text := bible._LEADING_MARKER.sub("", raw).strip())}))  # some are empty
    return out


@dataclass
class Run:
    chapter: int
    home: int                   # the WEB-C passage it goes to
    verses: list[Verse]

    @property
    def size(self) -> int:
        return sum(len(v.text) for v in self.verses)


def group_verses(verses: list[Verse], renders: dict[Ref, tuple[tuple[Ref, ...], Ref | None]],
                 passages: list[WebPassage]) -> list[Run]:
    """Consecutive verses of a chapter that go to one WEB-C passage, scraps joined."""
    home_of: dict[Ref, int] = {}
    for i, p in enumerate(passages):
        for v in p.verses:
            home_of.setdefault(v, i)
    homes: dict[Ref, int] = {}
    previous = None
    for v in verses:
        goes = renders[(v.chapter, v.verse)][1]
        previous = previous if goes is None else home_of[goes]
        if previous is None:
            raise ValueError(f"{v.book} {v.chapter}:{v.verse} opens the book and has no place")
        homes[(v.chapter, v.verse)] = previous

    chapters: dict[int, list[Run]] = {}
    for v in verses:
        runs = chapters.setdefault(v.chapter, [])
        home = homes[(v.chapter, v.verse)]
        if runs and runs[-1].home == home:
            runs[-1].verses.append(v)
        else:
            runs.append(Run(v.chapter, home, [v]))

    weight = Counter()
    for runs in chapters.values():
        for r in runs:
            weight[r.home] += r.size
    out: list[Run] = []
    for runs in chapters.values():
        kept: list[Run] = []
        waiting: list[Verse] = []           # a scrap that opens its chapter
        for i, r in enumerate(runs):
            scrap = (len(runs) > 1 and len(r.verses) <= SCRAP_VERSES and r.size < SCRAP_CHARS
                     and r.size < weight[r.home] / 2)
            if scrap and kept:
                kept[-1].verses.extend(r.verses)
            elif scrap and i + 1 < len(runs):
                waiting.extend(r.verses)
            elif kept and kept[-1].home == r.home and not waiting:
                kept[-1].verses.extend(r.verses)    # a scrap stood between the two
            else:
                r.verses[:0], waiting = waiting, []
                kept.append(r)
        out += kept
    return out


# --------------------------------------------------------------------------- references

def _label(ref: Ref) -> str:
    return f"{ref[0]}:{ref[1]}"


def _with_usual(name: str, first: Ref, last: Ref, web: list[Ref]) -> str:
    """"Psalms 22:1–6 (23:1–6)": WEB-C's numbers follow where the chapter or the first
    verse differs."""
    own = piece_reference(name, _label(first), _label(last), 1, 1)
    if not web or web[0] == first:
        return own
    usual = piece_reference("", _label(min(web)), _label(max(web)), 1, 1).strip()
    return f"{own} ({usual})"


def _chapter_labels(name: str, runs: list[Run], passages: list[WebPassage]) -> dict[int, str]:
    """"Psalms 22 (23)", "Psalms 9 (9–10)": the WEB-C chapters that render a real part of
    the chapter, where they are not the chapter itself."""
    sizes: dict[int, Counter] = defaultdict(Counter)
    for r in runs:
        sizes[r.chapter][min(passages[r.home].verses)[0]] += r.size
    out = {}
    for chapter, by_web in sizes.items():
        usual = sorted(c for c, n in by_web.items() if n >= CHAPTER_SHARE * by_web.total())
        out[chapter] = f"{name} {chapter}"
        if usual != [chapter]:
            out[chapter] += f" ({usual[0]}{f'–{usual[-1]}' if len(usual) > 1 else ''})"
    return out


# --------------------------------------------------------------------------- documents

def _link(pieces: list[tuple[Passage, list[Ref]]], passages: list[WebPassage],
          renders: dict[Ref, tuple[tuple[Ref, ...], Ref | None]]) -> list[str]:
    """Write each piece's `parallel`; return the anchors of WEB-C passages no piece
    renders."""
    # How much of each WEB-C verse each piece renders: split evenly among the verses that
    # render it.
    rendered_by = Counter(w for _, held in pieces for v in held for w in renders[v][0])
    shares: list[Counter] = []
    home_of = [(p, v) for p in range(len(passages)) for v in passages[p].verses]
    holders: dict[Ref, list[int]] = defaultdict(list)
    for p, v in home_of:
        holders[v].append(p)
    totals = [max(1, sum(p.verses.values())) for p in passages]
    for _, held in pieces:
        share: Counter = Counter()
        for v in held:
            for w in renders[v][0]:
                for p in holders.get(w, ()):
                    share[p] += passages[p].verses[w] / rendered_by[w] / totals[p]
        shares.append(share)
    linked: list[set[int]] = [{p for p, s in share.items() if s >= LINK_SHARE}
                              for share in shares]
    for p in range(len(passages)):
        if not any(p in chosen for chosen in linked):
            best = max(range(len(pieces)), key=lambda i: shares[i][p])
            if shares[best][p] > 0:
                linked[best].add(p)
    for (passage, _), share, chosen in zip(pieces, shares, linked):
        if not chosen and share:
            chosen.add(max(share, key=lambda p: (share[p], -p)))
        passage.metadata["parallel"] = [passages[p].anchor for p in sorted(chosen)]
    return [passages[p].anchor for p in range(len(passages))
            if not any(p in chosen for chosen in linked)]


def build_book(book: BookVerses, rows: list[VerseRow], web: Document) -> Document:
    name = book.name
    source_key = f"bible/{TRANSLATION}/{book.book_code}"
    slug = anchor_slug("bible", web.metadata["source_key"]) or bible.slugify_book(name)
    scheme = (ANCHOR_PREFIX, slug)
    renders = web_verse_of(rows)
    passages = web_passages(web)
    base = {"testament": book.testament, "translation": TRANSLATION}
    runs = group_verses(book.verses, renders, passages)
    labels = _chapter_labels(name, runs, passages)

    built: list[Passage] = []
    if book.prologue:
        key = make_anchor(*scheme, "prologue")
        built.append(Passage(content=clean_text(book.prologue), reference=f"{name}, Prologue",
                             anchor=key, chapter_key=key, chapter_label="Prologue", position=0,
                             metadata={**base, "parallel": [make_anchor(slug, "prologue")]}))
    pieces: list[tuple[Passage, list[Ref]]] = []
    for run in runs:
        tuples = [(v.chapter, v.verse, v.text) for v in run.verses]
        content = clean_text(bible._join_with_verse_markers(tuples))
        title = passages[run.home].title
        for text, _, label, anchor, units, (first, last) in bible._pieces(
                name, run.chapter, tuples, content,
                make_anchor(*scheme, run.chapter, run.verses[0].verse)):
            a, b = (tuple(int(x) for x in t.split(":")) for t in (first, last))
            held = [(c, v) for c, v, _ in tuples if a <= (c, v) <= b]
            usual = [w for v in held for w in renders[v][0]]
            # A verse WEB-C has far from the rest (Esther 11:1 is its 10:14) is not cited.
            usual = [w for w in usual if w in passages[run.home].verses] or usual
            passage = Passage(
                content=text, reference=_with_usual(name, a, b, usual), anchor=anchor,
                chapter_key=make_anchor(*scheme, run.chapter),
                chapter_label=labels[run.chapter], position=len(built), unit_label=label,
                metadata={**({"pericope": title} if title else {}), **base},
                source_units=units)
            built.append(passage)
            pieces.append((passage, held))
    placed = [v for _, held in pieces for v in held]
    if placed != [(v.chapter, v.verse) for v in book.verses]:
        raise ValueError(f"{name}: passages do not hold every verse once, in order")
    unrendered = _link(pieces, passages, renders)
    return Document(
        id=resolve_document_id("bible", source_key, ("bible", TRANSLATION, name)),
        collection="bible", title=name, translation=TRANSLATION,
        metadata={"testament": book.testament, "source_key": source_key,
                  "source_file": "engDRA_usfm/",
                  "anchor_scheme": ANCHOR_SCHEME,
                  **({"unrendered": unrendered} if unrendered else {})},
        passages=built)


def build_documents(web_documents: list[Document] | None = None) -> list[Document]:
    web = {d.title: d for d in (bible.build_documents() if web_documents is None
                                else web_documents)}
    books = load_books()
    if set(books) != set(web):
        raise ValueError(f"the two Bibles hold different books: {sorted(set(books) ^ set(web))}")
    table = load_verse_table(
        {n: [(v.chapter, v.verse) for v in b.verses] for n, b in books.items()},
        {n: sorted({v for p in web_passages(d) for v in p.verses}) for n, d in web.items()})
    return [build_book(books[n], table[n], web[n]) for n in sorted(books)]
