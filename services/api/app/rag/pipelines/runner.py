# services/api/app/rag/pipelines/runner.py
"""Sequences pipeline steps, measures timing, accumulates cost."""
from __future__ import annotations

import asyncio
import copy
import dataclasses
import logging
import time
from collections.abc import Callable

from app.config import settings
from app.rag import progress
from app.rag.pipelines import trace as stage_trace
from app.rag.pipelines.registry import PipelineConfig, RetrievalConfig
from app.rag.search_plan import SearchPlan
from app.rag.steps import (
    arrange,
    bible_translation,
    budget,
    collection_guarantee,
    dedup,
    degradation,
    embed,
    fetch_context,
    fetch_positions,
    hyde_none,
    hyde_s25,
    min_floor,
    named_passages,
    quota_cap,
    rerank,
    rerank_cohere,
    retrieve_fts,
    retrieve_vector,
    rrf,
    site_choice,
    stitch,
)
from app.rag.steps.cost_tracker import CostTracker
from app.rag.steps.types import (
    AttachedContext, ChunkCandidate, DeliveryOutcome, PipelineResult, RankedChunk,
    StepTiming,
)
from app.translations import BIBLE_TRANSLATION

logger = logging.getLogger(__name__)

_RETRIEVAL_STAGES = {"retrieve_vector", "retrieve_fts", "bible_translation"}
_HYDE_STAGES = {"hyde", "hyde_embed", "hyde_genre_select"}
_NON_QUALITY_ACTIONS = {"cost_estimated", "actual_cost_recorded"}
_RANKING_FAILURE_ACTIONS = {"collection_omitted"}


class PipelineExecutionError(RuntimeError):
    def __init__(
        self, stage: str,
        cost_breakdown: dict[str, float] | None = None, cost_eligible: bool = True,
    ):
        super().__init__(f"pipeline stage failed: {stage}")
        self.stage = stage
        # What the run had already spent when the stage failed (HyDE, embedding,
        # Cohere are billed whether or not the search finishes), so the SSE layer
        # can still record the search's cost.
        self.cost_breakdown = dict(cost_breakdown or {})
        self.cost_eligible = cost_eligible


def _delivery_outcome(
    delivered: int, quota: int | None, used_minimum_floor: bool,
) -> DeliveryOutcome:
    """`quota` None: the site picked the amount, so no list falls short of one."""
    if used_minimum_floor:
        return "minimum_floor"
    if quota is None:
        return "complete"
    return "complete" if delivered >= quota else "underfilled"


def _classify_outcomes(
    *,
    collections: list[str],
    pre_enrichment: dict[str, list[ChunkCandidate]],
    candidates: dict[str, list[ChunkCandidate]],
    ranked_count: int,
    ranked_collections: set[str],
    final_collections: set[str],
    events: list[dict],
) -> tuple[str, dict[str, str]]:
    """Classify empty/partial output from evidence only the backend possesses."""
    collection_outcomes: dict[str, str] = {}
    retrieval_degraded: set[str] = set()
    ranking_degraded: set[str] = set()
    ranking_failed: set[str] = set()
    global_retrieval_degraded = False
    global_ranking_degraded = False
    enrichment_degraded: set[str] = set()
    global_enrichment_degraded = False
    orphaned = False
    for event in events:
        stage = event.get("stage")
        scope = event.get("scope")
        if stage in _RETRIEVAL_STAGES or stage in _HYDE_STAGES:
            if scope:
                retrieval_degraded.add(str(scope).split("/", 1)[0])
            else:
                global_retrieval_degraded = True
        if (
            stage
            and (stage == "rerank_cohere" or str(stage).startswith("rerank_"))
            and event.get("action") not in _NON_QUALITY_ACTIONS
        ):
            if scope:
                ranking_degraded.add(str(scope).split("/", 1)[0])
            else:
                global_ranking_degraded = True
            if event.get("action") in _RANKING_FAILURE_ACTIONS:
                if scope:
                    ranking_failed.add(str(scope).split("/", 1)[0])
        if stage == "fetch_positions":
            orphaned = orphaned or event.get("reason") == "orphaned_candidates"
            if scope:
                enrichment_degraded.add(str(scope).split("/", 1)[0])
            else:
                global_enrichment_degraded = True

    for collection in collections:
        if collection in final_collections:
            collection_outcomes[collection] = (
                "results_degraded"
                if (
                    global_retrieval_degraded
                    or collection in retrieval_degraded
                    or global_enrichment_degraded
                    or collection in enrichment_degraded
                    or global_ranking_degraded
                    or collection in ranking_degraded
                )
                else "results"
            )
        elif pre_enrichment.get(collection) and not candidates.get(collection):
            collection_outcomes[collection] = "corpus_sync_failed"
        elif not candidates.get(collection) and (
            global_retrieval_degraded or collection in retrieval_degraded
        ):
            collection_outcomes[collection] = "retrieval_failed"
        elif candidates.get(collection) and (
            ranked_count == 0
            or collection not in ranked_collections
            or collection in ranking_failed
        ):
            collection_outcomes[collection] = "ranking_failed"
        elif candidates.get(collection):
            collection_outcomes[collection] = "below_threshold"
        else:
            collection_outcomes[collection] = "no_candidates"

    if final_collections:
        degraded_outcomes = {
            "results_degraded", "retrieval_failed", "corpus_sync_failed", "ranking_failed"
        }
        outcome = (
            "degraded_success"
            if any(value in degraded_outcomes for value in collection_outcomes.values())
            else "success"
        )
    elif any(value == "corpus_sync_failed" for value in collection_outcomes.values()) or orphaned:
        outcome = "corpus_sync_failed"
    elif any(value == "retrieval_failed" for value in collection_outcomes.values()):
        outcome = "retrieval_failed"
    elif any(value == "ranking_failed" for value in collection_outcomes.values()):
        outcome = "ranking_failed"
    else:
        outcome = "no_candidates"
    return outcome, collection_outcomes


