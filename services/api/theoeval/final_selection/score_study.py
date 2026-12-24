"""How the score behaves: where it stops paying, which parts move together, and what an
exceptional passage is worth beside a strong one. Findings about the method. The official
formula is read here and never changed."""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from itertools import combinations
from statistics import mean
from typing import Any

from theoeval.final_selection.methods import PARTS, _correlation, _within
from theoeval.final_selection.weights import PRESETS, agreement, score
from theoeval.scoring import ORIGINAL, _gain, w

GRADE_NAME = {4: "exceptional", 3: "strong", 2: "supporting"}
LENGTHS = (5, 10, 15, 20)
FULLNESS = (50, 80, 90, 95, 99)


def _yield_of(grades: Sequence[int]) -> float:
    v = sum(ORIGINAL.yield_values[g] for g in grades)
    return 100 * (1 - math.exp(-v / ORIGINAL.yield_scale))


def _precision(grades: Sequence[int]) -> float:
    return 100 * mean(ORIGINAL.signal_values[g] for g in grades)


def saturation(rows: Sequence[Mapping[str, Any]], arm: str) -> dict[str, Any]:
    """How fast "useful passages" fills, from the formula, and what one more card of each grade
    adds to a real list of ``arm`` cut to its first n cards. A card added at place 11 or later
    earns nothing for ranking, which reads the first ten."""
    full = {str(p): {name: math.ceil(-ORIGINAL.yield_scale * math.log(1 - p / 100) / ORIGINAL.yield_values[g] - 1e-9)
                     for g, name in GRADE_NAME.items()} for p in FULLNESS}
    rich = sorted(rows, key=lambda q: q["pool"]["by_grade"].get("4", 0) + q["pool"]["by_grade"].get("3", 0))
    half = len(rich) // 2
    groups = {"all": list(rows), "few_strong": rich[:half], "many_strong": rich[half:]}
    out: dict[str, Any] = {}
    for name, qs in groups.items():
        out[name] = {}
        for n in LENGTHS:
            cells: dict[str, list[tuple[float, float]]] = {k: [] for k in (*GRADE_NAME.values(), "strong_to_exceptional")}
            level = []
            for q in qs:
                grade = {c["passage_id"]: c["grade"] for c in q["candidates"]}
                g = [grade[i] for i in q["setups"][arm]["shown"]][:n]
                if len(g) < n:
                    continue
                y, p = _yield_of(g), _precision(g)
                level.append(y)
                for add, k in GRADE_NAME.items():
                    cells[k].append((_yield_of([*g, add]) - y, _precision([*g, add]) - p))
                if 3 in g:
                    at = len(g) - 1 - g[::-1].index(3)
                    h = [*g[:at], 4, *g[at + 1:]]
                    cells["strong_to_exceptional"].append((_yield_of(h) - y, _precision(h) - p))
            wy, wp = ORIGINAL.weights["Y"], ORIGINAL.weights["P"]
            out[name][str(n)] = {"questions": len(level), "useful_passages": mean(level) if level else None, "gain": {
                k: None if not v else {"useful_passages": mean(x[0] for x in v), "precision": mean(x[1] for x in v),
                                       "score": mean(wy * x[0] + wp * x[1] for x in v)} for k, v in cells.items()}}
    return {"full": full, "lists": out}


def exceptional(rows: Sequence[Mapping[str, Any]], arms: Sequence[str], comparisons: Sequence[tuple[str, str]]) -> dict[str, Any]:
    """What a 4 earns that a 3 does not, and pairs of lists where more exceptional passages
    left the official score level or lower."""
    shown = late = 0
    pairs = []
    for q in rows:
        grade = {c["passage_id"]: c["grade"] for c in q["candidates"]}
        for a in arms:
            at = [i for i, p in enumerate(q["setups"][a]["shown"], 1) if grade[p] == 4]
            shown += len(at)
            late += sum(i > ORIGINAL.k for i in at)
        for a, b in comparisons:
            x, y = q["setups"][a]["measures"] or {}, q["setups"][b]["measures"] or {}
            if x.get("Q") is None or y.get("Q") is None:
                continue
            more, d = y["exceptional"] - x["exceptional"], y["Q"] - x["Q"]
            if more < 0:
                a, b, x, y, more, d = b, a, y, x, -more, -d
            if more >= 2 and d <= 1:
                pairs.append({"case_id": q["case_id"], "question": q["question"], "more": b, "fewer": a, "extra": more,
                              "score_change": d, "exceptional": [x["exceptional"], y["exceptional"]],
                              "precision_change": y["P"] - x["P"], "ranking_change": y["R"] - x["R"]})
    return {
        "credit": {"ranking": _gain(4) / _gain(3), "useful_passages": ORIGINAL.yield_values[4] / ORIGINAL.yield_values[3],
                   "precision": ORIGINAL.signal_values[4] / ORIGINAL.signal_values[3]},
        # Ranking points for a 4 in place of a 3, before dividing by the best possible order.
        "place_weight": {str(i): w(i) for i in (1, 3, 5, 10)},
        "shown": shown, "after_ten": late, "share_after_ten": 100 * late / shown if shown else None,
        "level_despite_more": sorted(pairs, key=lambda r: (r["score_change"], -r["extra"])),
    }


