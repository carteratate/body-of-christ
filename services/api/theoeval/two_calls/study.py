"""Experiment 011, part 1: the live site against two calls, on ``development-30``.

Every saved answer that can be used is used: the first call of B and C is Experiment 009's
(``direct-v1``, which only rates; arranging is the second call's job), and ten of A's are
Experiment 007's. Nothing here asks a model except through ``answers.buy``, which needs a cap
and a name.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from decimal import Decimal
from pathlib import Path
from statistics import mean, median
from typing import Any

from app.rag.search_plan import _SITE_STEP_QUOTA
from app.rag.steps import min_floor, site_choice
from app.rag.steps.types import RankedChunk

from theoeval.artifacts import ArtifactError, RunDir
from theoeval.final_selection import analysis, judging
from theoeval.final_selection import build as runs
from theoeval.final_selection.arms import COHERE, LISTED, SITE, Arm, Design, declare
from theoeval.final_selection.freeze import Frozen
from theoeval.final_selection.prompts import DIRECT, PRODUCTION
from theoeval.final_selection.select import _FrozenVectors, merged
from theoeval.final_selection.weights import paired
from theoeval.model_comparison.answers import Item, Saved, Store, ask_for, ranking, settings_id, worst_case
from theoeval.model_comparison.providers import Ask, Tokens
from theoeval.model_comparison.spec import Entry, Plan, Spec
from theoeval.records import ModelSnapshot
from theoeval.two_calls import arrange

EXPERIMENT = "exp011"
SUITE = "development-30"
A, B, C = "live-site", "two-calls-terra", "two-calls-luna"
CAP = Decimal("2")

LIVE = Entry(provider="openai", model="gpt-6-luna", reasoning="medium", max_output_tokens=arrange.MAX_OUTPUT, name=A)
FIRST = Entry(provider="openai", model="gpt-6-luna", reasoning="none", max_output_tokens=arrange.MAX_OUTPUT, name="first-call", prompt=DIRECT)
# Whose saved answers serve: the live site's ranking (ten questions) and the first call (all thirty).
EARLIER = {A: "exp007", "first-call": "exp009"}


def second(arm: str, prompt: str) -> Entry:
    model, reasoning = {B: ("gpt-6.1-terra", "low"), C: ("gpt-6-luna", "medium")}[arm]
    return Entry(provider="openai", model=model, reasoning=reasoning, max_output_tokens=arrange.MAX_OUTPUT, name=arm, prompt=prompt)


def plan_for(home: Path | None = None, questions: str | Sequence[str] = SUITE) -> Plan:
    """The shared inputs and limits. Two tries: an unusable answer is asked for once more, then the list falls back."""
    return Plan(Spec.model_validate({
        "experiment": EXPERIMENT, "title": "Two calls against the live site", "questions": questions, "baseline": A,
        "models": [LIVE.model_dump(), FIRST.model_dump()], "seed": 11,
        "limits": {"max_usd": CAP, "tries": 2}}), home)


# --- the answers ------------------------------------------------------------------------------


async def _rating(plan: Plan, store: Store, case_id: str, e: Entry) -> Item:
    """A rating of every candidate, from the earlier experiment that asked for the same when one holds it."""
    f = plan.frozen[case_id]
    ask = await ask_for(f, e.prompt or PRODUCTION, e)
    old = [t for t in Store(EARLIER[e.key], plan.home).tries(case_id, e, 0, ask, f) if t.valid]
    return Item(case_id, e, 0, ask, old or store.tries(case_id, e, 0, ask, f))


@dataclass
class Case:
    frozen: Frozen
    live: Item
    first: Item
    short: list[RankedChunk]        # best first; empty until the first call is held
    cards: list[RankedChunk]        # the same, as the second call reads them
    rated: list[RankedChunk]
    seconds: dict[str, Item]        # B and C; none when there is nothing to arrange


async def cases(plan: Plan, prompt: str = arrange.CURRENT, store: Store | None = None) -> list[Case]:
    store = store or Store(EXPERIMENT, plan.home)
    out = []
    for c in plan.case_ids:
        f = plan.frozen[c]
        live, first = await _rating(plan, store, c, LIVE), await _rating(plan, store, c, FIRST)
        if first.answer is None:
            raise ArtifactError(f"{c}: there is no first call for this question")
        rated = await ranking(f, FIRST.prompt or PRODUCTION, first.answer.text)
        short = await arrange.shortlist(f, rated)
        cards = arrange.laid_out(c, short)
        asks = {}
        for arm in (B, C) if len(cards) > 1 else ():
            e = second(arm, prompt)
            ask = Ask(e.model, e.reasoning, arrange.system_for(prompt, cards), arrange.user_for(f.question, cards), arrange.SCHEMA,
                      e.max_output_tokens, {}, f"theoeval-{settings_id(e)}-0", "passage_order")
            asks[arm] = Item(c, e, 0, ask, store.tries(c, e, 0, ask, f), check=lambda text, n=len(cards): arrange.check(text, n))
        out.append(Case(f, live, first, short, cards, rated, asks))
    return out


def in_turn(got: Sequence[Case]) -> list[Item]:
    """The order of asking: within a question the setups take turns at going first."""
    out = []
    for n, x in enumerate(got):
        row = [x.live, *x.seconds.values()]
        out += row[n % len(row):] + row[:n % len(row)]
    return out


async def estimate(plan: Plan, prompt: str = arrange.CURRENT) -> dict[str, Any]:
    """What is left to buy. Prompt length is worked out from what the same cards took in the first call;
    the answer's length is a guess from how long these models thought when they rated."""
    writes = {A: 2_200, B: 1_200, C: 2_200}
    rows: dict[str, dict[str, float]] = {k: {"to_ask": 0, "saved": 0, "expected": 0.0, "ceiling": 0.0, "prompt": 0.0} for k in (A, B, C)}
    for x in await cases(plan, prompt):
        a = x.first.answer
        assert a and a.prompt_tokens
        per_char = a.prompt_tokens / (len(x.first.ask.system) + len(x.first.ask.user))
        for k, i in {A: x.live, **x.seconds}.items():
            row, facts = rows[k], plan.catalog.models[i.entry.model]
            row["saved"] += i.answer is not None
            if i.open(plan.spec.limits.tries):
                n = round(per_char * (len(i.ask.system) + len(i.ask.user)))
                row["to_ask"] += 1
                row["prompt"] += n
                row["expected"] += float(Tokens(n, writes[k], cache_write=n).cost(facts))
                row["ceiling"] += float(worst_case(i.ask, facts))
    return {"rows": rows, "spent": float(Store(EXPERIMENT, plan.home).spent()), "shortlists": [len(x.short) for x in await cases(plan, prompt)]}