def _pool_sizes(config: PipelineConfig, quota: int) -> tuple[int, int]:
    """(per-strategy retrieval k, RRF top_n) for this pipeline.

    The pool is sized to fill one Cohere search unit. The per-path retrieval depth
    stays at the standard 50 even for all eight Bible genres; RRF still limits the
    pool before Cohere.
    """
    pool = settings.cohere_max_pool
    if config.retrieval.retrieval_k_override is not None:
        # Ablation pipelines pin k so removing a path does not also deepen the
        # remaining ones (see RetrievalConfig.retrieval_k_override).
        return config.retrieval.retrieval_k_override, pool
    n_paths = int(config.retrieval.query) + int(config.retrieval.hyde) + int(config.retrieval.fts)
    return budget.retrieval_k(pool, n_paths), pool


# `run_from_candidates` deliberately does NOT stitch. It is the evaluation entry point,
# which scores retrieval and ranking against fixed candidate sets and never renders a
# card, so an attached passage would add two DB round trips and change nothing measured.
# The asymmetry with `run()` is intentional.
def _apply_stitching(
    final: list[RankedChunk], articles: dict,
) -> dict[str, AttachedContext]:
    """Index each result's attached context by chunk_id.

    `final` is NOT returned: `stitch.assemble` is a pure order-preserving map, so the
    result list this step receives is the result list it leaves behind. An earlier
    version merged cards and had to hand back a shortened list; that silently deleted
    scored results, and undoing it is what makes this a lookup rather than a transform.
    """
    return {
        item.chunk.chunk_id: AttachedContext(relation=item.relation, parts=item.parts)
        for item in stitch.assemble(final, articles)
        if item.is_stitched
    }


async def _stitching_context(final: list[RankedChunk], timed_async, timed_sync
                             ) -> dict[str, AttachedContext]:
    """The attached context for these results, or {} if anything goes wrong.

    The timing helpers are passed in because they close over `run_from_candidates`'s
    `timings` list. Reaching for them by name from module scope raises NameError, which
    this function's own guard would swallow — shipping the whole feature dead behind a
    green suite. `test_the_runner_attaches_context_end_to_end` is what stops that.

    Guarded, unlike the rest of the pipeline: by the time this runs, HyDE, embedding,
    retrieval, reranking and quota capping have all succeeded and nothing has been
    streamed yet. Letting an exception reach `_timed_sync` would raise
    PipelineExecutionError("stitch"), which the SSE layer reports as a ranking failure —
    discarding a complete, paid-for result set because a presentation flourish failed.

    The ASSEMBLY is inside the guard, not just the lookup: the lookup already degrades to
    {} on its own, so a guard around it alone would protect the half that needs it least.

    `record_recovery`, never `record`: `record` raises under DegradationPolicy.RAISE, and
    this call sits inside an except block, so it would escape the guard entirely.
    """
    try:
        articles = await timed_async(
            "fetch_context", fetch_context.articles(stitch.articles_needed(final)),
        )
        context = timed_sync("stitch", lambda: _apply_stitching(final, articles))
    except Exception as exc:
        logger.warning("stitching failed (%s); results stay unattached",
                       exc.__class__.__name__)
        degradation.record_recovery(
            "stitch", type(exc).__name__, "results_unstitched",
            scope="summa", details={"message": str(exc)[:300]},
        )
        return {}
    _trace_attachments(final, context)
    return context


