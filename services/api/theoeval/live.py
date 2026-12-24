"""The paid live run (#695, step 4b). Built and tested on fakes; NEVER run without a cap
Carter approved.

    python -m theoeval plan --suite S --scenario X --arms ... --approval --cap USD
    python -m theoeval run  --suite S --scenario X --arms ... --paid --cap USD --authorized-by NAME

(eval2a's CLI calls :func:`approval` and :func:`run_live`.)

One :class:`~theoeval.suites.plan.ExecutionPlan` (a suite under a scenario, crossed with arms
and repetitions) runs through the REAL runner (``runner.run``), tracing on, against the
real providers. Every request that costs production dollars passes four seams, where it
is checked, reserved and settled through :class:`~theoeval.policy.SpendPolicy`:

| Seam | One reservation covers |
|---|---|
| ``embed.run`` | the question's embedding |
| ``hyde_s25.run`` | every HyDE generation, the genre pick and the HyDE passages' embeddings of one search |
| ``rerank_cohere._rerank_one_collection`` | one collection's Cohere call |
| ``listwise.rerank_pool`` | the listwise call |

A reservation is that call's worst case from eval2a's forecast (``theoeval.forecast``) on
the one-item plan: a stage's ``worst_usd / requests_max`` per call, every retry billed. It
is settled at the cost the run's ``CostTracker`` recorded for the call, except when the
call failed, recorded a degradation (a retried, timed-out or malformed call may still have
billed) or used an unpriced model: then it settles at the full reservation. Our own
Postgres and Qdrant cost nothing per request and are not reserved.

Refusals, all before any call: a run with no cap or no authorizer (``PolicyRefused``, from
the policy itself), an unbounded forecast (a model with no pinned price), a cap below
what the remaining work can cost in the worst case with re-attempts, a plan carrying no
capture inputs, a plan that does not name its corpus or names another than the live one
(``theoeval.corpus_identity``), and a resume under another plan, cap or authorizer. During the run, an
item whose worst case the cap cannot cover is not started: the run stops with
``BudgetExhausted`` and stays resumable. A call that costs more than its reservation also
stops the run; its cost is recorded first.

**Captures.** Arms with one retrieval shape share a capture per case and repetition
(``ExecutionPlan``'s ``capture_key``, eval2a's fingerprints). The first arm to need one
buys it and stores it in the stage cache (``StageCache``, stage ``retrieval``) the
moment retrieval finishes; every later arm, and every resumed run, replays it through
``runner.run(retrieved=...)`` and buys nothing. A capture that recorded a degradation is
not cached, so a broken retrieval is never shared.

**The corpus.** The run reads the live corpus's identity before its first paid call and
refuses a plan made for another. It checks the publish and the vector index again after every
search, and the whole identity at the end. Until that last check passes, each finished search
is recorded as not eligible for scoring ("not checked"), its real record is held beside it
(``held_attempts.jsonl``), and no other run reuses this run's captures; passing releases them.
So a run stopped by Ctrl-C, a crash or a lost connection keeps nothing doubtful in use, and
resuming it checks and releases what it had. When a check finds another corpus, nobody can say
which searches it touched, so all of this session's are set aside, their captures leave the
cache and the run stops (``CorpusChanged``).

**Records.** Each attempt is appended ``running`` with its item's full worst case reserved
before its first call and again when it ends, settled (``reserved_usd`` 0, ``spend_usd``
what it cost); recovery (``suites.recovery``) treats a crash between the two as blocked
until someone settles it by hand. Its traced stages become StageEvents, its paid calls
ProviderSpans with their dollars, and every passage it saw a Passage record (corpus facts
from the candidates, access from ``documents.reader_access``). Judging is a separate step.
"""

from __future__ import annotations

import asyncio
import contextlib
import contextvars
import dataclasses
import logging
import operator
import subprocess
import time
from collections.abc import AsyncIterator, Awaitable, Callable, Iterable, Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime
from decimal import ROUND_CEILING, Decimal
from pathlib import Path
from typing import TYPE_CHECKING, Any, ClassVar
from unittest import mock

from theoeval import discards
from theoeval.artifacts import RunDir, latest_attempts, register_append_only
from theoeval.corpus_identity import IdentityError, Resolver, Unreadable, patiently, same_quick
from theoeval.export import export_run
from theoeval.hashing import passage_subject_hash, set_hash, sha256
from theoeval.policy import BudgetExhausted, PolicyRefused, SpendPolicy, WorstCaseExceeded
from theoeval.records import (
    CORPUS_CHANGED, CORPUS_UNCHECKED, Access, Attempt, Manifest, ModelSnapshot, Passage, ProviderSpan, Record,
)
from theoeval.suites.cache import StageCache
from theoeval.suites.plan import ExecutionPlan, PlanItem
from theoeval.suites.recovery import check_resume, interrupted, recover
from theoeval.trace_adapter import stage_events

if TYPE_CHECKING:
    from theoeval.citation_source import CitationSetup

logger = logging.getLogger(__name__)
_CENT = Decimal("0.000001")
# The degradation stages each seam's call records; any of them during the call settles it
# at its reservation.
_HYDE_STAGES = frozenset({"hyde", "hyde_embed", "hyde_genre_select"})



class CorpusStop(RuntimeError):
    """The run stopped because its corpus is in doubt."""


class CorpusChanged(CorpusStop):
    """The live corpus changed while the run was reading it; the doubtful searches are set aside."""


class CorpusUnchecked(CorpusStop):
    """The live corpus could not be read to check it. Nothing is lost: resuming checks again."""


class HeldAttempt(Record):
    """A finished attempt as it will count once its run's corpus is checked."""

    KIND: ClassVar[str] = "held_attempt"

    attempt: Attempt


register_append_only(HeldAttempt, "held_attempts.jsonl")
UNCHECKED_MARK = "corpus_unchecked"  # in the run's folder while its searches are unchecked


AccessLookup = Callable[[list[str]], Awaitable[dict[str, Access]]]


def _forecast(plan: ExecutionPlan, cached_keys: frozenset[str], max_card_tokens: int | None,
              citations: CitationSetup | None = None):
    from theoeval import forecast as fc

    return fc.forecast(plan, cached_keys=cached_keys,
                       max_card_tokens=fc.MAX_CARD_TOKENS if max_card_tokens is None else max_card_tokens,
                       citation_tokens=None if citations is None else citations.worst_tokens)


def _with(citations: CitationSetup | None) -> dict[str, Any]:
    """``citations=`` for an item-budget call only when there is a setup, so a stand-in
    budget without the parameter still drives a run without citation arms."""
    return {} if citations is None else {"citations": citations}


def _usd(value: float | Decimal | None) -> Decimal:
    return Decimal(str(value or 0)).quantize(_CENT, rounding=ROUND_CEILING)


# The forecast rounds each stage's dollars to four places, so a figure can sit up to half
# that below the true bound: a worst case takes it back.
_ROUNDING = Decimal("0.00005")


def _worst(value: float | None) -> Decimal:
    return _usd(value) + _ROUNDING if value else Decimal("0")


# --- what a call may cost ----------------------------------------------------------------


@dataclass(frozen=True)
class CallBudget:
    """One plan item's per-call worst cases, and their sum (the item's reservation)."""

    embed: Decimal = Decimal("0")
    hyde: Decimal = Decimal("0")
    cohere: Decimal = Decimal("0")
    listwise: Decimal = Decimal("0")
    citations: Decimal = Decimal("0")  # the citation proposer's one call (#728)
    total: Decimal = Decimal("0")
    models: Mapping[str, str | None] = field(default_factory=dict)
    # HTTP requests each call's reservation was priced for (every try of every request).
    # A call that sends more reserves its whole worst case again for each extra one.
    requests: Mapping[str, int] = field(default_factory=dict)


