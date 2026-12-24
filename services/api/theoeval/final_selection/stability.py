"""How much the final AI step's own answers vary, and whether that could change a conclusion.

The ten questions of ``stability-10`` are asked three times with each prompt: the
experiment's own answer (draw 0) and two more. Nothing else changes: the same candidates,
cards, order, model and settings. Each repeat is built as a run of its own
(``<run>-draw1``, ``<run>-draw2``), exactly as the main run is, so its matched count is
that repeat's own production list.

A repeat is never a question. Everything here is measured within a question and then
averaged over the ten, and none of it enters the experiment's averages or intervals.

Two different things vary. **Which passages** a list holds can change while its quality
does not, when one good passage replaces another, so both are reported: overlap for the
first, and grades and scores for the second.
"""

from __future__ import annotations

import json
from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from itertools import combinations
from math import sqrt
from pathlib import Path
from statistics import mean, variance
from typing import Any

from theoeval.artifacts import ArtifactError, RunDir, atomic_write_text
from theoeval.final_selection import analysis
from theoeval.final_selection.arms import COMPARISONS
from theoeval.suites.suite import load_suite

SUITE = "stability-10"
REPEATS = (1, 2)
SCORES = ("Q", "R", "Y", "P", "C", "H", "base")
MARGIN = analysis.MEASURES["Q"]["margin"]


def run_of(run_id: str, draw: int) -> str:
    return run_id if draw == 0 else f"{run_id}-draw{draw}"


def _share(a: Sequence[str], b: Sequence[str]) -> float | None:
    """Passages in both, as a share of the longer list."""
    return 100 * len(set(a) & set(b)) / max(len(a), len(b)) if a or b else None


def _spread(groups: Sequence[Sequence[float]]) -> float | None:
    """The typical distance of one answer from its question's average: the standard
    deviation within a question, pooled over questions."""
    usable = [g for g in groups if len(g) > 1]
    return sqrt(mean(variance(g) for g in usable)) if usable else None


def _average(values: Sequence[float | None]) -> float | None:
    got = [v for v in values if v is not None]
    return mean(got) if got else None


def setup(arm: str, draws: Mapping[str, Sequence[Mapping[str, Any]]]) -> dict[str, Any]:
    """One setup over the questions. ``draws``: question -> its analysis under each answer."""
    pairs: list[dict[str, float | None]] = []
    sometimes: Counter[str] = Counter()
    ranges: dict[str, list[float]] = {"first_strong": [], "first_exceptional": [], "exceptional": [], "strong": []}
    for qs in draws.values():
        grade = {c["passage_id"]: c["grade"] for c in qs[0]["candidates"]}
        lists = [q["setups"][arm]["shown"] for q in qs]
        for name, into in ranges.items():
            got = [m.get(name) for q in qs if (m := q["setups"][arm]["measures"])]
            if len(got) == len(qs) and None not in got:
                into.append(max(got) - min(got))
            elif len(got) == len(qs) and set(got) != {None}:
                sometimes[name] += 1
        for a, b in combinations(lists, 2):
            swapped = max(len(set(a) - set(b)), len(set(b) - set(a)))
            row: dict[str, float | None] = {"all": _share(a, b), "top3": _share(a[:3], b[:3]), "top5": _share(a[:5], b[:5]),
                                            "swapped": swapped, "exceptional_kept": None, "strong_kept": None, "regraded": None}
            if None not in (known := [grade.get(i) for i in {*a, *b}]) and known:
                for name, floor in (("exceptional_kept", 4), ("strong_kept", 3)):
                    row[name] = _share([i for i in a if grade[i] >= floor], [i for i in b if grade[i] >= floor])
                # Swapped cards that also changed the list's grades, however they are paired up.
                ga, gb = Counter(grade[i] for i in a), Counter(grade[i] for i in b)
                row["regraded"] = max((ga - gb).total(), (gb - ga).total())
            pairs.append(row)
    scores = {m: [[v for q in qs if (v := (q["setups"][arm]["measures"] or {}).get(m)) is not None] for qs in draws.values()]
              for m in SCORES}
    return {
        "spread": {m: _spread(g) for m, g in scores.items()},
        "scored": sum(len(g) == len(qs) for g, qs in zip(scores["Q"], draws.values(), strict=True)),
        "overlap": {k: _average([p[k] for p in pairs]) for k in ("all", "top3", "top5", "exceptional_kept", "strong_kept")},
        "swapped": _average([p["swapped"] for p in pairs]), "regraded": _average([p["regraded"] for p in pairs]),
        "moves": {k: {"mean": _average(v), "questions": len(v), "sometimes": sometimes[k]} for k, v in ranges.items()},
    }


