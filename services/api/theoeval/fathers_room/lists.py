"""The reader's lists with an idea and today's, judged side by side, graded, and counted. Experiment 020's, and 021's."""

from __future__ import annotations

import dataclasses
import json
from collections import Counter
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from statistics import mean, median
from types import SimpleNamespace
from typing import Any
from unittest import mock

from app.rag.steps.types import RankedChunk

from theoeval.artifacts import ArtifactError, RunDir
from theoeval.fathers_room import EXCEPTIONAL, EXPERIMENT, FATHERS, LAW, STRONG, SUMMA, searches
from theoeval.fathers_room import reach as step1
from theoeval.fathers_room.searches import GROUPS
from theoeval.final_selection import analysis, judging
from theoeval.final_selection import build as runs
from theoeval.final_selection.arms import LISTED, Arm, declare
from theoeval.final_selection.weights import paired
from theoeval.more_ways import library
from theoeval.more_ways.lists import _frozen
from theoeval.more_ways.rules import recommend
from theoeval.records import Attempt, ModelSnapshot
from theoeval.rerank_ab.live import frozen_of
from theoeval.rerankers import lists as exp012
from theoeval.rerankers import study
from theoeval.suites.partitions import families
from theoeval.two_calls import confirm
from theoeval.two_calls.confirm import SETS, keys

TODAY, IDEA = "today", "idea"


@dataclass(frozen=True)
class Compared:
    """An experiment whose only new side is ``idea``."""

    experiment: str
    name: str
    what: str
    idea: Callable[[str, Path | None], dict[str, Any]]
    spent: Callable[[Path | None], dict[str, Decimal]]
    groups: tuple[str, ...] = GROUPS
    asks: Callable[[str], bool] = lambda key: True  # which of the groups' searches it compares

    def keys(self, group: str) -> list[str]:
        return [k for k in keys(group) if self.asks(k)]

    @property
    def arms(self) -> dict[str, str]:
        return {TODAY: f"{self.experiment}-side-kvq", IDEA: f"{self.experiment}-side-wtz"}  # the judge's leak check refuses ordinary words


FATHERS_ROOM = Compared(EXPERIMENT, "More room for the Fathers", "Fathers searched deeper with 22 places, no Summa objections, 4 places for Church law.", searches.saved,
                        lambda home: {"openai": searches.store(home).spent(), "cohere": step1.store(home).spent()})


def run_of(group: str, of: Compared = FATHERS_ROOM) -> str:
    return f"{of.experiment}-lists-{group}"


def sides_of(key: str, home: Path | None = None, of: Compared = FATHERS_ROOM) -> dict[str, Any]:
    return {TODAY: step1.today(key, home), IDEA: of.idea(key, home)}


async def build(group: str, home: Path | None = None, of: Compared = FATHERS_ROOM) -> RunDir:
    """An ordinary run of the lists as readers would see them. Asks nothing."""
    ready: dict[str, Any] = {}
    inputs = []
    for k in of.keys(group):
        sides = sides_of(k, home, of)
        # The few passages corrected since the search are judged as the library has them now, on both sides.
        now = await library.passages({c["chunk_id"] for s in sides.values() for c in s["pool"]})
        sides = {s: x | {part: [c | {"content": now[c["chunk_id"]].content} for c in x[part]] for part in ("pool", "shown")} for s, x in sides.items()}
        f = await _frozen(sides, k, home)
        both = exp012.union(f[TODAY], f[IDEA])
        ranked: dict[str, Any] = {"cohere": both.pool_chunks()}
        for s, side in sides.items():
            shown = [dataclasses.replace(RankedChunk(**c), include=True) for c in side["shown"]]
            have = {c.chunk_id for c in shown}
            ranked[s] = [*shown, *(dataclasses.replace(c, include=False) for c in both.pool_chunks() if c.chunk_id not in have)]
        ready[both.case_id] = (ranked, {s: {"seconds": sum(c["seconds"] for c in side["calls"]), "cost_usd": "0"} for s, side in sides.items()})
        inputs.append(both)
    with mock.patch.object(exp012, "SIDES", (TODAY, IDEA)):
        inputs = exp012.one_version(inputs, ready)

    async def rankings(f: Any) -> Any:
        return ready[f.case_id]

    async def nothing(_: Any) -> list[Any]:
        return []

    pair = (of.arms[TODAY], of.arms[IDEA])
    arms = [Arm(pair[0], "A", "Live site now", "The live site's search.", TODAY, LISTED),
            Arm(pair[1], "B", of.name, of.what, IDEA, LISTED)]
    with mock.patch.object(runs, "cohere_only_product", nothing):
        return await runs.build_run(
            run_of(group, of), confirm.SUITE, inputs, home=home, rankings=rankings, uncut=True,
            models={e.key: ModelSnapshot(provider=e.provider, model=e.model, settings={"reasoning": e.reasoning}) for e in (exp012.RATES, exp012.ARRANGES)},
            design=declare(of.experiment, arms, pair[0], [(*pair, of.name)], [pair]), note=f"{of.experiment}, {group}", scope={"candidates": SETS[group]})


