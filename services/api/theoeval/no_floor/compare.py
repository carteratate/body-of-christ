"""The two sides' lists, judged as Experiment 013's were, and how many expected Bible passages readers see.

``decide`` is the rule. It was committed before anything was bought.
"""

from __future__ import annotations

import dataclasses
from collections import Counter
from collections.abc import Mapping, Sequence
from pathlib import Path
from statistics import mean, median
from types import SimpleNamespace
from typing import Any
from unittest import mock

from app.rag.steps.types import RankedChunk

from theoeval.artifacts import ArtifactError, RunDir
from theoeval.final_selection import analysis, judging
from theoeval.final_selection import build as runs
from theoeval.final_selection.arms import LISTED, Arm, declare
from theoeval.final_selection.freeze import Frozen, card_order
from theoeval.final_selection.weights import paired
from theoeval.landmarks.study import questions as landmark_questions
from theoeval.no_floor import EXPERIMENT, NEW, SIDES, TODAY, live
from theoeval.records import Attempt, ModelSnapshot
from theoeval.rerank_ab.live import frozen_of
from theoeval.rerankers import lists as exp012
from theoeval.rerankers import study
from theoeval.suites.partitions import families
from theoeval.two_calls import confirm
from theoeval.two_calls.confirm import FRESH, SETS, by_question, sign_flip

# The judge's leak check refuses a prompt holding a setup's name, so they may not be ordinary words.
ARMS = {TODAY: "exp015-side-mrf", NEW: "exp015-side-hjd"}
SHOWN_RUN = f"{EXPERIMENT}-shown"


def run_of(group: str) -> str:
    return f"{EXPERIMENT}-lists-{group}"


# --- the rule ---------------------------------------------------------------------------------


def decide(expected: Sequence[float], results: Mapping[str, str], points: Mapping[str, float], family: Mapping[str, str]) -> dict[str, Any]:
    """``expected``: each Bible question's expected passages shown, new less today. ``results``: search -> the judge's choice
    (``new``, ``today`` or neither). ``points``: new less today on ``fresh-30``'s nine-collection searches."""
    gain, luck = sum(expected), sign_flip(expected)
    scores = by_question(results, NEW, TODAY)
    lean, chance = mean(scores.values()), sign_flip(list(scores.values()))
    span = paired(points, family)["ranges"][0]
    checks = {"readers see more expected Bible passages, with less than a 1 in 20 chance of luck": gain > 0 and luck < 0.05,
              "the judge does not prefer today's lists with less than a 1 in 20 chance of luck": not (lean < 0 and chance < 0.05),
              "the points' 95% range is not wholly below zero": span is None or span[1] >= 0}
    return {"verdict": "remove the cut-off" if all(checks.values()) else "keep the cut-off", "checks": checks, "gain": gain, "luck": luck, "lean": lean,
            "chance": chance, "lean_range": paired(scores, family)["ranges"][0], "questions": len(scores), "points_range": span}


# --- the lists --------------------------------------------------------------------------------


def of(group: str) -> list[str]:
    return [k for k, g in live.searches().items() if g == group]


def got_of(key: str, home: Path | None) -> dict[str, Any]:
    got = live.saved(key, home)
    if got is None:
        raise ArtifactError(f"{key} has not been bought")
    return got


async def frozen(key: str, home: Path | None = None) -> dict[str, Frozen]:
    """Each side's passed-on passages, with what the judge is shown beside them."""
    base, got, out = dataclasses.replace(frozen_of(key, home), vectors={}, prefixed=[], access={}, summa=[]), got_of(key, home), {}
    for side in SIDES:
        chunks = [RankedChunk(**c) for c in got["sides"][side]["pool"]]
        look = await exp012.from_the_library(SimpleNamespace(frozen=base), chunks)  # type: ignore[arg-type]
        if look.gone:
            raise ArtifactError(f"{key}: {len(look.gone)} passages changed in the library since the search")
        ids = [c.chunk_id for c in chunks]
        out[side] = dataclasses.replace(base, scored=[dataclasses.asdict(c) for c in chunks], pool=ids, order=card_order(base.case_id, ids),
                                        summa=look.summa, access=dict(sorted(look.access.items())))
        out[side].check()
    return out