def _winners(draws: Mapping[str, Sequence[Mapping[str, Any]]], arms: Sequence[str], n: int) -> dict[str, Any]:
    def q(c: str, d: int, arm: str) -> float | None:
        return (draws[c][d]["setups"][arm]["measures"] or {}).get("Q")

    whole = [c for c in draws if all(q(c, d, a) is not None for d in range(n) for a in arms)]
    if not whole:
        return {"questions": 0, "by_answer": [], "same_question_winner": 0}
    table = [{a: mean(q(c, d, a) or 0.0 for c in whole) for a in arms} for d in range(n)]

    def best(row: Mapping[str, float]) -> list[str]:
        """Every setup within the tie margin of the top."""
        return [a for a in arms if max(row.values()) - row[a] <= MARGIN]

    per_question = [[set(best({a: q(c, d, a) or 0.0 for a in arms})) for d in range(n)] for c in whole]
    return {"questions": len(whole),
            "by_answer": [{"averages": row, "best": max(arms, key=row.__getitem__), "level_with_best": best(row)} for row in table],
            # a question's winner held when some setup is at or level with the top every time
            "same_question_winner": sum(bool(set.intersection(*w)) for w in per_question)}


def _comparison(draws: Mapping[str, Sequence[Mapping[str, Any]]], a: str, b: str, n: int, planned: int) -> dict[str, Any]:
    diffs = []
    for qs in draws.values():
        d = [((q["setups"][a]["measures"] or {}).get("Q"), (q["setups"][b]["measures"] or {}).get("Q")) for q in qs]
        if all(x is not None and y is not None for x, y in d):
            diffs.append([y - x for x, y in d])  # type: ignore[operator]
    spread = _spread(diffs)
    side: Callable[[float], int] = lambda v: 0 if abs(v) <= MARGIN else (1 if v > 0 else -1)  # noqa: E731
    return {"first": a, "second": b, "questions": len(diffs),
            "by_answer": [mean(d[i] for d in diffs) for i in range(n)] if diffs else [],
            "flipped": sum({1, -1} <= {side(v) for v in d} for d in diffs), "spread": spread,
            # How far one set of answers usually leaves an average over this many questions from
            # what many sets would give. Holds the judge's variation on newly made lists too.
            "noise_in_average": None if spread is None else 1.96 * spread / sqrt(planned), "planned": planned}


def compare(by_draw: Sequence[Mapping[str, Mapping[str, Any]]], *, planned: int) -> dict[str, Any]:
    """``by_draw[d]``: question -> its analysis with the d-th answers. ``planned`` is the
    number of open questions the full experiment averages over."""
    ids = sorted(set.intersection(*(set(d) for d in by_draw)))
    draws = {c: [d[c] for d in by_draw] for c in ids}
    arms = [a for a in by_draw[0][ids[0]]["setups"] if all(a in d[ids[0]]["setups"] for d in by_draw)]
    return {
        "answers": len(by_draw), "questions": [{"case_id": c, "question": draws[c][0]["question"],
                                                "places": [q["matched_count"] for q in draws[c]]} for c in ids],
        "setups": {a: setup(a, draws) for a in arms}, "winners": _winners(draws, arms, len(by_draw)),
        "comparisons": [_comparison(draws, a, b, len(by_draw), planned) for a, b, _ in COMPARISONS if {a, b} <= set(arms)],
    }


async def write(run_id: str, home: Path | None = None, only: Sequence[str] | None = None, *,
                repeats_of: str | None = None) -> dict[str, Any]:
    """Compare ``run_id`` with its repeats and save it beside the run's analysis. A later
    stage holds the same first answers, so it reads the repeats built for an earlier one,
    ``repeats_of``. ``only`` is for a rehearsal that holds some of the ten questions."""
    want = set(only or load_suite(SUITE).case_ids)
    by_draw = []
    for draw in (0, *REPEATS):
        name = run_of(repeats_of or run_id, draw) if draw else run_id
        _, questions = await analysis.analyse(name, home)
        by_draw.append({c: q for c, q in questions.items() if c in want})
        if lacking := want - set(by_draw[-1]):
            raise ArtifactError(f"{name} lacks {len(lacking)} of the {len(want)} repeated questions")
        if draw and any(a.get("draw") != draw for q in by_draw[-1].values() for a in q["answers"].values()):
            raise ArtifactError(f"{name} was not built from repeat {draw}")
    planned = sum(c.profile == "open" for c in load_suite("development-75").cases)
    out = compare(by_draw, planned=planned)
    atomic_write_text(RunDir.open(run_id, home).path / "derived" / analysis.FOLDER / "stability.json",
                      json.dumps(out, ensure_ascii=False, sort_keys=True) + "\n")
    return out
