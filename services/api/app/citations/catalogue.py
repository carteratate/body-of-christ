"""The catalogue a citation proposer reads (#728): what the corpus holds and how to cite it.

Three levels, each containing the one before:

- ``A0``: the collections searched and how to cite in each (no work list: the model's memory).
- ``A1``: plus every work in those collections, one line each: title and author, led by the
  key to cite where those do not lead to the work alone.
- ``A2``: plus how each work's places are numbered ("Book 1-22", "I q. 1-119").

Every form A2 shows is checked against the resolver as it is built, and a work no citation
could reach (every passage retired or unsearchable, or no form that resolves) is not listed.

The text is deterministic (sorted, no clock), so the same index and collections give the same
bytes: a provider's prompt cache can hold it, and ``version`` names it in a run's records.
"""
from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from typing import Literal

from app.citations import locators as loc
from app.citations.model import Citation, PassageRow
from app.citations.resolver import CitationIndex, Work, resolve
from app.citations.resolver import _place_text as place_text
from app.citations.text import roman

Level = Literal["A0", "A1", "A2"]
LEVELS: tuple[Level, ...] = ("A0", "A1", "A2")
CATALOGUE_VERSION = "catalogue-v1"
# A2 lists at most this many named divisions of a work without numbers.
MAX_LABELS = 8

CONVENTIONS: dict[str, str] = {
    "bible": 'Bible: work = book ("Romans", "1 Corinthians", "Psalms"), locator = "8:28", "8:28-30" or a chapter '
             '"8". This Bible numbers the Psalms as the Hebrew text does; for a Greek or Latin psalm number add '
             '"(Vulgate)" to the locator.',
    "catechism": 'Catechism: work = "ccc" for the Catechism of the Catholic Church, locator = paragraph "2559" or '
                 '"1030-1032"; other catechisms by their title and a part listed below.',
    "summa": 'Summa Theologiae: work = "summa", locator = part, question, article and section: '
             '"II-II, q. 83, a. 2", "I, q. 2, a. 3, co.", "I-II, q. 90, a. 1, ad 2", "III, q. 60, prologue".',
    "church-law": 'Church law: work = "cic" for the 1983 Code of Canon Law, locator = "Can. 1055"; other texts by '
                  'title and article or paragraph.',
    "papal": 'Papal documents: work = the title ("Rerum Novarum"), locator = paragraph "15" or "§15".',
    "councils": 'Councils: work = the council or document title ("Lumen Gentium", "Council of Trent"), locator = '
                'paragraph "8", or session, decree and chapter ("Session 6, Decree on Justification, Chapter 4"), or '
                'session and canon ("Session 6, Canon 9").',
    "roman-curia": 'Roman Curia: work = the document title, locator = paragraph or section number.',
    "church-fathers": 'Church Fathers: work = the work\'s title with its author ("City of God", author "Augustine"), '
                      'locator = its divisions in order: "Book XIX, chapter 13", "Letter 130", "Homily 53".',
    "theologians": 'Theologians: work = the title with its author, locator = part, book, chapter or section as the '
                   'work divides itself.',
}
GENERAL = ("Cite only what you believe this corpus holds. A place, not a page: never an edition's page, volume "
           "or column (PL, PG, p. 123). Leave the locator empty only for a short work. Zero citations is a "
           "good answer when nothing fits.")


@dataclass(frozen=True)
class Catalogue:
    level: Level
    collections: tuple[str, ...]
    text: str
    version: str              # catalogue-v1:<hash of the text>
    works: int                # works listed (0 at A0)

    @property
    def tokens(self) -> int:
        """A conservative estimate for budgets; the provider's count is the truth."""
        return estimate_tokens(self.text)


def estimate_tokens(text: str) -> int:
    """A conservative estimate for budgets, about 2.5 characters a token: real tokenizers give
    about 3.3 on this text, so it errs high. The provider's count is the truth."""
    return (len(text) * 2 + 4) // 5


def _range(nums: list[int]) -> str:
    nums = sorted(set(nums))
    if not nums:
        return ""
    gaps = len(nums) != nums[-1] - nums[0] + 1
    return f"{nums[0]}-{nums[-1]}" + (" (some missing)" if gaps else "") if len(nums) > 1 else str(nums[0])