def item_budget(plan: ExecutionPlan, item: PlanItem, *, cached_keys: frozenset[str],
                max_card_tokens: int | None = None, citations: CitationSetup | None = None) -> CallBudget:
    """Per-call worst cases for ``item``, from the forecast of the plan holding only it."""
    one = dataclasses.replace(plan, items=(item,))
    fc = _forecast(one, cached_keys, max_card_tokens, citations)
    if not fc.bounded:
        raise PolicyRefused(f"no pinned price for {fc.unpriced}: a paid run needs every price")
    stages = {s.stage: s for s in fc.stages}

    def worst(stage: str) -> Decimal:
        s = stages.get(stage)
        return _worst(s.worst_usd) if s is not None else Decimal("0")

    def per_call(stage: str) -> Decimal:
        s = stages.get(stage)
        if s is None or not s.requests_max:
            return Decimal("0")
        return (_worst(s.worst_usd) / s.requests_max).quantize(_CENT, rounding=ROUND_CEILING)

    embed = per_call("embed")
    hyde = worst("hyde") + worst("hyde_genre") + max(worst("embed") - embed, Decimal("0"))
    cohere, listwise = per_call("cohere"), per_call("listwise")
    citations_call = worst("citations")
    n_cohere = stages["cohere"].requests_max if "cohere" in stages else 0
    total = embed + hyde + cohere * n_cohere + listwise + citations_call
    models = {stage: s.model for stage, s in stages.items()}
    from theoeval.forecast import COHERE_SDK_TRIES, EMBED_TRIES, LLM_TRIES

    def n(stage: str) -> int:
        s = stages.get(stage)
        return s.requests_max if s is not None else 0

    requests = {
        "embed": EMBED_TRIES, "cohere": COHERE_SDK_TRIES, "listwise": LLM_TRIES, "citations": LLM_TRIES,
        # hyde_s25 embeds each HyDE passage itself (one text per request), so those are its own.
        "hyde": (n("hyde") + n("hyde_genre")) * LLM_TRIES + max(n("embed") - 1, 0) * EMBED_TRIES,
    }
    return CallBudget(embed=embed, hyde=hyde, cohere=cohere, listwise=listwise, citations=citations_call, total=total,
                      models=models, requests=requests)


# The approval's own reference, so the start check is the real item budget even where a
# test replaces the per-item one (`item_budget`) to drive the run.
_ITEM_BUDGET = item_budget


# --- the paid seams ------------------------------------------------------------------------


@dataclass(frozen=True)
class _Paid:
    """A paid provider as SpendPolicy.check sees it."""

    name: str
    billing: str = "paid"


@dataclass
class _Meter:
    """The HTTP requests one paid call sends, counted at the transport.

    An SDK retries inside a call (OpenAI and Anthropic on timeouts, 408/409/429 and 5xx;
    Cohere's client likewise), and only the final response reports usage. So every request
    is counted here, a retry marks the call's usage unknown (it settles at its whole
    reservation), and a request beyond those the reservation was priced for is first
    reserved again against the cap, at the call's whole worst case, or is never sent."""

    policy: SpendPolicy
    held: Decimal
    allowed: int
    single: bool = False  # one logical request per call: a second request is a retry
    sent: int = 0
    retried: bool = False
    extra: Decimal = Decimal("0")
    exhausted: BaseException | None = None

    def before_send(self, request: Any) -> None:
        self.sent += 1
        if request.headers.get("x-stainless-retry-count", "0") != "0" or (self.single and self.sent > 1):
            self.retried = True
        if self.sent > self.allowed:
            self.retried = True
            try:
                self.extra += self.policy.reserve(self.held)
            except BudgetExhausted as exc:
                self.exhausted = self.exhausted or exc
                raise


_METER: contextvars.ContextVar[_Meter | None] = contextvars.ContextVar("theoeval_paid_meter", default=None)
_SINGLE_REQUEST = frozenset({"embed", "cohere", "listwise", "citations"})  # one logical request per call


def _http_client_classes() -> list[type]:
    """Every HTTP client class a paid SDK may send through, async and sync. OpenAI and
    Anthropic send through ``httpx2`` (their own fork); Cohere through ``httpx``. The sync
    clients are for a synchronous port run in a thread (the citation proposer's
    ``ProposerPort.complete``): ``asyncio.to_thread`` copies the meter's context into it. A
    test builds each SDK's clients and checks their classes are here, so an SDK upgrade
    cannot slip past the meter."""
    import importlib

    classes = []
    for name in ("httpx", "httpx2"):
        try:
            module = importlib.import_module(name)
        except ImportError:
            continue
        classes += [module.AsyncClient, module.Client]
    return classes


@contextlib.contextmanager
def _metered_transport():
    """Count every request sent while a paid call's meter is set, on every client class
    ``_http_client_classes`` names (``send`` is where ``request`` and ``stream`` end)."""

    def metered(orig):
        if not asyncio.iscoroutinefunction(orig):
            def send_sync(self, request, *a, **kw):
                meter = _METER.get()
                if meter is not None:
                    meter.before_send(request)
                return orig(self, request, *a, **kw)

            send_sync.theoeval_metered = True  # type: ignore[attr-defined]
            return send_sync

        async def send(self, request, *a, **kw):
            meter = _METER.get()
            if meter is not None:
                meter.before_send(request)
            return await orig(self, request, *a, **kw)

        send.theoeval_metered = True  # type: ignore[attr-defined]
        return send

    with contextlib.ExitStack() as stack:
        for cls in _http_client_classes():
            stack.enter_context(mock.patch.object(cls, "send", metered(cls.send)))
        yield


@dataclass
class PaidSession:
    """Reserves and settles every paid call of one attempt; collects its spans."""

    policy: SpendPolicy
    attempt_id: str = ""
    budget: CallBudget = field(default_factory=CallBudget)
    spans: list[ProviderSpan] = field(default_factory=list)
    spent: Decimal = Decimal("0")
    exhausted: BaseException | None = None

    def begin(self, attempt_id: str, budget: CallBudget) -> None:
        self.attempt_id, self.budget = attempt_id, budget
        self.spans, self.spent, self.exhausted = [], Decimal("0"), None

    async def call(self, stage: str, reservation: Decimal, outer_tracker: Any,
                   run: Callable[[Any], Awaitable[Any]], degraded: Callable[[Any], bool]) -> Any:
        from app.rag.steps import degradation
        from app.rag.steps.cost_tracker import CostTracker

        self.policy.check(_Paid(f"live-{stage}"))  # type: ignore[arg-type]
        if self.exhausted is not None:
            # A call already cost more than it reserved, or the cap refused one: this
            # attempt buys nothing more.
            raise self.exhausted
        try:
            held = self.policy.reserve(reservation)
        except BudgetExhausted as exc:
            # A step may absorb this (Cohere falls back per collection): the flag is what
            # stops the run once the attempt returns.
            self.exhausted = self.exhausted or exc
            raise
        private = CostTracker()
        before = len(degradation.events())
        start = time.monotonic_ns()
        failed = False
        meter = _Meter(self.policy, held, self.budget.requests.get(stage, 1), single=stage in _SINGLE_REQUEST)
        token = _METER.set(meter)
        try:
            return await run(private)
        except BaseException:
            failed = True
            raise
        finally:
            _METER.reset(token)
            if meter.exhausted is not None:
                self.exhausted = self.exhausted or meter.exhausted
            held_all = held + meter.extra
            new = degradation.events()[before:]
            unknown = (failed or meter.retried or not private.cost_eligible
                       or any(degraded(e) for e in new))
            actual = held_all if unknown else _usd(private.total_cost())
            try:
                self.policy.settle(held_all, actual)
            except BudgetExhausted as exc:  # cost above its reservation: recorded, then stop
                self.exhausted = self.exhausted or exc
            if outer_tracker is not None:
                outer_tracker.merge(private)
            self.spent += actual
            self.spans.append(ProviderSpan(
                span_id=f"{self.attempt_id}:paid-{len(self.spans)}", attempt_id=self.attempt_id,
                stage=stage, provider=f"live-{stage}", model=self.budget.models.get(stage),
                billing="paid", start_ns=start,
                end_ns=max(time.monotonic_ns(), start), usage={k: float(v) for k, v in private.breakdown().items()},
                # What the call cost is what it would cost a production search alone.
                usage_known=not unknown, cost_usd=actual, standalone_cost_usd=actual,
            ))