def judge_plan(group: str, home: Path | None = None, of: Compared = FATHERS_ROOM) -> judging.PreparedJudging:
    return judging.plan(run_of(group, of), home, pairs=[(of.arms[TODAY], of.arms[IDEA])], sets=False, passages=False)


def shown(home: Path | None = None, of: Compared = FATHERS_ROOM) -> dict[str, set[str]]:
    return {k: {c["chunk_id"] for s in sides_of(k, home, of).values() for c in s["shown"]} for g in of.groups for k in of.keys(g)}


def _measured(ids: Sequence[str], grades: dict[str, int], by: dict[str, RankedChunk]) -> dict[str, float]:
    m, each = analysis.measures(ids, grades, count=None), [grades[i] for i in ids]
    assert m is not None
    return {"points": m["base"] or 0.0, "exceptional": each.count(EXCEPTIONAL), "strong": each.count(STRONG), "fair": each.count(2), "weak": sum(v <= 1 for v in each), "shown": len(each),
            "authors": len({by[i].author or by[i].document_title for i in ids}),
            **{f"{n}, {c}": sum(by[i].collection == c and grades[i] >= floor for i in ids) for c in (FATHERS, SUMMA, LAW) for n, floor in (("shown", 0), ("exceptional", EXCEPTIONAL))}}


def summary(rows: dict[str, dict[str, Any]], family: dict[str, str]) -> dict[str, Any]:
    results = {k: r["judged"]["result"] for k, r in rows.items()}
    out: dict[str, Any] = {"judged": Counter(results.values()), "graded": {
        m: {s: mean(r["graded"][s][m] for r in rows.values()) for s in (TODAY, IDEA)} | {"difference": paired({k: r["graded"][IDEA][m] - r["graded"][TODAY][m] for k, r in rows.items()}, family)}
        for m in next(iter(rows.values()))["graded"][TODAY]}}
    if "not_judged" not in results.values():
        out["rule"] = recommend(results, {k: r["graded"][IDEA]["points"] - r["graded"][TODAY]["points"] for k, r in rows.items()}, family, IDEA, TODAY)
    out["rated"] = {s: mean(r["rated"][s] for r in rows.values()) for s in (TODAY, IDEA)}
    out["seconds, middle"] = {s: [median(r["seconds"][s][n] for r in rows.values()) for n in (0, 1)] for s in (TODAY, IDEA)}
    out["usd a search"] = {s: mean(r["usd"][s] for r in rows.values()) for s in (TODAY, IDEA)}
    return out


def read_all(home: Path | None = None, of: Compared = FATHERS_ROOM) -> dict[str, Any]:
    family, earlier = families(), judging.earlier_grades(home)
    family |= {f"{k}.narrow": v for k, v in family.items()}
    said, rows = SimpleNamespace(preferences=analysis._preferences(home)), {}
    for g in of.groups:
        rd = RunDir.open(run_of(g, of), home)
        hashes = {(a.case_id, a.arm_id): a.displayed_set_hash for a in rd.iter(Attempt)}
        for k in of.keys(g):
            sides, case = sides_of(k, home, of), frozen_of(k, home).case_id
            by = {c["chunk_id"]: RankedChunk(**c) for s in sides.values() for c in (*s["pool"], *s["shown"])}
            lists = {s: [c["chunk_id"] for c in x["shown"]] for s, x in sides.items()}
            grades = study.grades_of({case: {i: by[i] for v in lists.values() for i in v}}, earlier)[case]
            if gone := {i for v in lists.values() for i in v} - set(grades):
                raise ArtifactError(f"{k}: {len(gone)} shown passages have no grade")
            rows[k] = {"question": sides[TODAY]["question"], "group": g, "shown": lists, "grades": grades, "cards": {i: [by[i].collection, by[i].author, by[i].document_title, by[i].reference] for i in grades},
                       "judged": analysis._preference(said, case, {s: {"set_hash": hashes[case, a]} for s, a in of.arms.items()}, TODAY, IDEA),  # type: ignore[arg-type]
                       "rated": {s: len(x["pool"]) for s, x in sides.items()}, "places": {s: Counter(c["collection"] for c in x["pool"]) for s, x in sides.items()},
                       "read by Terra": {s: x["card_orders"][1] for s, x in sides.items()}, "seconds": {s: [x["calls"][0]["seconds"], x["calls"][-1]["seconds"]] for s, x in sides.items()},
                       "usd": {s: sum(float(y["usd"]) for y in x["spans"] if y["stage"] == "listwise") for s, x in sides.items()}, "fell back": {s: x["degradations"] for s, x in sides.items()},
                       "graded": {s: _measured(ids, grades, by) for s, ids in lists.items()}}
    return {"searches": rows, "spent": {k: float(v) for k, v in of.spent(home).items()}, "all": summary(rows, family),
            **{g: summary({k: r for k, r in rows.items() if r["group"] == g}, family) for g in of.groups},
            "collections shown": {s: Counter(r["cards"][i][0] for r in rows.values() for i in r["shown"][s]) for s in (TODAY, IDEA)}}


def write(path: Path, home: Path | None = None, of: Compared = FATHERS_ROOM) -> dict[str, Any]:
    got = read_all(home, of)
    path.write_text(json.dumps(got, ensure_ascii=False, indent=1), "utf-8")
    return {k: v for k, v in got.items() if k != "searches"}
