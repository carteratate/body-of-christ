"""The two sides' lists side by side, the judging, and the rule. The rule was committed before anything was bought.

Old lists, one name per passage, the judge's instructions and the points are Experiment 012 part 2's.
"""

from __future__ import annotations

import dataclasses
from collections import Counter
from collections.abc import Mapping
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
from theoeval.final_selection.freeze import Frozen, card_order, path_for, read, write
from theoeval.final_selection.weights import paired
from theoeval.model_comparison.answers import Store
from theoeval.records import Attempt, ModelSnapshot
from theoeval.rerank_ab import EXPERIMENT
from theoeval.rerank_ab import live
from theoeval.rerankers import EXPERIMENT as EXP012
from theoeval.rerankers import lists as exp012
from theoeval.rerankers import study
from theoeval.rerankers.lists import NEW, SIDES, TODAY
from theoeval.suites.partitions import families
from theoeval.two_calls import confirm
from theoeval.two_calls.confirm import FRESH, SETS, by_question, sign_flip

JUDGE_TOKENS = 5_000_000
# The judge's leak check refuses a prompt holding a setup's name, so they may not be ordinary words.
ARMS = {TODAY: "exp013-side-kvq", NEW: "exp013-side-wzt"}
SHOWN_RUN = f"{EXPERIMENT}-shown"


def run_of(group: str) -> str:
    return f"{EXPERIMENT}-lists-{group}"


# --- the rule ---------------------------------------------------------------------------------


def decide(results: Mapping[str, str], points: Mapping[str, float], family: Mapping[str, str]) -> dict[str, Any]:
    """``results``: search -> the judge's choice (``new``, ``today`` or neither). ``points``: new less today on each of
    ``fresh-30``'s nine-collection searches. Each question counts once: the average of its searches."""
    scores = by_question(results, NEW, TODAY)
    lean, chance = mean(scores.values()), sign_flip(list(scores.values()))
    span = paired(points, family)["ranges"][0]
    lost = {"the new lists lose, with less than a 1 in 20 chance of luck": lean < 0 and chance < 0.05,
            "the points' 95% range is wholly below zero": span is not None and span[1] < 0}
    return {"verdict": "go back to Rerank 4 Pro" if any(lost.values()) else "keep Rerank 5 Pro", "checks": lost, "lean": lean, "chance": chance,
            "lean_range": paired(scores, family)["ranges"][0], "questions": len(scores), "points_range": span}


# --- the lists --------------------------------------------------------------------------------


def new_frozen(key: str, home: Path | None = None) -> Frozen:
    return read(key.removesuffix(".narrow"), home, f"new-{live.searches()[key]}", experiment=EXPERIMENT)


async def freeze(key: str, home: Path | None = None) -> int:
    """The new side's passed-on passages, with what the judge is shown beside them (Summa articles, reader access). How many are gone."""
    group, got = live.searches()[key], live.saved(key, home)
    if got is None:
        raise ArtifactError(f"{key} has not been bought")
    if path_for(key.removesuffix(".narrow"), home, f"new-{group}", experiment=EXPERIMENT).exists():
        return 0
    s = study.load(key, home, experiment=SETS[group])
    chunks = [RankedChunk(**c) for c in got["pool"]]
    look = await exp012.from_the_library(s, chunks)
    ids = [c.chunk_id for c in chunks]
    write(dataclasses.replace(s.frozen, scored=[dataclasses.asdict(c) for c in chunks], pool=ids, order=card_order(s.frozen.case_id, ids), vectors={}, prefixed=[],
                              summa=look.summa, access=dict(sorted(look.access.items())), source={**s.frozen.source, "reranker": got["cohere"][0]["model"]}),
          home, f"new-{group}", experiment=EXPERIMENT)
    return len(look.gone)