@contextlib.contextmanager
def paid_seams(session: PaidSession):
    """Route every paid call through ``session`` for the duration (see the module table)."""
    from app.rag.steps import embed, hyde_s25, rerank_cohere
    from app.rag.steps.llm_rerank import listwise

    orig_embed, orig_hyde = embed.run, hyde_s25.run
    orig_cohere, orig_listwise = rerank_cohere._rerank_one_collection, listwise.rerank_pool

    async def embed_run(query, cost_tracker, *a, **kw):
        return await session.call("embed", session.budget.embed, cost_tracker,
                                  lambda t: orig_embed(query, t, *a, **kw), lambda e: False)

    async def hyde_run(query, collections, cost_tracker, *a, **kw):
        return await session.call("hyde", session.budget.hyde, cost_tracker,
                                  lambda t: orig_hyde(query, collections, t, *a, **kw),
                                  lambda e: e.stage in _HYDE_STAGES)

    async def cohere_one(collection, candidates, query, cost_tracker, semaphore):
        return await session.call("cohere", session.budget.cohere, cost_tracker,
                                  lambda t: orig_cohere(collection, candidates, query, t, semaphore),
                                  lambda e: e.stage == "rerank_cohere" and e.scope == collection)

    async def listwise_pool(pool, query, cost_tracker, provider, step="rerank_listwise"):
        return await session.call("listwise", session.budget.listwise, cost_tracker,
                                  lambda t: orig_listwise(pool, query, t, provider, step=step),
                                  lambda e: str(e.stage).startswith("rerank_listwise"))

    with (_metered_transport(), mock.patch.object(embed, "run", embed_run), mock.patch.object(hyde_s25, "run", hyde_run),
          mock.patch.object(rerank_cohere, "_rerank_one_collection", cohere_one),
          mock.patch.object(listwise, "rerank_pool", listwise_pool)):
        yield session


# --- the manifest and the approval -----------------------------------------------------------


def _git_sha() -> str:
    try:
        return subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True, check=True,
                              cwd=Path(__file__).parent).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return "unknown"


def manifest_for(plan: ExecutionPlan, *, cap_usd: Decimal | str | float, authorized_by: str,
                 run_id: str, now: datetime | None = None,
                 max_card_tokens: int | None = None) -> Manifest:
    """The manifest a paid run of ``plan`` records (and the approval shows)."""
    from app.rag.steps.cost_tracker import pricing_snapshot
    from theoeval.suites.plan import retrieval_models

    models = {k: ModelSnapshot(provider="production", model=str(v)) for k, v in retrieval_models().items()}
    scope = {**plan.manifest_scope(), "max_card_tokens": max_card_tokens}
    return Manifest(
        run_id=run_id, created_at=now or datetime.now(UTC), mode="paid", cap_usd=Decimal(str(cap_usd)),
        authorized_by=authorized_by, git_sha=_git_sha(), suite=plan.suite, dataset_hash=plan.dataset_hash,
        subset_hash=plan.subset_hash, corpus_publication=plan.corpus.publication,
        vector_index=plan.corpus.vector_index, embedding_version=plan.corpus.embedding_version,
        collection_order=tuple(plan.defaults.collections), scope=scope, arms=plan.arms,
        models=models, seeds={"plan": plan.seed}, pricing_date=pricing_snapshot()["effective_date"],
    )


def _cap(value: Decimal | str | float | None) -> Decimal | None:
    if value is None:
        return None
    try:
        cap = Decimal(str(value))
    except ArithmeticError:
        raise PolicyRefused(f"cap {value!r} is not an amount of dollars") from None
    if not cap.is_finite():
        raise PolicyRefused(f"cap {value!r} is not an amount of dollars")
    return cap


def _remaining_plan(plan: ExecutionPlan, items: Iterable[PlanItem]) -> ExecutionPlan:
    return dataclasses.replace(plan, items=tuple(items))


def _unnamed(plan: ExecutionPlan) -> str:
    return (f"the plan does not name the corpus it reads ({', '.join(plan.corpus.unresolved)}): plan with "
            "--resolve-corpus")


def approval(plan: ExecutionPlan, *, cached_keys: frozenset[str] = frozenset(),
             cap_usd: Decimal | str | float | None = None, max_card_tokens: int | None = None,
             spent_usd: Decimal = Decimal("0"), citations: CitationSetup | None = None) -> dict[str, Any]:
    """What Carter approves before a paid run: the plan, the forecast and its worst case,
    the manifest the run would record, and what ``cap_usd`` covers.

    A run may start when the cap, less what is spent, covers the next search's worst case
    (``start_needs_usd``). It never spends past the cap: each search is started only if the
    rest of the cap covers its worst case, and each call is reserved at its own worst case
    first. A cap below the whole plan's worst case means the run may stop at the cap before
    it finishes, cleanly and resumably (``cap_covers`` says which). ``can_start`` is exactly
    the check :func:`run_live` makes before its first call. ``citations`` prices citation
    arms' proposer (#728); without it they are unpriced and the run cannot start."""
    fc = _forecast(plan, cached_keys, max_card_tokens, citations)
    raw_worst = fc.worst_with_reattempts_usd
    # Each stage's rounding, on every re-attempt, taken back (see _ROUNDING).
    from theoeval.suites.recovery import MAX_ATTEMPTS
    worst = None if raw_worst is None else _usd(raw_worst) + _ROUNDING * len(fc.stages) * MAX_ATTEMPTS
    plan_worst = None if fc.worst_usd is None else _usd(fc.worst_usd) + _ROUNDING * len(fc.stages)
    cap = _cap(cap_usd)
    reasons: list[str] = []
    start_needs: Decimal | None = None
    if not fc.bounded:
        reasons.append(f"unbounded: no pinned price for {fc.unpriced}")
    elif plan.items:
        start_needs = _ITEM_BUDGET(plan, plan.items[0], cached_keys=cached_keys,
                                   max_card_tokens=max_card_tokens, **_with(citations)).total
    covers = None
    if cap is None:
        reasons.append("no cap given")
    elif start_needs is not None and spent_usd + start_needs > cap:
        reasons.append(f"the cap {cap} is below the next search's worst case {start_needs} "
                       f"(plus {spent_usd} already spent)")
    elif worst is not None and plan_worst is not None and start_needs is not None:
        left = cap - spent_usd
        # The count uses the dearest search in the plan, not the next one, so it holds for
        # any order; each search's own check before it starts is what enforces the cap.
        dearest = max(start_needs, _usd(fc.item_worst_max_usd or 0) + _ROUNDING * len(fc.stages))
        covers = ("the whole plan, even if every search were redone" if left >= worst
                  else "the whole plan at its worst, though not every possible re-attempt" if left >= plan_worst
                  else (f"at least {min(int(left // dearest), len(plan.items)) if dearest else len(plan.items)} "
                        f"search(es) at their "
                        f"worst; the run stops cleanly at the cap if searches cost more than expected, "
                        f"and a new run with a higher cap reuses the retrieval already bought"))
    if plan.invalid_arms:
        reasons.append(f"invalid arms: {[a.arm_id for a in plan.invalid_arms]}")
    if plan.corpus.unresolved:
        reasons.append(_unnamed(plan))
    sheet = {
        "corpus": plan.corpus.to_json(),
        "what": "a PAID evaluation run against production providers; nothing runs until approved",
        "dry_run": plan.dry_run(cached_keys),
        "forecast": fc.to_json(),
        "worst_case_usd": None if worst is None else str(worst),
        "plan_worst_usd": None if plan_worst is None else str(plan_worst),
        "start_needs_usd": None if start_needs is None else str(start_needs),
        "cap_covers": covers,
        "already_spent_usd": str(spent_usd),
        "cap_usd": None if cap is None else str(cap),
        "can_start": not reasons,
        "refusals": reasons,
    }
    if cap is not None:
        sheet["manifest"] = manifest_for(
            plan, cap_usd=cap, authorized_by="<who approves>", run_id="<run id>",
            max_card_tokens=max_card_tokens).model_dump(mode="json")
    return sheet