@stage_trace.guarded
def _trace_attachments(final: list[RankedChunk], context: dict[str, AttachedContext]) -> None:
    trace = stage_trace.current()
    if trace is None:
        return
    for chunk in final:
        attached = context.get(chunk.chunk_id)
        if attached is not None:
            trace.attach("attach_context", chunk.chunk_id, chunk.collection,
                         attached.relation, attached.parts)


@stage_trace.guarded
def _trace_display(final: list[RankedChunk]) -> None:
    trace = stage_trace.current()
    if trace is not None:
        trace.narrow("display", final, final, reason="not_displayed")


@stage_trace.guarded
def _trace_result_shaping(
    ranked: list[RankedChunk], deduped: list[RankedChunk], guaranteed: list[RankedChunk],
    capped: list[RankedChunk], final: list[RankedChunk], quota: int | None,
    arranged: bool = False,
) -> None:
    """The run-wide stages after dedup: the guarantee, the quota cap, the floor. With no
    quota, one stage instead of the first two: the second ranking call's list
    (`second_call`), or the site's choice (`site_choice`)."""
    trace = stage_trace.current()
    if trace is None:
        return
    if arranged:
        trace.narrow("second_call", deduped, capped, reason="not_chosen")
    elif quota is None:
        trace.narrow("site_choice", deduped, capped, reason="site_choice")
    else:
        trace.narrow("collection_guarantee", deduped, guaranteed,
                     reason="not_guaranteed", added_reason="collection_guarantee")
        trace.narrow("quota_cap", guaranteed, capped, reason="quota_cap", cutoff=quota)
    if final is not capped:
        # The floor reads the whole scored list, not the capped one, and its picks were
        # already dropped upstream: it records only what it puts back, as `added`
        # (an exception to "one event per passage received", documented in the
        # contracts doc).
        stage = trace.open("min_floor", info={"read": len(ranked)})
        floor_in = {c.chunk_id: n for n, c in enumerate(ranked, 1)}
        for rank, chunk in enumerate(final, 1):
            score, source = stage_trace.score_of(chunk)
            stage.decisions.append(stage_trace.TracedDecision(
                chunk.chunk_id, "added", chunk.collection,
                input_rank=floor_in.get(chunk.chunk_id), output_rank=rank,
                score=score, score_source=source, reason="minimum_floor",
            ))


async def run_from_candidates(
    config: PipelineConfig,
    candidates: dict[str, list[ChunkCandidate]],
    query: str,
    collections: list[str],
    quota: int,
    degradation_policy: degradation.DegradationPolicy = degradation.DegradationPolicy.ALLOW,
    trace: stage_trace.StageTrace | None = None,
) -> PipelineResult:
    """Run only the pipeline-specific rerank and result-shaping stages.

    Evaluation uses this with a shared, captured candidate pool so reranker variants
    transform identical upstream evidence. Candidates are copied because downstream
    stages may mutate their objects. `trace` records each narrowing (`trace.py`).
    """
    if getattr(config, "citation", None) is not None:
        raise ValueError(f"{config.name}: citation arms run through runner.run (#728)")
    token = stage_trace.activate(trace)
    try:
        return await _run_from_candidates(
            config, candidates, query, collections, quota, degradation_policy,
        )
    finally:
        stage_trace.deactivate(token)


async def _run_from_candidates(
    config: PipelineConfig,
    candidates: dict[str, list[ChunkCandidate]],
    query: str,
    collections: list[str],
    quota: int,
    degradation_policy: degradation.DegradationPolicy,
) -> PipelineResult:
    tracker = CostTracker()
    rerank_cohere.begin_throttle_accounting()
    degradation.begin_degradation_accounting(degradation_policy)
    timings: list[StepTiming] = []
    t_total = time.perf_counter()
    candidates = copy.deepcopy(candidates)

    async def timed_async(step: str, coro):
        t0 = time.perf_counter()
        result = await coro
        timings.append(StepTiming(step=step, duration_s=time.perf_counter() - t0))
        return result

    def timed_sync(step: str, fn):
        t0 = time.perf_counter()
        result = fn()
        timings.append(StepTiming(step=step, duration_s=time.perf_counter() - t0))
        return result

    ranked, all_scored = await timed_async(
        "rerank", rerank.run(config.rerank, candidates, query, quota, tracker),
    )
    deduped = await timed_async("dedup", dedup.run(ranked))
    guaranteed = timed_sync(
        "collection_guarantee",
        lambda: collection_guarantee.run(deduped, all_scored, collections),
    )
    final = capped = timed_sync("quota_cap", lambda: quota_cap.run(guaranteed, quota))
    if not final and ranked:
        final = timed_sync("min_floor", lambda: min_floor.run(ranked, quota))
    _trace_result_shaping(ranked, deduped, guaranteed, capped, final, quota)
    _trace_display(final)

    return _result(config, final, timings, tracker, time.perf_counter() - t_total)


