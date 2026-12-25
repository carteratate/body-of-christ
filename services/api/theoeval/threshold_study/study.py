"""What each cut-off gives each model, read from the passages' own grades.

Works on any finished final-selection run whose passages are all graded, and writes
``derived/final_selection/thresholds.json`` with one file per question beside it. Lists at
other cut-offs were never judged as wholes, so every list here is scored on its passages alone
(``points``: ranking, useful passages and precision, out of 75), at the run's own cut-off too.

A cut-off chosen on the questions it is then read on flatters itself. ``held_out`` therefore
chooses it on some questions and reads it on the others, and ``level`` says how wide a stretch of
cut-offs does as well as the best one.
"""

from __future__ import annotations

import json
import random
from collections import Counter, defaultdict
from collections.abc import Mapping, Sequence
from pathlib import Path
from statistics import mean, median, quantiles
from typing import Any

from app.config import settings
from app.rag.steps.types import RankedChunk

from theoeval.artifacts import ArtifactError, RunDir, atomic_write_text
from theoeval.final_selection import analysis
from theoeval.final_selection.arms import COHERE, Arm
from theoeval.final_selection.oracle import oracle_ranking
from theoeval.final_selection.select import select
from theoeval.final_selection.weights import PRESETS, paired
from theoeval.threshold_study.replay import GRID, Step, at, ranking, steps

NAME = "thresholds"
STRONG, EXCEPTIONAL = 3, 4
LEVEL = 0.25   # points within which two cut-offs count as equally good
SPLITS = 400   # random halves for the held-out check
BINS = 20      # histogram bars from 0 to 1
MEASURES: dict[str, dict[str, str]] = {
    "points": {"label": "Points from the passages", "better": "up", "unit": "of 75",
               "plain": "Ranking, useful passages and precision added up with the official weights. The list as a whole is not judged here."},
    "R": {"label": "Ranking, top 10", "better": "up", "unit": "of 100", "plain": "Are the best passages near the top?"},
    "ndcg3": {"label": "Ranking, top 3", "better": "up", "unit": "of 100", "plain": "The same for the first three cards."},
    "ndcg5": {"label": "Ranking, top 5", "better": "up", "unit": "of 100", "plain": "The same for the first five cards."},
    "Y": {"label": "Useful passages", "better": "up", "unit": "of 100",
          "plain": "How much valuable material is shown; each strong passage adds less than the one before."},
    "P": {"label": "Precision", "better": "up", "unit": "of 100", "plain": "How much of what is shown is worth reading."},
    "exceptional_recall": {"label": "Exceptional passages shown", "better": "up", "unit": "%",
                           "plain": "Of the exceptional passages the model was offered, the share it shows."},
    "exceptional": {"label": "Exceptional cards", "better": "up", "unit": "a list", "plain": "Cards graded 4."},
    "strong": {"label": "Strong cards", "better": "up", "unit": "a list", "plain": "Cards graded 3."},
    "supporting": {"label": "Supporting cards", "better": "", "unit": "a list", "plain": "Cards graded 2."},
    "weak": {"label": "Weak cards", "better": "down", "unit": "a list", "plain": "Cards graded 0 or 1."},
    "length": {"label": "Cards shown", "better": "", "unit": "a list", "plain": "How long the list is."},
    "collections": {"label": "Collections shown", "better": "", "unit": "a list", "plain": "Collections with at least one card."},
    "good_collections": {"label": "Collections with a strong card", "better": "up", "unit": "a list",
                         "plain": "Collections with at least one card graded 3 or 4."},
}
LOSSES = {
    "threshold": "The cut-off: with no cut-off this passage would be shown",
    "ranking": "The ranking: a weaker passage was put above it and took its place",
    "rules": "The site's limits: its places went to passages at least as good",
    "duplicate": "Merged into a neighbouring passage that says nearly the same",
}


def read_list(ids: Sequence[str], grades: Mapping[str, int], collection: Mapping[str, str]) -> dict[str, float | None]:
    m = analysis.measures(ids, grades, count=None)
    assert m is not None
    return {**{k: m[k] for k in MEASURES if k in m}, "points": m["base"], "collections": len({collection[i] for i in ids}),
            "good_collections": len({collection[i] for i in ids if grades[i] >= STRONG})}