# --- the lists --------------------------------------------------------------------------------


@dataclass
class Listed:
    ranked: list[RankedChunk]     # the whole pool, the list to show first and marked fit
    fell_back: str | None         # why the site's own choice stands in, or None
    seconds: float | None         # both calls, one after the other; None when no answer was timed
    usd: float


async def second_list(plan: Plan, x: Case, arm: str) -> Listed:
    """What a reader would get: the second call's list, or the site's choice on the first call's scores."""
    first = x.first.answer
    assert first
    i, why = x.seconds.get(arm), None
    tries: Sequence[Saved] = i.tries if i else ()
    if i is None:
        why = "fewer than two passages to arrange"
    elif i.answer is None:
        if i.open(plan.spec.limits.tries):
            raise ArtifactError(f"{x.frozen.case_id}: {arm} has not been asked yet")
        why = i.tries[-1].problem or "no usable answer"
    if i is not None and i.answer is not None:
        show = arrange.chosen(i.answer.text, x.cards)
    else:
        fit = await merged(x.rated, _FrozenVectors(x.frozen), per_source_cap=max(1, len(x.rated)))
        show = site_choice.run(fit, list(x.frozen.collections)) or min_floor.run(
            x.rated, _SITE_STEP_QUOTA, focused=len(x.frozen.collections) == 1)
    ids = {c.chunk_id for c in show}
    ranked = [replace(c, include=True) for c in show] + [replace(c, include=False) for c in x.rated if c.chunk_id not in ids]
    return Listed(ranked, why, first.seconds + sum(t.seconds for t in tries),
                  float(Decimal(first.cost_usd) + sum((Decimal(t.cost_usd) for t in tries), Decimal(0))))