def _result(
    config: PipelineConfig, chunks: list[RankedChunk], timings: list[StepTiming],
    tracker: CostTracker, total_duration_s: float,
) -> PipelineResult:
    """What a live run and a replay report alike, including the rules for whether the run
    counts as evidence of quality or latency."""
    throttle_wait = rerank_cohere.throttle_wait_seconds()
    degraded = degradation.degradations()
    return PipelineResult(
        pipeline=config.name,
        chunks=chunks,
        step_timings=timings,
        total_duration_s=total_duration_s,
        cost_breakdown=tracker.breakdown(),
        total_cost=tracker.total_cost(),
        cost_eligible=tracker.cost_eligible,
        rerank_contract_version=rerank.contract_version(config.rerank),
        throttle_wait_s=throttle_wait,
        degradations=degraded,
        degradation_events=degradation.event_dicts(),
        recovery_events=degradation.recovery_event_dicts(),
        quality_eligible=not bool(degraded),
        latency_eligible=not bool(degraded) and throttle_wait <= 1.0,
    )


@stage_trace.guarded
def _trace_hyde(config: PipelineConfig, collections: list[str], hyde_vecs: dict) -> None:
    """HyDE writes passages no corpus holds, so its stage names no passage: it records
    how many vectors each collection got, and parents the HyDE retrieval paths."""
    trace = stage_trace.current()
    if trace is None or not config.retrieval.hyde:
        return
    for col in collections:
        trace.open("hyde", collection=col, parents=(),
                   info={"vectors": len(hyde_vecs.get(col, []))})


@stage_trace.guarded
def _trace_keyword(fts_raw: dict[str, list[dict]]) -> None:
    trace = stage_trace.current()
    if trace is None:
        return
    for col, rows in fts_raw.items():
        trace.ranked("retrieve:fts", rows, collection=col, parents=(), path="fts",
                     path_label="fts")


@stage_trace.guarded
def _trace_fusion(
    vec_raw: dict, fts_raw: dict[str, list[dict]],
    merged: dict[str, list[ChunkCandidate]], top_n: int,
) -> None:
    """Per collection, every passage any path returned: kept with its fused rank, or
    dropped below the fusion cutoff (`top_n`, plus each path's top three)."""
    trace = stage_trace.current()
    if trace is None:
        return
    # In the order fusion produced its collections; one with paths but no output last.
    for col in dict.fromkeys([*merged, *vec_raw, *fts_raw]):
        path_rows = [p.rows for p in vec_raw.get(col, [])] + [fts_raw.get(col, [])]
        # The input is every passage any path returned, ordered by its best rank on any
        # path (stable, so a tie keeps path order).
        best: dict[str, int] = {}
        for one_path in path_rows:
            for rank, row in enumerate(one_path, 1):
                best[str(row["id"])] = min(best.get(str(row["id"]), rank), rank)
        ordered = sorted((row for one_path in path_rows for row in one_path),
                         key=lambda row: best[str(row["id"])])
        rows, seen = [], set()  # once each, at its best rank: input ranks are 1..n
        for row in ordered:
            if str(row["id"]) not in seen:
                seen.add(str(row["id"]))
                rows.append(row)
        parents = trace.stage_ids("retrieve:", col)
        failed = sum(1 for s in trace.stages if s.stage_id in parents and "failed" in s.info)
        trace.narrow("fuse", rows, merged.get(col, []), reason="fusion_cutoff",
                     collection=col, parents=parents, cutoff=top_n,
                     info={"paths": len(parents) - failed})