def why_lost(found: Sequence[Step], cutoff: float, grades: Mapping[str, int], i: str) -> str | None:
    """What cost passage ``i`` its place at ``cutoff``, or None when it is shown. The cut-off is to
    blame only if taking it away would show the passage; otherwise it is whoever has its places."""
    now, free = at(found, cutoff), at(found, 0.0)
    if i in now.shown:
        return None
    if i in free.shown:
        return "threshold"
    if free.why.get(i) == "near_duplicate":
        return "duplicate"
    return "ranking" if any(grades[h] < grades[i] for h in free.held_by.get(i, ())) else "rules"


def _above(high: Sequence[float], low: Sequence[float]) -> float | None:
    """Chance that one of ``high`` scores above one of ``low``; a tie counts half."""
    if not high or not low:
        return None
    return mean((a > b) + 0.5 * (a == b) for a in high for b in low)


def ability(questions: Sequence[tuple[Mapping[str, int], Mapping[str, float]]]) -> dict[str, Any]:
    """How well the scores order the candidates, whatever the cut-off: no rescaling can change it."""
    out: dict[str, list[float]] = defaultdict(list)
    for grades, score in questions:
        for name, g in (("supporting", 2), ("strong", STRONG), ("exceptional", EXCEPTIONAL)):
            if (v := _above([score[i] for i in grades if grades[i] >= g], [score[i] for i in grades if grades[i] < g])) is not None:
                out[name].append(100 * v)
        out["different_scores"].append(len(set(score.values())))
    return {k: mean(v) for k, v in out.items()}


def meaning(pairs: Sequence[tuple[int, float]]) -> dict[str, Any]:
    """What a score says about the grade, over all candidates."""
    by_grade = {g: sorted(s for x, s in pairs if x == g) for g in range(5)}
    bars = {str(g): [0] * BINS for g in range(5)}
    for g, s in pairs:
        bars[str(g)][min(BINS - 1, int(s * BINS + 1e-9))] += 1
    bands = []
    for b in range(10):
        got = [g for g, s in pairs if min(9, int(s * 10 + 1e-9)) == b]
        bands.append({"from": b / 10, "to": (b + 1) / 10, "n": len(got), "grade": mean(got) if got else None,
                      **{k: 100 * mean(g >= x for g in got) if got else None for k, x in
                         (("supporting", 2), ("strong", STRONG), ("exceptional", EXCEPTIONAL))}})
    return {"bars": bars, "bands": bands, "grades": [{
        "grade": g, "n": len(v), "median": median(v) if v else None,
        "low": quantiles(v, n=10)[0] if len(v) > 1 else None, "high": quantiles(v, n=10)[-1] if len(v) > 1 else None}
        for g, v in by_grade.items()]}


def admitted(cases: Mapping[str, tuple[Sequence[Step], Mapping[str, int]]], width: float = 0.05) -> list[dict[str, Any]]:
    """Cards that appear when the cut-off drops by one more step of ``width``, and those they push out."""
    out = []
    edges = [round(x * width, 2) for x in range(round(GRID[-1] / width), 0, -1)]
    for high in edges:
        low = round(high - width, 2)
        new, gone = Counter[int](), Counter[int]()
        for found, grades in cases.values():
            a, b = set(at(found, high).shown), set(at(found, low).shown)
            new.update(grades[i] for i in b - a)
            gone.update(grades[i] for i in a - b)
        n = sum(new.values())
        out.append({"from": high, "to": low, "cards": n, "a_list": n / len(cases) if cases else None,
                    "grades": {str(g): new[g] for g in range(5)}, "gone": sum(gone.values()),
                    "grade": sum(g * k for g, k in new.items()) / n if n else None,
                    "worth_reading": 100 * sum(k for g, k in new.items() if g >= 2) / n if n else None,
                    "strong": 100 * sum(k for g, k in new.items() if g >= STRONG) / n if n else None})
    return out


