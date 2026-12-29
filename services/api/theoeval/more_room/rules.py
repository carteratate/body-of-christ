"""How places are shared, and what decides the experiment. Committed before anything was bought."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from theoeval.more_room import LEAST, LONGER, MOST, PLACES, SHARED, TODAY
from theoeval.more_ways.rules import recommend


def share(scores: Mapping[str, Sequence[float]], places: int = PLACES, least: int = LEAST, most: int = MOST) -> dict[str, int]:
    """Collection -> how many of its best passages go on. ``scores``: those over the cut-off, best first."""
    got = {c: min(least, len(v)) for c, v in scores.items()}
    rest = sorted((-s, c) for c, v in scores.items() for s in v[least:most])
    for _, c in rest[: max(0, places - sum(got.values()))]:
        got[c] += 1
    return got


def beats(results: Mapping[str, str], points: Mapping[str, float], family: Mapping[str, str], new: str, old: str) -> dict[str, Any]:
    """The judge prefers ``new`` with less than a 1 in 10 chance of luck, and its passage grades are not clearly worse."""
    return recommend(results, points, family, new, old)


def verdict(wins: Mapping[tuple[str, str], bool]) -> str:
    """``wins``: (older, newer) -> whether the newer beat it."""
    if wins[LONGER, SHARED] and wins[TODAY, SHARED]:
        return SHARED
    if wins[TODAY, LONGER]:
        return LONGER
    return "Carter decides" if wins[TODAY, SHARED] else TODAY
