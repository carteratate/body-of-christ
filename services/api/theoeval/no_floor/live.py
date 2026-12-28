"""Both sides of one search, through production's own runner: the site as it is, and the same with no similarity cut-off.

The question's embedding and the imagined passages are bought once and given to both sides, so the cut-off
(``retrieve_vector._QDRANT_SCORE_THRESHOLD``) is the only thing that differs until the results do.
The site has since dropped that cut-off, so new searches need the code of 7660e738; the saved ones can still be read.
"""

from __future__ import annotations

import contextlib
import dataclasses
import json
import random
import time
from collections.abc import Callable, Iterator, Sequence
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any
from unittest import mock

from theoeval.artifacts import ArtifactError, atomic_write_text
from theoeval.landmarks.study import questions as landmark_questions
from theoeval.live import CallBudget, PaidSession, _metered_transport
from theoeval.model_comparison.answers import Store
from theoeval.no_floor import EXPERIMENT, NEW, SIDES, TODAY
from theoeval.policy import BudgetExhausted, PolicyRefused, SpendPolicy
from theoeval.rerank_ab import live as exp013
from theoeval.rerankers.providers import TODAY as RERANK_4
from theoeval.rerankers.providers import worst_case
from theoeval.suites.partitions import refuse_holdout

FLOOR = 0.5  # the cut-off the site had
CAP = Decimal("10")  # $9 first; Carter raised it to finish after time-outs, whose worst case is counted as spent
SHARDS = 3                                       # searches bought at once, each shard with its own ledger and a third of the cap
HOLD = Decimal("0.45")                           # held for a whole search in the ledger, in case the process dies during it
EMBED_WORST, HYDE_WORST = Decimal("0.001"), Decimal("0.08")  # one search's; they cost about $0.004 together
LANDMARKS = "landmarks"
LANDMARK_COLLECTIONS = ("bible", "catechism", "church-fathers")


def searches() -> dict[str, str]:
    """Search -> its set: Experiment 013's 75, and the 30 Bible questions over three collections."""
    return exp013.searches() | {f"landmark-{n:02d}": LANDMARKS for n in range(1, len(landmark_questions()) + 1)}


def asked(key: str, home: Path | None = None) -> tuple[str, list[str]]:
    if searches()[key] == LANDMARKS:
        return landmark_questions()[int(key[-2:]) - 1]["question"], list(LANDMARK_COLLECTIONS)
    f = exp013.frozen_of(key, home)
    return f.question, list(f.collections)


class Shared:
    """One search's embedding and imagined passages: bought by the first side to need them, reused by the other."""

    def __init__(self, session: PaidSession | None) -> None:
        self.session, self.kept, self.bought = session, {}, []

    async def _once(self, name: str, worst: Decimal, tracker: Any, args: Any, run: Callable[[Any], Any]) -> Any:
        if name in self.kept:
            before, value = self.kept[name]
            if before != args:
                raise ArtifactError(f"the two sides asked for {name} differently: {before} and {args}")
            return value
        value = await run(tracker) if self.session is None else await self.session.call(name, worst, tracker, run, lambda e: str(e.stage).startswith("hyde"))
        self.kept[name] = (args, value)
        self.bought.append(name)
        return value

    @contextlib.contextmanager
    def seams(self) -> Iterator[None]:
        from app.rag.steps import embed, hyde_s25

        one, imagine = embed.run, hyde_s25.run

        async def embed_run(text: str, tracker: Any = None) -> Any:
            return await self._once("embed", EMBED_WORST, tracker, text, lambda t: one(text, t))

        async def hyde_run(query: str, collections: list[str], tracker: Any, **kw: Any) -> Any:
            return await self._once("hyde", HYDE_WORST, tracker, (query, tuple(collections), kw), lambda t: imagine(query, collections, t, **kw))

        # hyde_s25 embeds its own passages through a name of its own, which this leaves alone.
        with mock.patch.object(embed, "run", embed_run), mock.patch.object(hyde_s25, "run", hyde_run):
            yield


def needs_the_cut_off() -> None:
    from app.rag.steps import retrieve_vector

    if not hasattr(retrieve_vector, "_QDRANT_SCORE_THRESHOLD"):
        raise PolicyRefused("the site no longer has the similarity cut-off; this experiment's searches need the code of 7660e738")