def _eligible(row: PassageRow) -> bool:
    return row.searchable and not row.retired and not row.document_retired


# The first number in a place's words, Arabic or Roman, and the words before it ("Hymn",
# "Dei Filius, Chapter", "Book").
_NUMBER = re.compile(r"(?<![A-Za-z0-9])(\d+|[IVXLCDM]+)(?![A-Za-z0-9])")
MAX_GROUPS = 10  # numbered groups A2 shows per work
# Works whose numbers must name their numbering (the resolver's NUMBERING_RISK): A2 shows the tag.
NUMBERING_TAG = {"church-fathers/the-epistles-of-cyprian": "ANF"}


@dataclass(frozen=True)
class _Entry:
    contents: str   # what A2 shows ("" for a work cited whole, or the Bible)
    probe: str      # one locator that resolves, to check the work's title and author


def _resolves(index: CitationIndex, work: str, locator: str, author: str | None = None) -> str | None:
    """The work a citation lands on when it resolves to passages, else None."""
    res = resolve(Citation(1, work, locator, author), index)
    if res.outcome in ("resolved", "edition_mismatch") and res.passage_ids:
        return res.work_key
    return None


def _split(text: str) -> tuple[str, int, str] | None:
    """A place's words split at its first number: (before, number, after)."""
    m = _NUMBER.search(text)
    if m is None:
        return None
    n = int(m.group(1)) if m.group(1).isdigit() else roman(m.group(1))
    if not n:
        return None
    return text[:m.start()].strip(" ,.;:"), n, text[m.end():].strip(" ,.;:")


def _form(head: str, nums: str) -> str:
    return f"{head} {nums}".strip()


