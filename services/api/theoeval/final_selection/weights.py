"""The same grades under other weights: which conclusions depend on how the score is weighed.

Changing a weight asks no model anything. It re-adds the five parts already worked out for
each list (``analysis.question``) and works every difference and range out again, because a
range computed for one set of weights says nothing about another.

``original`` is the experiment's score and the only official one. The others were named by
Carter on 24 Dec 2026, after the development-30 results were read, to test how far the
conclusions lean on the weights. Nothing here is written back to a run's scores.
"""

from __future__ import annotations

import math
import random
from collections import defaultdict
from collections.abc import Mapping, Sequence
from functools import lru_cache
from itertools import combinations
from statistics import mean
from typing import Any

from theoeval.bootstrap import BOOTSTRAP_ITERATIONS, _percentile
from theoeval.final_selection.arms import B, COMPARISONS, Design, asked as comparisons_of
from theoeval.scoring import ORIGINAL

PARTS = ("R", "Y", "P", "C", "H")
PRESETS: dict[str, dict[str, Any]] = {
    "original": {"label": "Original", "plain": "The experiment's official score. Three quarters comes from the passages one by one, "
                 "a quarter from the list as a whole.", "weights": dict(ORIGINAL.weights)},
    "balanced": {"label": "Balanced", "plain": "Counts the list as a whole more: 40% instead of 25%.",
                 "weights": {"R": 0.25, "Y": 0.20, "P": 0.15, "C": 0.20, "H": 0.20}},
    "reader": {"label": "Reader-focused", "plain": "Half the score is the passages one by one, half the list as a whole.",
               "weights": {"R": 0.20, "Y": 0.15, "P": 0.15, "C": 0.25, "H": 0.25}},
}
MARGIN = 0.5  # points within which two scores count as level, as in the official report

Rows = Sequence[Mapping[str, Any]]


def normalised(weights: Mapping[str, float]) -> dict[str, float]:
    """The weights scaled so they add up to 1, whatever they added up to."""
    if set(weights) != set(PARTS) or any(not 0 <= v <= 1e6 for v in weights.values()):
        raise ValueError("give one weight of 0 or more (at most a million) for each of R, Y, P, C and H")
    if (total := math.fsum(weights.values())) <= 0:
        raise ValueError("at least one weight must be above 0")
    return {k: weights[k] / total for k in PARTS}


def rows(questions: Rows) -> list[dict[str, Any]]:
    """The parts of every open, fully graded list. ``questions`` as ``analysis`` saves them."""
    out = []
    for q in questions:
        if q["profile"] != "open" or not q["complete"]:
            continue
        parts = {}
        for arm, s in q["setups"].items():
            m = s["measures"] or {}
            if all(m.get(p) is not None for p in PARTS):
                parts[arm] = {p: m[p] for p in PARTS}
        out.append({"case_id": q["case_id"], "question": q["question"], "family": q["family"], "parts": parts,
                    "preferences": {k: p["result"] for k, p in q["preferences"].items()}})
    return out


def score(parts: Mapping[str, float], weights: Mapping[str, float]) -> float:
    return math.fsum(weights[p] * parts[p] for p in PARTS)


@lru_cache(maxsize=16)
def _draws(families: int) -> tuple[tuple[int, ...], ...]:
    """The redraws ``bootstrap.paired_bootstrap`` makes with its default seed, kept because
    every comparison of the same questions makes the same ones."""
    rng = random.Random(0)
    return tuple(tuple(rng.randrange(families) for _ in range(families)) for _ in range(BOOTSTRAP_ITERATIONS))


def paired(diffs: Mapping[str, float], families: Mapping[str, str], levels: Sequence[float] = (0.95,)) -> dict[str, Any]:
    """Mean, ranges and wins of one difference per question; the same arithmetic as
    ``paired_bootstrap``, for several levels at once."""
    groups: dict[str, list[float]] = defaultdict(list)
    for c in sorted(diffs):
        groups[families[c]].append(diffs[c])
    ranges: list[list[float] | None] = [None for _ in levels]
    if len(groups) > 1:
        sums = [math.fsum(groups[k]) for k in sorted(groups)]
        sizes = [len(groups[k]) for k in sorted(groups)]
        even = len(set(sizes)) == 1
        stats = sorted(sum(map(sums.__getitem__, d)) / (sizes[0] * len(d) if even else sum(map(sizes.__getitem__, d)))
                       for d in _draws(len(sums)))
        ranges = [[_percentile(stats, (1 - v) / 2), _percentile(stats, 1 - (1 - v) / 2)] for v in levels]
    v = list(diffs.values())
    wins, losses = sum(d > MARGIN for d in v), sum(d < -MARGIN for d in v)
    return {"n": len(v), "mean": mean(v) if v else None, "wins": wins, "losses": losses, "ties": len(v) - wins - losses,
            "ranges": ranges}


