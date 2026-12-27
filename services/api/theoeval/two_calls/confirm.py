"""Experiment 011, part 2: the two calls against the live site on 45 questions neither was tuned on,
and on 30 narrow searches.

A search is one question over one choice of collections, named by its key: ``legacy-015`` for the
wide one, ``legacy-015.narrow`` for the narrow one. The library moved on after ``fresh-30`` was
searched, so there are three sets of searches, each from one version, and one run for each.

B is part 1's, unchanged: same prompts, shortlist, checks and fallback. Every answer is bought
again in one sitting, one request at a time. Nothing here asks a model except through
``answers.buy``, which needs a cap and a name. The rule (``decide``) was committed before any
answer was bought.
"""

from __future__ import annotations

import dataclasses
import random
from collections import Counter
from collections.abc import Awaitable, Callable, Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from statistics import mean
from typing import Any

from theoeval.artifacts import ArtifactError, RunDir
from theoeval.final_selection import analysis, judging
from theoeval.final_selection import build as runs
from theoeval.final_selection.arms import COHERE, LISTED, SITE, Arm, Design, declare
from theoeval.final_selection.freeze import Frozen, frozen_ids, read
from theoeval.final_selection.prompts import PRODUCTION
from theoeval.final_selection.weights import paired
from theoeval.model_comparison.answers import Bought, Item, Send, Store, ask_for, buy, ranking, worst_case
from theoeval.model_comparison.providers import Ask, Tokens
from theoeval.model_comparison.spec import Entry, catalog
from theoeval.policy import PolicyRefused
from theoeval.records import ModelSnapshot
from theoeval.suites.partitions import refuse_holdout
from theoeval.suites.scenarios import scenario
from theoeval.suites.suite import load_suite
from theoeval.two_calls import arrange, study
from theoeval.two_calls.study import A, B, FIRST, LIVE

EXPERIMENT = "exp011-part-2"
SUITE = "confirm-45"
NARROW = "narrow-30"
D = "terra-one-call"
CAP = Decimal("8")            # all of part 2, the searches included
JUDGE_TOKENS = 7_000_000
JUDGE_EACH = 25_600           # what one side-by-side comparison took in part 1
ONE_CALL = Entry(provider="openai", model="gpt-6.1-terra", reasoning="low", max_output_tokens=arrange.MAX_OUTPUT, name=D)
DRAWS = (1, 2)                # the extra answers of the steadiness check
GIVE_UP = 3                   # searches in a row that could not be answered

# Where each set's frozen candidates are, the run that searched them, and the run of its lists.
FRESH, NEW, NARROWED = "fresh", "new", "narrow"
SETS = {FRESH: "exp010-searches", NEW: "exp011-wide-searches", NARROWED: "exp011-narrow-searches"}
SEARCHED = {FRESH: "exp010-searches-1", NEW: "exp011-wide-searches-1", NARROWED: "exp011-narrow-searches-1"}


def run_of(group: str) -> str:
    return f"{EXPERIMENT}-{group}"


def narrow_pairs(cases: Sequence[str]) -> dict[str, list[str]]:
    """The narrow search of each question, by seed: 15 over one collection (each of the nine once, six of
    them once more) and 15 over three (each collection five times, no trio twice). A poor match stays."""
    cols = ["bible", "catechism", "summa", "papal", "councils", "church-fathers", "theologians", "church-law", "roman-curia"]
    rng, asked = random.Random("exp011:narrow"), sorted(cases)
    rng.shuffle(asked)
    ones = [*cols, "bible", "catechism", "summa", "papal", "church-fathers", "theologians"]
    rng.shuffle(ones)
    while True:
        bag = cols * 5
        rng.shuffle(bag)
        threes = [tuple(sorted(bag[i:i + 3], key=cols.index)) for i in range(0, 45, 3)]
        if all(len(set(t)) == 3 for t in threes) and len(set(threes)) == 15:
            break
    return {**{c: [x] for c, x in zip(asked[:15], ones)}, **{c: list(t) for c, t in zip(asked[15:], threes)}}


