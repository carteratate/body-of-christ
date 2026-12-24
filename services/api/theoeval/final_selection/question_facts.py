"""What each development-30 question plainly is, and plainly asks for.

Written on 24 Dec 2026 from the question text alone, for diagnosis. Nothing here enters a
score, and nothing says which passages an open question ought to show. A requirement is
listed only where the question itself names it: a work, an author, a period, a council, two
things to compare, or what "the Church" teaches. A match says the reader was shown something
from what they named, never that it answered them.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

TYPES = {
    "author": "About one author", "work": "About one work", "comparison": "Compares named sources",
    "historical": "Historical", "theological": "Broad theological", "practical": "Practical or pastoral",
}
# Anything not named is broad theological.
TYPE_OF = {
    "new-003": "author", "legacy-053": "author", "new-005": "work", "legacy-012": "work", "new-009": "comparison",
    "new-001": "historical", "new-017": "historical", "legacy-003": "practical", "legacy-016": "practical",
    "legacy-019": "practical",
}


@dataclass(frozen=True)
class Requirement:
    kind: str   # work, author, period, subject, source
    asks: str   # in the reader's terms
    how: str    # how a match is told, in words
    match: Callable[[Any], bool]  # takes a candidate: document_title, author, collection, reference, content


def _title(*starts: str) -> Callable[[Any], bool]:
    return lambda c: any((c.document_title or "").startswith(s) for s in starts)


def _author(name: str) -> Callable[[Any], bool]:
    return lambda c: name in (c.author or "")


def _text(*patterns: str) -> Callable[[Any], bool]:
    found = [re.compile(p, re.IGNORECASE) for p in patterns]
    return lambda c: all(p.search(c.content or "") for p in found)


_OFFICIAL = ("catechism", "councils", "papal", "roman-curia", "church-law")
_SECOND = re.compile(r"Justin|Ignatius|Polycarp|Irenaeus|Tertullian|Barnabas|Aristides|Athenagoras|Theophilus|Hermas|Papias")
_SECOND_TITLES = ("The Teaching of the Twelve Apostles", "Epistle to Diognetus", "The Martyrdom of Justin", "The Martyrdom of Polycarp",
                  "The Passion of the Scillitan", "Fragments from the Lost Writings of Irenaeus")


def _second_century(c: Any) -> bool:
    return bool(_SECOND.search(c.author or "")) or _title(*_SECOND_TITLES)(c)


def _church(asks: str) -> Requirement:
    return Requirement("source", asks, "a passage from the catechisms, councils, popes, Roman offices or church law",
                       lambda c: c.collection in _OFFICIAL)


REQUIREMENTS: dict[str, tuple[Requirement, ...]] = {
    "new-009": (
        Requirement("work", "Leo XIII's Rerum Novarum", "a passage from that encyclical", _title("Rerum Novarum")),
        Requirement("work", "John Paul II's Centesimus Annus", "a passage from that encyclical", _title("Centesimus Annus"))),
    "new-005": (Requirement("work", "Augustine's Confessions", "a passage from the Confessions", _title("The Confessions of Saint Augustine")),),
    "new-003": (Requirement("author", "Irenaeus in his own words", "a passage by Irenaeus", _author("Irenaeus")),),
    "legacy-053": (Requirement("author", "Paul in his own words", "a passage from Romans or Galatians, where he says it", _title("Romans", "Galatians")),),
    "legacy-012": (Requirement("work", "The story of Jacob at the Jabbok", "Genesis 32", lambda c: (c.reference or "").startswith("Genesis 32")),),
    "new-001": (Requirement("period", "Christians of the second century", "a writer of about 100 to 200", _second_century),),
    "new-017": (Requirement("subject", "The Council of Nicaea", "a passage that names Nicaea", _text(r"\bNic(?:a|æ)?ea|\bNice\b|Nicene")),
                Requirement("subject", "Which books are in the Bible", "a passage on the canon or the sacred books",
                            _text(r"canon(?:ical)?\b.{0,80}(?:book|scripture)|(?:book|scripture)s?.{0,80}\bcanon"))),
    "legacy-031": (Requirement("subject", "Christ's Ascension", "a passage that speaks of the Ascension", _text(r"\bascen(?:sion|ded)\b|\bascends?\b")),
                   Requirement("subject", "Mary's Assumption", "a passage that speaks of the Assumption", _text(r"\bassumption\b|\bassumed\b.{0,60}(?:heaven|glory|body)"))),
    "new-011": (Requirement("subject", "Noah's ark as a figure of baptism", "one passage naming both the ark, Noah or the flood, and baptism",
                            _text(r"\bark\b|\bNoah\b|\bNoe\b|\bflood\b|\bdeluge\b", r"\bbapti")),),
    "legacy-002": (_church("What the Church teaches"),), "legacy-007": (_church("What the Church teaches"),),
    "legacy-011": (_church("Why the Church says it"),), "legacy-020": (_church("What the Church means"),),
    "legacy-067": (_church("What the Church teaches"),),
    "new-019": (Requirement("work", "C. S. Lewis's The Problem of Pain", "a passage by C. S. Lewis", _author("Lewis")),),
}
