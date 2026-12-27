"""Part 2: do readers get better lists?

The setup part 1 chose against today's live search, on Experiment 011's 75 searches. Everything after
the reranker is production's: the two calls, their instructions, shortlist, checks and fallback. How many
passages reach the first call follows a rule the site could ship (``passed_on``), not today's answer.

``decide`` is the rule for switching. It was committed, with every seed, before anything was bought.
"""

from __future__ import annotations

import dataclasses
import json
import random
from collections import Counter
from collections.abc import Awaitable, Callable, Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from statistics import mean, median
from types import SimpleNamespace
from typing import Any
from unittest import mock

from app.rag.steps import budget

from theoeval.artifacts import ArtifactError, RunDir, latest_attempts
from theoeval.final_selection import analysis, judging
from theoeval.final_selection import build as runs
from theoeval.final_selection.arms import LISTED, Arm, declare
from theoeval.final_selection.freeze import Frozen, card_order, read, write
from theoeval.final_selection.prompts import DIRECT
from theoeval.final_selection.weights import paired
from theoeval.model_comparison.answers import Bought, Item, Send, Store, ask_for, buy, ranking
from theoeval.model_comparison.providers import Ask
from theoeval.model_comparison.spec import catalog
from theoeval.records import Attempt, ModelSnapshot, ProviderSpan
from theoeval.rerankers import EXPERIMENT, study
from theoeval.rerankers.providers import ALL, Reranker
from theoeval.rerankers.study import BY_COLLECTION, CAP, OVERALL, Scored, Search
from theoeval.suites.partitions import families, refuse_holdout
from theoeval.two_calls import arrange, confirm
from theoeval.two_calls import study as exp011
from theoeval.two_calls.confirm import FRESH, SETS, by_question, keys, sign_flip

TODAY, NEW = "today", "new"
SIDES = (TODAY, NEW)
# The setups' names in the runs. The judge's leak check refuses a prompt holding one, so they may not be ordinary words.
ARMS = {TODAY: "exp012-side-today", NEW: "exp012-side-new"}
PLACES = {9: 83, 3: 61, 1: 22}   # "best overall": Carter's figures, about today's averages (82.3, 60.5 and 21.5)
SEATS = budget.TerminalSeats(minimum=10, total=80, maximum=25)  # "by collection": production's rule, without the 0.30 floor
MAX_OUTPUT = 8_192               # what production allows an answer (``settings.llm_rerank_max_tokens``)
JUDGE_EACH = 26_500              # what one side-by-side comparison took in Experiment 011
RATES = exp011.FIRST.model_copy(update={"max_output_tokens": MAX_OUTPUT})
ARRANGES = exp011.second(exp011.B, arrange.CURRENT).model_copy(update={"max_output_tokens": MAX_OUTPUT})
GIVE_UP = 3
SHOWN_RUN = f"{EXPERIMENT}-part-2-shown"


def run_of(group: str) -> str:
    return f"{EXPERIMENT}-part-2-lists-{group}"  # the first runs, without "lists", had the setups named in ordinary words


# --- what reaches the first call --------------------------------------------------------------


def passed_on(scores: study.Scores, collections: int, way: str) -> list[str]:
    if way == OVERALL:
        return study.best_overall(scores, PLACES[collections])
    each = SEATS.per_collection(sum(1 for rows in scores.values() if rows))
    return study.by_collection(scores, dict.fromkeys(scores, each))


@dataclass
class Live:
    """What the later steps look up while they run, read from the live library and never written to it."""

    vectors: dict[str, list[float]]
    prefixed: list[str]
    summa: list[dict[str, Any]]
    access: dict[str, str]
    gone: list[str]       # passages the library no longer holds, or holds with other words


LookUp = Callable[[Search, list[Any]], Awaitable[Live]]