def _best(curve: Sequence[float]) -> int:
    """The highest point; of equals, the middle one."""
    top = max(curve)
    level = [i for i, v in enumerate(curve) if v >= top - 1e-9]
    return level[len(level) // 2]


def _mean_curve(points: Mapping[str, Sequence[float]], cases: Sequence[str]) -> list[float]:
    return [mean(points[c][k] for c in cases) for k in range(len(GRID))]


def held_out(points: Mapping[str, Sequence[float]], families: Mapping[str, str], now: float) -> dict[str, Any]:
    """The best cut-off, how firm it is, and what choosing one gains on questions it was not chosen on."""
    cases, here = sorted(points), GRID.index(round(now, 2))
    curve = _mean_curve(points, cases)
    best = _best(curve)
    lo = hi = best
    while lo > 0 and curve[lo - 1] >= curve[best] - LEVEL:
        lo -= 1
    while hi < len(GRID) - 1 and curve[hi + 1] >= curve[best] - LEVEL:
        hi += 1
    groups = sorted({families[c] for c in cases})
    left: dict[str, float] = {}
    for g in groups:
        rest = [c for c in cases if families[c] != g]
        if rest:
            k = _best(_mean_curve(points, rest))
            left |= {c: points[c][k] - points[c][here] for c in cases if families[c] == g}
    rng, gains, picks = random.Random(0), [], []
    for _ in range(SPLITS if len(groups) > 3 else 0):
        half = set(rng.sample(groups, len(groups) // 2))
        a, b = [c for c in cases if families[c] in half], [c for c in cases if families[c] not in half]
        k = _best(_mean_curve(points, a))
        picks.append(GRID[k])
        gains.append(mean(points[c][k] - points[c][here] for c in b))
    got = paired(left, families) if left else None
    return {
        "best": GRID[best], "at_best": curve[best], "now": GRID[here], "at_now": curve[here],
        "level": [GRID[lo], GRID[hi]], "level_within": LEVEL,
        "left_out": None if got is None else {"mean": got["mean"], "interval": got["ranges"][0]},
        "halves": None if not gains else {
            "gain": mean(gains), "better": 100 * mean(g > 0 for g in gains),
            "picked": [quantiles(picks, n=10)[0], median(picks), quantiles(picks, n=10)[-1]]},
        # Told the answer, question by question: no cut-off, however chosen, can give more than this.
        "perfect": mean(max(points[c]) for c in cases)}


def losses(cases: Mapping[str, tuple[Sequence[Step], Mapping[str, int]]], cutoff: float, grade: int) -> dict[str, Any]:
    why, each = Counter[str](), []
    for c, (found, grades) in cases.items():
        for i, g in grades.items():
            if g == grade and (w := why_lost(found, cutoff, grades, i)):
                why[w] += 1
                each.append({"case_id": c, "passage_id": i, "why": w})
    offered = sum(g == grade for _, grades in cases.values() for g in grades.values())
    return {"offered": offered, "shown": offered - len(each), "why": {k: why[k] for k in LOSSES}, "each": each}


async def possible(ev: analysis._Evidence, cases: Sequence[str], arm: Arm) -> dict[str, float | None]:
    """What the site's rules give when the candidates come in the order of their grades."""
    rows = []
    for c in cases:
        f, grades = ev.frozen_for(c), ev.grades[c]
        s = await select(f, Arm("best", "", "", "", "grades", arm.policy), oracle_ranking(f, grades), budget=None)
        rows.append(read_list([x.chunk_id for x in s.shown], grades, {i: f.chunk(i).collection for i in f.pool}))
    return {m: _mean([r[m] for r in rows]) for m in MEASURES}


def _mean(values: Sequence[float | None]) -> float | None:
    got = [v for v in values if v is not None]
    return mean(got) if got else None


async def repeats(run: RunDir, home: Path | None, arms: Mapping[str, Arm], cases: Mapping[str, Any]) -> dict[str, dict[int, dict[str, list[RankedChunk]]]]:
    """Every saved answer a model comparison bought: setup -> answer -> question -> its ranking."""
    if "comparison" not in run.manifest().scope:
        return {}
    from theoeval.model_comparison.answers import Store, items
    from theoeval.model_comparison.build import ranked_by
    from theoeval.model_comparison.spec import Plan, Spec

    spec = Spec.model_validate(run.manifest().scope["comparison"]["spec"])
    plan = Plan(spec.model_copy(update={"repetitions": 5}), home)
    got: dict[str, dict[int, dict[str, list[RankedChunk]]]] = defaultdict(lambda: defaultdict(dict))
    for i in await items(plan, Store(spec.experiment, home)):
        if i.answer is None or i.case_id not in cases or i.entry.key not in arms:
            continue
        ranked = await ranked_by(plan, i.entry, i.case_id, i.tries, i.draw)
        assert ranked is not None
        got[i.entry.key][i.draw][i.case_id] = ranked[0]
    return got


async def _again(run: RunDir, home: Path | None, arms: Mapping[str, Arm], ev: analysis._Evidence,
                 families: Mapping[str, str]) -> dict[str, list[dict[str, Any]]]:
    """The curve of every further answer a model comparison bought: a cut-off that suits one
    answer should suit the next."""
    out = {}
    for arm, draws in (await repeats(run, home, arms, families)).items():
        if len(draws) < 2:
            continue
        cases = sorted(set.intersection(*(set(x) for x in draws.values())))
        points = {d: {c: _points(await steps(ev.frozen_for(c), arms[arm], x[c]), ev, c) for c in cases} for d, x in sorted(draws.items())}
        curves = {d: _mean_curve(x, cases) for d, x in points.items()}
        out[arm] = [{"answer": d + 1, "questions": len(cases), "points": c, "best": GRID[_best(c)]} for d, c in curves.items()]
    return out


def _points(found: Sequence[Step], ev: analysis._Evidence, case_id: str) -> list[float]:
    grades = ev.grades[case_id]
    of = {s.start: analysis.measures(s.shown, grades, count=None) for s in found}
    return [(of[at(found, t).start] or {})["base"] or 0.0 for t in GRID]


async def write(run_id: str, home: Path | None = None) -> dict[str, Any]:
    run = RunDir.open(run_id, home)
    ev = analysis._Evidence(run_id, home)
    arms = {a.arm_id: a for a in ev.design.arms if a.ranking != COHERE}
    if not arms:
        raise ArtifactError(f"{run_id} has no setup whose scores come from a model")
    whole = [c for c in sorted(ev.side) if len(ev.grades.get(c, {})) == len(ev.side[c]["pool"])]
    rows = [c for c in whole if ev.cases[c].profile == "open" and max(ev.grades[c].values()) > 0]
    if not rows:
        raise ArtifactError(f"{run_id}: no open question has every passage graded")
    families = {c: ev.cases[c].family_id or c for c in rows}
    found: dict[str, dict[str, list[Step]]] = {a: {} for a in arms}
    scores: dict[str, dict[str, dict[str, float]]] = {a: {} for a in arms}
    for c in whole:
        f = ev.frozen_for(c)
        for a, arm in arms.items():
            ranked = ranking(f, ev.side[c]["rankings"][arm.ranking])
            scores[a][c] = {x.chunk_id: x.reranker_score for x in ranked}
            found[a][c] = await steps(f, arm, ranked)
    own = {a: arm.policy.floor if arm.policy.floor is not None else settings.listwise_include_floor for a, arm in arms.items()}
    for a in arms:  # the replay must give the run's own lists at the run's own cut-off
        if wrong := [c for c in whole if list(at(found[a][c], own[a]).shown) != ev.side[c]["natural"][a]]:
            raise ArtifactError(f"{run_id}: replaying {a} at {own[a]} does not give the run's list for {wrong[:3]}")

    base, setups = ev.design.baseline, []
    values: dict[str, dict[str, list[dict[str, float | None]]]] = {}
    for a, arm in arms.items():
        values[a] = {}
        for c in rows:
            col = {i: ev.frozen_for(c).chunk(i).collection for i in ev.side[c]["pool"]}
            of = {s.start: read_list(s.shown, ev.grades[c], col) for s in found[a][c]}
            values[a][c] = [of[at(found[a][c], t).start] for t in GRID]
    again = await _again(run, home, arms, ev, families)
    for a, arm in arms.items():
        points = {c: [v["points"] or 0.0 for v in values[a][c]] for c in rows}
        here = GRID.index(round(own[a], 2))
        cases = {c: (found[a][c], ev.grades[c]) for c in rows}
        against = {}
        for k in range(0, len(GRID), 5):
            got = paired({c: points[c][k] - points[c][here] for c in rows}, families)
            against[str(GRID[k])] = {"mean": got["mean"], "interval": got["ranges"][0]}
        w = {n: p["weights"] for n, p in PRESETS.items()}
        firm = held_out(points, families, own[a])
        firm["other_weights"] = {n: GRID[_best([mean(sum(w[n][p] * (values[a][c][k][p] or 0) for p in ("R", "Y", "P")) for c in rows)
                                                for k in range(len(GRID))])] for n in w if n != "original"}
        setups.append({
            "key": a, "title": arm.label, "baseline": a == base, "cutoff": own[a],
            "curves": {m: [_mean([values[a][c][k][m] for c in rows]) for k in range(len(GRID))] for m in MEASURES},
            "against_own": against, "choice": firm, "again": again.get(a, []),
            "ability": ability([(ev.grades[c], scores[a][c]) for c in rows]),
            "meaning": meaning([(ev.grades[c][i], s) for c in rows for i, s in scores[a][c].items()]),
            "admitted": admitted(cases),
            "lost": {str(g): {k: v for k, v in losses(cases, own[a], g).items() if k != "each"} for g in (EXCEPTIONAL, STRONG)},
            "passing": [mean(sum(s >= t for s in scores[a][c].values()) for c in rows) for t in GRID]})
    length = next((s["curves"]["length"][GRID.index(round(s["cutoff"], 2))] for s in setups if s["baseline"]), None)
    for s in setups:  # the cut-off whose lists are as long as the baseline's, so length explains nothing
        s["as_long"] = None if length is None else min(
            GRID, key=lambda t: (round(abs(s["curves"]["length"][GRID.index(t)] - length), 9), abs(t - s["cutoff"])))
    out = {"run_id": run_id, "grid": list(GRID), "site_cutoff": settings.listwise_include_floor,
           "place_kept_from": settings.guarantee_min_score, "baseline": base, "measures": MEASURES, "losses": LOSSES,
           "questions": [{"case_id": c, "question": ev.cases[c].question} for c in rows],
           "left_out": [c for c in sorted(ev.side) if c not in rows], "setups": setups,
           "possible": await possible(ev, rows, arms.get(base, next(iter(arms.values())))),
           "offered": dict(Counter(str(g) for c in rows for g in ev.grades[c].values()))}
    folder = run.path / "derived" / analysis.FOLDER
    for c in rows:
        atomic_write_text(folder / NAME / f"{c}.json", json.dumps(_question(ev, c, found, scores, values, own), ensure_ascii=False) + "\n")
    atomic_write_text(folder / f"{NAME}.json", json.dumps(out, ensure_ascii=False, sort_keys=True) + "\n")
    return out


def _question(ev: analysis._Evidence, c: str, found: Mapping[str, Mapping[str, Sequence[Step]]],
              scores: Mapping[str, Mapping[str, Mapping[str, float]]], values: Mapping[str, Mapping[str, Sequence[Mapping[str, Any]]]],
              own: Mapping[str, float]) -> dict[str, Any]:
    f = ev.frozen_for(c)
    place = {i: n for n, i in enumerate(f.pool)}  # passages by number: the lists repeat them many times
    chunks = [f.chunk(i) for i in f.pool]
    return {
        "case_id": c, "question": ev.cases[c].question,
        "passages": [{"passage_id": x.chunk_id, "grade": ev.grades[c][x.chunk_id], "collection": x.collection, "work": x.document_title,
                      "reference": x.reference, "scores": {a: scores[a][c][x.chunk_id] for a in found}} for x in chunks],
        "setups": {a: {
            "cutoff": own[a], "points": [v["points"] for v in values[a][c]],
            "lost": {str(place[i]): w for i in f.pool if (w := why_lost(found[a][c], own[a], ev.grades[c], i))},
            "steps": [{"from": s.start, "shown": [place[i] for i in s.shown], "guaranteed": [place[i] for i in s.guaranteed],
                       "why": {str(place[i]): w for i, w in s.why.items()}} for s in found[a][c]]} for a in found}}