def agreement(data: Rows, weights: Mapping[str, float]) -> dict[str, dict[str, int]]:
    """Whether the higher-scored list is the one the judge steadily preferred, per pair. The
    judge also graded the lists, so this is a check of the arithmetic, not a second opinion."""
    out: dict[str, dict[str, int]] = {}
    for q in data:
        for pair, result in q["preferences"].items():
            a, b = pair.split(">")
            if a not in q["parts"] or b not in q["parts"]:
                continue
            row = out.setdefault(pair, dict.fromkeys(("same", "opposite", "score_level", "judge_tie", "depends_on_order",
                                                      "same_list", "not_judged"), 0))
            if result in (a, b):
                d = score(q["parts"][b], weights) - score(q["parts"][a], weights)
                row["score_level" if abs(d) <= MARGIN else "same" if (d > 0) == (result == b) else "opposite"] += 1
            else:
                row["judge_tie" if result == "tie" else result] += 1
    return out


def best(parts: Mapping[str, Mapping[str, float]], weights: Mapping[str, float], order: Sequence[str]) -> list[str]:
    """The setups level with the highest score on one question, highest first."""
    scores = {a: score(parts[a], weights) for a in order if a in parts}
    top = max(scores.values(), default=0.0)
    return sorted((a for a, v in scores.items() if v >= top - MARGIN), key=lambda a: -scores[a])


def view(data: Rows, arms: Sequence[str], weights: Mapping[str, float], design: Design | None = None) -> dict[str, Any]:
    """Everything the score says under ``weights``, beside what it says officially."""
    w, official = normalised(weights), PRESETS["original"]["weights"]
    # One set of questions for every setup, so two averages never rest on different ones.
    data = [q for q in data if all(a in q["parts"] for a in arms)]
    families = {q["case_id"]: q["family"] for q in data}
    value = {a: {q["case_id"]: score(q["parts"][a], w) for q in data} for a in arms}
    was = {a: {q["case_id"]: score(q["parts"][a], official) for q in data} for a in arms}

    def average(x: Mapping[str, float]) -> float | None:
        return mean(x.values()) if x else None

    def places(x: Mapping[str, Mapping[str, float]]) -> dict[str, int]:
        ordered = sorted(arms, key=lambda a: -(average(x[a]) or 0))
        return {a: i for i, a in enumerate(ordered, 1)}

    asked = design.comparisons if design else comparisons_of(arms)
    declared = design.declared if design else COMPARISONS
    base = design.baseline if design else B
    levels = (0.95, 1 - 0.05 / max(1, len(asked)))

    def compare(a: str, b: str) -> dict[str, Any]:
        got = paired({c: value[b][c] - value[a][c] for c in families}, families, levels)
        ranges = got.pop("ranges")
        return {"first": a, "second": b, **got, "interval": ranges[0], "strict_interval": ranges[1]}

    now, then = places(value), places(was)
    moved = []
    for q in data:
        x, y = best(q["parts"], official, arms), best(q["parts"], w, arms)
        if x[0] != y[0]:
            # ``level``: some setup is at or within the margin of the top both times, so the
            # change of first place is not a change worth reading into.
            moved.append({"case_id": q["case_id"], "question": q["question"], "official": x, "now": y, "level": bool(set(x) & set(y))})
    return {
        "weights": w, "official": all(abs(w[p] - official[p]) < 1e-9 for p in PARTS), "questions": len(data),
        "setups": [{"arm_id": a, "score": average(value[a]), "official_score": average(was[a]), "place": now[a],
                    "official_place": then[a],
                    "points": {p: w[p] * mean(q["parts"][a][p] for q in data) if data else None for p in PARTS},
                    "against_production": compare(base, a) if base in arms and a != base else None} for a in arms],
        "comparisons": [{**compare(a, b), "asks": asks, "exploratory": (a, b, asks) not in declared}
                        for a, b, asks in asked],
        "planned": len(asked), "agreement": agreement(data, w), "winner_changes": moved,
    }


def robustness(data: Rows, arms: Sequence[str], design: Design | None = None) -> dict[str, Any]:
    """The three named weightings side by side, and which orderings of two setups hold in all."""
    views = {k: view(data, arms, p["weights"], design) for k, p in PRESETS.items()}
    order = {k: {s["arm_id"]: s["score"] for s in v["setups"]} for k, v in views.items()}
    flips = []
    if data and arms:
        for a, b in combinations(arms, 2):
            gaps = {k: (order[k][b] or 0) - (order[k][a] or 0) for k in order}
            if min(gaps.values()) < 0 < max(gaps.values()):
                flips.append({"first": a, "second": b, "gaps": gaps})
    return {"profiles": views, "flips": flips}
