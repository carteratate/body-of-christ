"""What the models gave for what they took: quality, speed, cost and reliability in one file.

Reads a built run, its grades and the saved answers, and writes
``derived/final_selection/models.json`` beside the ordinary analysis. Asks nothing.

Three kinds of number stay apart (``kind`` in the file): **measured** came from a request made
for this comparison; **saved** came from an earlier experiment's answers, so its speed is never
set beside a fresh one; **estimated** adds the rest of a search, which was not run here.
"""

from __future__ import annotations

import json
from collections import Counter
from collections.abc import Collection, Mapping, Sequence
from decimal import Decimal
from pathlib import Path
from statistics import mean, median
from typing import Any

from theoeval.artifacts import ArtifactError, RunDir, atomic_write_text
from theoeval.bootstrap import _percentile
from theoeval.final_selection import analysis, final_study, lists, weights
from theoeval.final_selection.arms import COHERE
from theoeval.final_selection.build import cohere_ranking
from theoeval.final_selection.build import lists as select_lists
from theoeval.model_comparison import providers
from theoeval.model_comparison.answers import Item, Saved, Store, ask_for, items
from theoeval.model_comparison.build import ranked_by
from theoeval.model_comparison.spec import Entry, Plan, RestOfSearch, Spec

NAME = "models"
VOLUMES = (1_000, 10_000, 100_000)
PRODUCTION_WAITS = 60.0  # seconds before a live search gives up on this step (openai_provider.py)
ENOUGH = {"p90": 10, "p95": 20}  # answers needed before a slow-end figure says anything


def reused(a: Saved) -> bool:
    """The provider still held most of this prompt from an earlier request, so the answer was
    faster and cheaper than a reader's first search would be."""
    return bool(a.prompt_tokens) and a.cached_tokens > (a.prompt_tokens or 0) / 2


def even(plan: Plan, cases: Collection[str], by: Mapping[tuple[str, str, int], Item]) -> set[tuple[str, int]]:
    """The (question, repeat) pairs every model asked here answered afresh. Speed and cost are read on
    these alone, so no model looks quicker or cheaper for having failed the long questions."""
    keys = [e.key for e in plan.spec.models if not e.saved_answers]
    return {(c, d) for c in cases for d in plan.draws
            if all((i := by.get((c, k, d))) and i.answer and not reused(i.answer) for k in keys)}


def speed(got: Sequence[Saved], left_out: int, tries: Sequence[Saved]) -> dict[str, Any]:
    s = sorted(a.seconds for a in got)
    return {
        "n": len(s), "left_out": left_out, "median": median(s) if s else None, "mean": mean(s) if s else None,
        "min": s[0] if s else None, "max": s[-1] if s else None,
        "p90": _percentile(s, 0.90) if len(s) >= ENOUGH["p90"] else None, "p95": _percentile(s, 0.95) if len(s) >= ENOUGH["p95"] else None,
        "each": [{"case_id": a.case_id, "seconds": a.seconds, "draw": a.draw} for a in got],
        "over_production_limit": sum(x > PRODUCTION_WAITS for x in s),
        "lost_to_failed_tries": sum(t.waited + (0 if t.valid else t.seconds) for t in tries)}


def reliability(wanted: Sequence[Item]) -> dict[str, Any]:
    """How often the model's own answers could be used. Trouble on the way to it (a busy provider, a broken
    connection) is counted apart: it did not get to answer."""
    own = {id(i): [t for t in i.tries if not t.outside] for i in wanted}
    asked = [i for i in wanted if own[id(i)]]
    first = sum(own[id(i)][0].valid for i in asked)
    ok = sum(i.answer is not None for i in asked)
    bad = [t for i in wanted for t in i.tries if not t.valid]
    return {"questions": len(asked), "tries": sum(len(i.tries) for i in wanted), "first_try": first, "after_retry": ok - first,
            "failed": len(asked) - ok,
            "outside": sum(t.outside for t in bad), "too_slow": sum(t.kind == "timeout" for t in bad), "never_reached": sum(bool(i.tries) and not own[id(i)] for i in wanted), "kinds": dict(Counter(t.kind for t in bad)),
            "problems": [{"case_id": t.case_id, "draw": t.draw, "try_no": t.try_no, "kind": t.kind, "problem": t.problem} for t in bad]}


def cost(fresh: Sequence[Saved], answers: Sequence[Saved], tries: Sequence[Saved], everything: Sequence[Saved], rest: RestOfSearch) -> dict[str, Any]:
    """``fresh`` prices one answer; ``tries`` are those for the run's questions, ``answers`` the usable
    ones among them, and ``everything`` whatever was paid for this model."""
    spent = sum((Decimal(t.cost_usd) for t in everything), Decimal(0))
    # What one more question would cost: an ordinary answer, plus the share failed tries added.
    wasted = sum((Decimal(t.cost_usd) for t in tries if not t.valid and t.cost_known), Decimal(0))
    each = float(mean(Decimal(a.cost_usd) for a in fresh) + wasted / len(answers)) if fresh else None
    search = None if each is None else each + rest.usd
    return {"spent_usd": float(spent), "per_answer_usd": each, "search_usd": search,
            "at": {str(n): None if search is None or each is None else {"step": each * n, "search": search * n} for n in VOLUMES},
            "unknown_bills": sum(not t.cost_known for t in everything)}