def keys(group: str) -> list[str]:
    fresh = load_suite("fresh-30").case_ids
    if group == NARROWED:
        return [f"{c}.narrow" for c in sorted(scenario(NARROW).cases)]
    return [c for c in load_suite(SUITE).case_ids if (c in fresh) == (group == FRESH)]


def steady_keys() -> list[str]:
    """The ten wide searches answered three times."""
    return sorted(random.Random("exp011:steady").sample(sorted(load_suite(SUITE).case_ids), 10))


class Plan:
    """What ``answers.buy`` needs to know, with every search's frozen candidates under its key."""

    def __init__(self, home: Path | None = None, only: Sequence[str] | None = None) -> None:
        self.home, self.catalog = home, catalog()
        self.spec = study.Spec.model_validate({
            "experiment": study.EXPERIMENT, "title": "Two calls against the live site, part 2", "questions": SUITE, "baseline": A,
            "models": [LIVE.model_dump(), FIRST.model_dump(), ONE_CALL.model_dump()], "seed": 11,
            "limits": {"max_usd": CAP, "tries": 2}}).model_copy(update={"experiment": EXPERIMENT})
        self.group: dict[str, str] = {}
        self.frozen: dict[str, Frozen] = {}
        for g, folder in SETS.items():
            have = set(frozen_ids(home, experiment=folder))
            for k in keys(g):
                c = k.removesuffix(".narrow")
                if (only is None or k in only) and c in have:
                    self.frozen[k], self.group[k] = read(c, home, experiment=folder), g
        self.missing = [k for g in SETS for k in keys(g) if (only is None or k in only) and k not in self.frozen]
        refuse_holdout([f.case_id for f in self.frozen.values()])

    def cards(self, key: str, draw: int = 0) -> Frozen:
        f = self.frozen[key]
        if not draw:
            return f
        order = list(f.pool)
        random.Random(f"{EXPERIMENT}:{key}:{draw}").shuffle(order)
        return dataclasses.replace(f, order=order)

    def of(self, group: str) -> list[str]:
        return [k for k, g in self.group.items() if g == group]


def setups(plan: Plan, key: str) -> tuple[str, ...]:
    return (A, B) if plan.group[key] == NARROWED else (A, B, D)


@dataclass(frozen=True)
class Unit:
    """One setup's whole answer to one search: one request, or B's two."""

    key: str
    setup: str
    draw: int = 0


def units(plan: Plan) -> list[Unit]:
    """The order of asking: the searches in a seeded order, the setups of each in one of its own; then the repeats."""
    rng, out = random.Random("exp011:part-2:order"), []
    steady = [k for k in steady_keys() if k in plan.frozen]
    for draw, some in ((0, sorted(plan.frozen)), *((d, steady) for d in DRAWS)):
        for k in rng.sample(some, len(some)):
            has = setups(plan, k) if not draw else (A, B)
            out += [Unit(k, s, draw) for s in rng.sample(has, len(has))]
    return out


# --- the answers ------------------------------------------------------------------------------


async def rating(plan: Plan, store: Store, key: str, e: Entry, draw: int = 0) -> Item:
    f = plan.cards(key, draw)
    ask = await ask_for(f, e.prompt or PRODUCTION, e, draw)
    return Item(key, e, draw, ask, store.tries(key, e, draw, ask, f))


async def two_calls(plan: Plan, store: Store, key: str, draw: int = 0) -> study.Case | None:
    """B's first call and, once it is held, its second. None before that."""
    first = await rating(plan, store, key, FIRST, draw)
    if first.answer is None:
        return None
    f = plan.cards(key, draw)
    rated = await ranking(f, FIRST.prompt or PRODUCTION, first.answer.text)
    short = await arrange.shortlist(f, rated)
    cards = arrange.laid_out(f"{f.case_id}:{draw}" if draw else f.case_id, short)
    seconds = {}
    if len(cards) > 1:
        e = study.second(B, arrange.CURRENT)
        ask = Ask(e.model, e.reasoning, arrange.system_for(arrange.CURRENT, cards), arrange.user_for(f.question, cards), arrange.SCHEMA,
                  e.max_output_tokens, {}, f"theoeval-{study.settings_id(e)}-{draw}", "passage_order")
        seconds[B] = Item(key, e, draw, ask, store.tries(key, e, draw, ask, f), check=lambda text: arrange.check(text, len(cards)))
    return study.Case(f, first, first, short, cards, rated, seconds)