def design(prompt: str = arrange.CURRENT) -> Design:
    arms = [
        Arm(A, "A", "Live site", "GPT-6 Luna (medium) scores every candidate; the site's code shows the best, up to 20.", A, SITE),
        Arm(B, "B", "Two calls, Terra arranges", f"GPT-6 Luna without reasoning rates every candidate ({FIRST.prompt}); GPT-6.1 Terra (low) reads the best 30 "
            f"or so together and picks and orders the list ({prompt}).", B, LISTED),
        Arm(C, "C", "Two calls, Luna arranges", f"The same first call and shortlist as B; GPT-6 Luna (medium) picks and orders ({prompt}).", C, LISTED)]
    return declare(EXPERIMENT, arms, A, [(A, B, "Two calls with Terra instead of the live site"), (A, C, "Two calls with Luna instead of the live site")],
                   [(A, B), (A, C)])


async def build(plan: Plan, run_id: str, prompt: str = arrange.CURRENT) -> RunDir:
    """An ordinary run of the three setups' lists as readers would see them. Asks nothing."""
    if not run_id.startswith(f"{EXPERIMENT}-"):
        raise ArtifactError(f"name the run {EXPERIMENT}-...: its judging is found by that name")
    ready: dict[str, Any] = {}
    said: dict[str, dict[str, str]] = {B: {}, C: {}}
    for x in await cases(plan, prompt):
        c = x.frozen.case_id
        if (live := x.live.answer) is None:
            raise ArtifactError(f"{c}: the live site's ranking is missing")
        ranked = {COHERE: runs.cohere_ranking(x.frozen), A: await ranking(x.frozen, PRODUCTION, live.text)}
        took = {A: _said(live, live.seconds, float(live.cost_usd))}
        for arm in (B, C):
            got = await second_list(plan, x, arm)
            ranked[arm] = got.ranked
            i = x.seconds.get(arm)
            took[arm] = _said(i.answer if i and i.answer else x.first.answer, got.seconds, got.usd, i.tries if i else ())
            if got.fell_back:
                said[arm][c] = got.fell_back
        ready[c] = (ranked, took)

    async def rankings(f: Frozen) -> Any:
        return ready[f.case_id]

    models = {e.key: ModelSnapshot(provider=e.provider, model=e.model, settings={"reasoning": e.reasoning})
              for e in (LIVE, FIRST, second(B, prompt), second(C, prompt))}
    return await runs.build_run(run_id, SUITE, list(plan.frozen.values()), home=plan.home, rankings=rankings, uncut=True, design=design(prompt),
                                models=models, note="Experiment 011, part 1",
                                scope={"candidates": plan.spec.candidates, "prompt": prompt, "first_prompt": FIRST.prompt, "fallbacks": said})


def _said(a: Saved | None, seconds: float | None, usd: float, tries: Sequence[Saved] = ()) -> dict[str, Any]:
    assert a
    return {"seconds": seconds, "input_tokens": a.prompt_tokens or 0, "output_tokens": a.output_tokens or 0, "cost_usd": str(usd), "model": a.model,
            "effort": a.reasoning, "try_no": a.try_no, "draw": 0, "refused_tries": [t.problem for t in tries if not t.valid]}


