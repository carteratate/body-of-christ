"""The reader's lists under the three setups: judged side by side, graded, and counted."""

from __future__ import annotations

import dataclasses
import json
from collections import Counter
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
from theoeval.final_selection.weights import paired
from theoeval.more_room import EXPERIMENT, LONGER, PAIRS, SETUPS, SHARED, TODAY, searches
from theoeval.more_room.rules import beats, verdict
from theoeval.more_ways.lists import _frozen
from theoeval.never_find import readers, results
from theoeval.records import Attempt, ModelSnapshot
from theoeval.rerank_ab.live import frozen_of
from theoeval.rerankers import lists as exp012
from theoeval.rerankers import study
from theoeval.suites.partitions import families
from theoeval.two_calls import confirm
from theoeval.two_calls.confirm import FRESH, SETS, keys

RUN = f"{EXPERIMENT}-lists"
ARMS = {TODAY: "exp019-side-kvq", LONGER: "exp019-side-wtz", SHARED: "exp019-side-bnd"}  # the judge's leak check refuses ordinary words
KINDS = ("exceptional", "strong", "fair", "weak")


def sides_of(key: str, home: Path | None = None) -> dict[str, Any]:
    return {s: searches.saved(s, key, home) for s in SETUPS}


async def build(home: Path | None = None) -> RunDir:
    """An ordinary run of the lists as readers would see them. Asks nothing."""
    ready: dict[str, Any] = {}
    inputs = []
    for k in keys(FRESH):
        sides = sides_of(k, home)
        f = await _frozen(sides, k, home)
        both = exp012.union(exp012.union(f[TODAY], f[LONGER]), f[SHARED])
        ranked: dict[str, Any] = {"cohere": both.pool_chunks()}
        for s, side in sides.items():
            shown = [dataclasses.replace(RankedChunk(**c), include=True) for c in side["shown"]]
            have = {c.chunk_id for c in shown}
            ranked[s] = [*shown, *(dataclasses.replace(c, include=False) for c in both.pool_chunks() if c.chunk_id not in have)]
        ready[both.case_id] = (ranked, {s: {"seconds": sum(c["seconds"] for c in side["calls"]), "cost_usd": "0"} for s, side in sides.items()})
        inputs.append(both)
    with mock.patch.object(exp012, "SIDES", SETUPS):
        inputs = exp012.one_version(inputs, ready)

    async def rankings(f: Any) -> Any:
        return ready[f.case_id]

    async def nothing(_: Any) -> list[Any]:
        return []

    arms = [Arm(ARMS[TODAY], "A", "Live site now", "The live site's search.", TODAY, LISTED),
            Arm(ARMS[LONGER], "B", "Longer reading", "The second ranking call reads 60 passages instead of 30.", LONGER, LISTED),
            Arm(ARMS[SHARED], "C", "Longer reading, shared places", "It reads 60, and the collections share 90 places.", SHARED, LISTED)]
    pairs = [(ARMS[a], ARMS[b]) for a, b in PAIRS]
    with mock.patch.object(runs, "cohere_only_product", nothing):
        return await runs.build_run(
            RUN, confirm.SUITE, inputs, home=home, rankings=rankings, uncut=True,
            models={e.key: ModelSnapshot(provider=e.provider, model=e.model, settings={"reasoning": e.reasoning}) for e in (exp012.RATES, exp012.ARRANGES)},
            design=declare(EXPERIMENT, arms, ARMS[TODAY], [(a, b, "More room") for a, b in pairs], pairs), note="Experiment 019", scope={"candidates": SETS[FRESH]})


def judge_plan(home: Path | None = None) -> judging.PreparedJudging:
    return judging.plan(RUN, home, pairs=[(ARMS[a], ARMS[b]) for a, b in PAIRS], sets=False, passages=False)


def shown(home: Path | None = None) -> dict[str, set[str]]:
    return {k: {c["chunk_id"] for s in sides_of(k, home).values() for c in s["shown"]} for k in keys(FRESH)}


def real_misses(home: Path | None = None) -> dict[str, set[str]]:
    """Experiment 018's 85: exceptional, not shown today, and clearly worth adding in both blind readings."""
    jobs, _, _ = results.sittings(home)
    out: dict[str, set[str]] = {}
    for a in readers.agreed(jobs, home):
        if a["kind"] == readers.MISSED and min(a["worth"]) >= 2:
            out.setdefault(a["key"], set()).add(a["id"])
    return out