async def steps(plan: Plan, store: Store, u: Unit) -> list[Item]:
    """The requests of a unit that can be made now, the second call only once the first is held."""
    if u.setup != B:
        return [await rating(plan, store, u.key, LIVE if u.setup == A else ONE_CALL, u.draw)]
    case = await two_calls(plan, store, u.key, u.draw)
    return [await rating(plan, store, u.key, FIRST, u.draw)] if case is None else list(case.seconds.values())


def ended(plan: Plan, items: Sequence[Item]) -> bool:
    return all(not i.open(plan.spec.limits.tries) for i in items)


async def ask_all(plan: Plan, *, cap_usd: Decimal, authorized_by: str, send: Send, say: Callable[[str], None] = lambda _: None,
                  sleep: Callable[[float], Awaitable[None]] | None = None) -> Bought:
    """Every answer still missing, one request at a time. ``cap_usd`` is for the answers alone. Safe to start again."""
    if plan.missing:
        raise PolicyRefused(f"{len(plan.missing)} searches have no frozen candidates yet ({plan.missing[0]}, ...)")
    store, whole, failed = Store(EXPERIMENT, plan.home), Bought(), 0
    more = {} if sleep is None else {"sleep": sleep}
    for u in units(plan):
        for _ in range(2 if u.setup == B else 1):
            now = await steps(plan, store, u)
            if ended(plan, now):
                continue
            got = await buy(plan, cap_usd=cap_usd, authorized_by=authorized_by, send=send, say=say, **more,  # type: ignore[arg-type]
                            wanted=lambda s, u=u: steps(plan, s, u))
            whole.asked += got.asked
            whole.valid += got.valid
            whole.notes += got.notes
            whole.left_alone |= got.left_alone
            if got.stopped or got.left_alone:
                whole.stopped = got.stopped or "; ".join(got.left_alone.values())
                return whole
            failed = 0 if got.valid else failed + 1
            if failed >= GIVE_UP:
                whole.stopped = f"{GIVE_UP} requests in a row gave no usable answer"
                return whole
    return whole


def searches_spent(home: Path | None = None) -> Decimal:
    from theoeval.final_selection.responses import search_spent

    return sum((search_spent(home, experiment=SETS[g]) for g in (NEW, NARROWED)), Decimal(0))


async def estimate(plan: Plan) -> dict[str, Any]:
    """What is spent and what is left to buy, from the frozen cards. A token holds about 4.4 characters of them."""
    store = Store(EXPERIMENT, plan.home)
    writes = {LIVE.key: 1_900, FIRST.key: 900, ONE_CALL.key: 850, B: 60}
    rows = {k: {"left": 0, "expected": 0.0, "worst": 0.0} for k in writes}

    def add(key: str, e: Entry, chars: int, ask: Ask | None) -> None:
        facts, n = plan.catalog.models[e.model], round(chars / 4.4)
        rows[key]["left"] += 1
        rows[key]["expected"] += float(Tokens(n, writes[key], cache_write=n).cost(facts))
        rows[key]["worst"] = max(rows[key]["worst"], float(worst_case(ask, facts)) if ask else 0.0)

    for u in units(plan):
        if u.setup != B:
            i = await rating(plan, store, u.key, LIVE if u.setup == A else ONE_CALL, u.draw)
            if i.answer is None:
                add(i.entry.key, i.entry, len(i.ask.system) + len(i.ask.user), i.ask)
            continue
        case = await two_calls(plan, store, u.key, u.draw)
        if case is None:
            i = await rating(plan, store, u.key, FIRST, u.draw)
            chars = len(i.ask.system) + len(i.ask.user)
            add(FIRST.key, FIRST, chars, i.ask)
            pool = len(plan.frozen[u.key].pool)
            add(B, study.second(B, arrange.CURRENT), round(chars * min(1.0, 30 / pool)), None)
        else:
            for i in case.seconds.values():
                if i.answer is None:
                    add(B, i.entry, len(i.ask.system) + len(i.ask.user), i.ask)
    return {"rows": rows, "searches": float(searches_spent(plan.home)), "answers": float(store.spent()), "missing": plan.missing}