# --- records -----------------------------------------------------------------------------------


async def documents_access(document_ids: list[str]) -> dict[str, Access]:
    """``documents.reader_access`` for each document (read-only). A document the lookup
    cannot answer for counts as excerpt-only: its text is never treated as clearable."""
    from app.db import get_pool

    pool = get_pool()
    if pool is None or not document_ids:
        return {}
    async with pool.acquire() as conn:
        rows = await conn.fetch(
            "SELECT id::text AS id, reader_access FROM documents WHERE id = ANY($1::uuid[])", document_ids)
    return {r["id"]: ("full" if r["reader_access"] == "full" else "excerpt") for r in rows}


def _passages(candidates: Iterable[Any], access: Mapping[str, Access], corpus: str) -> dict[str, Passage]:
    out: dict[str, Passage] = {}
    for c in candidates:
        if c.chunk_id in out:
            continue
        out[c.chunk_id] = Passage(
            passage_id=c.chunk_id, document_id=c.document_id, corpus_version=corpus, anchor=c.anchor,
            chapter_key=c.chapter_key, reference=c.reference, content_sha256=sha256(c.content),
            collection=c.collection, document_title=c.document_title, author=c.author,
            voice=getattr(c, "voice", None), access=access.get(c.document_id, "excerpt"),
        )
    return out


# --- the run -------------------------------------------------------------------------------------


@contextlib.asynccontextmanager
async def production_providers() -> AsyncIterator[None]:
    """Start and stop the clients a search uses, as ``scripts/run_eval_suite.py`` does."""
    from app.db import close_pool, init_pool
    from app.rag.api_keys import close_api_keys, init_api_keys
    from app.rag.qdrant_client import close_qdrant, init_qdrant
    from app.rag.steps.embed import close_embed, init_embed
    from app.rag.steps.hyde_luna import close as close_hyde_luna
    from app.rag.steps.hyde_luna import init as init_hyde_luna
    from app.rag.steps.llm_rerank.openai_provider import close as close_luna
    from app.rag.steps.llm_rerank.openai_provider import init as init_luna
    from app.rag.steps.rerank_cohere import close_cohere, init_cohere
    from app.rag.steps.rerank_haiku import close_rerank, init_rerank

    await init_pool()
    init_embed(); init_qdrant(); init_api_keys(); init_hyde_luna()
    init_rerank(); init_cohere(); init_luna()
    try:
        yield
    finally:
        await close_luna(); await close_hyde_luna(); await close_cohere(); await close_rerank()
        await close_api_keys(); await close_embed(); await close_qdrant()
        await close_pool()


def _pipeline(arm, citations: CitationSetup | None = None):
    from app.rag.pipelines.registry import fastlane_arm
    from theoeval.suites import plan as plan_module

    if arm.pipeline is None:
        return fastlane_arm(arm.code)
    lookup = getattr(plan_module, "registry_pipeline", None)
    if lookup is not None:
        config = lookup(arm.pipeline)
    else:
        from app.rag.pipelines.registry import PIPELINES
        config = PIPELINES.get(arm.pipeline)
    if config is None:
        raise PolicyRefused(f"arm {arm.arm_id}: no pipeline {arm.pipeline!r}")
    if getattr(config, "citation", None) is not None and citations is None:
        # #728: a citation arm needs a proposer and passage rows (run_live's `citations`).
        # No live proposer port exists until Carter approves one, so the CLI passes none.
        raise PolicyRefused(f"arm {arm.arm_id}: a citation arm needs a citation setup "
                            "(a proposer and passage rows); none was given")
    return config


def _search_plan(item: PlanItem):
    from app.rag.search_plan import resolve_search_plan

    scopes = item.search.scopes
    return resolve_search_plan(list(item.search.collections), item.search.quota,
                               {c: dict(s) for c, s in scopes.items()} if scopes else None)


def _check_capture_inputs(plan: ExecutionPlan) -> Mapping[str, Mapping[str, Any]]:
    """Every item's capture inputs, each rebuilding its key, or a refusal."""
    from theoeval.suites.fingerprints import stage_fingerprint

    inputs: Mapping[str, Mapping[str, Any]] = getattr(plan, "capture_inputs", None) or {}
    missing = sorted({i.capture_key for i in plan.items} - set(inputs))
    if missing:
        raise PolicyRefused(f"this plan carries no capture inputs for {len(missing)} capture key(s), so "
                            "captures cannot be cached under their keys (ExecutionPlan.capture_inputs)")
    wrong = [k for k in {i.capture_key for i in plan.items} if stage_fingerprint("retrieval", inputs[k]) != k]
    if wrong:
        raise PolicyRefused(f"{len(wrong)} capture key(s) do not match their inputs")
    return inputs


def _existing(run_id: str, home: Path | None) -> RunDir | None:
    from theoeval.artifacts import ArtifactError

    try:
        return RunDir.open(run_id, home)
    except ArtifactError:
        return None