def read_all(home: Path | None = None) -> dict[str, Any]:
    family, earlier = families(), judging.earlier_grades(home)
    said, rows, missed = SimpleNamespace(preferences=analysis._preferences(home)), {}, real_misses(home)
    rd = RunDir.open(RUN, home)
    hashes = {(a.case_id, a.arm_id): a.displayed_set_hash for a in rd.iter(Attempt)}
    for k in keys(FRESH):
        sides, case = sides_of(k, home), frozen_of(k, home).case_id
        by = {c["chunk_id"]: RankedChunk(**c) for s in sides.values() for c in (*s["pool"], *s["shown"])}
        lists = {s: [c["chunk_id"] for c in x["shown"]] for s, x in sides.items()}
        grades = study.grades_of({case: {i: by[i] for v in lists.values() for i in v}}, earlier)[case]
        if gone := {i for v in lists.values() for i in v} - set(grades):
            raise ArtifactError(f"{k}: {len(gone)} shown passages have no grade")
        setups = {s: {"set_hash": hashes[case, a]} for s, a in ARMS.items()}
        row: dict[str, Any] = {
            "question": sides[TODAY]["question"], "shown": lists, "grades": grades, "cards": {i: [by[i].collection, by[i].author, by[i].document_title, by[i].reference] for i in grades},
            "judged": {f"{a} / {b}": analysis._preference(said, case, setups, a, b) for a, b in PAIRS},  # type: ignore[arg-type]
            "rated": {s: len(x["pool"]) for s, x in sides.items()}, "read": {s: len(x["card_orders"][1]) for s, x in sides.items()},
            "places": {s: Counter(c["collection"] for c in x["pool"]) for s, x in sides.items()},
            "terra_seconds": {s: x["calls"][-1]["seconds"] for s, x in sides.items()}, "fell back": {s: x["degradations"] for s, x in sides.items()},
            "tokens": {s: [[c["input_tokens"], c["output_tokens"]] for c in x["calls"]] for s, x in sides.items()},
            "real misses": {"all": sorted(missed.get(k, ())), **{f"read by Terra, {s}": sorted(missed.get(k, set()) & set(x["card_orders"][1])) for s, x in sides.items()},
                            **{f"shown, {s}": sorted(missed.get(k, set()) & set(v)) for s, v in lists.items()}}, "graded": {}}
        for s, ids in lists.items():
            m, each = analysis.measures(ids, grades, count=None), [grades[i] for i in ids]
            assert m is not None
            row["graded"][s] = {"points": m["base"] or 0.0, "exceptional": each.count(4), "strong": each.count(3), "fair": each.count(2), "weak": sum(v <= 1 for v in each), "shown": len(each),
                                "exceptional in the first 3": each[:3].count(4), "collections": len({by[i].collection for i in ids}), "authors": len({by[i].author or by[i].document_title for i in ids})}
        rows[k] = row
    out: dict[str, Any] = {"searches": rows, "spent": float(searches.store(home).spent()), "pairs": {}}
    wins: dict[tuple[str, str], bool] = {}
    for a, b in PAIRS:
        name, got = f"{a} / {b}", {k: r["judged"][f"{a} / {b}"]["result"] for k, r in rows.items()}
        out["pairs"][name] = {"judged": Counter(got.values()),
                              **{m: paired({k: r["graded"][b][m] - r["graded"][a][m] for k, r in rows.items()}, family) for m in next(iter(rows.values()))["graded"][TODAY]}}
        if "not_judged" not in got.values():
            out["pairs"][name]["rule"] = rule = beats(got, {k: r["graded"][b]["points"] - r["graded"][a]["points"] for k, r in rows.items()}, family, b, a)
            wins[a, b] = rule["recommend"]
    if len(wins) == len(PAIRS):
        out["verdict"] = verdict(wins)
    out["average"] = {s: {**{m: mean(r["graded"][s][m] for r in rows.values()) for m in next(iter(rows.values()))["graded"][s]}, "rated": mean(r["rated"][s] for r in rows.values()),
                          "read": mean(r["read"][s] for r in rows.values()), "terra seconds, middle": median(r["terra_seconds"][s] for r in rows.values()), "terra seconds, longest": max(r["terra_seconds"][s] for r in rows.values()),
                          "real misses read": sum(len(r["real misses"][f"read by Terra, {s}"]) for r in rows.values()), "real misses shown": sum(len(r["real misses"][f"shown, {s}"]) for r in rows.values())} for s in SETUPS}
    out["collections"] = {s: {"places": sum((Counter(r["places"][s]) for r in rows.values()), Counter()), "shown": Counter(r["cards"][i][0] for r in rows.values() for i in r["shown"][s]),
                              "exceptional shown": Counter(r["cards"][i][0] for r in rows.values() for i in r["shown"][s] if r["grades"][i] == 4)} for s in SETUPS}
    return out


def write(path: Path, home: Path | None = None) -> dict[str, Any]:
    got = read_all(home)
    path.write_text(json.dumps(got, ensure_ascii=False, indent=1), "utf-8")
    return {k: v for k, v in got.items() if k != "searches"}