@contextlib.contextmanager
def cut_off(side: str, lists: dict[str, list[list[Any]]]) -> Iterator[None]:
    """The one difference, and a note of every list the search by meaning returned."""
    from app.rag.steps import retrieve_vector

    search = retrieve_vector._search_vector

    async def noted(scope: Any, vec: Any, limit: int, label: str, params: Any = None, scores: dict[str, float] | None = None) -> Any:
        mine: dict[str, float] = {}
        rows = await search(scope, vec, limit, label, params, scores=mine)
        if scores is not None:
            scores.update(mine)
        lists[f"{scope.collection}/{label}"] = [[r["id"], round(mine[r["id"]], 6)] for r in rows]
        return rows

    needs_the_cut_off()
    floor = FLOOR if side == TODAY else None
    with mock.patch.object(retrieve_vector, "_search_vector", noted), mock.patch.object(retrieve_vector, "_QDRANT_SCORE_THRESHOLD", floor):
        yield


def rerank_4_worst(query: str, documents: list[str]) -> Decimal:
    return worst_case(RERANK_4, query, {"": documents})


async def run_side(side: str, question: str, collections: Sequence[str], shared: Shared, session: PaidSession | None) -> dict[str, Any]:
    """One side's search as the live site makes it, start to finish."""
    from app.rag.pipeline import _PRODUCTION_PIPELINE
    from app.rag.pipelines import runner
    from app.rag.pipelines.registry import PIPELINES
    from app.rag.pipelines.trace import StageTrace
    from app.rag.search_plan import resolve_search_plan

    plan, trace, seen, lists, kept = resolve_search_plan(list(collections), None), StageTrace(), exp013.Seen(), {}, []
    if list(plan.collections) != list(collections):
        raise ArtifactError(f"the site would search {plan.collections}, not {collections}")
    with shared.seams(), cut_off(side, lists), exp013.watched(seen, session, rerank_4_worst):
        got = await runner.run(config=PIPELINES[_PRODUCTION_PIPELINE], query=question, collections=list(plan.collections), quota=plan.quota,
                               search_plan=plan, trace=trace, on_retrieved=kept.append)
    (found,) = kept
    if found.degradation_events:  # nothing about the cut-off: this search is asked again, not judged
        raise ArtifactError(f"the search itself was degraded: {found.degradation_events}")
    return {
        "lists": lists, "keyword": {s.collection: len(s.decisions) for s in trace.stage_named("retrieve:fts")},
        "candidates": {c: [x.chunk_id for x in v] for c, v in found.merged.items()}, "cohere": seen.cohere, "calls": seen.calls,
        "pool": [dataclasses.asdict(c) for c in seen.pool], "shown": [dataclasses.asdict(c) for c in got.chunks],
        "contract": got.rerank_contract_version, "degradations": got.degradations, "recovery_events": got.recovery_events,
        "timings": {t.step: t.duration_s for t in got.step_timings}, "cost_breakdown": got.cost_breakdown}


def problems(got: dict[str, Any]) -> list[str]:
    """What differs between the two sides that the cut-off does not explain, read off what was sent and returned."""
    out, (old, new) = [], (got["sides"][TODAY], got["sides"][NEW])
    if set(old["lists"]) != set(new["lists"]):
        out.append("the sides made different searches")
    for name in set(old["lists"]) & set(new["lists"]):
        a, b = old["lists"][name], new["lists"][name]
        if any(s < FLOOR for _, s in a):
            out.append(f"{name}: today's side kept a passage under the cut-off")
        if {i for i, _ in a} != {i for i, s in b if s >= FLOOR}:
            out.append(f"{name}: today's list is not the new one's part over the cut-off")
    for side, x in got["sides"].items():
        for c in x["cohere"]:
            if (c.get("model"), c.get("max_tokens_per_doc")) != ("rerank-v4.0-pro", 1500):
                out.append(f"{side}, {c['collection']}: the reranker was asked otherwise, or failed")
    settings = [[(c["model"], c["reasoning"], c["max_output_tokens"]) for c in x["calls"]] for x in (old, new)]
    if settings[0] != settings[1]:
        out.append(f"the ranking calls differ: {settings}")
    return out