async def from_the_library(s: Search, chosen: list[Any]) -> Live:
    """Read-only. ``chosen``: the passages passed on, as ranked chunks."""
    from app.db import get_pool
    from app.rag.qdrant_client import get_qdrant_client, read_collection
    from app.rag.steps import fetch_context, stitch
    from theoeval.final_selection.freeze_live import _close
    from theoeval.live import documents_access

    pool, client = get_pool(), get_qdrant_client()
    assert pool is not None and client is not None
    ids = [c.chunk_id for c in chosen]
    async with pool.acquire() as conn:
        rows = {r["id"]: r["content"] for r in await conn.fetch(
            "SELECT id::text AS id, content FROM chunks WHERE id = ANY($1::uuid[]) AND retired_at IS NULL", ids)}
    gone = [c.chunk_id for c in chosen if rows.get(c.chunk_id) != c.content]
    close = sorted(_close(chosen))
    points = await client.retrieve(collection_name=read_collection(), ids=close, with_vectors=True, with_payload=["embed_sha256"]) if close else []
    vectors: dict[str, Any] = {i: s.frozen.vectors[i] for i in close if i in s.frozen.vectors}
    vectors |= {str(p.id): list(p.vector) for p in points if p.vector is not None and str(p.id) not in vectors}
    if missing := set(close) - set(vectors):
        raise ArtifactError(f"{s.frozen.case_id}: the library has no vector for {len(missing)} passages the near-duplicate check may need: {sorted(missing)[:3]}")
    needed = stitch.articles_needed(chosen)
    articles = await fetch_context.articles(needed)
    if missing := needed - {k for _, k in articles}:
        raise ArtifactError(f"{s.frozen.case_id}: the library has no Summa passages for {sorted(missing)[:3]}")
    documents = sorted({c.document_id for c in chosen})
    known = {d: s.frozen.access[d] for d in documents if d in s.frozen.access}
    known |= dict(await documents_access([d for d in documents if d not in known]))
    if missing := set(documents) - set(known):
        raise ArtifactError(f"{s.frozen.case_id}: {len(missing)} documents are no longer in the library")
    return Live(vectors, sorted({i for i in s.frozen.prefixed if i in close} | {str(p.id) for p in points if (p.payload or {}).get("embed_sha256")}),
                [{"document_id": d, "chapter_key": k, "parts": [dataclasses.asdict(c) for c in parts]} for (d, k), parts in sorted(articles.items())],
                known, gone)


async def freeze_new(s: Search, got: Scored, way: str, look_up: LookUp, group: str, home: Path | None = None) -> tuple[Frozen, list[str]]:
    """The new setup's candidates as the first call will read them, saved once. Also which are gone from the library."""
    scores = got.scores(s)
    value = {i: v for rows in scores.values() for i, v in rows}
    have = s.by_id()
    chosen = [study.as_ranked(have[i], value[i]) for i in passed_on(scores, len(s.frozen.collections), way)]
    chosen.sort(key=lambda c: -c.reranker_score)
    live = await look_up(s, chosen)
    ids = [c.chunk_id for c in chosen]
    f = dataclasses.replace(
        s.frozen, scored=[dataclasses.asdict(c) for c in chosen], pool=ids, order=card_order(s.frozen.case_id, ids), vectors=live.vectors,
        prefixed=live.prefixed, summa=live.summa, access=dict(sorted(live.access.items())),
        source={**s.frozen.source, "reranker": got.reranker, "way": way})
    write(f, home, f"new-{group}", experiment=EXPERIMENT)
    return read(f.case_id, home, f"new-{group}", experiment=EXPERIMENT), live.gone


# --- the answers ------------------------------------------------------------------------------


class Plan:
    """What ``answers.buy`` needs, with each search's two sets of candidates under ``<search>.<side>``."""

    def __init__(self, home: Path | None = None, only: Sequence[str] | None = None) -> None:
        self.home, self.catalog = home, catalog()
        self.spec = exp011.Spec.model_validate({
            "experiment": EXPERIMENT, "title": "The new reranker's lists against today's", "questions": confirm.SUITE, "baseline": RATES.key,
            "models": [RATES.model_dump(), exp011.LIVE.model_dump()], "seed": 12, "limits": {"max_usd": CAP, "tries": 2}})
        self.group = {k: g for g in SETS for k in keys(g) if only is None or k in only}
        self.frozen: dict[str, Frozen] = {}
        for k, g in self.group.items():
            c = k.removesuffix(".narrow")
            self.frozen[f"{k}.{TODAY}"] = read(c, home, experiment=SETS[g])
            self.frozen[f"{k}.{NEW}"] = read(c, home, f"new-{g}", experiment=EXPERIMENT)
        refuse_holdout([f.case_id for f in self.frozen.values()])

    def cards(self, key: str, draw: int = 0) -> Frozen:
        return self.frozen[key]

    def of(self, group: str) -> list[str]:
        return [k for k, g in self.group.items() if g == group]


