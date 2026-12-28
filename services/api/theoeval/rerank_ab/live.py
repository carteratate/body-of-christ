"""The new side: production's own runner, from a saved search, against the real providers.

``runner.run`` is called as ``rag/pipeline.py`` calls it for a search with no amount setting, plus
``retrieved`` (the saved search, before the reranker) and a trace. Nothing of the seat rule, the cut-off
or the text sent is restated here. What this adds goes round the three provider calls: money is held
before each, and what was sent and answered is written down.
"""

from __future__ import annotations

import contextlib
import contextvars
import dataclasses
import json
import random
import time
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any
from unittest import mock

from theoeval.artifacts import ArtifactError, atomic_write_text
from theoeval.final_selection.freeze import Frozen, read
from theoeval.hashing import sha256
from theoeval.live import CallBudget, PaidSession, _metered_transport
from theoeval.model_comparison.answers import Store
from theoeval.model_comparison.spec import catalog
from theoeval.policy import BudgetExhausted, PolicyRefused, SpendPolicy
from theoeval.rerank_ab import EXPERIMENT
from theoeval.suites.partitions import refuse_holdout
from theoeval.two_calls.confirm import SETS, keys

CAP = Decimal("4")
HOLD = Decimal("1.50")  # held for a whole search in the ledger, in case the process dies during it
TRIES = 3               # requests a provider's SDK may send for one call
_CALL: contextvars.ContextVar[dict[str, Any]] = contextvars.ContextVar("rerank_ab_call")  # the collection being reranked in this task


@dataclass
class Seen:
    """What production sent and got, as it happened."""

    cohere: list[dict[str, Any]] = field(default_factory=list)
    calls: list[dict[str, Any]] = field(default_factory=list)
    pool: list[Any] = field(default_factory=list)


def searches() -> dict[str, str]:
    """Search -> its set. Experiment 012 part 2's 75."""
    return {k: g for g in SETS for k in keys(g)}


def frozen_of(key: str, home: Path | None = None) -> Frozen:
    return read(key.removesuffix(".narrow"), home, experiment=SETS[searches()[key]])


def capture_of(f: Frozen, home: Path | None = None) -> Any:
    from app.rag.pipelines import runner
    from theoeval.suites.cache import StageCache

    found = list((StageCache(home).root / "retrieval").glob(f"*/{f.source['capture_key']}.json"))
    if len(found) != 1:
        raise ArtifactError(f"{f.case_id}: {len(found)} stored retrievals")
    return runner.Retrieved.from_json(json.loads(found[0].read_text("utf-8"))["value"])


def rerank_5_worst(query: str, documents: list[str]) -> Decimal:
    return sum((Decimal(len(d.encode()) + len(query.encode()) + 100) for d in documents), Decimal(0)) * Decimal("0.05") / 1_000_000


@contextlib.contextmanager
def watched(seen: Seen, session: PaidSession | None, cohere_worst: Callable[[str, list[str]], Decimal] | None = None) -> Iterator[None]:
    """Note every provider call; with a ``session``, hold its worst case first and settle it after.
    ``cohere_worst`` (question, documents) prices a reranker call; without it, Rerank 5 Pro's price by the token."""
    from app.rag.steps import arrange, rerank_cohere
    from app.rag.steps.llm_rerank import listwise

    one, pooled, ask = rerank_cohere._rerank_one_collection, listwise.rerank_pool, listwise.call_provider
    ask_second, retry = arrange.call_provider, rerank_cohere._rerank_with_retry

    async def with_retry(**kw: Any) -> Any:
        got = await retry(**kw)
        billed = getattr(getattr(got, "meta", None), "billed_units", None)
        _CALL.get().update({
            "model": kw["model"], "max_tokens_per_doc": kw["max_tokens_per_doc"], "documents": len(kw["documents"]), "top_n": kw["top_n"],
            "sent": sha256(json.dumps([kw["query"], *kw["documents"]], ensure_ascii=False)), "tokens": getattr(billed, "input_tokens", None),
            "scores": [s for _, s in sorted((r.index, r.relevance_score) for r in got.results)]})
        return got

    async def one_collection(collection: str, candidates: list[Any], query: str, tracker: Any, semaphore: Any) -> Any:
        async def run(t: Any) -> Any:
            return await one(collection, candidates, query, t, semaphore)

        row = {"collection": collection, "candidates": len(candidates), "began": time.perf_counter()}
        seen.cohere.append(row)
        _CALL.set(row)  # each collection runs in its own task, so this is seen by its own request only
        if session is None:
            got = await run(tracker)
        else:
            from app.rag.steps.rerank_docs import cohere_document

            documents = [cohere_document(c) for c in candidates]
            worst = (cohere_worst or rerank_5_worst)(query, documents) * TRIES
            got = await session.call("cohere", worst, tracker, run, lambda e: e.stage == "rerank_cohere" and e.scope == collection)
        row["ended"] = time.perf_counter()
        return got

    async def note_pool(pool: list[Any], *a: Any, **kw: Any) -> Any:
        seen.pool = [dataclasses.replace(c) for c in pool]
        return await pooled(pool, *a, **kw)

    def noted(orig: Callable[..., Any]) -> Callable[..., Any]:
        async def call(provider: Any, system: str, user: str, max_tokens: int, schema: dict[str, Any]) -> Any:
            row = {"model": provider.model_id, "reasoning": provider.reasoning_effort, "max_output_tokens": max_tokens, "system": sha256(system),
                   "user": sha256(user), "schema": sha256(json.dumps(schema, sort_keys=True))}
            began = time.perf_counter()
            if session is None:
                got = await orig(provider, system, user, max_tokens, schema)
            else:
                sent = len(system.encode()) + len(user.encode()) + len(json.dumps(schema).encode()) + 1_000
                p = catalog().models[provider.model_id].price(sent)
                worst = (sent * max(p.input, p.cache_write) + max_tokens * p.output) * TRIES / Decimal(1_000_000)

                async def run(t: Any) -> Any:
                    r = await orig(provider, system, user, max_tokens, schema)
                    t.record("call", provider.model_id, input_tokens=r.input_tokens, output_tokens=r.output_tokens,
                             cached_tokens=r.cached_tokens, cache_write_tokens=r.cache_write_tokens)
                    return r

                got = await session.call("listwise", worst, None, run, lambda e: False)
            seen.calls.append({**row, "seconds": time.perf_counter() - began, "text": got.text, "error": got.completion_error,
                               "input_tokens": got.input_tokens, "output_tokens": got.output_tokens})
            return got

        return call

    with (mock.patch.object(rerank_cohere, "_rerank_with_retry", with_retry), mock.patch.object(rerank_cohere, "_rerank_one_collection", one_collection),
          mock.patch.object(listwise, "rerank_pool", note_pool), mock.patch.object(listwise, "call_provider", noted(ask)),
          mock.patch.object(arrange, "call_provider", noted(ask_second))):
        yield