def run_live(plan: ExecutionPlan, *, cap_usd: Decimal | str | float, authorized_by: str,
             run_id: str | None = None, home: Path | None = None, cache: StageCache | None = None,
             max_card_tokens: int | None = None, access: AccessLookup | None = None,
             providers: Callable[[], contextlib.AbstractAsyncContextManager[Any]] | None = None,
             citations: CitationSetup | None = None,
             corpus: tuple[Resolver, Resolver] | None = None, holdout: bool = False) -> RunDir:
    """Run ``plan`` paid, or resume it; see the module docstring for every refusal. Nothing
    is written, not even the run's folder, until every refusal has been checked.

    ``access`` and ``providers`` default to production's (``documents_access``,
    ``production_providers``); tests pass fakes. ``citations`` runs #728's citation arms:
    its proposer prices and answers them (each call reserved and settled like any paid
    call, each proposal shared through the stage cache); without it they are refused.
    ``corpus`` is (the whole identity, the quick one); it defaults to the live readers.
    ``holdout`` says a plan with holdout questions is meant (theoeval.suites.partitions)."""
    from theoeval.suites.partitions import HoldoutRefused, refuse_holdout

    try:
        refuse_holdout({i.case_id for i in plan.items}, deliberate=holdout)
    except HoldoutRefused as exc:
        raise PolicyRefused(str(exc)) from None
    cap = _cap(cap_usd)
    SpendPolicy("paid", cap, authorized_by)  # refuses a missing cap or authorizer first
    assert cap is not None
    if plan.corpus.unresolved:
        raise PolicyRefused(_unnamed(plan))
    capture_inputs = _check_capture_inputs(plan)
    if plan.invalid_arms:
        raise PolicyRefused(f"invalid arms: {[a.arm_id for a in plan.invalid_arms]}")
    if citations is None:
        for arm in plan.arms:
            _pipeline(arm, None)  # a citation arm without a setup refuses before anything is written
    cache = cache or StageCache(home)
    run_id = run_id or f"live-{plan.suite}-{datetime.now(UTC).strftime('%Y%m%dT%H%M%SZ')}"

    rd = _existing(run_id, home)
    attempts: list[Attempt] = []
    if rd is not None:
        m = rd.manifest()
        if m.mode != "paid":
            raise PolicyRefused(f"run {run_id} is a {m.mode} run; a paid run cannot resume it")
        if m.cap_usd != cap or m.authorized_by != authorized_by:
            raise PolicyRefused(f"run {run_id} was approved at {m.cap_usd} by {m.authorized_by}; "
                                "a different cap or authorizer is a new approval and a new run")
        check_resume(m, plan)
        attempts = list(rd.iter(Attempt))
        policy = SpendPolicy.from_manifest(m, attempts)  # refuses an open reservation
    else:
        policy = SpendPolicy("paid", cap, authorized_by)
    checked = rd is not None and (rd.path / UNCHECKED_MARK).exists()
    if rd is not None and checked:
        # Before the cap can refuse: what the run already made is checked and kept even when the
        # cap covers no more.
        asyncio.run(_check_start(plan, providers or production_providers, corpus))
        _release(rd)
        export_run(rd)
    rec = recover(plan, attempts)
    sheet = approval(_remaining_plan(plan, [r.item for r in rec.to_run]),
                     cached_keys=cache.keys("retrieval"), cap_usd=cap,
                     max_card_tokens=max_card_tokens, spent_usd=policy.spent, citations=citations)
    if not sheet["can_start"]:
        raise PolicyRefused("; ".join(sheet["refusals"]))
    if not checked:
        asyncio.run(_check_start(plan, providers or production_providers, corpus))
    if rd is None:
        rd = RunDir.create(manifest_for(plan, cap_usd=cap, authorized_by=authorized_by, run_id=run_id,
                                        max_card_tokens=max_card_tokens), home)
    now = datetime.now(UTC)
    for orphan in rec.orphaned:
        rd.append(interrupted(orphan, now))

    try:
        asyncio.run(_run_items(plan, rd, policy, rec.to_run, cache, capture_inputs, max_card_tokens,
                               access or documents_access, providers or production_providers, citations,
                               corpus))
    except CorpusStop:
        export_run(rd)
        raise
    except WorstCaseExceeded as exc:
        export_run(rd)
        raise WorstCaseExceeded(
            f"{exc}. A call cost more than its worst case, so the bound the cap relies on was "
            f"wrong: ${policy.spent} recorded against the ${policy.cap_usd} cap. Check the "
            f"provider's bill before any further paid run") from exc
    except BudgetExhausted as exc:
        # A clean stop: everything bought is recorded and exported.
        export_run(rd)
        done = sum(1 for a in latest_attempts(rd.iter(Attempt)) if a.completion in ("completed", "degraded"))
        raise BudgetExhausted(f"{exc}. Stopped at the cap after {done} of {len(plan.items)} searches, "
                              f"${policy.spent} of ${policy.cap_usd} spent. Its results so far are "
                              f"exported. A cap is approved once per run: to go further, start a new "
                              f"--run-id with a higher cap; the retrieval it already bought is reused "
                              f"from the cache") from exc
    export_run(rd)
    return rd


TEXTS = "texts.jsonl"


class TextLog:
    """The run's ``texts.jsonl``: ``{"content_sha256", "content"}`` per line, the shape
    calibration and the read API read, each hash once. It stays in the run's folder: local,
    never published.

    It follows the records' rules (``artifacts.py``): opening it cuts a line a crash left
    half-written, and each append is flushed and fsynced. Lines are ASCII-escaped JSON, so a
    passage holding U+2028, U+2029 or NEL never splits a line for a reader that splits on
    every line break."""

    def __init__(self, rd: RunDir) -> None:
        import json

        from theoeval.artifacts import _drop_torn_tail

        self.path = rd.path / TEXTS
        self.have: set[str] = set()
        if self.path.exists():
            with self.path.open("r+b") as f:
                _drop_torn_tail(f)
                f.seek(0)
                for line in f.read().split(b"\n"):
                    if line:
                        self.have.add(json.loads(line)["content_sha256"])

    def add(self, texts: Mapping[str, str]) -> None:
        import json
        import os

        lines = [json.dumps({"content_sha256": h, "content": t}) + "\n"
                 for h, t in sorted(texts.items()) if h not in self.have]
        if not lines:
            return
        with self.path.open("a", encoding="ascii") as f:
            f.writelines(lines)
            f.flush()
            os.fsync(f.fileno())
        self.have.update(texts)


BOUGHT_SPANS = "theoeval_bought_spans"
BOUGHT_RUN = "theoeval_bought_run"


def _keep_capture(cache: StageCache, inputs: Mapping[str, Any], seen: list[Any],
                  bought: Callable[[], list[ProviderSpan]] = list, run_id: str = ""):
    """Cache a healthy capture, and beside it the paid calls that bought it (every span the
    attempt has when retrieval ends: retrieval runs before any reranking call), so an arm
    that replays it can carry that cost as shared work (:func:`_shared_spans`)."""
    def keep(captured: Any) -> None:
        seen.append(captured)
        if captured.degradation_events:
            return
        try:
            # The spans ride in the capture's own entry (`Retrieved.from_json` reads only
            # its fields), so a capture and the calls that bought it are cached together.
            cache.put("retrieval", inputs, {**captured.to_json(), BOUGHT_RUN: run_id,
                                            BOUGHT_SPANS: [sp.model_dump(mode="json") for sp in bought()]})
        except Exception as exc:  # a cache failure must not abort a search already paid for
            logger.warning("live: capture not cached (%s: %s); later arms will buy their own",
                           type(exc).__name__, exc)
    return keep