# --- the free reading and the rule ------------------------------------------------------------

READ = {"points": "points from the passages, of 75", "exceptional3": "exceptional in the first 3", "exceptional5": "exceptional in the first 5",
        "ndcg5": "ordering of the first 5, of 100", "ndcg10": "ordering of the first 10, of 100", "good": "strong or exceptional cards",
        "exceptional": "exceptional cards", "supporting": "supporting cards", "weak": "weak cards", "cautions": "attribution warnings", "length": "cards shown",
        "collections": "collections shown", "author": "most cards by one author", "seconds": "seconds, ranking only", "usd": "dollars, ranking only"}


def row(q: Mapping[str, Any], arm: str, frozen: Frozen) -> dict[str, float]:
    m, shown = q["setups"][arm]["measures"], q["setups"][arm]["shown"]
    grade = {c["passage_id"]: c["grade"] for c in q["candidates"]}
    by = Counter(frozen.chunk(i).author for i in shown if frozen.chunk(i).author)
    return {"points": m["base"] or 0.0, "exceptional3": sum(grade[i] == 4 for i in shown[:3]), "exceptional5": sum(grade[i] == 4 for i in shown[:5]),
            "ndcg5": m["ndcg5"] or 0.0, "ndcg10": m["R"] or 0.0, "good": m["strong"] + m["exceptional"], "exceptional": m["exceptional"],
            "supporting": m["supporting"], "weak": m["weak"], "cautions": m["cautions"], "length": len(shown), "collections": m["collections"],
            "author": max(by.values(), default=0), "seconds": q["answers"][arm]["seconds"], "usd": float(q["answers"][arm]["cost_usd"])}


def pick(points: Mapping[str, float]) -> str:
    """The setup the judge reads: the better on points, or C, the cheaper, when they are within half a point."""
    return B if points[B] - points[C] > 0.5 else C


def verdict(wins: int, losses: int, interval: tuple[float, float] | None) -> str:
    """``go on``, ``stop`` or ``unclear``, by the rule fixed before any answer was bought."""
    if wins <= losses or (interval is not None and interval[1] < 0):
        return "stop"
    return "go on" if wins - losses >= 5 else "unclear"


async def read(run_id: str, home: Path | None = None) -> dict[str, Any]:
    """Everything the passage grades say, free. Brings in the grades already held."""
    judging.reuse(run_id, home)
    ev = analysis._Evidence(run_id, home)
    questions = [await analysis.question(ev, c) for c in sorted(ev.side)]
    if lacking := [q["case_id"] for q in questions if not q["complete"]]:
        raise ArtifactError(f"{run_id}: not every passage is graded for {', '.join(lacking)}")
    rows = {q["case_id"]: {a: row(q, a, ev.frozen_for(q["case_id"])) for a in (A, B, C)} for q in questions}
    open_ = [q["case_id"] for q in questions if q["profile"] == "open"]
    families = {q["case_id"]: q["family"] for q in questions}
    average = {a: {m: mean(rows[c][a][m] for c in open_) for m in READ} for a in (A, B, C)}
    for a in average:
        average[a]["seconds"] = median(rows[c][a]["seconds"] for c in open_)
    change = {a: {m: paired({c: rows[c][a][m] - rows[c][A][m] for c in open_}, families) for m in READ} for a in (B, C)}
    winner = pick({a: average[a]["points"] for a in (B, C)})
    judged = {a: Counter(q["preferences"][f"{A}>{a}"]["result"] for q in questions if q["profile"] == "open") for a in (B, C)}
    out: dict[str, Any] = {"run_id": run_id, "open": open_, "special": [q["case_id"] for q in questions if q["profile"] != "open"], "rows": rows,
                           "average": average, "change": change, "pick": winner, "fallbacks": ev.run.manifest().scope["fallbacks"],
                           "judged": {a: dict(n) for a, n in judged.items()}, "questions": {q["case_id"]: q for q in questions}}
    n = judged[winner]
    if not n["not_judged"]:
        out["verdict"] = verdict(n[winner], n[A], change[winner]["points"]["ranges"][0])
    return out


