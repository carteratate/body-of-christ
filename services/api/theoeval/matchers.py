"""Passage matchers shared by the corpus integrity checks and the evaluation (gap G20).

``Match`` describes a passage by the facts that identify it: its document or work, its
anchor (a unit and its later pieces), its citation and the range it cites, its speaker's role
and voice, its author. It was written for ``scripts/republish_checks.py``, which still uses it
unchanged; here it also reads the evaluation's ``Passage`` records, so a case can assert that
a named passage is shown.

The two uses stay apart. Corpus integrity (does the corpus hold this passage, retired or
not, with these facts) belongs to the republish checks and reads the database. Ranking
quality (did a search show it, and how high) belongs to the evaluation and reads a run's
records. The matcher is the only thing they share.

A matcher reads its facts by name from whatever it is given, so any object with these
attributes works: the republish checks' ``Hit`` or a ``theoeval.records.Passage``. A fact the
object does not carry counts as absent: a ``text`` condition never matches a ``Passage``,
which holds no text. ``label``, ``text``, ``text_source``, ``text_status`` and ``work_key``
read facts only the republish checks' corpus rows carry (a ``Passage`` has ``work_id``, not
``work_key``); on the evaluation's records they never match. A speaker's role is not a
condition yet: live runs do not record one.
"""
from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

from theoeval.metrics import reference_matches


def _get(p: Any, name: str) -> Any:
    return getattr(p, name, None)


def _document(p: Any) -> str | None:
    return _get(p, "document_id")


def _anchor_in(anchor: str | None, unit: str) -> bool:
    """The unit and its later pieces: "nostra-aetate/4" holds "nostra-aetate/4" and
    "nostra-aetate/4/from-e18", not "nostra-aetate/40"."""
    return anchor == unit or (anchor or "").startswith(unit + "/")


@dataclass(frozen=True)
class Match:
    """A passage, described by the facts that identify it. Every field set must hold."""

    document: str | None = None
    collection: str | None = None
    # The unit and its later pieces: "nostra-aetate/4" matches "nostra-aetate/4" and
    # "nostra-aetate/4/from-e18", not "nostra-aetate/40".
    anchor: str | None = None
    reference: str | None = None    # regex, searched
    label: str | None = None        # regex on unit_label, searched
    text: str | None = None         # substring of the text, any case
    voice: str | None = None
    text_source: str | None = None
    text_status: str | None = None
    work_key: str | None = None
    author: str | None = None       # regex on the author the card shows
    what: str = ""                  # how --list names it; generated when empty
    # Added for the evaluation (G20):
    work: str | None = None         # regex on the document's title, any case
    # A citation the card's must equal or open with, metrics.reference_matches' rule: "John 3:16"
    # meets "John 3:16-21", never "John 3:1-21". Containment in a range is not read yet.
    cites: str | None = None

    def matches(self, hit: Any, registry: Any = None) -> bool:
        if self.document and _document(hit) != self.document:
            return False
        if self.collection and _get(hit, "collection") != self.collection:
            return False
        if self.anchor and not _anchor_in(_get(hit, "anchor"), self.anchor):
            return False
        if self.reference and not re.search(self.reference, _get(hit, "reference") or ""):
            return False
        if self.label and not re.search(self.label, _get(hit, "unit_label") or ""):
            return False
        if self.text and self.text.lower() not in (_get(hit, "content") or "").lower():
            return False
        for name in ("voice", "text_source", "text_status", "work_key"):
            wanted = getattr(self, name)
            if wanted and _get(hit, name) != wanted:
                return False
        if self.author and not re.search(self.author, _get(hit, "author") or ""):
            return False
        if self.work and not re.search(self.work, _get(hit, "document_title") or "", re.IGNORECASE):
            return False
        if self.cites and not reference_matches(self.cites, _get(hit, "reference")):
            return False
        return True

    def describe(self) -> str:
        if self.what:
            return self.what
        parts = []
        if self.work:
            parts.append(f"work /{self.work}/")
        if self.anchor:
            parts.append(f"anchor {self.anchor}")
        if self.reference:
            parts.append(f"citation /{self.reference}/")
        if self.cites:
            parts.append(f"citing {self.cites}")
        if self.label:
            parts.append(f"label /{self.label}/")
        if self.text:
            parts.append(f'text "{self.text}"')
        for name in ("voice", "text_source", "text_status", "work_key", "collection"):
            if getattr(self, name):
                parts.append(f"{name} {getattr(self, name)}")
        if self.author:
            parts.append(f"author /{self.author}/")
        if self.document:
            parts.append(f"in document {self.document[:8]}")
        return "a passage with " + ", ".join(parts)


# --- Ranking assertions over the cards a search showed ---------------------------------


@dataclass(frozen=True)
class Found:
    ok: bool
    rank: int | None    # the first matching card, 1-based
    detail: str


def _short(p: Any) -> str:
    return f"{_get(p, 'reference') or _get(p, 'anchor') or _get(p, 'passage_id') or _get(p, 'id')}"


def shows(match: Match, shown: Sequence[Any], within: int | None = None) -> Found:
    """At least one of the cards shown (the first ``within`` when set) matches."""
    for i, p in enumerate(shown[:within] if within else shown, 1):
        if match.matches(p):
            return Found(True, i, f"card {i}: {_short(p)}")
    where = f" in the first {within}" if within else ""
    return Found(False, None, f"no card{where} is {match.describe()}")


def shows_first(match: Match, shown: Sequence[Any]) -> Found:
    if shown and match.matches(shown[0]):
        return Found(True, 1, f"first card: {_short(shown[0])}")
    return Found(False, None, f"the first card is not {match.describe()}")


def never_shows(match: Match, shown: Sequence[Any]) -> Found:
    bad = [i for i, p in enumerate(shown, 1) if match.matches(p)]
    if bad:
        return Found(False, bad[0], f"card {bad[0]} is {match.describe()}: {_short(shown[bad[0] - 1])}")
    return Found(True, None, f"none of {len(shown)} cards is {match.describe()}")
