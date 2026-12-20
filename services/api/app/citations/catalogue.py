"""The catalogue a citation proposer reads (#728): what the corpus holds and how to cite it.

Three levels, each containing the one before:

- ``A0``: the collections searched and how to cite in each (no work list: the model's memory).
- ``A1``: plus every work in those collections, one line each: key, title, author.
- ``A2``: plus, for structured works, their top divisions ("book 1-22", "q. 1-119 in I").

The text is deterministic (sorted, no clock), so the same index and collections give the same
bytes: a provider's prompt cache can hold it, and ``version`` names it in a run's records.
"""
from __future__ import annotations

import hashlib
from dataclasses import dataclass
from typing import Literal

from app.citations import locators as loc
from app.citations.resolver import CitationIndex, Work
from app.citations.resolver import _place_text as place_text

Level = Literal["A0", "A1", "A2"]
LEVELS: tuple[Level, ...] = ("A0", "A1", "A2")
CATALOGUE_VERSION = "catalogue-v1"
# A2 lists at most this many named divisions of a work without numbers.
MAX_LABELS = 8
LABEL_WORDS = 6  # a label's first words: the resolver matches a named part by its opening words

CONVENTIONS: dict[str, str] = {
    "bible": 'Bible: work = book ("Romans", "1 Corinthians", "Psalms"), locator = "8:28", "8:28-30" or a chapter '
             '"8". This Bible numbers the Psalms as the Hebrew text does; for a Greek or Latin psalm number add '
             '"(Vulgate)" to the locator.',
    "catechism": 'Catechism: work = "ccc" for the Catechism of the Catholic Church, locator = paragraph "2559" or '
                 '"1030-1032"; the Roman Catechism by its title and part.',
    "summa": 'Summa Theologiae: work = "summa", locator = part, question, article and section: '
             '"II-II, q. 83, a. 2", "I, q. 2, a. 3, co.", "I-II, q. 90, a. 1, ad 2", "III, q. 60, prologue".',
    "church-law": 'Church law: work = "cic" for the 1983 Code of Canon Law, locator = "Can. 1055"; other texts by '
                  'title and article or paragraph.',
    "papal": 'Papal documents: work = the title ("Rerum Novarum"), locator = paragraph "15" or "§15".',
    "councils": 'Councils: work = the council or document title ("Lumen Gentium", "Council of Trent"), locator = '
                'paragraph "8", or session and chapter ("Session 6, Chapter 4"), or canon ("Canon VII").',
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
        """An estimate (about four characters a token) for budgets; the provider's count is the truth."""
        return estimate_tokens(self.text)


def estimate_tokens(text: str) -> int:
    return (len(text) + 3) // 4


def _range(nums: list[int]) -> str:
    nums = sorted(set(nums))
    if not nums:
        return ""
    gaps = len(nums) != nums[-1] - nums[0] + 1
    return f"{nums[0]}-{nums[-1]}" + (" (some missing)" if gaps else "") if len(nums) > 1 else str(nums[0])


def contents(work: Work) -> str:
    """A work's top divisions, briefly: "book 1-22", "I q. 1-119; I-II q. 1-114", "chapters 1-28"."""
    if work.scheme == "summa":
        by_part: dict[str, list[int]] = {}
        for p in work.places:
            if isinstance(p, loc.SummaPlace) and p.part and p.question is not None:
                by_part.setdefault(p.part, []).append(p.question)
        return "; ".join(f"{part} q. {_range(qs)}" for part, qs in
                         sorted(by_part.items(), key=lambda kv: loc.SUMMA_PARTS.index(kv[0])))
    if work.scheme == "bible":
        chapters = [c for p in work.places if isinstance(p, loc.BiblePlace) and p.chapter_end < 10**6
                    for c in range(p.chapter, p.chapter_end + 1)]
        return f"chapters {_range(chapters)}" if chapters else ""
    tops: dict[str, list[int]] = {}
    for p in work.places:
        if isinstance(p, tuple) and p:
            kind, lo, hi = p[0]
            tops.setdefault(kind or "#", []).extend(range(lo, min(hi, lo + 500) + 1))
    numbered = ""
    if tops:
        kind = max(tops, key=lambda k: (len(set(tops[k])), k))  # the kind most passages start with
        word = "number" if kind == "#" else kind
        numbered = f"{word} {_range(tops[kind])}"
    first: dict[str, str] = {}  # label key -> its first row's own wording, in reading order
    for row, lab, p in zip(work.rows, work.labels, work.places, strict=True):
        if lab and lab not in first and not p:  # a part named in words only
            text = loc.PART_OF.sub("", place_text(row)).strip(" ,.;:")
            words = text.split()
            first[lab] = " ".join(words[:LABEL_WORDS]) + (" ..." if len(words) > LABEL_WORDS else "")
    if not first or (len(first) == 1 and not numbered):
        return numbered
    shown = list(first.values())[:MAX_LABELS]
    named = "parts: " + "; ".join(shown) + ("; ..." if len(first) > MAX_LABELS else "")
    return f"{numbered}; {named}" if numbered else named


def build(index: CitationIndex, level: Level, collections: tuple[str, ...] | frozenset[str]) -> Catalogue:
    """The catalogue for these collections at this level. Works outside them are not listed."""
    if level not in LEVELS:
        raise ValueError(f"level must be one of {LEVELS}, not {level!r}")
    cols = tuple(sorted(set(collections)))
    lines = ["# Collections searched and how to cite them", GENERAL]
    lines += [f"- {CONVENTIONS.get(c, f'{c}: work = the title, locator = its numbered division.')}" for c in cols]
    works = []
    if level != "A0":
        works = sorted((w for w in index.works.values() if w.collection in cols),
                       key=lambda w: (cols.index(w.collection), w.key))
        lines.append("\n# Works held (key | title | author" + (" | contents)" if level == "A2" else ")"))
        current = None
        for w in works:
            if w.collection != current:
                current = w.collection
                lines.append(f"## {current}")
            parts = [w.key, w.title, w.author or ""]
            if level == "A2":
                parts.append(contents(w))
            lines.append(" | ".join(parts).rstrip(" |"))
    text = "\n".join(lines) + "\n"
    digest = hashlib.sha256(f"{CATALOGUE_VERSION}\n{text}".encode()).hexdigest()[:16]
    return Catalogue(level, cols, text, f"{CATALOGUE_VERSION}:{digest}", len(works))