def units(plan: Plan) -> list[str]:
    """The order of asking: the searches in a seeded order, the two sides of each in one of its own."""
    rng, out = random.Random(f"{EXPERIMENT}:part-2:order"), []
    for k in rng.sample(sorted(plan.group), len(plan.group)):
        out += [f"{k}.{s}" for s in rng.sample(SIDES, 2)]
    return out


async def _first(plan: Plan, store: Store, key: str) -> Item:
    f = plan.frozen[key]
    ask = await ask_for(f, DIRECT, RATES)
    return Item(key, RATES, 0, ask, store.tries(key, RATES, 0, ask, f))


async def case(plan: Plan, store: Store, key: str) -> exp011.Case | None:
    """The first call and, once it is held, the second. None before that."""
    first = await _first(plan, store, key)
    if first.answer is None:
        return None
    f = plan.frozen[key]
    rated = await ranking(f, DIRECT, first.answer.text)
    short = await arrange.shortlist(f, rated)
    cards, seconds = arrange.laid_out(f.case_id, short), {}
    if len(cards) > 1:
        ask = Ask(ARRANGES.model, ARRANGES.reasoning, arrange.system_for(arrange.CURRENT, cards), arrange.user_for(f.question, cards), arrange.SCHEMA,
                  MAX_OUTPUT, {}, f"theoeval-{exp011.settings_id(ARRANGES)}-0", "passage_order")
        seconds[exp011.B] = Item(key, ARRANGES, 0, ask, store.tries(key, ARRANGES, 0, ask, f), check=lambda text: arrange.check(text, len(cards)))
    return exp011.Case(f, first, first, short, cards, rated, seconds)


async def steps(plan: Plan, store: Store, key: str) -> list[Item]:
    got = await case(plan, store, key)
    return [await _first(plan, store, key)] if got is None else list(got.seconds.values())


async def ask_all(plan: Plan, *, cap_usd: Decimal, authorized_by: str, send: Send, say: Callable[[str], None] = lambda _: None,
                  sleep: Callable[[float], Awaitable[None]] | None = None) -> Bought:
    """Every answer still missing, one request at a time. ``cap_usd`` covers the whole experiment. Safe to start again."""
    store, whole, failed = Store(EXPERIMENT, plan.home), Bought(), 0
    more = {} if sleep is None else {"sleep": sleep}
    for key in units(plan):
        for _ in range(2):
            if all(not i.open(plan.spec.limits.tries) for i in await steps(plan, store, key)):
                continue
            got = await buy(plan, cap_usd=cap_usd, authorized_by=authorized_by, send=send, say=say, **more,  # type: ignore[arg-type]
                            wanted=lambda s, k=key: steps(plan, s, k))
            whole.asked += got.asked
            whole.valid += got.valid
            whole.notes += got.notes
            if got.stopped or got.left_alone:
                whole.stopped = got.stopped or "; ".join(got.left_alone.values())
                return whole
            failed = 0 if got.valid else failed + 1
            if failed >= GIVE_UP:
                whole.stopped = f"{GIVE_UP} requests in a row gave no usable answer"
                return whole
    return whole


async def listed(plan: Plan, store: Store, key: str) -> exp011.Listed:
    got = await case(plan, store, key)
    if got is None:
        raise ArtifactError(f"{key}: no usable first call")
    return await exp011.second_list(plan, got, exp011.B)  # type: ignore[arg-type]


# --- the lists side by side -------------------------------------------------------------------


def union(today: Frozen, new: Frozen) -> Frozen:
    """Both sides' candidates as one input, so one run can hold both lists. Nothing is chosen from it."""
    extra = [i for i in new.pool if i not in set(today.pool)]
    ids = [*today.pool, *extra]
    articles = {(a["document_id"], a["chapter_key"]): a for a in (*new.summa, *today.summa)}
    return dataclasses.replace(today, scored=[dataclasses.asdict(today.chunk(i)) for i in today.pool] + [dataclasses.asdict(new.chunk(i)) for i in extra],
                               pool=ids, order=card_order(today.case_id, ids), vectors={}, prefixed=[], summa=list(articles.values()),
                               access={**new.access, **today.access})


FACTS = ("content", "reference", "collection", "document_id", "document_title", "author", "anchor", "chapter_key", "position", "annotation", "unit_label", "voice")