async def build(plan: exp012.Plan, group: str) -> RunDir:
    """An ordinary run of a set's lists as readers would see them. Asks nothing."""
    store, ready, inputs, fell = Store(EXP012, plan.home), {}, [], {s: {} for s in SIDES}
    for k in plan.of(group):
        old, got = plan.frozen[f"{k}.{TODAY}"], live.saved(k, plan.home)
        assert got is not None
        both, today = exp012.union(old, new_frozen(k, plan.home)), await exp012.listed(plan, store, f"{k}.{TODAY}")
        lists = {TODAY: list(today.ranked), NEW: [dataclasses.replace(RankedChunk(**c), include=True) for c in got["shown"]]}
        shown_new = [c.chunk_id for c in lists[NEW]]
        ranked: dict[str, Any] = {"cohere": both.pool_chunks()}
        for s in SIDES:
            have = {c.chunk_id for c in lists[s]}
            ranked[s] = [*lists[s], *(dataclasses.replace(c, include=False) for c in both.pool_chunks() if c.chunk_id not in have)]
        if [c.chunk_id for c in ranked[NEW] if c.include] != shown_new:
            raise ArtifactError(f"{k}: the new list changed on the way")
        usd = sum(float(x["usd"]) for x in got["spans"] if x["stage"] != "cohere")
        took = {TODAY: {"seconds": today.seconds, "cost_usd": str(today.usd)}, NEW: {"seconds": sum(c["seconds"] for c in got["calls"]), "cost_usd": str(usd)}}
        for s, why in ((TODAY, today.fell_back), (NEW, "; ".join(got["degradations"]) or None)):
            if why:
                fell[s][both.case_id] = why
        ready[both.case_id] = (ranked, took)
        inputs.append(both)
    inputs = exp012.one_version(inputs, ready)

    async def rankings(f: Frozen) -> Any:
        return ready[f.case_id]

    async def nothing(_: Frozen) -> list[Any]:
        return []

    arms = [Arm(ARMS[TODAY], "A", "Before the switch", "The live site just before #882: Rerank 4 Pro.", TODAY, LISTED),
            Arm(ARMS[NEW], "B", "Live site now", "The live site with #882: Rerank 5 Pro.", NEW, LISTED)]
    with mock.patch.object(runs, "cohere_only_product", nothing):  # a figure of Experiment 006 that needs every vector
        return await runs.build_run(
            run_of(group), confirm.SUITE, inputs, home=plan.home, rankings=rankings, uncut=True,
            models={e.key: ModelSnapshot(provider=e.provider, model=e.model, settings={"reasoning": e.reasoning}) for e in (exp012.RATES, exp012.ARRANGES)},
            design=declare(EXPERIMENT, arms, ARMS[TODAY], [(ARMS[TODAY], ARMS[NEW], "Rerank 5 Pro instead of Rerank 4 Pro")], [(ARMS[TODAY], ARMS[NEW])]),
            note=f"Experiment 013: {group}", scope={"candidates": SETS[group], "fallbacks": fell})


def judge_plan(group: str, home: Path | None) -> judging.PreparedJudging:
    """The two lists of each search side by side, both ways round, and nothing else. Sends nothing."""
    return judging.plan(run_of(group), home, pairs=[(ARMS[TODAY], ARMS[NEW])], sets=False, passages=False)


def shown(group: str, home: Path | None) -> dict[str, dict[str, list[str]]]:
    return {c: {s: x["shown"][ARMS[s]] for s in SIDES} for c, x in runs.sidecars(RunDir.open(run_of(group), home)).items()}


def ungraded(home: Path | None) -> dict[str, tuple[study.Search, list[str]]]:
    """The passages either list shows on ``fresh-30``'s nine-collection searches that no judge has graded."""
    earlier, out = judging.earlier_grades(home), {}
    for c, by in shown(FRESH, home).items():
        s = study.load(c, home)
        have = study.grades_of({c: s.by_id()}, earlier)[c]
        if ids := sorted({i for x in SIDES for i in by[x]} - set(have)):
            out[c] = (s, ids)
    return out


# --- everything the lists say -----------------------------------------------------------------