def _shared_spans(entry: Mapping[str, Any] | None, attempt_id: str, run_id: str,
                  tag: str = "shared") -> list[ProviderSpan]:
    """The calls that bought a replayed capture, as this attempt's shared work: the same
    usage and standalone cost, nothing spent again (``cost_usd`` 0) and ``cache_hit`` set.
    ``parent_span_id`` names the call that was paid: its span id when this run bought it,
    else ``<run>/<span id>`` (span ids repeat across runs; a run id holds no "/"). Each
    carries no time of its own (a replay takes none), so latency views leave them out. A
    capture cached before its spans were (an older stage cache) has none, and its arm's
    estimate then omits retrieval. A span that no longer validates is skipped with a
    warning: copying the cost of work already paid for never stops a paid run."""
    raw = (entry or {}).get(BOUGHT_SPANS) or []
    bought_in = (entry or {}).get(BOUGHT_RUN) or "unknown-run"
    now = time.monotonic_ns()
    out = []
    for n, value in enumerate(raw):
        try:
            paid = ProviderSpan.model_validate(value)
        except Exception as exc:
            logger.warning("live: a cached capture's span no longer validates (%s); not copied", exc)
            continue
        parent = paid.span_id if bought_in == run_id else f"{bought_in}/{paid.span_id}"
        out.append(paid.model_copy(update={
            "span_id": f"{attempt_id}:{tag}-{n}", "attempt_id": attempt_id,
            "parent_span_id": parent, "cache_hit": True, "cost_usd": Decimal("0"),
            "start_ns": now, "end_ns": now, "queue_ns": 0, "throttle_ns": 0,
        }))
    return out


class _ProposerCallFailed(Exception):
    """The proposer's port failed: the call settles at its whole reservation."""


class _ProposerUsageUnknown(Exception):
    """The port answered without both input and output usage: the answer stands, and the
    call settles at its whole reservation (it may have cost anything up to it)."""


def _proposer_prompt_key(setup: CitationSetup, level: str, cols: tuple[str, ...]) -> str:
    """What the proposer's answer depends on besides the question, model, level, collections
    and draw: the system prompt actually sent (instructions and catalogue), the output cap
    and the proposer's code (its parsing), so an edit without a version bump is not reused.
    Any edit to ``theoeval/proposer.py``, even a comment, starts new proposals: on purpose."""
    import hashlib
    from pathlib import Path as _P

    from theoeval import proposer as pm

    system = pm.system_prompt(setup.proposer.catalogue(level, cols))  # type: ignore[arg-type]
    code = hashlib.sha256(_P(pm.__file__).read_bytes()).hexdigest()[:12]
    digest = hashlib.sha256(system.encode()).hexdigest()[:16]
    return f"{pm.PROMPT_VERSION}:{digest}:out{pm.PROPOSER_MAX_TOKENS}:code{code}"


def _paid_proposer(session: PaidSession, cache: StageCache, setup: CitationSetup, item: PlanItem,
                   run_id: str, attempt_id: str, state: dict[str, Any]):
    """The citation proposer for one attempt (#728): one proposal per question, proposer,
    catalogue and repetition, shared by every citation arm through the stage cache (stage
    ``proposal``). The arm that buys it reserves the call's worst case and settles what it
    used; every other arm writes ``cache_hit`` copies of its span, as a replayed capture
    does. A call that failed is not cached, so the next arm asks again; an unreadable answer
    is that draw's answer and is shared like any other. A damaged cache entry is moved aside
    and bought again with a warning, never stopping the run. ``state["replayed"]`` says the
    attempt reused a proposal: its wall clock left the proposer call out."""
    from theoeval.citation_source import propose_once, proposal_from_json, proposal_to_json
    from theoeval.proposer import model_id

    async def propose(question, cols, config, tracker):
        inputs = {"question": question, "model": model_id(config.proposer_model), "level": config.level,
                  "collections": list(cols), "catalogue": setup.catalogue_version(config.level, cols),
                  "prompt": _proposer_prompt_key(setup, config.level, cols), "draw": item.repetition}
        try:
            entry = cache.get("proposal", inputs)
            if entry is not None:
                proposal = proposal_from_json(entry["proposal"])
                session.spans.extend(_shared_spans(entry, attempt_id, run_id, tag="shared-proposal"))
                state["replayed"] = True
                return proposal
        except Exception as exc:
            logger.warning("live: cached proposal unreadable (%s: %s); buying it again", type(exc).__name__, exc)
            try:
                cache.discard("proposal", inputs)
            except OSError as gone:  # cache trouble never stops a run: this one just is not reused
                logger.warning("live: damaged proposal not moved aside (%s)", gone)
        got: dict[str, Any] = {}

        async def call(t):
            got["p"] = p = await propose_once(setup, question, cols, config, t)
            if p.error is not None and p.error.startswith("the call failed"):
                raise _ProposerCallFailed(p.error)
            if not {"input", "output"} <= set(p.usage):
                raise _ProposerUsageUnknown(p.model)
            return p

        before = len(session.spans)
        try:
            proposal = await session.call("citations", session.budget.citations, tracker, call, lambda e: False)
        except _ProposerCallFailed:
            return got["p"]  # its span is recorded at the whole reservation; nothing cached
        except _ProposerUsageUnknown:
            proposal = got["p"]  # settled at the whole reservation; the answer is shared as usual
        bought = [sp for sp in session.spans[before:] if sp.stage == "citations"]
        try:
            cache.put("proposal", inputs, {"proposal": proposal_to_json(proposal), BOUGHT_RUN: run_id,
                                           BOUGHT_SPANS: [sp.model_dump(mode="json") for sp in bought]})
        except Exception as exc:
            logger.warning("live: proposal not cached (%s: %s); later arms will buy their own",
                           type(exc).__name__, exc)
        return proposal

    return propose


def _write_citation_summaries(rd: RunDir, trace: Any, attempt_id: str, item: PlanItem) -> None:
    """eval1's ``CitationSummary`` (the Citations view's record) for each ``citations`` stage
    the attempt traced: the lifecycle, the fallback counts and the proposal."""
    stages = list(trace.stage_named("citations"))
    if not stages:
        return
    from theoeval.citation_view import summary_from_info

    for st in stages:
        rd.append(summary_from_info(st.info, attempt_id=attempt_id, case_id=item.case_id, arm_id=item.arm_id))


def _readers(corpus: tuple[Resolver, Resolver] | None) -> tuple[Resolver, Resolver]:
    from theoeval import corpus_identity

    return corpus or (corpus_identity.resolve, corpus_identity.quick)


async def _check_start(plan: ExecutionPlan, providers, corpus) -> None:
    """Refuse, before anything is written or bought, a plan for another corpus than the live one."""
    async with providers():
        try:
            now = await patiently(_readers(corpus)[0])
        except IdentityError as exc:
            raise PolicyRefused(str(exc)) from exc
    if now != plan.corpus:
        raise PolicyRefused(f"the plan is for {plan.corpus.to_json()}, but the live corpus is {now.to_json()}: "
                            "plan again")


def _because(a: Attempt, why: str) -> str:
    return f"{a.reason}; {why}" if a.reason else why


def _hold(rd: RunDir, final: Attempt) -> None:
    """Record a finished search as unchecked, and beside it, first, the record it gets once
    checked: a crash between the two leaves an open attempt, never one nobody can release."""
    rd.append(HeldAttempt(attempt=final))
    rd.append(final.model_copy(update={"quality_eligible": False, "latency_eligible": False, "cost_eligible": False,
                                       "reason": _because(final, CORPUS_UNCHECKED)}))


def _release(rd: RunDir) -> None:
    """The corpus is still the plan's: every search not set aside counts."""
    held = {h.attempt.attempt_id: h.attempt for h in rd.iter(HeldAttempt)}
    for a in latest_attempts(rd.iter(Attempt)):
        # One set aside stays so, even if a rollback brings the plan's corpus back.
        if (a.reason is not None and CORPUS_UNCHECKED in a.reason and CORPUS_CHANGED not in a.reason
                and a.attempt_id in held):
            rd.append(held[a.attempt_id])
    (rd.path / UNCHECKED_MARK).unlink(missing_ok=True)