# --- the lists --------------------------------------------------------------------------------


@dataclass
class Got:
    """What one setup gave one search. Every try counts in the time and the money, as a reader would wait for it."""

    ranked: list[Any]
    seconds: float
    usd: float
    said: Any
    tries: list[Any]
    fell_back: str | None = None


async def answer(plan: Plan, store: Store, u: Unit) -> Got:
    limits = plan.spec.limits
    if u.setup != B:
        i = await rating(plan, store, u.key, LIVE if u.setup == A else ONE_CALL, u.draw)
        if i.answer is None:
            raise ArtifactError(f"{u.key}: no usable answer from {u.setup}")
        return Got(await ranking(plan.cards(u.key, u.draw), PRODUCTION, i.answer.text), sum(t.seconds for t in i.tries),
                   sum(float(t.cost_usd) for t in i.tries), i.answer, i.tries)
    case = await two_calls(plan, store, u.key, u.draw)
    if case is None:
        raise ArtifactError(f"{u.key}: no usable first call")
    if any(i.open(limits.tries) for i in case.seconds.values()):
        raise ArtifactError(f"{u.key}: the second call has not been asked yet")
    got = await study.second_list(plan, case, B)  # type: ignore[arg-type]
    tries = [*case.first.tries, *(t for i in case.seconds.values() for t in i.tries)]
    last = case.seconds[B].answer if B in case.seconds else None
    return Got(got.ranked, sum(t.seconds for t in tries), sum(float(t.cost_usd) for t in tries), last or case.first.answer, tries, got.fell_back)


NOTHING, SKIPPED = "no passage was chosen", "fewer than two passages to arrange"


def why_fell_back(why: str) -> str:
    """``nothing`` when Terra chose no passage, ``skipped`` when there was nothing to arrange, else ``failed``.
    Only ``failed`` counts against B; the others are listed."""
    return {NOTHING: "nothing", SKIPPED: "skipped"}.get(why, "failed")


def design(group: str) -> Design:
    arms = [
        Arm(A, "A", "Live site", "GPT-6 Luna (medium) scores every candidate; the site's code shows the best, up to 20.", A, SITE),
        Arm(B, "B", "Two calls, Terra arranges", f"GPT-6 Luna without reasoning rates every candidate ({FIRST.prompt}); GPT-6.1 Terra (low) reads the "
            f"best 30 or so together and picks and orders the list ({arrange.CURRENT}).", B, LISTED),
        Arm(D, "D", "Terra, one call", "GPT-6.1 Terra (low) scores every candidate with production's prompt; the site's code shows the best, up to 20.", D, SITE)]
    pairs = [(A, B), (D, B)] if group != NARROWED else [(A, B)]
    asks = [(A, B, "Two calls with Terra instead of the live site")]
    if group != NARROWED:
        asks += [(D, B, "Two calls instead of Terra in one"), (A, D, "Terra in one call instead of the live site")]
    return declare(EXPERIMENT, arms if group != NARROWED else arms[:2], A, asks, pairs)


async def build(plan: Plan, group: str) -> RunDir:
    """An ordinary run of a set's lists as readers would see them. Asks nothing."""
    store = Store(EXPERIMENT, plan.home)
    fell: dict[str, str] = {}
    ready: dict[str, Any] = {}
    for k in plan.of(group):
        f = plan.frozen[k]
        ranked, took = {COHERE: runs.cohere_ranking(f)}, {}
        for s in setups(plan, k):
            got = await answer(plan, store, Unit(k, s))
            ranked[s] = got.ranked
            took[s] = study._said(got.said, got.seconds, Decimal(str(got.usd)), got.tries)  # type: ignore[arg-type]
            if got.fell_back:
                fell[f.case_id] = got.fell_back
        ready[f.case_id] = (ranked, took)

    async def rankings(f: Frozen) -> Any:
        return ready[f.case_id]

    models = {e.key: ModelSnapshot(provider=e.provider, model=e.model, settings={"reasoning": e.reasoning})
              for e in (LIVE, FIRST, study.second(B, arrange.CURRENT), *(() if group == NARROWED else (ONE_CALL,)))}
    return await runs.build_run(run_of(group), SUITE, [plan.frozen[k] for k in plan.of(group)], home=plan.home, rankings=rankings, uncut=True,
                                design=design(group), models=models, note=f"Experiment 011, part 2: {group}",
                                scope={"candidates": SETS[group], "prompt": arrange.CURRENT, "first_prompt": FIRST.prompt, "fallbacks": fell})