def _numbered(work: Work, index: CitationIndex, rows: list[PassageRow]) -> list[tuple[str, str]]:
    """(shown text, a locator that resolves) for each group of numbered places that resolves
    as shown. A group is the places sharing the words before their first number."""
    groups: dict[str, list[tuple[int, str]]] = {}
    for row in rows:
        words = re.sub(r"\s*\([^)]*\)", "", loc.PART_OF.sub("", place_text(row))).strip()  # "(Ben. 71)"
        if (sp := _split(words)) is not None:
            groups.setdefault(sp[0], []).append((sp[1], sp[2]))
    tag = f" ({NUMBERING_TAG[work.key]})" if work.key in NUMBERING_TAG else ""
    out: list[tuple[str, str]] = []
    for head in groups:  # reading order
        nums = sorted({n for n, _ in groups[head]})
        probes = [_form(head, str(n)) + tag for n in sorted({nums[0], nums[len(nums) // 2], nums[-1]})]
        if all(_resolves(index, work.key, pr) == work.key for pr in probes):
            shown = _range(nums)
            missing = " (some missing)" if shown.endswith(" (some missing)") else ""
            out.append((_form(head, shown.removesuffix(missing)) + tag + missing, probes[0]))
            continue
        # The number repeats under different parts ("Book 3" holds chapters 1-25, as does
        # every book): one level down for each, where that resolves.
        for n in nums[:MAX_GROUPS]:
            subs: dict[str, list[int]] = {}
            for m, rest in groups[head]:
                if m == n and (sp2 := _split(rest)) is not None:
                    subs.setdefault(sp2[0], []).append(sp2[1])
            for head2, ns in sorted(subs.items()):
                first = ", ".join(x for x in (_form(head, str(n)), head2) if x)
                pr = [f"{first} {k}" for k in sorted({min(ns), max(ns)})]
                if all(_resolves(index, work.key, x) == work.key for x in pr):
                    out.append((f"{first} {_range(ns)}", pr[0]))
    return out[:MAX_GROUPS]


def _named(index: CitationIndex, work: Work, rows: list[PassageRow]) -> list[str]:
    """Parts named in words only, each by its shortest opening that resolves to it."""
    shown: list[str] = []
    for row in rows:
        text = loc.PART_OF.sub("", place_text(row)).split(";")[0].strip(" ,.;:")  # ";" separates parts here
        segments = [x.strip() for x in re.split(r",| · ", text) if x.strip()]
        for k in range(1, len(segments) + 1):
            cand = ", ".join(segments[:k])
            if cand in shown or "|" in cand:  # the catalogue's own separator
                break
            res = resolve(Citation(1, work.key, cand), index)
            if res.outcome == "resolved" and row.passage_id in res.passage_ids:
                shown.append(cand)
                break
        if len(shown) > MAX_LABELS:
            break
    return shown


def _entry(work: Work, index: CitationIndex) -> _Entry | None:
    """What A2 shows for a work, every form checked against the resolver. None when no
    citation could reach an eligible passage of it."""
    rows = [(r, p) for r, p in zip(work.rows, work.places, strict=True) if _eligible(r)]
    if not rows:
        return None
    if work.scheme == "summa":
        by_part: dict[str, list[int]] = {}
        for _r, p in rows:
            if isinstance(p, loc.SummaPlace) and p.part and p.question is not None:
                by_part.setdefault(p.part, []).append(p.question)
        parts = sorted(by_part.items(), key=lambda kv: loc.SUMMA_PARTS.index(kv[0]))
        if not parts:
            return None
        return _Entry("; ".join(f"{part} q. {_range(qs)}" for part, qs in parts), f"{parts[0][0]}, q. {min(parts[0][1])}")
    if work.scheme == "bible":
        return _Entry("", "1")
    numbered = _numbered(work, index, [r for r, p in rows if isinstance(p, tuple) and p])
    named = _named(index, work, [r for r, p in rows if not p])
    if not numbered and not named:
        return _Entry("", "") if _resolves(index, work.key, "") == work.key else None
    text = "; ".join(t for t, _ in numbered)
    if named:
        listed = "parts: " + "; ".join(named[:MAX_LABELS]) + ("; ..." if len(named) > MAX_LABELS else "")
        text = f"{text}; {listed}" if text else listed
    return _Entry(text, numbered[0][1] if numbered else named[0])


def _line(work: Work, index: CitationIndex, entry: _Entry, level: Level) -> str:
    """title | author [| contents], led by the key to cite when the title and author alone do
    not lead to this work."""
    by_title = _resolves(index, work.title, entry.probe, work.author) == work.key
    cells = ([] if by_title else [f'work="{work.key}"']) + [work.title]
    if work.author:
        cells.append(work.author)
    if level == "A2" and entry.contents:
        cells.append(entry.contents)
    return " | ".join(cells)


def build(index: CitationIndex, level: Level, collections: tuple[str, ...] | frozenset[str]) -> Catalogue:
    """The catalogue for these collections at this level. Works outside them, and works no
    citation could reach (every passage retired or unsearchable, or no form that resolves),
    are not listed."""
    if level not in LEVELS:
        raise ValueError(f"level must be one of {LEVELS}, not {level!r}")
    cols = tuple(sorted(set(collections)))
    lines = ["# Collections searched and how to cite them", GENERAL]
    lines += [f"- {CONVENTIONS.get(c, f'{c}: work = the title, locator = its numbered division.')}" for c in cols]
    listed = 0
    if level != "A0":
        works = sorted((w for w in index.works.values() if w.collection in cols),
                       key=lambda w: (cols.index(w.collection), w.key))
        lines.append("\n# Works held: title | author" + (" | how its places are numbered" if level == "A2" else "")
                     + '\nCite a work by its title and author, or as work="..." where a line starts with one.')
        current = None
        books: list[str] = []
        for w in works:
            entry = _entry(w, index)
            if entry is None:
                continue
            if w.collection != current:
                if books:  # the Bible's books on one line: their names are how they are cited
                    lines.append("; ".join(books))
                    books = []
                current = w.collection
                lines.append(f"## {current}")
            listed += 1
            if w.scheme == "bible":
                books.append(w.title)
            else:
                lines.append(_line(w, index, entry, level))
        if books:
            lines.append("; ".join(books))
    text = "\n".join(lines) + "\n"
    digest = hashlib.sha256(f"{CATALOGUE_VERSION}\n{text}".encode()).hexdigest()[:16]
    return Catalogue(level, cols, text, f"{CATALOGUE_VERSION}:{digest}", listed)