async def build(group: str, home: Path | None = None) -> RunDir:
    """An ordinary run of a set's lists as readers would see them. Asks nothing."""
    ready, inputs = {}, []
    for k in of(group):
        got, f = got_of(k, home), await frozen(k, home)
        both = exp012.union(f[TODAY], f[NEW])
        ranked: dict[str, Any] = {"cohere": both.pool_chunks()}
        for s in SIDES:
            shown = [dataclasses.replace(RankedChunk(**c), include=True) for c in got["sides"][s]["shown"]]
            have = {c.chunk_id for c in shown}
            ranked[s] = [*shown, *(dataclasses.replace(c, include=False) for c in both.pool_chunks() if c.chunk_id not in have)]
        took = {s: {"seconds": sum(c["seconds"] for c in got["sides"][s]["calls"]), "cost_usd": str(_calls_usd(got["sides"][s]))} for s in SIDES}
        ready[both.case_id] = (ranked, took)
        inputs.append(both)
    inputs = exp012.one_version(inputs, ready)

    async def rankings(f: Frozen) -> Any:
        return ready[f.case_id]

    async def nothing(_: Frozen) -> list[Any]:
        return []

    arms = [Arm(ARMS[TODAY], "A", "Live site now", "The live site, dropping passages under 0.50 similarity.", TODAY, LISTED),
            Arm(ARMS[NEW], "B", "Without the cut-off", "The live site with that cut-off removed.", NEW, LISTED)]
    with mock.patch.object(runs, "cohere_only_product", nothing):  # a figure of Experiment 006 that needs every vector
        return await runs.build_run(
            run_of(group), confirm.SUITE, inputs, home=home, rankings=rankings, uncut=True,
            models={e.key: ModelSnapshot(provider=e.provider, model=e.model, settings={"reasoning": e.reasoning}) for e in (exp012.RATES, exp012.ARRANGES)},
            design=declare(EXPERIMENT, arms, ARMS[TODAY], [(ARMS[TODAY], ARMS[NEW], "No similarity cut-off")], [(ARMS[TODAY], ARMS[NEW])]),
            note=f"Experiment 015: {group}", scope={"candidates": SETS[group]})


def judge_plan(group: str, home: Path | None) -> judging.PreparedJudging:
    """The two lists of each search side by side, both ways round, and nothing else. Sends nothing."""
    return judging.plan(run_of(group), home, pairs=[(ARMS[TODAY], ARMS[NEW])], sets=False, passages=False)


def shown(group: str, home: Path | None) -> dict[str, dict[str, list[str]]]:
    return {c: {s: x["shown"][ARMS[s]] for s in SIDES} for c, x in runs.sidecars(RunDir.open(run_of(group), home)).items()}


def as_search(key: str, home: Path | None) -> study.Search:
    """Everything either side passed on or shows, in the shape the grading queue takes."""
    sides, by = got_of(key, home)["sides"], {}
    for s in SIDES:
        for c in (*sides[s]["pool"], *sides[s]["shown"]):
            by.setdefault(c["chunk_id"], RankedChunk(**c))
    cols: dict[str, list[Any]] = {}
    for c in by.values():
        cols.setdefault(c.collection, []).append(c)
    return study.Search(key, frozen_of(key, home), cols)


def ungraded(home: Path | None) -> dict[str, tuple[study.Search, list[str]]]:
    """The passages either list shows on ``fresh-30``'s nine-collection searches that no judge has graded."""
    earlier, out = judging.earlier_grades(home), {}
    for c, by in shown(FRESH, home).items():
        s = as_search(c, home)
        have = study.grades_of({c: s.by_id()}, earlier)[c]
        if ids := sorted({i for x in SIDES for i in by[x]} - set(have)):
            out[c] = (s, ids)
    return out


# --- everything the lists say -----------------------------------------------------------------


def _calls_usd(side: Mapping[str, Any]) -> float:
    return sum(float(x["usd"]) for x in side["spans"] if x["stage"] == "listwise")


def expected_seen(home: Path | None = None) -> list[dict[str, Any]]:
    """Every expected Bible passage and how far each side took it: found, passed on, shown."""
    out = []
    for n, q in enumerate(landmark_questions(), 1):
        sides = got_of(f"landmark-{n:02d}", home)["sides"]
        for e in q["expected"]:
            ids = {p["id"] for p in e["passages"]}
            out.append({"n": n, "question": q["question"], "wanted": e["wanted"], "why": e["why"]} | {s: {
                "found": bool(ids & set(sides[s]["candidates"].get("bible", []))),
                "passed on": bool(ids & {c["chunk_id"] for c in sides[s]["pool"]}), "shown": bool(ids & {c["chunk_id"] for c in sides[s]["shown"]})} for s in SIDES})
    return out


