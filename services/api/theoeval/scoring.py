"""Deterministic scoring of displayed results (plan "Scoring specification", #686).

Pure arithmetic over grades already judged: no model call, so a changed weight recomputes
every score instantly and reversibly. Raw grades stay immutable; a ``Profile`` is a named,
versioned set of weights and choices, and the dashboard may only explore a copy.

For an open question with complete judgments, with ``r`` the displayed card's grade in
actual display order, ``w(i) = 1/log2(i+1)``:

- R  ranked quality     100 x nDCG@10 against the best ordering of the eligible judged pool
- Y  valuable yield     V = sum of yield values, 100 x (1 - exp(-V/4))
- P  signal             100 x mean signal value (``original``), or the position-weighted
                        mean over all displayed cards (``position``)
- C  complementarity    25 x the set judge's complementarity grade
- H  holistic           25 x the set judge's holistic grade

Q = sum of weight x component. An exact duplicate card (same passage shown twice) earns no
additional gain or yield after its first occurrence, and counts as grade 0 in P: a repeat is
burden to the reader, not signal. A grade that is missing is not zero:
``score_open`` refuses an incomplete display rather than scoring it as complete.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass, field


@dataclass(frozen=True)
class Profile:
    name: str
    weights: dict[str, float] = field(default_factory=lambda: {"R": 0.30, "Y": 0.25, "P": 0.20, "C": 0.15, "H": 0.10})
    yield_values: tuple[float, ...] = (0.0, 0.0, 0.2, 0.6, 1.0)
    signal_values: tuple[float, ...] = (0.0, 0.0, 0.5, 1.0, 1.0)
    signal: str = "original"  # or "position"
    yield_scale: float = 4.0
    k: int = 10

    def __post_init__(self) -> None:
        if set(self.weights) != {"R", "Y", "P", "C", "H"}:
            raise ValueError("a profile weighs exactly R, Y, P, C and H")
        if self.signal not in ("original", "position"):
            raise ValueError(f"unknown signal variant {self.signal!r}")


ORIGINAL = Profile("original-v1")
POSITION = Profile("position-v1", signal="position")
PROFILES = {p.name: p for p in (ORIGINAL, POSITION)}


class IncompleteJudgments(ValueError):
    """A displayed card has no valid grade; the search cannot be scored as complete."""


def w(i: int) -> float:
    """Position discount for one-based display position ``i``."""
    return 1.0 / math.log2(i + 1)


def _gain(grade: int) -> float:
    return 2.0**grade - 1.0


def dcg(grades: Sequence[int], k: int) -> float:
    return sum(_gain(g) * w(i) for i, g in enumerate(grades[:k], start=1))


@dataclass(frozen=True)
class Components:
    R: float | None
    Y: float
    P: float
    C: float | None
    H: float | None
    ndcg3: float | None = None
    ndcg5: float | None = None

    def base(self, profile: Profile) -> float:
        """The first three components' points, the part set judgments do not touch."""
        r = self.R or 0.0
        return profile.weights["R"] * r + profile.weights["Y"] * self.Y + profile.weights["P"] * self.P

    def q(self, profile: Profile) -> float | None:
        if self.C is None or self.H is None or self.R is None:
            return None
        return self.base(profile) + profile.weights["C"] * self.C + profile.weights["H"] * self.H


def _dedupe(cards: Sequence[tuple[str, int | None]]) -> list[int | None]:
    """Grades in display order with an exact repeat of a passage contributing grade 0."""
    seen: set[str] = set()
    out: list[int | None] = []
    for pid, g in cards:
        if pid in seen:
            out.append(0)
        else:
            seen.add(pid)
            out.append(g)
    return out


def score_open(
    cards: Sequence[tuple[str, int | None]],
    pool: Sequence[int],
    profile: Profile,
    complementarity: int | None = None,
    holistic: int | None = None,
    reader: Sequence[int | None] | None = None,
) -> Components:
    """Score one displayed result for an open question.

    ``cards`` are (passage_id, grade) in actual display order. ``pool`` is the grades of
    every eligible judged passage for the question (the union across compared arms), which
    sets the nDCG ceiling. When the pool holds nothing relevant, R is undefined (None) and
    the case is flagged for gap analysis rather than scored.

    ``reader``, when given, is each card's grade as the reader saw it (with its attached
    context), in the same order as ``cards``. Y and P use it; R and nDCG keep the cards'
    raw grades, the same kind of grade the pool's ceiling is built from. Each card counts
    once in each component, so neither grade is ever added to the other.
    """
    if any(g is None for _, g in cards):
        raise IncompleteJudgments("a displayed card has no grade")
    grades: list[int] = [g for g in _dedupe(cards) if g is not None]
    if reader is not None:
        if len(reader) != len(cards) or any(g is None for g in reader):
            raise IncompleteJudgments("a displayed card has no reader-facing grade")
        shown = [g for g in _dedupe([(pid, r) for (pid, _), r in zip(cards, reader)]) if g is not None]
    else:
        shown = grades

    def ndcg(k: int) -> float | None:
        ideal = dcg(sorted(pool, reverse=True), k)
        got = dcg(grades, k)
        if got > ideal + 1e-9:
            raise ValueError("the displayed cards beat the pool's ideal ordering: a shown card is missing from the pool")
        return None if ideal == 0 else 100.0 * got / ideal

    v = sum(profile.yield_values[g] for g in shown)
    y = 100.0 * (1.0 - math.exp(-v / profile.yield_scale))

    if not shown:
        p = 0.0
    elif profile.signal == "original":
        p = 100.0 * sum(profile.signal_values[g] for g in shown) / len(shown)
    else:
        ws = [w(i) for i in range(1, len(shown) + 1)]
        p = 100.0 * sum(wi * profile.signal_values[g] for wi, g in zip(ws, shown)) / sum(ws)

    return Components(
        R=ndcg(profile.k),
        Y=y,
        P=p,
        C=None if complementarity is None else 25.0 * complementarity,
        H=None if holistic is None else 25.0 * holistic,
        ndcg3=ndcg(3),
        ndcg5=ndcg(5),
    )