def _drop_doubtful_captures(rd: RunDir, cache: StageCache, capture_inputs) -> None:
    """Leave out the captures another run bought and never checked (it was stopped, or its folder
    is gone so nobody can tell)."""
    for inputs in capture_inputs.values():
        entry = cache.get("retrieval", inputs)
        bought_in = entry.get(BOUGHT_RUN) if isinstance(entry, Mapping) else None
        if not bought_in or bought_in == rd.path.name:
            continue
        buyer = rd.path.parent / bought_in
        if not (buyer / "manifest.json").exists() or (buyer / UNCHECKED_MARK).exists():
            for stage in ("retrieval", "discards"):
                cache.discard(stage, inputs)


def _set_aside(rd: RunDir, cache: StageCache, capture_inputs, items: Iterable[tuple[PlanItem, str]], why: str) -> None:
    """Keep searches of a corpus that changed under them out of every score: their captures
    leave the cache, and their attempts are recorded again as ineligible (the last record wins)."""
    latest = {a.attempt_id: a for a in latest_attempts(rd.iter(Attempt))}
    for item, attempt_id in items:
        for stage in ("retrieval", "discards"):
            cache.discard(stage, capture_inputs[item.capture_key])
        a = latest.get(attempt_id)
        if a is not None:
            rd.append(a.model_copy(update={"quality_eligible": False, "latency_eligible": False,
                                           "cost_eligible": False, "reason": _because(a, why)}))


async def _run_items(plan, rd, policy, retries, cache, capture_inputs, max_card_tokens, access, providers,
                     citations=None, corpus=None):
    whole, quick = _readers(corpus)
    _drop_doubtful_captures(rd, cache, capture_inputs)
    _release(rd)  # a resumed run's earlier searches: the start check just passed
    (rd.path / UNCHECKED_MARK).touch()
    if plan.exhaustive:
        _drop_captures_without_discards(plan, rd, cache, capture_inputs)
    book = DiscardBook()
    arms = {a.arm_id: a for a in plan.arms}
    questions = await asyncio.to_thread(_questions, plan)
    known: dict[str, Passage] = {p.passage_id: p for p in rd.iter(Passage)}
    texts = TextLog(rd)
    session = PaidSession(policy)
    ran: list[tuple[PlanItem, str]] = []
    async with providers():
        try:
            for retry in retries:
                budget = item_budget(plan, retry.item, cached_keys=cache.keys("retrieval"),
                                     max_card_tokens=max_card_tokens, **_with(citations))
                if policy.spent + policy.reserved + budget.total > policy.cap_usd:
                    raise BudgetExhausted(f"cap {policy.cap_usd} cannot cover {retry.item.item_id}'s worst case "
                                          f"{budget.total} (spent {policy.spent})")
                ran.append((retry.item, retry.attempt_id))  # first: a search that fails may have cached its capture
                await _run_item(plan, rd, session, retry, budget, arms, questions, known, cache,
                                capture_inputs, access, texts, citations, book)
                await _still_the_same(plan, rd, cache, capture_inputs, quick, ran, same_quick)
        except CorpusStop:
            raise
        except Exception:  # the cap, or a failure: what was bought is still checked before it can be reused
            await _still_the_same(plan, rd, cache, capture_inputs, whole, ran, operator.eq)
            _release(rd)
            raise
        await _still_the_same(plan, rd, cache, capture_inputs, whole, ran, operator.eq)
        _release(rd)


async def _still_the_same(plan, rd, cache, capture_inputs, read: Resolver, doubtful, same) -> None:
    """Set ``doubtful`` aside and stop when the corpus is not the plan's any more. When it cannot
    be read, stop with every search left unchecked, for a resume to check."""
    if not doubtful:
        return
    try:
        now = await patiently(read)
        why = None if same(plan.corpus, now) else f"the live corpus is now {now.publication} on {now.vector_index}"
    except Unreadable as exc:
        raise CorpusUnchecked(f"stopped: {exc}. Nothing is lost: run the same command again to check the corpus, "
                              "keep the searches already made and go on") from exc
    except IdentityError as exc:  # read, and its parts disagree: a publish is under way
        why = str(exc)
    if why is not None:
        _set_aside(rd, cache, capture_inputs, doubtful, f"{CORPUS_CHANGED}: {why}")
        raise CorpusChanged(f"stopped: {why}. {len(doubtful)} search(es) are kept in the run but left out of every "
                            "score, pool and timing, and their captures are not reused. Plan again and use a new --run-id")


async def _run_item(plan, rd, session, retry, budget, arms, questions, known, cache, capture_inputs, access,
                    texts, citations=None, book=None):
    """One attempt. Whatever happens after its first record, its spans and a settled
    record are written, so no dollar it spent goes unrecorded and the run stays resumable."""
    from app.rag.pipelines import runner
    from app.rag.pipelines.trace import StageTrace

    item: PlanItem = retry.item
    base = Attempt(attempt_id=retry.attempt_id, run_id=rd.manifest().run_id, case_id=item.case_id,
                   arm_id=item.arm_id, repetition=item.repetition, parent_attempt_id=retry.parent_attempt_id,
                   source="live", started_at=datetime.now(UTC), completion="running", quota=item.search.quota,
                   collections=tuple(item.search.collections), reserved_usd=budget.total)
    rd.append(base)
    session.begin(retry.attempt_id, budget)
    probe = discards.Probe(plan.exhaustive) if plan.exhaustive else None
    final: Attempt | None = None
    result, error, cached = None, "interrupted", None
    try:
        inputs = capture_inputs[item.capture_key]
        raw = cache.get("retrieval", inputs)
        cached = runner.Retrieved.from_json(raw) if raw is not None else None
        seen: list[Any] = []
        trace = StageTrace()
        search = _search_plan(item)
        config = _pipeline(arms[item.arm_id], citations)
        source = None
        cited_source = None
        proposal_state: dict[str, Any] = {}
        if getattr(config, "citation", None) is not None:
            from app.rag.steps.citation_retrieval import use_source
            from theoeval.citation_source import ProposerCitationSource

            assert citations is not None  # _pipeline refused otherwise
            cited_source = ProposerCitationSource(citations, propose=_paid_proposer(
                session, cache, citations, item, rd.manifest().run_id, retry.attempt_id, proposal_state))
            source = use_source(cited_source)
        with paid_seams(session), source or contextlib.nullcontext(), (
                probe.watching() if probe is not None else contextlib.nullcontext()):
            try:
                result = await runner.run(
                    config, questions[item.case_id], list(search.collections),
                    search.quota, search_plan=search, trace=trace, retrieved=cached,
                    on_retrieved=None if cached is not None else _keep_capture(
                        cache, inputs, seen, lambda: list(session.spans), rd.manifest().run_id))
            except runner.PipelineExecutionError as exc:
                error = f"pipeline stage failed: {exc.stage}"
        if cached is not None:  # a replay that failed later still used this retrieval
            session.spans.extend(_shared_spans(raw, retry.attempt_id, rd.manifest().run_id))
        _write_citation_summaries(rd, trace, retry.attempt_id, item)
        if session.exhausted is None and result is not None:
            final = await _record_result(plan, rd, base, item, result, trace, cached, seen, known, access,
                                         texts, _cited_candidates(cited_source))
            if proposal_state.get("replayed"):
                # The proposer call was another arm's: this wall clock left it out.
                why = "citation proposal replayed from a shared draw"
                final = final.model_copy(update={"latency_eligible": False,
                                                 "reason": f"{final.reason}; {why}" if final.reason else why})
    except BaseException as exc:  # recorded as the attempt's failure below, then re-raised
        error = f"{type(exc).__name__}: {exc}"[:300]
        raise
    finally:
        for span in session.spans:
            rd.append(span)
        settled = {"reserved_usd": Decimal("0"), "spend_usd": session.spent, "finished_at": datetime.now(UTC)}
        if final is not None and session.exhausted is None:
            _hold(rd, final.model_copy(update=settled))
        else:
            # A stop at the cap is not the item's failure: abandoned, it does not count
            # toward recovery's failure limit, and the resume retries it.
            stopped = session.exhausted is not None
            rd.append(base.model_copy(update={
                **settled, "completion": "abandoned" if stopped else "failed",
                "reason": "budget_exhausted" if stopped else error,
                "quality_eligible": False, "latency_eligible": False}))
    if probe is not None:  # the search is over and recorded; nothing here can change it
        try:
            await _record_discards(plan, rd, probe, book, item.capture_key, cache, inputs, cached, seen, access, texts, retry.attempt_id)
        except Exception as exc:  # a diagnostic never stops a paid run
            logger.warning("live: discards not recorded (%s: %s)", type(exc).__name__, exc)
            rd.append(discards.DepthProbe(attempt_id=retry.attempt_id, collected=False,
                                          reason=f"not recorded: {type(exc).__name__}"))
    if session.exhausted is not None:
        kind = WorstCaseExceeded if isinstance(session.exhausted, WorstCaseExceeded) else BudgetExhausted
        raise kind(f"{item.item_id}: {session.exhausted}")