@stage_trace.guarded
def _trace_eligibility(
    before: dict[str, list[ChunkCandidate]], after: dict[str, list[ChunkCandidate]],
) -> None:
    trace = stage_trace.current()
    if trace is None:
        return
    reasons = trace.pending_reasons("eligibility")
    for col, chunks in before.items():
        trace.narrow("eligibility", chunks, after.get(col, []), reason="not_in_corpus",
                     collection=col, reasons=reasons)


@dataclasses.dataclass
class Retrieved:
    """One search's retrieval, as evaluation captures and replays it (`run`'s
    `retrieved` / `on_retrieved`): the candidates after the corpus lookup and before it,
    retrieval's step timings, the degradations and recoveries it recorded, what it
    cost, and, when the run was traced, its stages (`trace.TracedStage`)."""

    merged: dict[str, list[ChunkCandidate]]
    pre_enrichment: dict[str, list[ChunkCandidate]]
    timings: list[StepTiming]
    degradation_events: list[dict]
    recovery_events: list[dict]
    cost_breakdown: dict[str, float]
    trace_stages: list[stage_trace.TracedStage] = dataclasses.field(default_factory=list)

    def to_json(self) -> dict:
        def pools(p: dict[str, list[ChunkCandidate]]) -> dict:
            return {col: [dataclasses.asdict(c) for c in cs] for col, cs in p.items()}
        return {
            "merged": pools(self.merged), "pre_enrichment": pools(self.pre_enrichment),
            "timings": [dataclasses.asdict(t) for t in self.timings],
            "degradation_events": self.degradation_events, "recovery_events": self.recovery_events,
            "cost_breakdown": self.cost_breakdown,
            "trace_stages": [dataclasses.asdict(s) for s in self.trace_stages],
        }

    @classmethod
    def from_json(cls, value: dict) -> Retrieved:
        def pools(p: dict) -> dict[str, list[ChunkCandidate]]:
            return {col: [ChunkCandidate(**c) for c in cs] for col, cs in p.items()}
        return cls(
            merged=pools(value["merged"]), pre_enrichment=pools(value["pre_enrichment"]),
            timings=[StepTiming(**t) for t in value["timings"]],
            degradation_events=list(value["degradation_events"]),
            recovery_events=list(value["recovery_events"]),
            cost_breakdown=dict(value["cost_breakdown"]),
            trace_stages=[stage_trace.TracedStage.from_json(s) for s in value["trace_stages"]],
        )


def _capture_retrieved(
    merged: dict[str, list[ChunkCandidate]], pre_enrichment: dict[str, list[ChunkCandidate]],
    timings: list[StepTiming], tracker: CostTracker,
) -> Retrieved:
    trace = stage_trace.current()
    return Retrieved(
        merged=copy.deepcopy(merged), pre_enrichment=copy.deepcopy(pre_enrichment),
        timings=list(timings), degradation_events=degradation.event_dicts(),
        recovery_events=degradation.recovery_event_dicts(), cost_breakdown=tracker.breakdown(),
        trace_stages=copy.deepcopy(trace.stages) if trace is not None else [],
    )


def _replay_retrieved(
    retrieved: Retrieved, timings: list[StepTiming],
) -> tuple[dict[str, list[ChunkCandidate]], dict[str, list[ChunkCandidate]]]:
    """Put a capture back where a fresh retrieval would have left the run: its timings,
    its degradations and recoveries (so outcomes and eligibility match), its traced
    stages. Its cost is not recorded again: nothing was bought."""
    timings.extend(retrieved.timings)
    degradation.restore(retrieved.degradation_events, retrieved.recovery_events)
    trace = stage_trace.current()
    if trace is not None:
        trace.adopt(copy.deepcopy(retrieved.trace_stages))
    return copy.deepcopy(retrieved.merged), copy.deepcopy(retrieved.pre_enrichment)


def hyde_overrides(retrieval: RetrievalConfig) -> dict[str, str]:
    """HyDE model overrides a pipeline pins, as `hyde_s25.run` keyword arguments.

    Only the ones actually set, so a production-default pipeline calls HyDE exactly
    as before and the settings stay the single source of its defaults.
    """
    pinned = {
        "passage_model": retrieval.hyde_luna_model,
        "genre_model": retrieval.hyde_genre_luna_model,
    }
    return {key: value for key, value in pinned.items() if value is not None}


