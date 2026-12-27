"""Winner sensitivity of the scoring formula under unseen perturbations (plan, "Scoring
acceptance fixtures": "Add unseen perturbations and report winner sensitivity").

A pair of displays (digits are grades in display order, as in the plan's table) has a
winner under a profile. Each perturbation changes one side by one small step a reader
could plausibly see from one run to the next, and the report counts how often the winner
flips, by kind:

- ``swap``   two adjacent cards with different grades change places (layout only);
- ``junk``   one grade-0 card is appended (layout only);
- ``drop``   the last card is removed (layout only);
- ``grade``  one card's grade moves by one (what a judge might disagree on).

The pool is the union of both sides, as in the plan's fixtures. A layout change keeps the
pair's original pool: a card an arm stops showing still exists, so dropping it must not
lower the other side's ideal. A ``grade`` change rebuilds the pool, since the judge's
disagreement changes that passage's grade everywhere. A perturbation that leaves the
pool with nothing relevant has no winner and is not counted. Set grades stay fixed: this measures the first three components and the
formula, not the set judge. Pure arithmetic; nothing here calls a model.
"""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field

from theoeval.scoring import Profile, score_open

KINDS = ("swap", "junk", "drop", "grade")
LAYOUT = ("swap", "junk", "drop")


@dataclass(frozen=True)
class SetGrades:
    left_c: int
    left_h: int
    right_c: int
    right_h: int


@dataclass(frozen=True)
class Sensitivity:
    winner: str  # "left", "right" or "tie"
    margin: float  # left Q minus right Q
    tried: Counter = field(default_factory=Counter)
    flipped: Counter = field(default_factory=Counter)

    def rate(self, kinds: tuple[str, ...] = KINDS) -> float:
        tried = sum(self.tried[k] for k in kinds)
        return sum(self.flipped[k] for k in kinds) / tried if tried else 0.0

    def to_json(self) -> dict:
        return {"winner": self.winner, "margin": round(self.margin, 2),
                "flip_rate": round(self.rate(), 3), "layout_flip_rate": round(self.rate(LAYOUT), 3),
                "tried": dict(self.tried), "flipped": dict(self.flipped)}


def perturbations(digits: str) -> list[tuple[str, str]]:
    """Every one-step perturbation of a display, as (kind, digits)."""
    out: list[tuple[str, str]] = []
    for i in range(len(digits) - 1):
        if digits[i] != digits[i + 1]:
            out.append(("swap", digits[:i] + digits[i + 1] + digits[i] + digits[i + 2:]))
    out.append(("junk", digits + "0"))
    if len(digits) > 1:
        out.append(("drop", digits[:-1]))
    for i, d in enumerate(digits):
        for g in (int(d) - 1, int(d) + 1):
            if 0 <= g <= 4:
                out.append(("grade", digits[:i] + str(g) + digits[i + 1:]))
    return out


def margin(left: str, right: str, profile: Profile, grades: SetGrades,
           pool: list[int] | None = None) -> float | None:
    """Left Q minus right Q, each side scored against ``pool`` (default: the pair's union);
    None when the pool holds nothing relevant, so neither side has a ranked quality."""
    if pool is None:
        pool = [int(d) for d in left + right]
    lq = score_open([(f"L{i}", int(d)) for i, d in enumerate(left)], pool, profile,
                    grades.left_c, grades.left_h).q(profile)
    rq = score_open([(f"R{i}", int(d)) for i, d in enumerate(right)], pool, profile,
                    grades.right_c, grades.right_h).q(profile)
    if lq is None or rq is None:
        return None
    return lq - rq


def _winner(m: float, tie: float) -> str:
    return "tie" if abs(m) <= tie else ("left" if m > 0 else "right")


def winner_sensitivity(left: str, right: str, profile: Profile, grades: SetGrades,
                       tie: float = 0.0) -> Sensitivity:
    """How often one small perturbation of either side changes the winner."""
    m = margin(left, right, profile, grades)
    if m is None:
        raise ValueError("a pair needs relevant evidence in its pool to have a winner")
    win = _winner(m, tie)
    tried: Counter = Counter()
    flipped: Counter = Counter()
    for side in ("left", "right"):
        for kind, digits in perturbations(left if side == "left" else right):
            pool = None if kind == "grade" else [int(d) for d in left + right]
            pm = (margin(digits, right, profile, grades, pool) if side == "left"
                  else margin(left, digits, profile, grades, pool))
            if pm is None:
                continue
            tried[kind] += 1
            if _winner(pm, tie) != win:
                flipped[kind] += 1
    return Sensitivity(win, m, tried, flipped)