def _whole(rows: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Medians for time, means for money. The embedding and imagined passages were bought once, so both sides get their cost and time."""
    out: dict[str, Any] = {"searches": len(rows)}
    for s in SIDES:
        whole, usd, cohere = [], [], []
        for g in rows:
            mine, both = g["sides"][s], g["sides"].values()
            t = dict(mine["timings"])
            for step in ("embed", "hyde"):
                t[step] = max(x["timings"].get(step, 0) for x in both)
            whole.append(sum(v for k, v in t.items() if k != "retrieve_fts"))
            early = sum(float(x["usd"]) for y in both for x in y["spans"] if x["stage"] in ("embed", "hyde"))
            cohere.append(sum(float(x["usd"]) for x in mine["spans"] if x["stage"] == "cohere"))
            usd.append(early + cohere[-1] + _calls_usd(mine))
        out[s] = {"seconds": median(whole), "slow": study.slow(whole), "usd": mean(usd), "cohere_usd": mean(cohere),
                  "to_cohere": mean(sum(len(v) for v in g["sides"][s]["candidates"].values()) for g in rows), "passed_on": mean(len(g["sides"][s]["pool"]) for g in rows),
                  "shown": mean(len(g["sides"][s]["shown"]) for g in rows)}
    return out


async def read_all(home: Path | None = None) -> dict[str, Any]:
    family, earlier = families(), judging.earlier_grades(home)
    said, rows = SimpleNamespace(preferences=analysis._preferences(home)), {}
    for g in SETS:
        rd = RunDir.open(run_of(g), home)
        side = runs.sidecars(rd)
        hashes = {(a.case_id, a.arm_id): a.displayed_set_hash for a in rd.iter(Attempt)}
        for k in of(g):
            s = as_search(k, home)
            case, by = s.frozen.case_id, s.by_id()
            lists = {x: side[case]["shown"][ARMS[x]] for x in SIDES}
            row: dict[str, Any] = {"question": s.question, "collections": list(s.frozen.collections), "shown": lists,
                                   "judged": analysis._preference(said, case, {x: {"set_hash": hashes[(case, ARMS[x])]} for x in SIDES}, TODAY, NEW)}  # type: ignore[arg-type]
            row["by_collection"] = {x: dict(Counter(by[i].collection for i in lists[x])) for x in SIDES}
            row["cards"] = {i: {"reference": by[i].reference, "work": by[i].document_title, "collection": by[i].collection} for x in SIDES for i in lists[x]}
            if g == FRESH:
                grades = study.grades_of({case: by}, earlier)[case]
                if lacking := {i for x in SIDES for i in lists[x]} - set(grades):
                    raise ArtifactError(f"{k}: {len(lacking)} shown passages have no grade")
                row["graded"] = {}
                for x in SIDES:
                    m, each = analysis.measures(lists[x], grades, count=None), [grades[i] for i in lists[x]]
                    assert m is not None
                    row["graded"][x] = {"points": m["base"] or 0.0, "exceptional": each.count(4), "good": sum(v >= 3 for v in each), "weak": sum(v <= 1 for v in each)}
                row["grades"] = {i: grades[i] for x in SIDES for i in lists[x]}
            rows[k] = row
    seen = expected_seen(home)
    every = {k: got_of(k, home) for k in live.searches()}
    out: dict[str, Any] = {"searches": rows, "expected": seen, "spent": float(live.spent(home)), "problems": {k: p for k, g in every.items() if (p := live.problems(g))},
                           "fell_back": {f"{k}.{s}": g["sides"][s]["degradations"] for k, g in every.items() for s in SIDES if g["sides"][s]["degradations"]}}
    results = {k: x["judged"]["result"] for k, x in rows.items()}
    graded = {k: x["graded"] for k, x in rows.items() if "graded" in x}
    out["expected_totals"] = {step: {s: sum(e[s][step] for e in seen) for s in SIDES} | {
        "only new": sum(e[NEW][step] > e[TODAY][step] for e in seen), "only today": sum(e[TODAY][step] > e[NEW][step] for e in seen)} for step in ("found", "passed on", "shown")}
    per = [sum(e[NEW]["shown"] - e[TODAY]["shown"] for e in seen if e["n"] == n) for n in range(1, len(landmark_questions()) + 1)]
    out["expected_questions"] = {"better": sum(v > 0 for v in per), "worse": sum(v < 0 for v in per), "same": sum(v == 0 for v in per)}
    if "not_judged" in results.values():
        return out
    out["rule"] = decide(per, results, {k: v[NEW]["points"] - v[TODAY]["points"] for k, v in graded.items()}, family)
    parts = {"all": results} | {f"{n} collections": {k: r for k, r in results.items() if len(rows[k]["collections"]) == n} for n in (9, 3, 1)}
    out["judged"] = {n: Counter(r if r in SIDES else "undecided" for r in v.values()) for n, v in parts.items()}
    out["graded"] = {m: {x: mean(v[x][m] for v in graded.values()) for x in SIDES} | {"difference": paired({k: v[NEW][m] - v[TODAY][m] for k, v in graded.items()}, family)}
                     for m in ("points", "exceptional", "good", "weak")}
    for n in (9, 3, 1):
        mine = [k for k in rows if len(rows[k]["collections"]) == n]
        out.setdefault("whole", {})[str(n)] = _whole([every[k] for k in mine])
        cols = sorted({c for k in mine for c in rows[k]["collections"]})
        out.setdefault("places", {})[str(n)] = {c: {x: mean(rows[k]["by_collection"][x].get(c, 0) for k in mine if c in rows[k]["collections"]) for x in SIDES} for c in cols}
    out["whole"][live.LANDMARKS] = _whole([every[k] for k in of(live.LANDMARKS)])
    return out