async def run(
    config: PipelineConfig,
    query: str,
    collections: list[str],
    quota: int | None,
    user_id: str | None = None,
    degradation_policy: degradation.DegradationPolicy = degradation.DegradationPolicy.ALLOW,
    search_plan: SearchPlan | None = None,
    cost_tracker: CostTracker | None = None,
    trace: stage_trace.StageTrace | None = None,
    retrieved: Retrieved | None = None,
    on_retrieved: Callable[[Retrieved], None] | None = None,
) -> PipelineResult:
    """`cost_tracker` lets the caller keep what the run spent even if the run is
    cancelled mid-way (a client leaving during ranking); a fresh one otherwise.

    `trace` records what each narrowing did to each passage, for evaluation
    (`trace.py`). None, as every live search passes, records nothing and changes
    nothing.

    `retrieved` and `on_retrieved` are for evaluation only (`theoeval.live`), and live
    search passes neither. `on_retrieved` receives what retrieval produced, before
    reranking. A run given `retrieved` skips retrieval, makes none of its provider calls,
    and reranks that capture exactly as a fresh run would rerank its own, except that a
    replay names no passages (`PipelineConfig.naming`): a capture does not hold them."""
    token = stage_trace.activate(trace)
    try:
        return await _run(
            config, query, collections, quota, user_id, degradation_policy,
            search_plan, cost_tracker, retrieved, on_retrieved,
        )
    finally:
        stage_trace.deactivate(token)