def judge_plan(group: str, home: Path | None, pair: tuple[str, str]) -> judging.PreparedJudging:
    """One pair of setups side by side, both ways round, and nothing else. Sends nothing."""
    return judging.plan(run_of(group), home, pairs=[pair], sets=False, passages=False)


# --- the rule, committed before any answer was bought -----------------------------------------


def sign_flip(values: Sequence[float]) -> float:
    """How often luck alone would lean this far or further, either way: every question's value kept, its sign tossed. Exact."""
    sizes = [round(2 * abs(v)) for v in values if v]
    ways: Counter[int] = Counter({0: 1})
    for n in sizes:
        after: Counter[int] = Counter()
        for total, w in ways.items():
            after[total + n] += w
            after[total - n] += w
        ways = after
    seen = abs(round(2 * sum(values)))
    return sum(w for t, w in ways.items() if abs(t) >= seen) / 2 ** len(sizes)


def value(result: str, want: str = B, other: str = A) -> int:
    """+1 when the judge steadily preferred ``want``, -1 when ``other``, 0 for a tie, an order-bound choice or the same list."""
    if result == "not_judged":
        raise ArtifactError("a comparison has not been judged")
    return {want: 1, other: -1}.get(result, 0)


def by_question(results: Mapping[str, str], want: str = B, other: str = A) -> dict[str, float]:
    """Each question once: the average of its searches."""
    got: dict[str, list[int]] = {}
    for k, r in results.items():
        got.setdefault(k.removesuffix(".narrow"), []).append(value(r, want, other))
    return {c: mean(v) for c, v in got.items()}


def decide(results: Mapping[str, str], points: Mapping[str, float], weak: Mapping[str, float], failed: int,
           blind: Mapping[str, int] | None, skipped: bool = False) -> dict[str, Any]:
    """The five conditions. ``results``: search -> the judge's choice; ``points`` and ``weak``: B less A on each
    of fresh-30's wide searches; ``failed``: B's fallbacks, not counting those where Terra chose nothing;
    ``blind``: Carter's choices, None until he has made them; ``skipped``: he left the reading out (27 Dec),
    so that condition is untested and the other four decide."""
    scores = by_question(results)
    chance, lean = sign_flip(list(scores.values())), mean(scores.values())
    narrow = Counter(value(r) for k, r in results.items() if k.endswith(".narrow"))
    span = paired(points, {c: c for c in points})["ranges"][0]
    points_ok = span is None or span[1] >= 0
    checks: dict[str, bool | None] = {
        "main": lean > 0 and chance < 0.05,
        "narrow": narrow[1] >= narrow[-1],
        "points": points_ok and mean(weak.values()) <= 1e-9,
        "fallbacks": failed / len(results) < 0.02,
        "blind": None if blind is None else blind.get(B, 0) >= blind.get(A, 0),
    }
    lost = [k for k, ok in checks.items() if ok is False]
    verdict = "keep" if lost else "waiting for Carter's reading" if checks["blind"] is None and not skipped else "switch"
    if lost == ["narrow"] and (checks["blind"] or skipped):
        verdict = "Carter's decision: only the narrow searches failed"
    return {"verdict": verdict, "checks": checks, "chance": chance, "lean": lean, "questions": len(scores), "narrow": dict(narrow), "points": span}


# --- what each list looks like ----------------------------------------------------------------