def one_version(inputs: list[Frozen], ready: dict[str, tuple[dict[str, list[Any]], Any]]) -> list[Frozen]:
    """A run holds one version of each passage, but the library changed between some searches (a passage credited to
    Theodoret in one is Athanasius's in the next). Each passage takes one version throughout, that of the first search
    showing it, so both lists of a comparison name it alike. Changes what the judge reads of it, never a list."""
    version: dict[str, dict[str, Any]] = {}
    chunks = [c for f in inputs for s in SIDES for c in ready[f.case_id][0][s]]
    for c in sorted(chunks, key=lambda c: not c.include):  # stable: the shown ones first
        version.setdefault(c.chunk_id, {k: getattr(c, k) for k in FACTS})
    for f in inputs:
        ranked = ready[f.case_id][0]
        for name, cs in ranked.items():
            ranked[name] = [dataclasses.replace(c, **version[c.chunk_id]) for c in cs]

    def same(row: dict[str, Any]) -> dict[str, Any]:
        return {**row, **{k: v for k, v in version.get(row["chunk_id"], {}).items() if k in row}}

    return [dataclasses.replace(f, scored=[same(x) for x in f.scored], summa=[{**a, "parts": [same(x) for x in a["parts"]]} for a in f.summa]) for f in inputs]


async def build(plan: Plan, group: str) -> RunDir:
    """An ordinary run of a set's lists as readers would see them. Asks nothing."""
    store, ready, fell, inputs = Store(EXPERIMENT, plan.home), {}, {s: {} for s in SIDES}, []
    for k in plan.of(group):
        both = union(plan.frozen[f"{k}.{TODAY}"], plan.frozen[f"{k}.{NEW}"])
        ranked: dict[str, Any] = {"cohere": both.pool_chunks()}
        took = {}
        for s in SIDES:
            got = await listed(plan, store, f"{k}.{s}")
            have = {c.chunk_id for c in got.ranked}
            ranked[s] = [*got.ranked, *(dataclasses.replace(c, include=False) for c in both.pool_chunks() if c.chunk_id not in have)]
            took[s] = {"seconds": got.seconds, "cost_usd": str(got.usd)}
            if got.fell_back:
                fell[s][both.case_id] = got.fell_back
        ready[both.case_id] = (ranked, took)
        inputs.append(both)
    inputs = one_version(inputs, ready)

    async def rankings(f: Frozen) -> Any:
        return ready[f.case_id]

    async def nothing(_: Frozen) -> list[Any]:
        return []

    arms = [Arm(ARMS[TODAY], "A", "Today's live search", "Rerank 4 Pro chooses the candidates; two calls rate and arrange them.", TODAY, LISTED),
            Arm(ARMS[NEW], "B", "The new reranker", "The reranker part 1 chose reads every candidate; the same two calls follow.", NEW, LISTED)]
    with mock.patch.object(runs, "cohere_only_product", nothing):  # a figure of Experiment 006 that needs every vector
        return await runs.build_run(
            run_of(group), confirm.SUITE, inputs, home=plan.home, rankings=rankings, uncut=True,
            models={e.key: ModelSnapshot(provider=e.provider, model=e.model, settings={"reasoning": e.reasoning}) for e in (RATES, ARRANGES)},
            design=declare(EXPERIMENT, arms, ARMS[TODAY], [(ARMS[TODAY], ARMS[NEW], "The new reranker instead of today's")], [(ARMS[TODAY], ARMS[NEW])]),
            note=f"Experiment 012, part 2: {group}", scope={"candidates": SETS[group], "fallbacks": fell})


def judge_plan(group: str, home: Path | None) -> judging.PreparedJudging:
    """The two lists of each search side by side, both ways round, and nothing else. Sends nothing."""
    return judging.plan(run_of(group), home, pairs=[(ARMS[TODAY], ARMS[NEW])], sets=False, passages=False)


def shown(group: str, home: Path | None) -> dict[str, dict[str, list[str]]]:
    return {c: {s: x["shown"][ARMS[s]] for s in SIDES} for c, x in runs.sidecars(RunDir.open(run_of(group), home)).items()}


# --- the rule for switching, committed before anything was bought -----------------------------