class DiscardBook:
    """The exhaustive mode's state for one session. Setups that share a retrieval share its
    discards: the first attempt records them, the others name it."""

    def __init__(self) -> None:
        self.watched: dict[str, tuple[discards.Probe, Any]] = {}  # capture key -> its probe, not yet collected
        self.recorded: dict[str, str] = {}  # capture key -> the attempt that holds its discards


def _drop_captures_without_discards(plan, rd, cache, capture_inputs) -> None:
    """A stop between a retrieval and its probe leaves a capture nobody can look deeper from:
    buy it again, unless a finished search of this run already used it (its copies must share it)."""
    used = {(a.case_id, a.arm_id, a.repetition) for a in latest_attempts(rd.iter(Attempt))
            if a.completion in ("completed", "degraded")}
    keep = {i.capture_key for i in plan.items if (i.case_id, i.arm_id, i.repetition) in used}
    for key, inputs in capture_inputs.items():
        if key not in keep and cache.get("retrieval", inputs) is not None and _cached_discards(cache, inputs) is None:
            for stage in ("retrieval", "discards"):
                cache.discard(stage, inputs)


def _cached_discards(cache: StageCache, inputs) -> dict[str, Any] | None:
    value = cache.get("discards", inputs)
    return value if value is not None and value.get("version") == discards.VERSION else None


async def _record_discards(plan, rd, probe, book, key, cache, inputs, cached, seen, access, texts, attempt_id) -> None:
    """The exhaustive mode's records for one attempt: a fresh search's early discards, or, for
    a replayed one, those of the search that bought the retrieval."""
    if key in book.recorded:
        rd.append(discards.DepthProbe(attempt_id=attempt_id, collected=True, same_as=book.recorded[key]))
        return
    if seen:
        book.watched[key] = (probe, seen[0])
    value = _cached_discards(cache, inputs) if cached is not None else None
    if value is None and key in book.watched:  # a probe that failed for an earlier setup is tried again
        watched, capture = book.watched[key]
        value = await watched.collect(capture.pre_enrichment)
        if value["probe"]["collected"] and not capture.degradation_events:  # kept only beside a kept capture
            try:
                cache.put("discards", inputs, value)
            except Exception as exc:
                logger.warning("live: discards not cached (%s: %s)", type(exc).__name__, exc)
    if value is None:
        value = discards.nothing("the retrieval did not finish" if cached is None else
                                 "the shared capture was kept without its discards")
    found = discards.candidates(value)
    facts = _passages(found, await access(sorted({c.document_id for c in found})), plan.corpus.publication)
    texts.add({sha256(c.content): c.content for c in found})
    one, many = discards.records(value, attempt_id, facts)
    rd.append_all(many)
    rd.append(one)  # last: a probe on record means its discards are too
    if one.collected and (cached is not None or not seen[0].degradation_events):
        book.recorded[key] = attempt_id
        book.watched.pop(key, None)


def _cited_candidates(source: Any) -> list[Any]:
    """The passages a citation source handed the runner, as candidates (#728)."""
    if source is None:
        return []
    from app.rag.steps.citation_retrieval import _candidate

    return [_candidate(row, 0.0) for row in source.rows_seen.values()]


async def _record_result(plan, rd, base, item, result, trace, cached, seen, known, access, texts,
                         cited=()) -> Attempt:
    """The attempt's passages and stage events, and its outcome (not yet settled). ``cited``:
    the passages its citations brought in, recorded even when a later stage cut them, since
    their stage events name them and the judge pool reads every passage any stage saw."""
    capture = cached if cached is not None else (seen[0] if seen else None)
    candidates = [c for pool in (capture.pre_enrichment.values() if capture else []) for c in pool]
    candidates += [p for ctx in result.context.values() for p in ctx.parts]
    candidates += list(result.chunks)
    # Last: a shown cited passage keeps the card fetch_positions filled in (voice, chapter
    # key...), and only a cut one is recorded from its bare lookup row. Only rows some stage
    # event names are recorded: a passage the guards refused never reaches the judge.
    named = {e.passage_id for st in trace.stages for e in st.decisions}
    candidates += [c for c in cited if c.chunk_id in named]
    new = [c for c in candidates if c.chunk_id not in known]
    facts = _passages(new, await access(sorted({c.document_id for c in new})), plan.corpus.publication)
    # Text before the records that name it, so a crash never leaves a passage without one.
    texts.add({sha256(c.content): c.content for c in new if c.chunk_id in facts
                       and facts[c.chunk_id].content_sha256 == sha256(c.content)})
    for p in facts.values():
        rd.append(p)
        known[p.passage_id] = p
    for e in stage_events(trace, base.attempt_id):
        rd.append(e)
    shown = [known[c.chunk_id] for c in result.chunks if c.chunk_id in known]
    return base.model_copy(update={
        "completion": "degraded" if result.degradations else "completed",
        "degradations": tuple(result.degradations), "outcome": result.outcome,
        "collection_outcomes": dict(result.collection_outcomes),
        "delivery_outcome": result.delivery_outcome, "used_minimum_floor": result.used_minimum_floor,
        "quality_eligible": result.quality_eligible,
        # A replayed capture skips retrieval's wall clock, and its retrieval spend sits
        # with the arm that bought it: neither its time nor its cost compares.
        "latency_eligible": result.latency_eligible and cached is None,
        "cost_eligible": result.cost_eligible and cached is None,
        "reason": "retrieval replayed from a shared capture" if cached is not None else None,
        "displayed_set_hash": set_hash(item.case_id, [passage_subject_hash(p) for p in shown]),
    })


def _questions(plan: ExecutionPlan) -> dict[str, str]:
    from theoeval.suites.suite import load_suite

    return {c.case_id: c.question for c in load_suite(plan.suite).cases}
