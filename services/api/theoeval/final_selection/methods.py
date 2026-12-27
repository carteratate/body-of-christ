"""Whether the measures themselves reward the right thing. Findings about the method, never
a reason to change it during the experiment: the formulas, rubrics and weights stay as they
are, and these definitions were fixed before any result.

Every figure reads open, fully graded questions. ``rows`` are questions x setups.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from itertools import combinations
from math import sqrt
from statistics import mean, stdev
from typing import Any

from theoeval.scoring import ORIGINAL, score_open

PARTS = ("R", "Y", "P", "C", "H")
FULL = 95.0  # a part this high has almost nothing left to give
# Standard deviation of the overall score when one list's whole-list grades are asked again: 20
# lists of run final-pick-free-judge, 22 Dec 2026. Passage grades were not repeated there.
JUDGE_SPREAD = 0.74


def _correlation(x: Sequence[float], y: Sequence[float]) -> float | None:
    if len(x) < 3:
        return None
    mx, my = mean(x), mean(y)
    a, b = sum((v - mx) ** 2 for v in x), sum((v - my) ** 2 for v in y)
    return sum((v - mx) * (w - my) for v, w in zip(x, y, strict=True)) / sqrt(a * b) if a > 1e-12 and b > 1e-12 else None


def _within(rows: Sequence[Mapping[str, Any]], a: str, b: str) -> float | None:
    """Correlation of two parts across setups of the same question (each question's average
    taken out), which is what a comparison of setups reads."""
    xs: list[float] = []
    ys: list[float] = []
    for q in rows:
        got = [(m[a], m[b]) for s in q["setups"].values() if (m := s["measures"]) and m[a] is not None and m[b] is not None]
        if len(got) > 1:
            mx, my = mean(g[0] for g in got), mean(g[1] for g in got)
            xs += [g[0] - mx for g in got]
            ys += [g[1] - my for g in got]
    return _correlation(xs, ys)


def _grades(q: Mapping[str, Any]) -> dict[str, int]:
    return {c["passage_id"]: c["grade"] for c in q["candidates"]}


def _yield(rows: Sequence[Mapping[str, Any]], arm: str) -> dict[str, Any]:
    """Useful passages after the first 5, 10 ... cards of ``arm``, and how often it is full."""
    after = {}
    for n in (5, 10, 15, 20, 25):
        got = []
        for q in rows:
            g, shown = _grades(q), q["setups"][arm]["shown"]
            if len(shown) >= n:
                got.append(score_open([(i, g[i]) for i in shown[:n]], list(g.values()), ORIGINAL).Y)
        after[str(n)] = {"mean": mean(got) if got else None, "questions": len(got)}
    full = [s["measures"]["Y"] >= FULL for q in rows for s in q["setups"].values() if s["measures"]]
    return {"after": after, "share_full": 100 * mean(full) if full else None, "full_from": FULL}


def _upgrade(rows: Sequence[Mapping[str, Any]], arm: str) -> dict[str, Any]:
    """What the passage points gain when an exceptional passage left out takes the place of
    the last strong card, and a strong one the place of the last supporting card. Only
    questions with such a card and such a passage count."""
    out = {}
    for name, low in (("strong_to_exceptional", 3), ("supporting_to_strong", 2)):
        gains = []
        for q in rows:
            g, shown = _grades(q), q["setups"][arm]["shown"]
            at = next((i for i in reversed(shown) if g[i] == low), None)
            better = next((i for i in g if g[i] == low + 1 and i not in shown), None)
            if at is None or better is None:
                continue
            swapped = [better if i == at else i for i in shown]
            points = [score_open([(i, g[i]) for i in ids], list(g.values()), ORIGINAL).base(ORIGINAL) for ids in (shown, swapped)]
            gains.append(points[1] - points[0])
        out[name] = {"mean": mean(gains) if gains else None, "questions": len(gains)}
    return out


def _discovery(rows: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Whether lists with more passages the judge called distinct, each worth reading, score
    higher on variety and overall, between setups of one question."""
    share, variety, overall = [], [], []
    moved: list[tuple[float, float, float]] = []  # the same three, each question's average taken out
    for q in rows:
        g, first = _grades(q), len(share)
        for s in q["setups"].values():
            w = s["whole_list"]
            if not w or not s["measures"] or s["measures"]["Q"] is None or not s["shown"]:
                continue
            share.append(100 * mean((w["labels"].get(i) or {}).get("label") == "distinct" and g[i] >= 2 for i in s["shown"]))
            variety.append(float(w["variety"]))
            overall.append(s["measures"]["Q"])
        if len(share) > first:
            mine = list(zip(share[first:], variety[first:], overall[first:], strict=True))
            mid = [mean(col) for col in zip(*mine, strict=True)]
            moved += [(x - mid[0], y - mid[1], z - mid[2]) for x, y, z in mine]
    a, b, c = ([m[i] for m in moved] for i in range(3))
    counts = {str(v): sum(x == v for x in variety) for v in sorted(set(variety))}
    return {"lists": len(share), "distinct_and_useful": mean(share) if share else None,
            "with_variety": _correlation(a, b), "with_overall": _correlation(a, c), "variety_grades": counts}


def _agreement(rows: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """How often the overall score picks the list the judge steadily preferred, and the one
    the judge graded higher as a whole. A score difference within the tie margin picks none."""
    from theoeval.final_selection.analysis import MEASURES

    margin = MEASURES["Q"]["margin"]
    head = {"same": 0, "opposite": 0, "score_level": 0}
    whole = dict(head)

    def note(into: dict[str, int], diff: float, second_better: bool) -> None:
        into["score_level" if abs(diff) <= margin else "same" if (diff > 0) == second_better else "opposite"] += 1

    for q in rows:
        m = {a: s["measures"] for a, s in q["setups"].items() if s["measures"] and s["measures"]["Q"] is not None}
        for pair, p in q["preferences"].items():
            a, b = pair.split(">")
            if p["result"] in (a, b) and a in m and b in m:
                note(head, m[b]["Q"] - m[a]["Q"], p["result"] == b)
        for a, b in combinations(m, 2):
            if m[a]["H"] != m[b]["H"]:
                # Without its own 10%, or the score would partly agree with itself.
                rest = (m[b]["Q"] - 0.1 * m[b]["H"]) - (m[a]["Q"] - 0.1 * m[a]["H"])
                note(whole, rest, m[b]["H"] > m[a]["H"])
    return {"head_to_head": head, "whole_list": whole}


def report(rows: Sequence[Mapping[str, Any]], arm: str) -> dict[str, Any] | None:
    """``arm`` is the setup whose lists stand for "today" where one is needed."""
    rows = [q for q in rows if q["profile"] == "open" and q["complete"]]
    if not rows:
        return None
    levels = [s["measures"] for q in rows for s in q["setups"].values() if s["measures"] and s["measures"]["Q"] is not None]
    return {
        "questions": len(rows), "yield": _yield(rows, arm), "upgrade": _upgrade(rows, arm), "discovery": _discovery(rows),
        "correlation": {f"{a}{b}": {"across_setups": _within(rows, a, b),
                                    "across_lists": _correlation([m[a] for m in levels], [m[b] for m in levels])}
                        for a, b in combinations(PARTS, 2)},
        "spread": {p: stdev(m[p] for m in levels) if len(levels) > 1 else None for p in (*PARTS, "Q")},
        "agreement": _agreement(rows), "judge_spread": JUDGE_SPREAD,
    }