def decide(results: Mapping[str, str], points: Mapping[str, float], cheaper: bool, faster: bool, family: Mapping[str, str]) -> dict[str, Any]:
    """``results``: search -> the judge's choice (``new``, ``today`` or neither); ``points``: new less today on each of
    ``fresh-30``'s wide searches; ``cheaper`` and ``faster`` (by half a second or more): the typical wide search.

    "Wins at least as often as it loses overall" is read from the main measure: the average over questions is not below zero."""
    scores = by_question(results, NEW, TODAY)
    lean, chance = mean(scores.values()), sign_flip(list(scores.values()))
    narrow = Counter(confirm.value(r, NEW, TODAY) for k, r in results.items() if k.endswith(".narrow"))
    span = paired(points, family)["ranges"][0]
    checks = {"wins clearly": lean > 0 and chance < 0.05, "wins at least as often": lean >= 0, "narrow": narrow[1] >= narrow[-1],
              "points": span is None or span[1] >= 0, "cheaper or faster": cheaper or faster}
    if checks["wins clearly"] and checks["narrow"] and checks["points"]:
        verdict = "switch for quality"
    elif checks["wins at least as often"] and checks["narrow"] and checks["points"] and checks["cheaper or faster"]:
        verdict = "Carter's decision, for cost or speed"
    else:
        verdict = "keep Rerank 4 Pro"
    return {"verdict": verdict, "checks": checks, "lean": lean, "chance": chance, "questions": len(scores), "narrow": dict(narrow), "points": span}


# --- everything the lists say -----------------------------------------------------------------


def other_steps(group: str, home: Path | None) -> dict[str, dict[str, float]]:
    """From the live searches that found the candidates: the reranker's own time and money, and everything before it, from
    the first request to a provider until the reranker's. (An attempt's own length includes the harness writing it down.)"""
    rd = RunDir.open(confirm.SEARCHED[group], home)
    spans: dict[str, list[ProviderSpan]] = {}
    for x in rd.iter(ProviderSpan):
        if x.attempt_id:
            spans.setdefault(x.attempt_id, []).append(x)
    out = {}
    for a in latest_attempts(rd.iter(Attempt)):
        every = spans.get(a.attempt_id, [])
        if a.completion != "completed" or not (mine := [x for x in every if x.stage == "cohere"]):
            continue
        began = min(x.start_ns for x in mine)
        rerank = (max(x.end_ns for x in mine) - began) / 1e9
        usd = sum(float(x.cost_usd or 0) for x in mine)
        out[a.case_id] = {"rerank_seconds": rerank, "rerank_usd": usd, "seconds": (began - min(x.start_ns for x in every)) / 1e9,
                          "usd": float(a.spend_usd or 0) - usd}
    return out


def search_of(plan: Plan, key: str) -> Search:
    return study.load(key, plan.home, experiment=SETS[plan.group[key]])


