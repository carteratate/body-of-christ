"""The reader's lists with an idea against today's saved ones: judged side by side, graded, and counted."""

from __future__ import annotations

import dataclasses
from collections import Counter
from collections.abc import Sequence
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
from theoeval.more_ways import EXPERIMENT, TODAY, naming, reach
from theoeval.more_ways.rules import BETTER, recommend
from theoeval.records import Attempt, ModelSnapshot
from theoeval.rerank_ab.live import frozen_of
from theoeval.rerankers import lists as exp012
from theoeval.rerankers import study
from theoeval.suites.partitions import families
from theoeval.two_calls import confirm
from theoeval.two_calls.confirm import FRESH, SETS, keys

NARROW = "narrow"
OTHERS = "new"  # 15 questions the second prompt was not written from
GROUPS = (FRESH, OTHERS, NARROW)
WIDE = (FRESH, OTHERS)
OLD_ARM, NEW_ARM = "exp017-side-kvq", "exp017-side-wtz"  # the judge's leak check refuses ordinary words


def run_of(idea: str, group: str) -> str:
    return f"{EXPERIMENT}-lists-{idea}-{group}"


def sides_of(idea: str, key: str, home: Path | None = None) -> dict[str, Any]:
    got = reach.saved(idea, key, True, home)
    if got is None:
        raise ArtifactError(f"{idea}, {key}: not bought yet")
    return {TODAY: naming.today(key, home), idea: got}


def _ranked(rows: Sequence[dict[str, Any]]) -> list[RankedChunk]:
    # A frozen pool holds reranker scores only. A passage that went past the reranker has none; its 0.0 is not shown to the judge.
    return [dataclasses.replace(RankedChunk(**c), score_source="cohere") for c in rows]


async def _frozen(sides: dict[str, Any], key: str, home: Path | None) -> dict[str, Frozen]:
    base, out = dataclasses.replace(frozen_of(key, home), vectors={}, prefixed=[], access={}, summa=[]), {}
    for name, side in sides.items():
        chunks = _ranked(side["pool"])
        look = await exp012.from_the_library(SimpleNamespace(frozen=base), chunks)  # type: ignore[arg-type]
        if look.gone:
            raise ArtifactError(f"{key}: {len(look.gone)} passages changed in the library since the search")
        ids = [c.chunk_id for c in chunks]
        out[name] = dataclasses.replace(base, scored=[dataclasses.asdict(c) for c in chunks], pool=ids, order=card_order(base.case_id, ids),
                                        summa=look.summa, access=dict(sorted(look.access.items())))
        out[name].check()
    return out


def _version(inputs: list[Frozen], ready: dict[str, Any], idea: str) -> list[Frozen]:
    with mock.patch.object(exp012, "SIDES", (TODAY, idea)):
        return exp012.one_version(inputs, ready)


async def build(idea: str, group: str, home: Path | None = None) -> RunDir:
    """An ordinary run of the lists as readers would see them. Asks nothing."""
    ready: dict[str, Any] = {}
    inputs = []
    for k in keys(group):
        sides = sides_of(idea, k, home)
        f = await _frozen(sides, k, home)
        both = exp012.union(f[TODAY], f[idea])
        ranked: dict[str, Any] = {"cohere": both.pool_chunks()}
        for s, side in sides.items():
            shown = [dataclasses.replace(RankedChunk(**c), include=True) for c in side["shown"]]
            have = {c.chunk_id for c in shown}
            ranked[s] = [*shown, *(dataclasses.replace(c, include=False) for c in both.pool_chunks() if c.chunk_id not in have)]
        ready[both.case_id] = (ranked, {s: {"seconds": sum(c["seconds"] for c in side["calls"]), "cost_usd": str(_usd(side, "listwise"))} for s, side in sides.items()})
        inputs.append(both)
    inputs = _version(inputs, ready, idea)

    async def rankings(f: Frozen) -> Any:
        return ready[f.case_id]

    async def nothing(_: Frozen) -> list[Any]:
        return []

    arms = [Arm(OLD_ARM, "A", "Live site now", "The live site's search.", TODAY, LISTED), Arm(NEW_ARM, "B", "With the idea", "The live site's search with one idea added.", idea, LISTED)]
    with mock.patch.object(runs, "cohere_only_product", nothing):
        return await runs.build_run(
            run_of(idea, group), confirm.SUITE, inputs, home=home, rankings=rankings, uncut=True,
            models={e.key: ModelSnapshot(provider=e.provider, model=e.model, settings={"reasoning": e.reasoning}) for e in (exp012.RATES, exp012.ARRANGES)},
            design=declare(EXPERIMENT, arms, OLD_ARM, [(OLD_ARM, NEW_ARM, "One idea added")], [(OLD_ARM, NEW_ARM)]), note=f"Experiment 017: {idea}, {group}", scope={"candidates": SETS[group]})


def judge_plan(idea: str, group: str, home: Path | None = None) -> judging.PreparedJudging:
    return judging.plan(run_of(idea, group), home, pairs=[(OLD_ARM, NEW_ARM)], sets=False, passages=False)


def _usd(side: dict[str, Any], stage: str) -> float:
    return sum(float(x["usd"]) for x in side["spans"] if x["stage"] == stage)