async def _run(
    config: PipelineConfig,
    query: str,
    collections: list[str],
    quota: int | None,
    user_id: str | None,
    degradation_policy: degradation.DegradationPolicy,
    search_plan: SearchPlan | None,
    cost_tracker: CostTracker | None,
    retrieved: Retrieved | None = None,
    on_retrieved: Callable[[Retrieved], None] | None = None,
) -> PipelineResult:
    if search_plan is not None:
        collections = list(search_plan.collections)
        quota = search_plan.step_quota
    if quota is None:
        raise ValueError("a run without a quota needs a search plan that lets the site choose")
    site_chooses = search_plan is not None and search_plan.site_chooses
    # Set only for a search in another Bible than the default, whose calls stay as they were.
    in_translation = (
        {"translation": search_plan.translation}
        if search_plan is not None and search_plan.translation != BIBLE_TRANSLATION else {}
    )
    tracker = cost_tracker if cost_tracker is not None else CostTracker()
    # Fresh throttle accounting per run so waits are attributed to this pipeline.
    rerank_cohere.begin_throttle_accounting()
    degradation.begin_degradation_accounting(degradation_policy)
    timings: list[StepTiming] = []
    t_total = time.perf_counter()

    def _timed_sync(step: str, fn_lambda):
        t0 = time.perf_counter()
        try:
            result = fn_lambda()
        except Exception as exc:
            raise PipelineExecutionError(
                step, tracker.breakdown(), tracker.cost_eligible,
            ) from exc
        timings.append(StepTiming(step=step, duration_s=time.perf_counter() - t0))
        return result

    async def _timed_async(step: str, coro):
        t0 = time.perf_counter()
        try:
            result = await coro
        except Exception as exc:
            raise PipelineExecutionError(
                step, tracker.breakdown(), tracker.cost_eligible,
            ) from exc
        timings.append(StepTiming(step=step, duration_s=time.perf_counter() - t0))
        return result

    async def _retrieve() -> tuple[dict[str, list[ChunkCandidate]], dict[str, list[ChunkCandidate]]]:
        """Embed, HyDE, both searches, fusion and the corpus lookup: everything a
        retrieval capture holds (`Retrieved`)."""
        hyde_module = hyde_s25 if config.retrieval.hyde else hyde_none
        focused_bible_hyde = bool(
            search_plan is not None
            and search_plan.one_collection_in_depth
            and collections == ["bible"]
            and config.retrieval.hyde
        )

        k, top_n = _pool_sizes(config, quota)
        # Genre and issuer scopes (5.1a); None when nothing is narrowed, so retrieval runs
        # as it did before scopes existed.
        scopes = (
            {scope.collection: scope for scope in search_plan.scopes}
            if search_plan is not None and search_plan.scopes
            else None
        )
        # Keyword search needs only the question, so it runs alongside embed, HyDE and
        # vector retrieval rather than after them, and is awaited where RRF needs it. Its
        # StepTiming is its own run time. If an earlier step fails (or the run is
        # cancelled), the finally below cancels it, so no query is left running.
        if config.retrieval.hyde:
            progress.report("planned", lambda: {"samples": hyde_s25.sample_counts(
                collections, all_bible_genres=focused_bible_hyde, scopes=scopes)})
        fts_task: asyncio.Task | None = None
        if config.retrieval.fts:
            async def _keyword_search() -> tuple[dict, float]:
                t0 = time.perf_counter()
                found = await retrieve_fts.run(
                    query, collections, quota, user_id, k=k, mode=config.retrieval.fts_mode,
                    scopes=scopes, **in_translation,
                )
                progress.report("keyword")
                return found, time.perf_counter() - t0

            fts_task = asyncio.create_task(_keyword_search())
        try:
            # The path-subset arms can turn the direct-vector path off; production never does.
            query_vec = (await _timed_async("embed", embed.run(query, tracker))
                         if config.retrieval.query else None)
            if names is not None and query_vec is not None:
                names.give_vector(query_vec)
            overrides = hyde_overrides(config.retrieval) if config.retrieval.hyde else {}
            hyde_call = (
                hyde_s25.run(query, collections, tracker, all_bible_genres=True, **overrides)
                if focused_bible_hyde
                else hyde_module.run(query, collections, tracker, scopes=scopes, **overrides)
            )
            hyde_vecs = await _timed_async("hyde", hyde_call)
            _trace_hyde(config, collections, hyde_vecs)
            vec_raw   = await _timed_async("retrieve_vector", retrieve_vector.run(
                query_vec, hyde_vecs, collections, quota, user_id, k=k,
                scopes=scopes,
                oversampling=config.retrieval.qdrant_oversampling,
                rescore=config.retrieval.qdrant_rescore,
                **({} if config.retrieval.query else {"query_path": False}),
            ))
            if in_translation:
                vec_raw = await _timed_async(
                    "bible_translation", bible_translation.swap_paths(vec_raw))
            if fts_task is not None:
                try:
                    fts_raw, fts_s = await fts_task
                except Exception as exc:
                    raise PipelineExecutionError(
                        "retrieve_fts", tracker.breakdown(), tracker.cost_eligible,
                    ) from exc
                timings.append(StepTiming(step="retrieve_fts", duration_s=fts_s))
                _trace_keyword(fts_raw)
            else:
                # Lexical ablation — dense only. RRF handles a missing path natively.
                fts_raw = {}
        finally:
            if fts_task is not None:
                if not fts_task.done():
                    fts_task.cancel()
                    await asyncio.wait({fts_task})
                if not fts_task.cancelled():
                    # Retrieves a failure an earlier step's exception superseded, so
                    # asyncio does not log it as never retrieved.
                    fts_task.exception()
        merged    = _timed_sync("rrf", lambda: rrf.run(
            vec_raw, fts_raw, quota, top_n=top_n, k=config.retrieval.rrf_k,
        ))
        _trace_fusion(vec_raw, fts_raw, merged, top_n)
        pre_enrichment = {col: list(chunks) for col, chunks in merged.items()}
        merged    = await _timed_async("fetch_positions", fetch_positions.run(merged))
        _trace_eligibility(pre_enrichment, merged)
        # What Cohere is about to read, which is fewer than were found when they are long.
        progress.report("found", lambda: {"collections": {
            col: progress.found_by(vec_raw.get(col, []), fts_raw.get(col, []),
                                   rerank_cohere.packed(query, merged.get(col, []))[0])
            for col in collections}})
        return merged, pre_enrichment

    two_calls = config.two_calls if site_chooses else None
    # Asked for before anything else, so the search waits for the answer as little as it can.
    names = (
        named_passages.start(config.naming, query, collections, search_plan.scopes or (), tracker,
                             **in_translation)
        if config.naming is not None and site_chooses and search_plan is not None and retrieved is None
        else None
    )
    try:
        citation = getattr(config, "citation", None)  # evaluation only (#728); None in production
        if citation is not None and citation.mode == "alone":
            # Configuration 1: the citations are the only candidates, so nothing is retrieved.
            merged, pre_enrichment = {}, {}
        elif retrieved is not None:
            merged, pre_enrichment = _replay_retrieved(retrieved, timings)
        else:
            merged, pre_enrichment = await _retrieve()
            if on_retrieved is not None:
                on_retrieved(_capture_retrieved(merged, pre_enrichment, timings, tracker))
        citation_hook = None
        if citation is not None:
            from app.rag.steps import citation_retrieval

            merged, citation_hook = await _timed_async("citations", citation_retrieval.apply(
                citation, merged, query=query, collections=collections,
                top_n=_pool_sizes(config, quota)[1], rrf_k=config.retrieval.rrf_k,
                cost_tracker=tracker,
                scopes=({scope.collection: scope for scope in search_plan.scopes}
                        if search_plan is not None and search_plan.scopes else None),
                found_by_retrieval=citation_retrieval.retrieved_ids(pre_enrichment),
            ))
        hook_kw = {} if citation_hook is None else {"citations": citation_hook}
        if two_calls is not None:
            hook_kw["two_calls"] = two_calls
        if names is not None:
            hook_kw["names"] = names
        terminal_budget = (
            search_plan.terminal_candidate_budget
            if search_plan is not None and search_plan.focused
            else None
        )
        rerank_coro = (
            rerank.run(
                config.rerank, merged, query, quota, tracker,
                terminal_candidate_budget=terminal_budget, **hook_kw,
            )
            if terminal_budget is not None
            else rerank.run(config.rerank, merged, query, quota, tracker, **hook_kw)
        )
        ranked, all_scored = await _timed_async("rerank", rerank_coro)
    finally:
        if names is not None:
            names.close()
    if names is not None:
        timings.extend(names.timings)
    dedup_coro = (
        dedup.run(
            ranked, per_source_cap=search_plan.max_passages_per_source, focused=True,
        )
        if search_plan is not None and search_plan.focused
        # No limit per work when the site picks: only near-duplicates are merged.
        else dedup.run(ranked, per_source_cap=max(1, len(ranked)))
        if site_chooses
        else dedup.run(ranked)
    )
    deduped = await _timed_async("dedup", dedup_coro)
    arranged = None
    if two_calls is not None:
        arranged = await _timed_async("arrange", arrange.run(
            deduped, query, collections, two_calls, tracker))
    if arranged is not None:
        final = guaranteed = capped = arranged
    elif site_chooses:
        final = guaranteed = capped = _timed_sync(
            "site_choice", lambda: site_choice.run(deduped, collections))
    else:
        guaranteed = _timed_sync("collection_guarantee", lambda: collection_guarantee.run(deduped, all_scored, collections))
        final = capped = _timed_sync("quota_cap", lambda: quota_cap.run(guaranteed, quota))

    # Last-resort floor: if scoring excluded everything, surface best-effort
    # candidates rather than returning a silent "no results" (see min_floor).
    used_minimum_floor = False
    if not final and ranked:
        final = _timed_sync("min_floor", lambda: min_floor.run(
            ranked, quota,
            focused=search_plan is not None and search_plan.one_collection_in_depth,
        ))
        used_minimum_floor = bool(final)
    _trace_result_shaping(ranked, deduped, guaranteed, capped, final,
                          None if site_chooses else quota, arranged is not None)

    # Attach the passage that completes each Summa result. AFTER quota_cap on purpose:
    # this is presentation attached to a result, not a result itself, so it must never
    # consume a slot the user's quota would give to a different passage. One batched
    # query, and none at all for the majority of searches, which return no Summa
    # objection or reply.
    context = await _stitching_context(final, _timed_async, _timed_sync)
    _trace_display(final)

    result = _result(config, final, timings, tracker, time.perf_counter() - t_total)
    outcome, collection_outcomes = _classify_outcomes(
        collections=collections,
        pre_enrichment=pre_enrichment,
        candidates=merged,
        ranked_count=len(ranked),
        ranked_collections={chunk.collection for chunk in ranked},
        final_collections={chunk.collection for chunk in final},
        events=result.degradation_events,
    )
    if result.degradations:
        logger.warning(
            "pipeline_runner: pipeline=%s DEGRADED %s — rerank did not fully run; "
            "this result is not comparable with a healthy one",
            config.name, result.degradations,
        )
    logger.info(
        "pipeline_runner: pipeline=%s mode=%s duration=%.2fs (throttle %.2fs) "
        "cost=$%.6f chunks=%d recoveries=%d degraded=%s",
        config.name, config.rerank.mode, result.total_duration_s, result.throttle_wait_s,
        result.total_cost, len(final), len(result.recovery_events), bool(result.degradations),
    )
    for event in result.recovery_events:
        logger.info(
            "pipeline_recovery: pipeline=%s stage=%s scope=%s reason=%s "
            "action=%s details=%s",
            config.name,
            event.get("stage"),
            event.get("scope"),
            event.get("reason"),
            event.get("action"),
            event.get("details"),
        )

    return dataclasses.replace(
        result,
        outcome=outcome,
        collection_outcomes=collection_outcomes,
        context=context,
        delivery_outcome=_delivery_outcome(
            len(final), None if site_chooses else quota, used_minimum_floor),
        used_minimum_floor=used_minimum_floor,
        **({} if arranged is None else {"rerank_contract_version": arrange.CONTRACT_VERSION}),
    )