def judge_plan(run_id: str, home: Path | None, arm: str) -> judging.PreparedJudging:
    """The chosen setup's lists beside the live site's, both ways round, and nothing else. Sends nothing."""
    return judging.plan(run_id, home, pairs=[(A, arm)], sets=False)


def text(d: Mapping[str, Any]) -> str:
    out = [f"{d['run_id']}: {len(d['open'])} open questions; {', '.join(d['special'])} read apart. Seconds are medians.", "",
           f"{'':36}{'A':>9}{'B':>9}{'C':>9}   B against A (95%)            C against A (95%)"]
    for m, words in READ.items():
        span = []
        for a in (B, C):
            got = d["change"][a][m]
            lo, hi = got["ranges"][0] or (float("nan"),) * 2
            span.append(f"{got['mean']:+.3g} ({lo:+.3g} to {hi:+.3g})")
        out.append(f"{words:36}" + "".join(f"{d['average'][a][m]:9.4g}" for a in (A, B, C)) + f"   {span[0]:28} {span[1]}")
    out.append(f"\nfell back: {({a: len(x) for a, x in d['fallbacks'].items()})}. For the judge: {d['pick']}")
    out.append(f"judge: {d['judged'][d['pick']]}" + (f" -> {d['verdict']}" if "verdict" in d else ""))
    return "\n".join(out)


# --- the free checks --------------------------------------------------------------------------


async def kept(plan: Plan, prompt: str) -> dict[str, float]:
    """How much of the exceptional passages the shortlist keeps when the first call has ``prompt``: of all of
    them together, and averaged over the open questions that have any."""
    ev = analysis._Evidence("exp007-stage-2", plan.home)
    whose = "exp007" if prompt == PRODUCTION else "exp009"
    e = FIRST.model_copy(update={"prompt": None if prompt == PRODUCTION else prompt})
    got: list[tuple[int, int, int]] = []
    for c in plan.case_ids:
        f = plan.frozen[c]
        a = next(t for t in Store(whose, plan.home).tries(c, e, 0, await ask_for(f, prompt, e), f) if t.valid)
        short = await arrange.shortlist(f, await ranking(f, prompt, a.text))
        best = {i for i, g in ev.grades[c].items() if g == 4}
        if ev.cases[c].profile == "open":
            got.append((len(best & {x.chunk_id for x in short}), len(best), len(short)))
    return {"kept": sum(k for k, _, _ in got), "exceptional": sum(n for _, n, _ in got), "share": 100 * sum(k for k, _, _ in got) / sum(n for _, n, _ in got),
            "by_question": mean(100 * k / n for k, n, _ in got if n), "shortlist": mean(s for _, _, s in got)}


# --- the check on A ---------------------------------------------------------------------------


async def replay(source: str, arm: str, home: Path | None = None) -> list[dict[str, float]]:
    """The live rule on another run's saved ranking: cards, strong, exceptional and weak per open question."""
    from theoeval.final_selection.select import select
    from theoeval.threshold_study.replay import ranking as again

    ev = analysis._Evidence(source, home)
    a = replace(ev.design.by_id[arm], policy=SITE)
    out = []
    for c in sorted(ev.side):
        if ev.cases[c].profile != "open":
            continue
        got = await select(ev.frozen_for(c), a, again(ev.frozen_for(c), ev.side[c]["rankings"][a.ranking]), budget=None)
        g = [ev.grades[c][x.chunk_id] for x in got.shown]
        out.append({"cards": len(g), "strong": sum(x >= 3 for x in g), "exceptional": sum(x == 4 for x in g), "weak": sum(x <= 1 for x in g)})
    return out