def needs_rerank_5() -> None:
    from app.rag.steps.rerank_cohere import COHERE_RERANK_MODEL

    if COHERE_RERANK_MODEL != "rerank-v5.0-pro":
        raise PolicyRefused(f"the site now uses {COHERE_RERANK_MODEL}; this experiment's new lists need the code of 4ec4cb75")


async def run_search(question: str, collections: Sequence[str], capture: Any, session: PaidSession | None = None) -> dict[str, Any]:
    """One search as the live site makes it, from its saved candidates on."""
    from app.rag.pipeline import _PRODUCTION_PIPELINE
    from app.rag.pipelines import runner
    from app.rag.pipelines.registry import PIPELINES
    from app.rag.pipelines.trace import StageTrace
    from app.rag.search_plan import resolve_search_plan

    needs_rerank_5()
    plan, trace, seen = resolve_search_plan(list(collections), None), StageTrace(), Seen()
    if list(plan.collections) != list(collections):
        raise ArtifactError(f"the site would search {plan.collections}, not {collections}")
    already = {t["step"] for t in capture.to_json()["timings"]}
    with watched(seen, session):
        got = await runner.run(config=PIPELINES[_PRODUCTION_PIPELINE], query=question, collections=list(plan.collections), quota=plan.quota,
                               search_plan=plan, trace=trace, retrieved=capture)
    return {
        "question": question, "collections": list(collections), "candidates": {c: [x.chunk_id for x in v] for c, v in capture.merged.items()},
        "cohere": seen.cohere, "calls": seen.calls, "pool": [dataclasses.asdict(c) for c in seen.pool],
        "seats": {s.collection: {"info": s.info, "kept": [d.passage_id for d in s.decisions if d.decision == "kept"]} for s in trace.stage_named("seat_trim")},
        "shown": [dataclasses.asdict(c) for c in got.chunks], "contract": got.rerank_contract_version,
        "degradations": got.degradations, "degradation_events": got.degradation_events, "recovery_events": got.recovery_events,
        "timings": {t.step: t.duration_s for t in got.step_timings if t.step not in already}, "cost_breakdown": got.cost_breakdown}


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


async def buy(*, cap_usd: Decimal, authorized_by: str, home: Path | None = None, only: Sequence[str] | None = None,
              say: Callable[[str], None] = lambda _: None) -> str | None:
    """Every search not saved yet, one at a time. ``cap_usd`` covers the whole experiment. Safe to start again.
    A list the site made with its own fallback is kept: that is what a reader would have got. Returns why it stopped early."""
    if cap_usd > CAP:
        raise PolicyRefused(f"Experiment 013 may spend ${CAP}; ${cap_usd} is more")
    needs_rerank_5()
    todo = [k for k in in_order() if (only is None or k in only) and saved(k, home) is None]
    refuse_holdout([k.removesuffix(".narrow") for k in todo])
    store = Store(EXPERIMENT, home)
    with store.alone(), _metered_transport():
        policy = SpendPolicy("paid", cap_usd, authorized_by)
        policy._spent = store.spent()
        session = PaidSession(policy)
        for k in todo:
            if policy._spent + HOLD > cap_usd:
                return f"${policy._spent} of ${cap_usd} spent: the next search's worst case no longer fits"
            f = frozen_of(k, home)
            session.begin(k, CallBudget(requests={"cohere": TRIES, "listwise": TRIES}))
            mark = f"{k}:{time.time_ns()}"
            store.log(id=mark, state="reserved", usd=str(HOLD))
            try:
                got = await run_search(f.question, f.collections, capture_of(f, home), session)
            finally:
                store.log(id=mark, state="settled", usd=str(session.spent), known=all(s.usage_known for s in session.spans))
            if session.exhausted is not None:
                raise session.exhausted if isinstance(session.exhausted, BudgetExhausted) else BudgetExhausted(str(session.exhausted))
            got |= {"key": k, "at": datetime.now(UTC).isoformat(), "usd": str(session.spent),
                    "spans": [{"stage": s.stage, "usd": str(s.cost_usd), "known": s.usage_known} for s in session.spans]}
            atomic_write_text(path_of(k, home), json.dumps(got, ensure_ascii=False, indent=1) + "\n")
            say(f"{k}: {len(got['pool'])} passed on, {len(got['shown'])} shown, ${session.spent:.4f}" + (f", fell back: {got['degradations']}" if got["degradations"] else ""))
    return None