# --- buying -----------------------------------------------------------------------------------


def path_of(key: str, home: Path | None = None) -> Path:
    return Store(EXPERIMENT, home).folder / "searches" / f"{key}.json"


def saved(key: str, home: Path | None = None) -> dict[str, Any] | None:
    path = path_of(key, home)
    return json.loads(path.read_text("utf-8")) if path.exists() else None


def in_order() -> list[str]:
    todo = sorted(searches())
    random.Random(f"{EXPERIMENT}:order").shuffle(todo)
    return todo


def ledger(shard: int, home: Path | None = None) -> Store:
    return Store(f"{EXPERIMENT}-shard-{shard}", home)


def spent(home: Path | None = None) -> Decimal:
    return sum((ledger(i, home).spent() for i in range(SHARDS + 1)), Decimal(0))


async def buy(shard: int, *, cap_usd: Decimal, authorized_by: str, home: Path | None = None, only: Sequence[str] | None = None,
              say: Callable[[str], None] = lambda _: None) -> str | None:
    """A shard's searches not saved yet, one at a time. ``cap_usd`` covers the experiment; a shard may spend a third of it.
    Shard ``SHARDS``, once the others have stopped, takes every search left and may spend what they left of the cap.
    Safe to start again. Returns why it stopped early."""
    if cap_usd > CAP:
        raise PolicyRefused(f"Experiment 015 may spend ${CAP}; ${cap_usd} is more")
    needs_the_cut_off()
    rest = shard == SHARDS
    todo = [k for k in (in_order() if rest else in_order()[shard::SHARDS]) if (only is None or k in only) and saved(k, home) is None]
    refuse_holdout([k.removesuffix(".narrow") for k in todo if searches()[k] != LANDMARKS])
    store, failed = ledger(shard, home), 0
    mine = cap_usd - spent(home) + store.spent() if rest else cap_usd / SHARDS
    with store.alone(), _metered_transport():
        policy = SpendPolicy("paid", mine, authorized_by)
        policy._spent = store.spent()
        session = PaidSession(policy)
        for k in todo:
            if policy._spent + HOLD > mine:
                return f"${policy._spent} of ${mine} spent: the next search's worst case no longer fits"
            question, collections = asked(k, home)
            session.begin(k, CallBudget(requests={"embed": 4, "hyde": 200, "cohere": exp013.TRIES, "listwise": exp013.TRIES}))
            mark, shared, sides = f"{k}:{time.time_ns()}", Shared(session), {}
            store.log(id=mark, state="reserved", usd=str(HOLD))
            order = random.Random(f"{EXPERIMENT}:{k}").sample(SIDES, 2)
            why = None
            try:
                for side in order:
                    first = len(session.spans)
                    sides[side] = await run_side(side, question, collections, shared, session)
                    sides[side]["spans"] = [{"stage": s.stage, "usd": str(s.cost_usd), "known": s.usage_known} for s in session.spans[first:]]
            except ArtifactError as exc:
                why = str(exc)
            finally:
                store.log(id=mark, state="settled", usd=str(session.spent), known=all(s.usage_known for s in session.spans))
            if session.exhausted is not None:
                raise session.exhausted if isinstance(session.exhausted, BudgetExhausted) else BudgetExhausted(str(session.exhausted))
            if why is not None:
                say(f"{k}: left for the next start: {why}")
                failed += 1
                if failed == 3:
                    return "three searches failed"
                continue
            got = {"key": k, "question": question, "collections": collections, "order": order, "sides": sides, "at": datetime.now(UTC).isoformat(), "usd": str(session.spent)}
            atomic_write_text(path_of(k, home), json.dumps(got, ensure_ascii=False, indent=1) + "\n")
            say(f"{k}: passed on {[len(sides[s]['pool']) for s in SIDES]}, shown {[len(sides[s]['shown']) for s in SIDES]}, ${session.spent:.4f}"
                + (f", PROBLEMS {p}" if (p := problems(got)) else "") + "".join(f", {s} fell back: {sides[s]['degradations']}" for s in SIDES if sides[s]["degradations"]))
    return None