async def read_part_2(plan: Plan, reranker: Reranker) -> dict[str, Any]:
    store, family = Store(EXPERIMENT, plan.home), families()
    preferences = SimpleNamespace(preferences=analysis._preferences(plan.home))
    earlier = judging.earlier_grades(plan.home)
    searches: dict[str, Any] = {}
    for g in SETS:
        if not (here := plan.of(g)):
            continue
        rd = RunDir.open(run_of(g), plan.home)
        side, fell = runs.sidecars(rd), rd.manifest().scope["fallbacks"]
        hashes = {(a.case_id, a.arm_id): a.displayed_set_hash for a in rd.iter(Attempt)}
        steps_before = other_steps(g, plan.home)
        for k in here:
            s, f = search_of(plan, k), plan.frozen[f"{k}.{TODAY}"]
            lists, both = {x: side[f.case_id]["shown"][ARMS[x]] for x in SIDES}, union(f, plan.frozen[f"{k}.{NEW}"])
            q = analysis._preference(preferences, f.case_id, {x: {"set_hash": hashes[(f.case_id, ARMS[x])]} for x in SIDES}, TODAY, NEW)  # type: ignore[arg-type]
            row: dict[str, Any] = {
                "group": g, "question": f.question, "collections": list(f.collections), "judged": q, "shown": {x: lists[x] for x in SIDES},
                "fell_back": {x: fell[x].get(f.case_id) for x in SIDES}, "passed_on": {x: len(plan.frozen[f"{k}.{x}"].pool) for x in SIDES},
                "shape": {x: confirm.shape(both, lists[x]) for x in SIDES}, "several_authors": confirm.several_authors(f),
                "ranking": {x: {"seconds": side[f.case_id]["answers"][x]["seconds"], "usd": float(side[f.case_id]["answers"][x]["cost_usd"])} for x in SIDES},
                "before": steps_before.get(f.case_id)}
            if (got := study.saved(s, reranker, plan.home)) is not None:
                row["rerank"] = {"seconds": got.seconds, "usd": float(got.usd)}
            pool, sent = set(f.pool), s.sent_today
            fresh = [i for i in lists[NEW] if i not in pool]
            row["new_to_readers"] = {"never_read": [i for i in fresh if i not in sent], "ranked_too_low": [i for i in fresh if i in sent]}
            if g == FRESH:
                grades = study.grades_of({f.case_id: s.by_id()}, earlier)[f.case_id]
                if lacking := {i for x in SIDES for i in lists[x]} - set(grades):
                    raise ArtifactError(f"{k}: {len(lacking)} shown passages have no grade")
                row["graded"] = {}
                for x in SIDES:
                    m = analysis.measures(lists[x], grades, count=None)
                    assert m is not None
                    got4 = [grades[i] for i in lists[x]]
                    row["graded"][x] = {"points": m["base"] or 0.0, "exceptional3": got4[:3].count(4), "exceptional5": got4[:5].count(4),
                                        "exceptional": got4.count(4), "good": sum(v >= 3 for v in got4), "weak": sum(v <= 1 for v in got4)}
                row["grades"] = {i: grades[i] for x in SIDES for i in lists[x]}
            row["cards"] = {i: {"reference": both.chunk(i).reference, "work": both.chunk(i).document_title, "author": both.chunk(i).author,
                                "collection": both.chunk(i).collection} for x in SIDES for i in lists[x]}
            searches[k] = row
    out: dict[str, Any] = {"reranker": reranker.name, "searches": searches, "spent": float(store.spent()), "time": whole_search(searches)}
    results = {k: x["judged"]["result"] for k, x in searches.items()}
    if "not_judged" in results.values():
        return out
    graded = {k: x["graded"] for k, x in searches.items() if "graded" in x}
    # Every wide search's own figures; the steps before the reranker are the same on both sides.
    wide = out["time"].get("9") or next(iter(out["time"].values()))
    out["rule"] = decide(results, {k: v[NEW]["points"] - v[TODAY]["points"] for k, v in graded.items()},
                         wide[NEW]["usd"] < wide[TODAY]["usd"], wide[NEW]["seconds"] <= wide[TODAY]["seconds"] - study.FASTER, family)
    out["graded"] = {m: {x: mean(v[x][m] for v in graded.values()) for x in SIDES}
                     | {"difference": paired({k: v[NEW][m] - v[TODAY][m] for k, v in graded.items()}, family)}
                     for m in next(iter(graded.values()))[NEW]} if graded else {}
    parts = {"all": results, "wide": {k: r for k, r in results.items() if not k.endswith(".narrow")},
             "narrow": {k: r for k, r in results.items() if k.endswith(".narrow")}}
    parts |= {g: {k: r for k, r in results.items() if searches[k]["group"] == g} for g in SETS}
    parts |= {f"{n} collections": {k: r for k, r in results.items() if len(searches[k]["collections"]) == n} for n in (1, 3)}
    out["judged"] = {n: {**Counter(r if r in SIDES else "undecided" for r in v.values()),
                         "lean": mean(w := list(by_question(v, NEW, TODAY).values())), "chance": sign_flip(w)} for n, v in parts.items() if v}
    return out


def whole_search(searches: Mapping[str, Any]) -> dict[str, Any]:
    """Collections searched -> each side's typical whole search, up to the list being ready. Medians for time, means for money.
    Today's reranking is timed as the live searches made it; the new one's as bought here."""
    out: dict[str, Any] = {}
    for n in sorted({len(x["collections"]) for x in searches.values()}):
        rows = [x for x in searches.values() if len(x["collections"]) == n and x["before"] and "rerank" in x]
        if not rows:
            continue
        out[str(n)] = {"searches": len(rows)}
        for s in SIDES:
            rerank = [(x["before"]["rerank_seconds"], x["before"]["rerank_usd"]) if s == TODAY else (x["rerank"]["seconds"], x["rerank"]["usd"]) for x in rows]
            out[str(n)][s] = {
                "rerank_seconds": median(r for r, _ in rerank), "rerank_usd": mean(u for _, u in rerank),
                "ranking_seconds": median(x["ranking"][s]["seconds"] for x in rows), "ranking_usd": mean(x["ranking"][s]["usd"] for x in rows),
                "seconds": median(x["before"]["seconds"] + r + x["ranking"][s]["seconds"] for x, (r, _) in zip(rows, rerank, strict=True)),
                "slow": study.slow([x["before"]["seconds"] + r + x["ranking"][s]["seconds"] for x, (r, _) in zip(rows, rerank, strict=True)]),
                "usd": mean(x["before"]["usd"] + u + x["ranking"][s]["usd"] for x, (_, u) in zip(rows, rerank, strict=True))}
    return out