def shape(f: Frozen, shown: Sequence[str]) -> dict[str, float]:
    chunks = [f.chunk(i) for i in shown]
    by = Counter(c.author for c in chunks if c.author)
    have = {c.collection for c in chunks}
    return {"length": len(shown), "collections": len(have), "authors": len(by), "author": max(by.values(), default=0),
            "author_share": max(by.values(), default=0) / len(shown), "empty": sum(c not in have for c in f.collections)}


def slow(values: Sequence[float]) -> float:
    """The slow case: 95 of 100 are no slower."""
    v = sorted(values)
    return v[max(0, -(-95 * len(v) // 100) - 1)]


def several_authors(f: Frozen) -> bool:
    return len({a for c in f.pool_chunks() if (a := c.author)}) > 1


async def steadiness(plan: Plan) -> dict[str, dict[str, float]]:
    """How much of a list, and of its first five, two answers to the same cards in another order share."""
    from itertools import combinations

    from theoeval.final_selection.select import select

    store, arms = Store(EXPERIMENT, plan.home), design(FRESH).by_id
    out = {}
    for s in (A, B):
        whole, five = [], []
        for k in steady_keys():
            lists = []
            for d in (0, *DRAWS):
                got = await answer(plan, store, Unit(k, s, d))
                lists.append([c.chunk_id for c in (await select(plan.frozen[k], arms[s], got.ranked, budget=None)).shown])
            for x, y in combinations(lists, 2):
                whole.append(len(set(x) & set(y)) / len(set(x) | set(y)))
                five.append(len(set(x[:5]) & set(y[:5])) / 5)
        out[s] = {"whole": mean(whole), "first_five": mean(five)}
    return out


async def read_all(plan: Plan, blind: Mapping[str, int] | None = None, skipped: bool = False) -> dict[str, Any]:
    """Everything the lists, the saved grades and the judge say, and the rule."""
    searches: dict[str, Any] = {}
    for g in SETS:
        if g == FRESH:
            judging.reuse(run_of(g), plan.home)
        ev = analysis._Evidence(run_of(g), plan.home)
        fell = ev.run.manifest().scope["fallbacks"]
        for k in plan.of(g):
            f = plan.frozen[k]
            q = await analysis.question(ev, f.case_id)
            if g == FRESH and not q["complete"]:
                raise ArtifactError(f"{k}: not every candidate is graded")
            has = setups(plan, k)
            searches[k] = {
                "group": g, "question": f.question, "collections": list(f.collections), "several_authors": several_authors(f),
                "shown": {s: q["setups"][s]["shown"] for s in has}, "fell_back": fell.get(f.case_id),
                "seconds": {s: q["answers"][s]["seconds"] for s in has}, "usd": {s: float(q["answers"][s]["cost_usd"]) for s in has},
                "shape": {s: shape(f, q["setups"][s]["shown"]) for s in has},
                "cut": shape(f, q["setups"][A]["shown"][:len(q["setups"][B]["shown"])]),
                "graded": {s: study.row(q, s, f) for s in has} if g == FRESH else None,
                "judged": {p: v for p, v in q["preferences"].items()}}
    results = {k: x["judged"][f"{A}>{B}"]["result"] for k, x in searches.items()}
    out: dict[str, Any] = {"searches": searches}
    if "not_judged" in results.values():
        return out
    fresh = {k: x["graded"] for k, x in searches.items() if x["graded"]}
    out["rule"] = decide(results, {k: g[B]["points"] - g[A]["points"] for k, g in fresh.items()},
                         {k: g[B]["weak"] - g[A]["weak"] for k, g in fresh.items()},
                         sum(x["fell_back"] is not None and why_fell_back(x["fell_back"]) == "failed" for x in searches.values()), blind, skipped)
    against = {k: x["judged"][f"{D}>{B}"]["result"] for k, x in searches.items() if x["group"] != NARROWED}
    if "not_judged" not in against.values():
        v = by_question(against, B, D)
        out["against_one_call"] = {"lean": mean(v.values()), "chance": sign_flip(list(v.values())), "results": dict(Counter(against.values()))}
    return out