def read_all(idea: str, home: Path | None = None) -> dict[str, Any]:
    family, earlier = families(), judging.earlier_grades(home)
    said, rows = SimpleNamespace(preferences=analysis._preferences(home)), {}
    for g in GROUPS:
        rd = RunDir.open(run_of(idea, g), home)
        side = runs.sidecars(rd)
        hashes = {(a.case_id, a.arm_id): a.displayed_set_hash for a in rd.iter(Attempt)}
        for k in keys(g):
            sides = sides_of(idea, k, home)
            case = frozen_of(k, home).case_id
            by = {c["chunk_id"]: RankedChunk(**c) for s in sides.values() for c in (*s["pool"], *s["shown"])}
            lists = {s: side[case]["shown"][a] for s, a in ((TODAY, OLD_ARM), (idea, NEW_ARM))}
            grades = study.grades_of({case: by}, earlier)[case]
            was, extra = {c["chunk_id"] for c in sides[TODAY]["pool"]}, sides[idea]["extra"]["straight"]
            named = naming.saved(k, home, True)
            assert named is not None
            row: dict[str, Any] = {
                "question": sides[idea]["question"], "group": g, "places": named["options"][BETTER]["citations"], "naming_error": named["options"][BETTER]["error"], "collections": sides[idea]["collections"], "shown": lists,
                "judged": analysis._preference(said, case, {s: {"set_hash": hashes[(case, a)]} for s, a in ((TODAY, OLD_ARM), (idea, NEW_ARM))}, TODAY, idea),  # type: ignore[arg-type]
                "grades": {i: grades[i] for s in lists.values() for i in s if i in grades}, "named": len(extra), "new to the ranking": sorted(set(extra) - was),
                "new and shown": [i for i in lists[idea] if i in set(extra) - was], "cards": {i: [by[i].collection, by[i].document_title, by[i].reference] for i in {*lists[TODAY], *lists[idea], *extra}},
                "seconds": {s: x["timings"].get("rerank", 0) for s, x in sides.items()}, "calls_seconds": {s: [c["seconds"] for c in x["calls"]] for s, x in sides.items()},
                "naming_seconds": named["options"][BETTER]["seconds"], "usd": {s: _usd(x, "listwise") for s, x in sides.items()}, "naming_usd": float(named["options"][BETTER]["fresh_usd"]),
                "fell back": sides[idea]["degradations"]}
            if set(lists[TODAY]) | set(lists[idea]) <= set(grades):
                row["graded"] = {}
                for s, ids in lists.items():
                    m, each = analysis.measures(ids, grades, count=None), [grades[i] for i in ids]
                    assert m is not None
                    row["graded"][s] = {"points": m["base"] or 0.0, "exceptional": each.count(4), "strong": each.count(3), "fair": each.count(2), "weak": sum(v <= 1 for v in each), "shown": len(each)}
            elif g in WIDE:
                raise ArtifactError(f"{k}: shown passages have no grade")
            rows[k] = row
    out: dict[str, Any] = {"searches": rows, "spent": float(reach.spent(home))}
    wide = {k: r for k, r in rows.items() if len(r["collections"]) == 9}
    out["graded"] = {m: {s: mean(r["graded"][s][m] for r in wide.values()) for s in (TODAY, idea)}
                     | {"difference": paired({k: r["graded"][idea][m] - r["graded"][TODAY][m] for k, r in wide.items()}, family)} for m in ("points", "exceptional", "strong", "fair", "weak", "shown")}
    results = {k: r["judged"]["result"] for k, r in rows.items()}
    out["judged"] = {str(n): Counter(v if v in (TODAY, idea) else "undecided" for k, v in results.items() if len(rows[k]["collections"]) == n) for n in (9, 3, 1)}
    out["judged on the other questions"] = Counter(results[k] if results[k] in (TODAY, idea) else "undecided" for k in keys(OTHERS))
    if "not_judged" not in results.values():
        out["rule"] = recommend(results, {k: r["graded"][idea]["points"] - r["graded"][TODAY]["points"] for k, r in wide.items()}, family, idea, TODAY)
    for n in (9, 3, 1):
        mine = [r for r in rows.values() if len(r["collections"]) == n]
        out.setdefault("sizes", {})[str(n)] = {
            "named": mean(r["named"] for r in mine), "new to the ranking": mean(len(r["new to the ranking"]) for r in mine), "new and shown": sum(len(r["new and shown"]) for r in mine),
            "ranking_usd": {s: mean(r["usd"][s] for r in mine) for s in (TODAY, idea)}, "naming_usd": mean(r["naming_usd"] for r in mine), "naming_seconds": median(r["naming_seconds"] for r in mine),
            "calls_seconds": {s: median(sum(r["calls_seconds"][s]) for r in mine) for s in (TODAY, idea)}}
        places = {s: Counter(r["cards"][i][0] for r in mine for i in r["shown"][s]) for s in (TODAY, idea)}
        out.setdefault("places", {})[str(n)] = {c: {s: places[s][c] for s in places} for c in sorted({*places[TODAY], *places[idea]})}
    return out


def shown_wide(idea: str, home: Path | None = None) -> dict[str, set[str]]:
    """What either list shows on the nine-collection searches, to be graded."""
    return {k: {c["chunk_id"] for s in sides_of(idea, k, home).values() for c in s["shown"]} for g in WIDE for k in keys(g)}