def _whole(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Each side's whole search, up to the list being ready. Medians for time, means for money. The steps before the
    reranker are the saved searches', the same on both sides; the old reranking is timed as those searches made it."""
    out: dict[str, Any] = {"searches": len(rows)}
    for s in SIDES:
        whole = [x["before"]["seconds"] + x["took"][s]["rerank_seconds"] + x["took"][s]["calls_seconds"] for x in rows]
        out[s] = {"rerank_seconds": median(x["took"][s]["rerank_seconds"] for x in rows), "calls_seconds": median(x["took"][s]["calls_seconds"] for x in rows),
                  "seconds": median(whole), "slow": study.slow(whole), "rerank_usd": mean(x["took"][s]["rerank_usd"] for x in rows),
                  "calls_usd": mean(x["took"][s]["calls_usd"] for x in rows), "usd": mean(x["before"]["usd"] + x["took"][s]["rerank_usd"] + x["took"][s]["calls_usd"] for x in rows)}
    return out


async def read_all(plan: exp012.Plan) -> dict[str, Any]:
    home, family, earlier = plan.home, families(), judging.earlier_grades(plan.home)
    said = SimpleNamespace(preferences=analysis._preferences(home))
    searches: dict[str, Any] = {}
    for g in SETS:
        rd = RunDir.open(run_of(g), home)
        side, fell, before = runs.sidecars(rd), rd.manifest().scope["fallbacks"], exp012.other_steps(g, home)
        hashes = {(a.case_id, a.arm_id): a.displayed_set_hash for a in rd.iter(Attempt)}
        for k in plan.of(g):
            old, new, got = plan.frozen[f"{k}.{TODAY}"], new_frozen(k, home), live.saved(k, home)
            assert got is not None
            case, both = old.case_id, exp012.union(old, new)
            lists, frozen = {x: side[case]["shown"][ARMS[x]] for x in SIDES}, {TODAY: old, NEW: new}
            by = {x: Counter(c.collection for c in frozen[x].pool_chunks()) for x in SIDES}
            answers, spent = side[case]["answers"], [x for x in got["spans"] if x["stage"] == "cohere"]
            row: dict[str, Any] = {
                "group": g, "question": old.question, "collections": list(old.collections), "shown": lists,
                "judged": analysis._preference(said, case, {x: {"set_hash": hashes[(case, ARMS[x])]} for x in SIDES}, TODAY, NEW),  # type: ignore[arg-type]
                "fell_back": {x: fell[x].get(case) for x in SIDES}, "passed_on": {x: dict(by[x]) for x in SIDES}, "shape": {x: confirm.shape(both, lists[x]) for x in SIDES},
                "before": before[case],
                "took": {TODAY: {"rerank_seconds": before[case]["rerank_seconds"], "rerank_usd": before[case]["rerank_usd"]},
                         NEW: {"rerank_seconds": max(c["ended"] for c in got["cohere"]) - min(c["began"] for c in got["cohere"]), "rerank_usd": sum(float(x["usd"]) for x in spent)}},
                "cards": {i: {"reference": both.chunk(i).reference, "work": both.chunk(i).document_title, "author": both.chunk(i).author, "collection": both.chunk(i).collection}
                          for x in SIDES for i in lists[x]}}
            for x in SIDES:
                row["took"][x] |= {"calls_seconds": answers[x]["seconds"], "calls_usd": float(answers[x]["cost_usd"])}
            if g == FRESH:
                grades = study.grades_of({case: study.load(k, home).by_id()}, earlier)[case]
                if lacking := {i for x in SIDES for i in lists[x]} - set(grades):
                    raise ArtifactError(f"{k}: {len(lacking)} shown passages have no grade")
                row["graded"] = {}
                for x in SIDES:
                    m, of = analysis.measures(lists[x], grades, count=None), [grades[i] for i in lists[x]]
                    assert m is not None
                    row["graded"][x] = {"points": m["base"] or 0.0, "exceptional": of.count(4), "good": sum(v >= 3 for v in of)}
            searches[k] = row
    results = {k: x["judged"]["result"] for k, x in searches.items()}
    parts = {"all": results} | {f"{n} collections": {k: r for k, r in results.items() if len(searches[k]["collections"]) == n} for n in (9, 3, 1)}
    graded = {k: x["graded"] for k, x in searches.items() if "graded" in x}
    out: dict[str, Any] = {"searches": searches, "spent": float(Store(EXPERIMENT, home).spent())}
    if "not_judged" in results.values():
        return out
    out["rule"] = decide(results, {k: v[NEW]["points"] - v[TODAY]["points"] for k, v in graded.items()}, family)
    out["judged"] = {n: Counter(r if r in SIDES else "undecided" for r in v.values()) for n, v in parts.items()}
    out["graded"] = {m: {x: mean(v[x][m] for v in graded.values()) for x in SIDES} | {"difference": paired({k: v[NEW][m] - v[TODAY][m] for k, v in graded.items()}, family)}
                     for m in ("points", "exceptional", "good")}
    for n in (9, 3, 1):
        rows = [x for x in searches.values() if len(x["collections"]) == n]
        out.setdefault("whole", {})[str(n)] = _whole(rows)
        out.setdefault("shape", {})[str(n)] = {x: {m: mean(r["shape"][x][m] for r in rows) for m in ("length", "collections", "author_share")} for x in SIDES}
        cols = sorted({c for r in rows for c in r["collections"]})
        out.setdefault("passed_on", {})[str(n)] = {c: {x: mean(r["passed_on"][x].get(c, 0) for r in rows if c in r["collections"]) for x in SIDES} for c in cols}
    return out