# --- does the live site still do what Experiment 011's saved answers did? ---------------------


async def matches(home: Path | None = None, *, seats: bool = True) -> list[str]:
    """What differs between the shipped search and the saved two-call answers of Experiment 011. Empty: they match exactly."""
    from app.config import settings
    from app.rag.pipeline import _PRODUCTION_PIPELINE
    from app.rag.pipelines.registry import PIPELINES
    from app.rag.steps import arrange as live
    from app.rag.steps import site_choice
    from theoeval.final_selection import freeze_live
    from theoeval.final_selection.responses import request_for

    out, c = [], PIPELINES[_PRODUCTION_PIPELINE]
    say = lambda ok, what: None if ok else out.append(what)  # noqa: E731
    two = c.two_calls
    say(two is not None and (two.model, two.effort, two.rating_effort) == (ARRANGES.model, ARRANGES.reasoning, RATES.reasoning), "the second call's settings")
    say(settings.rerank_luna_model == RATES.model and c.rerank.llm_model in (None, RATES.model), "the first call's model")
    say(c.rerank.terminal_seats == SEATS, "the seat rule")
    say((live.SHORTLIST, live.TRIES, live.SCHEMA, site_choice.MAX_PASSAGES) == (arrange.SHORTLIST, 2, arrange.SCHEMA, arrange.MAX_PASSAGES), "the shortlist or checks")
    say(settings.llm_rerank_max_tokens == exp011.FIRST.max_output_tokens,
        f"the longest answer allowed: {settings.llm_rerank_max_tokens} tokens on the site, {exp011.FIRST.max_output_tokens} in Experiment 011")
    for g in SETS:
        found = {x.attempt.case_id: x for x in freeze_live.find([confirm.SEARCHED[g]], home)} if seats else {}
        for k in keys(g):
            f = read(k.removesuffix(".narrow"), home, experiment=SETS[g])
            say((await request_for(f, DIRECT)).system == live.rating_prompt(f.pool_chunks()), f"{k}: the first call's instructions")
            say(arrange.system_for(arrange.CURRENT, f.pool_chunks()) == live.arrange_prompt(f.pool_chunks()), f"{k}: the second call's instructions")
            if seats:
                _, pool = await freeze_live.seat(found[f.case_id], f.question)
                say([x.chunk_id for x in pool] == f.pool, f"{k}: the candidates")
    return out


def chosen_setup(home: Path | None) -> tuple[Reranker, str]:
    """The setup part 1 chose, as ``part-1`` saved it."""
    path = Store(EXPERIMENT, home).folder / "part-1.json"
    if not path.exists() or not (rule := json.loads(path.read_text("utf-8"))["rule"])["go_on"]:
        raise ArtifactError("part 1 has not chosen a setup")
    name, way = rule["setup"].split(", ", 1)
    assert way in (BY_COLLECTION, OVERALL)
    return ALL[name], way


def wanted_scores(home: Path | None, only: Sequence[str] | None = None) -> list[tuple[Search, Reranker]]:
    r, _ = chosen_setup(home)
    want = [(k, SETS[g]) for g in SETS for k in keys(g) if only is None or k in only]
    random.Random(f"{EXPERIMENT}:part-2:scores").shuffle(want)
    return [(study.load(k, home, experiment=e), r) for k, e in want]


def ungraded(home: Path | None) -> dict[str, tuple[Search, list[str]]]:
    """The passages either list shows on ``fresh-30``'s wide searches that no judge has graded."""
    earlier, out = judging.earlier_grades(home), {}
    for c, by in shown(FRESH, home).items():
        s = study.load(c, home)
        have = study.grades_of({c: s.by_id()}, earlier)[c]
        if ids := sorted({i for x in SIDES for i in by[x]} - set(have)):
            out[c] = (s, ids)
    return out