def tokens(answers: Sequence[Saved]) -> dict[str, float | None]:
    def average(name: str) -> float | None:
        got = [v for a in answers if (v := getattr(a, name)) is not None]
        return mean(got) if got else None
    return {k: average(f"{k}_tokens") for k in ("prompt", "cached", "cache_write", "output", "reasoning")}


def frontier(points: Mapping[str, tuple[float | None, float | None, float | None]]) -> dict[str, list[str] | None]:
    """key -> the models that beat it: at least as good, as quick and as cheap, and better in one.
    An empty list means nothing does. None where a number is missing."""
    whole = {k: (-p[0], p[1], p[2]) for k, p in points.items() if p[0] is not None and p[1] is not None and p[2] is not None}
    return {k: None if k not in whole else [o for o, x in whole.items() if x != whole[k] and all(a <= b for a, b in zip(x, whole[k], strict=True))]
            for k in points}


async def _lists(plan: Plan, case_id: str, ranked: Mapping[str, Any], uncut: bool) -> dict[str, Any]:
    d, f = plan.design(), plan.frozen[case_id]
    arms = [a for a in d.arms if a.ranking in ranked]
    return await select_lists(f, {COHERE: cohere_ranking(f), **ranked}, arms, uncut=uncut, base=d.by_id[d.baseline])


async def equal_length(plan: Plan, rows: Sequence[Mapping[str, Any]], by: Mapping[tuple[str, str, int], Item]) -> list[dict[str, Any]]:
    """The comparisons again with every list held to the baseline's length. Points from the
    passages only: these lists were never judged as wholes."""
    base: dict[str, dict[str, float]] = {}
    for q in rows:
        c = q["case_id"]
        ranked = {}
        for e in plan.spec.models:
            i = by.get((c, e.key, 0))
            got = await ranked_by(plan, e, c, i.tries if i else ())
            assert got is not None  # the question is in the run, so every model answered it
            ranked[e.key] = got[0]
        grades = {x["passage_id"]: x["grade"] for x in q["candidates"]}
        for k, s in (await _lists(plan, c, ranked, False)).items():
            m = analysis.measures([x.chunk_id for x in s.shown], grades, count=s.budget)
            if m and m["base"] is not None:
                base.setdefault(k, {})[c] = m["base"]
    families, b = {q["case_id"]: q["family"] for q in rows}, base.get(plan.spec.baseline, {})
    out = []
    for e in plan.spec.models:
        if e.key != plan.spec.baseline:
            got = weights.paired({c: v - b[c] for c, v in base.get(e.key, {}).items() if c in b}, families)
            out.append({"key": e.key, "mean": got["mean"], "interval": got["ranges"][0], "n": got["n"]})
    return out


async def repeats(plan: Plan, questions: Mapping[str, Mapping[str, Any]], by: Mapping[tuple[str, str, int], Item]) -> list[dict[str, Any]]:
    """How much one model's list changes when it is asked the same thing again."""
    out = []
    for e in plan.spec.models:
        rows = []
        for c, q in questions.items():
            grades = {x["passage_id"]: x["grade"] for x in q["candidates"]}
            shown = []
            for d in plan.draws:
                i = by.get((c, e.key, d))
                got = await ranked_by(plan, e, c, i.tries, d) if i and not e.saved_answers else None
                if got:
                    s = (await _lists(plan, c, {e.key: got[0], plan.spec.baseline: got[0]}, True))[e.key]
                    shown.append([x.chunk_id for x in s.shown])
            if len(shown) < 2 or not q["complete"]:
                continue
            points = [m["base"] for ids in shown if (m := analysis.measures(ids, grades, count=None)) and m["base"] is not None]
            same = [len(set(a) & set(b)) / max(1, len(set(a) | set(b))) for n, a in enumerate(shown) for b in shown[n + 1:]]
            rows.append({"case_id": c, "answers": len(shown), "points": points, "spread": max(points) - min(points) if points else None,
                         "same_cards": 100 * mean(same)})
        if rows:
            spread = [r["spread"] for r in rows if r["spread"] is not None]
            out.append({"key": e.key, "questions": len(rows), "spread": mean(spread) if spread else None,
                        "same_cards": mean(r["same_cards"] for r in rows), "each": rows})
    return out


async def _request(plan: Plan, e: Entry) -> dict[str, Any]:
    case = plan.case_ids[0]
    ask = await ask_for(plan.frozen[case], plan.spec.prompt_of(e), e)
    return {"case_id": case, "body": providers.shown(providers.ADAPTERS[e.provider].body(ask)), "system": ask.system}