def correlations(rows: Sequence[Mapping[str, Any]], comparisons: Sequence[tuple[str, str]]) -> dict[str, Any]:
    lists = [m for q in rows for s in q["setups"].values() if (m := s["measures"]) and m["Q"] is not None]
    changes = [{p: y[p] - x[p] for p in PARTS} for q in rows for a, b in comparisons
               if (x := q["setups"][a]["measures"]) and (y := q["setups"][b]["measures"]) and x["Q"] is not None and y["Q"] is not None]
    return {f"{a}{b}": {"across_lists": _correlation([m[a] for m in lists], [m[b] for m in lists]),
                        "across_setups": _within(rows, a, b),
                        "in_changes": _correlation([c[a] for c in changes], [c[b] for c in changes])}
            for a, b in combinations(PARTS, 2)} | {"lists": len(lists), "changes": len(changes)}


def discovery(rows: Sequence[Mapping[str, Any]], arms: Sequence[str]) -> dict[str, Any]:
    """Cards that stand alone for their collection against cards from crowded ones: are they
    good, and are they new? This measures worth beside the list, not whether a reader would
    have met the source anyway, which no saved grade says."""
    cells: dict[str, list[tuple[int, str]]] = {"alone": [], "two_or_three": [], "four_or_more": []}
    for q in rows:
        by = {c["passage_id"]: c for c in q["candidates"]}
        seen: set[str] = set()  # setups that showed the same list count once
        for a in arms:
            s = q["setups"][a]
            if not s["whole_list"] or s["set_hash"] in seen:
                continue
            seen.add(s["set_hash"])
            cols = [by[i]["collection"] for i in s["shown"]]
            for i in s["shown"]:
                n = cols.count(by[i]["collection"])
                k = "alone" if n == 1 else "two_or_three" if n <= 3 else "four_or_more"
                cells[k].append((by[i]["grade"], (s["whole_list"]["labels"].get(i) or {}).get("label") or ""))
    return {k: {"cards": len(v), "strong": 100 * mean(g >= 3 for g, _ in v) if v else None,
                "useful": 100 * mean(g >= 2 for g, _ in v) if v else None,
                "different": 100 * mean(x in ("distinct", "corroboration") for _, x in v) if v else None,
                "strong_and_different": 100 * mean(g >= 3 and x in ("distinct", "corroboration") for g, x in v) if v else None}
            for k, v in cells.items()}


def disagreements(data: Sequence[Mapping[str, Any]], pairs: Sequence[tuple[str, str]]) -> list[dict[str, Any]]:
    """Where the official score rose by 5 points or more while neither grade of the list as a
    whole did."""
    out = []
    for q in data:
        for a, b in pairs:
            if a not in q["parts"] or b not in q["parts"]:
                continue
            x, y = q["parts"][a], q["parts"][b]
            d = score(y, PRESETS["original"]["weights"]) - score(x, PRESETS["original"]["weights"])
            if d >= 5 and y["C"] <= x["C"] and y["H"] <= x["H"]:
                out.append({"case_id": q["case_id"], "question": q["question"], "first": a, "second": b, "score_change": d,
                            "variety": [x["C"] / 25, y["C"] / 25], "usefulness": [x["H"] / 25, y["H"] / 25],
                            "judge": q["preferences"].get(f"{a}>{b}")})
    return sorted(out, key=lambda r: -r["score_change"])


def report(rows: Sequence[Mapping[str, Any]], data: Sequence[Mapping[str, Any]], arms: Sequence[str], today: str,
           comparisons: Sequence[tuple[str, str]]) -> dict[str, Any]:
    return {"saturation": saturation(rows, today), "correlation": correlations(rows, comparisons),
            "exceptional": exceptional(rows, arms, comparisons), "discovery": discovery(rows, arms),
            "agreement": {k: agreement(data, p["weights"]) for k, p in PRESETS.items()},
            "disagreements": disagreements(data, [c for c in comparisons if c[0] == today])}