async def write(run_id: str, home: Path | None = None) -> dict[str, Any]:
    run = RunDir.open(run_id, home)
    scope = run.manifest().scope
    if "comparison" not in scope:
        raise ArtifactError(f"{run_id} is not a model comparison")
    config = scope["comparison"]
    plan = Plan(Spec.model_validate(config["spec"]), home)
    if {c: f.digest for c, f in plan.frozen.items()} != config["candidates"]:
        raise ArtifactError(f"{run_id}: the frozen candidates are not the ones it was built from")
    s, rest = plan.spec, plan.catalog.rest_of_search
    ev = analysis._Evidence(run_id, home)
    questions = {c: await analysis.question(ev, c) for c in sorted(ev.side)}
    rows = [q for q in questions.values() if q["profile"] == "open" and q["complete"]]
    frozen = {c: ev.frozen_for(c) for c in questions}
    design, base = ev.design, s.baseline
    level = 1 - 0.05 / design.planned
    make_up = lists.composition(list(questions.values()), ev.arms, frozen, base)
    robust = weights.robustness(weights.rows(list(questions.values())), ev.arms, design)
    wanted = await items(plan, Store(s.experiment, home))
    by = {(i.case_id, i.entry.key, i.draw): i for i in wanted}

    fair = even(plan, questions, by)
    models = []
    for e in s.models:
        mine = [i for i in wanted if i.entry.key == e.key]
        here = [i for i in mine if i.case_id in questions]
        answers, tries = [i.answer for i in here if i.answer], [t for i in here for t in i.tries]
        same = [i.answer for i in here if i.answer and (i.case_id, i.draw) in fair]
        average = analysis._average(rows, e.key)
        change = None if e.key == base else {
            **{k: v for k, v in analysis._paired(rows, base, e.key, "Q").items() if k != "per_question"},
            "strict_interval": analysis._paired(rows, base, e.key, "Q", level=level)["interval"]}
        fast, price = speed(same, len(answers) - len(same), tries), cost(same, answers, tries, [t for i in mine for t in i.tries], rest)
        models.append({
            "key": e.key, "title": e.title, "provider": e.provider, "model": e.model, "reasoning": e.reasoning,
            "max_output_tokens": e.max_output_tokens, "params": e.params, "kind": "saved" if e.saved_answers else "measured",
            "saved_from": e.saved_answers, "baseline": e.key == base, "facts": config["catalog"]["models"][e.model],
            "scores": {m: average[m]["mean"] for m in analysis.MEASURES},
            "profiles": {k: next(x["score"] for x in v["setups"] if x["arm_id"] == e.key) for k, v in robust["profiles"].items()},
            "change": change, "speed": fast, "cost": price, "tokens": tokens(same), "reliability": reliability(mine),
            "answered_as": sorted({a.answered_as for a in answers if a.answered_as}),
            "search_seconds": None if fast["median"] is None else fast["median"] + rest.seconds,
            "request": await _request(plan, e)})
    baseline = next(m for m in models if m["key"] == base)
    for m in models:
        x, y = m["cost"]["search_usd"], baseline["cost"]["search_usd"]
        m["cost"]["search_vs_baseline"] = None if x is None or not y else 100 * (x / y - 1)
        x, y = m["cost"]["per_answer_usd"], baseline["cost"]["per_answer_usd"]
        m["cost"]["step_vs_baseline"] = None if x is None or not y else 100 * (x / y - 1)
    beaten = frontier({m["key"]: (m["scores"]["Q"], m["speed"]["median"], m["cost"]["per_answer_usd"]) for m in models})
    for m in models:
        m["beaten_by"] = beaten[m["key"]]
    out = {
        "run_id": run_id, "experiment": s.experiment, "title": s.title, "baseline": base, "fingerprint": scope["fingerprint"],
        "config": config, "questions": {"asked": list(plan.case_ids), "scored": [q["case_id"] for q in rows], "left_out": scope["left_out"],
                                        "special": [c for c, q in questions.items() if q["profile"] != "open"]},
        "rest_of_search": json.loads(rest.model_dump_json()), "volumes": list(VOLUMES), "models": models,
        "comparisons": [final_study.compare(rows, a, b, why, level, make_up["per_question"]) for a, b, why in design.comparisons] if rows else [],
        "composition": {k: v for k, v in make_up.items() if k != "per_question"},
        "fulfilment": lists.fulfilment(list(questions.values()), ev.arms, frozen),
        "weights": {k: {"questions": v["questions"], "comparisons": v["comparisons"]} for k, v in robust["profiles"].items()},
        "flips": robust["flips"], "equal_length": await equal_length(plan, rows, by), "repeats": await repeats(plan, questions, by),
        "special": [{"case_id": q["case_id"], "question": q["question"], "profile": q["profile"], "result": q.get("special")}
                    for q in questions.values() if q["profile"] != "open"]}
    atomic_write_text(run.path / "derived" / analysis.FOLDER / f"{NAME}.json", json.dumps(out, ensure_ascii=False, sort_keys=True) + "\n")
    return out
