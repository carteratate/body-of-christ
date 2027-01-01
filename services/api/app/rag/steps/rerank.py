"""Rerank dispatcher: composes Cohere and/or an LLM reranker per pipeline config.

Two modes, selected by whether a pipeline adds an LLM after Cohere:

- `cohere_only`  — Cohere per collection, keep top `quota`. Terminal.
- `both`         — Cohere per collection keeping `quota + extra`, merged and trimmed
                   to a global cap, then ONE listwise LLM call over the whole pool.

Evaluation's Fastlane arms add two routes without Cohere, `fusion_only` and
`listwise_only`, which only `FastlaneRerankConfig` selects (see it).

`both` returns two lists. The second is every Cohere-scored candidate, which
`collection_guarantee` needs: it injects a result for any selected collection missing
after dedup, and a collection whose candidates all fell below the keep floor
contributes nothing to the listwise pool. Handing the guarantee only the pool would
silently disable it for exactly the weak collections it exists to protect.
"""
from __future__ import annotations

import dataclasses
import logging
import time
from dataclasses import dataclass
from typing import Any

from app.config import settings
from app.rag import progress
from app.rag.pipelines import trace as stage_trace
from app.rag.steps import arrange, budget, named_passages, rerank_cohere
from app.rag.steps.cost_tracker import CostTracker
from app.rag.steps.llm_rerank import listwise
from app.rag.steps.llm_rerank.openai_provider import PROVIDER as LUNA_PROVIDER
from app.rag.steps.llm_rerank.openai_provider import REASONING_EFFORTS as LUNA_REASONING_EFFORTS
from app.rag.steps.rerank_haiku import PROVIDER as HAIKU_PROVIDER
from app.rag.steps.types import ChunkCandidate, RankedChunk

logger = logging.getLogger(__name__)

# Pipeline names remain stable API, but earlier runs are a different methodology and
# must be segmented in evaluation/reporting.
#   v1 -> v2 (2026-08-20): PASSAGE ROLE. Both LLM rerank prompts now tell the model
#   that an 'Objection N' unit label marks a position the author states in order to
#   REFUTE, and both LLM inputs now carry that label (`llm_card` for listwise, and
#   the since-removed pointwise reranker's passage record). Objections are 39.3% of
#   the Summa, so this deliberately changes their scoring and v1/v2 quality numbers
#   are NOT comparable.
#   v2 -> v3 (2026-11-12): REJECTED VOICE (corpus cleanup 2.4d). A card whose passage
#   has `voice = "rejected"` carries a "Rejected position (...)" line, and the system
#   prompt gains one instruction when any card does. Byte-identical without one, and
#   no live passage has the field before the Phase 4 apply, so v2 and v3 scores agree
#   until then; afterwards they are not comparable.
#   v3 -> v4 (2026-12-09): CONDEMNED VOICE (5.6a). A card whose passage has
#   `voice = "condemned"` carries a "Condemned writer's document (...)" line, and the
#   system prompt gains its instruction when any card does. Byte-identical without one,
#   so v3 and v4 agree until the first condemned passage is published.
LLM_RERANK_CONTRACT_VERSION = "structured-positional-v4-condemned-voice"

# Cohere has no prompt, but `rerank_docs.cohere_document` now injects the unit label
# into the document text, so its INPUT changed on the same date. A `cohere_only`
# pipeline therefore needs its own segmentation marker: without one, pre- and
# post-change `hyde_cohere` runs record `None` alike and silently pool into one
# comparison. The two versions are tracked separately because the changes are
# independent — a future prompt-only edit must not imply Cohere's input moved.
# v3 (2026-11-12): the rejected-voice line joins the document, as on the listwise card.
# v4 (2026-12-09): the condemned-voice line joins the document likewise (5.6a).
COHERE_RERANK_CONTRACT_VERSION = "cohere-doc-v4-condemned-voice"
# A Fastlane arm that ends at fusion (`FastlaneRerankConfig`, evaluation only): results
# in RRF order, nothing scored. v1 (2026-12-20).
FUSION_ORDER_CONTRACT_VERSION = "rrf-order-v1"


def contract_version(config: "RerankConfig") -> str | None:
    """Return the evaluation methodology version for a rerank configuration.

    `both` reports the LLM version: it is the terminal reranker and the stronger
    statement, and a `both` run whose LLM contract matches necessarily has the
    matching Cohere document contract too (they moved together).
    """
    if config.llm_provider is not None:
        return LLM_RERANK_CONTRACT_VERSION
    if config.use_cohere:
        return COHERE_RERANK_CONTRACT_VERSION
    return FUSION_ORDER_CONTRACT_VERSION if config.mode == "fusion_only" else None

# Each provider instance is owned by the module that owns its client, so there is
# exactly one client per API and one place it is initialised. See
# rerank_haiku._HaikuClientProvider for why Haiku's lives outside llm_rerank/.
PROVIDERS = {
    HAIKU_PROVIDER.name: HAIKU_PROVIDER,
    LUNA_PROVIDER.name: LUNA_PROVIDER,
}


@dataclass(frozen=True)
class RerankConfig:
    """Which rerankers a pipeline runs.

    Cohere always runs in a `RerankConfig` (evaluation's `FastlaneRerankConfig`
    subclass is the one exception). An LLM alone (the pointwise `llm_only` mode) was removed in
    October 2026; `use_cohere=False` is rejected at construction rather than
    silently returning raw RRF order as if it had been scored.
    """

    use_cohere: bool
    llm_provider: str | None
    # Evaluation-arm overrides for the Luna reranker. None means the production
    # default (`settings.rerank_luna_model`, `openai_provider.REASONING_EFFORT`).
    # On the config rather than read from settings so `dataclasses.asdict` puts
    # them in the methodology fingerprint and arms stay segmentable.
    llm_model: str | None = None
    llm_reasoning_effort: str | None = None
    # How many candidates per collection reach the terminal listwise call in `both`
    # mode (issue #235; production sets it). None keeps the pre-#235 quota-based keep
    # (`cohere_keep_extra`) and fixed global cap (`llm_pool_global_cap`). A focused
    # plan's terminal_candidate_budget still takes precedence.
    terminal_seats: budget.TerminalSeats | None = None

    def __post_init__(self) -> None:
        if not self.use_cohere:
            raise ValueError(
                "RerankConfig must enable Cohere: pipelines run Cohere alone or "
                "Cohere followed by one listwise LLM call."
            )
        self._check_llm()

    def _check_llm(self) -> None:
        if self.llm_provider is not None and self.llm_provider not in PROVIDERS:
            raise ValueError(
                f"Unknown llm_provider {self.llm_provider!r}. "
                f"Valid: {sorted(PROVIDERS)}"
            )
        overridden = self.llm_model is not None or self.llm_reasoning_effort is not None
        if overridden and self.llm_provider != LUNA_PROVIDER.name:
            raise ValueError(
                "llm_model / llm_reasoning_effort overrides are only supported for "
                f"the {LUNA_PROVIDER.name!r} provider, got {self.llm_provider!r}."
            )
        if (
            self.llm_reasoning_effort is not None
            and self.llm_reasoning_effort not in LUNA_REASONING_EFFORTS
        ):
            raise ValueError(
                f"Unknown llm_reasoning_effort {self.llm_reasoning_effort!r}. "
                f"Valid: {sorted(LUNA_REASONING_EFFORTS)}"
            )

        if self.terminal_seats is not None and not self.llm_provider:
            raise ValueError(
                "terminal_seats only applies when both Cohere and an LLM reranker run."
            )

    def provider(self):
        """The configured LLM provider, with any evaluation-arm overrides applied."""
        base = PROVIDERS[self.llm_provider]
        if self.llm_provider == LUNA_PROVIDER.name:
            return base.with_overrides(self.llm_model, self.llm_reasoning_effort)
        return base

    @property
    def mode(self) -> str:
        return "both" if self.llm_provider else "cohere_only"


@dataclass(frozen=True)
class FastlaneRerankConfig(RerankConfig):
    """Evaluation only (#690): a `RerankConfig` that may leave Cohere out.

    Production's rule that Cohere always runs stays on `RerankConfig`; the Fastlane
    arms that switch it off (`registry.FASTLANE_ARMS`, never `PIPELINES`) opt in by
    using this class. Without Cohere a run takes one of two routes:

    - `fusion_only` (no LLM either): every fused candidate, in RRF order, is a result
      (`include=True`, score = the RRF score, `score_source` "rrf"); dedup, the source
      caps and the quota cap shape it as they shape any ranking.
    - `listwise_only`: each collection seats its first `terminal_seats.per_collection`
      candidates in RRF order, with no score floor (an RRF score is no relevance
      measurement to hold one against), and the one listwise call ranks them. A focused
      plan's terminal budget sets the seats instead, as it does for `both`.

    Both routes score with RRF (at most about 0.15), below `guarantee_min_score`, so the
    collection guarantee never fires on them; it has nothing to do, since every passage
    is `include=True` and each collection with candidates reaches dedup.

    A Fastlane arm WITH Cohere uses plain `RerankConfig`, so the arm that turns every
    stage on is production's own configuration.
    """

    def __post_init__(self) -> None:
        if self.use_cohere:
            raise ValueError("FastlaneRerankConfig is for arms without Cohere; "
                             "use RerankConfig for one with it")
        if self.llm_provider is not None and self.terminal_seats is None:
            raise ValueError("an LLM-only arm needs terminal_seats: it has no Cohere "
                             "keep to size its listwise pool")
        self._check_llm()

    @property
    def mode(self) -> str:
        return "listwise_only" if self.llm_provider else "fusion_only"


def _llm_pool_from(
    per_collection: dict[str, list[RankedChunk]], quota: int,
    terminal_candidate_budget: int | None = None,
    config: RerankConfig | None = None,
) -> list[RankedChunk]:
    """Build the terminal pool above the keep floor, then trim globally.

    Standard searches keep quota plus the configured slack. A focused plan supplies
    its explicit terminal budget, which becomes both the per-collection keep and the
    global cap. Focused mode has one collection by contract. A pipeline's
    `terminal_seats` rule (production's, since #235) sets the keep from the number of collections with Cohere
    candidates (below-floor ones included, though they seat only one) and makes the
    cap seats x those collections, so it never trims.

    The returned pool is sorted globally by score. That matters because it is also
    what `listwise.rerank_pool` returns on any failure, and `dedup`, `quota_cap` and
    `min_floor` all document that their input is score-sorted descending — building
    it collection-by-collection would hand them a list grouped by collection, and
    each would then keep the wrong chunks without any error.
    """
    seats = config.terminal_seats if config is not None else None
    active = sum(1 for ranked in per_collection.values() if ranked)
    if terminal_candidate_budget is not None:
        keep = terminal_candidate_budget
    elif seats is not None:
        keep = seats.per_collection(active)
    else:
        keep = budget.cohere_keep(quota, with_llm=True)
    kept: dict[str, list[RankedChunk]] = {}
    for col, ranked in per_collection.items():
        eligible = [
            r for r in ranked if r.reranker_score >= settings.cohere_keep_score_floor
        ]
        if eligible:
            kept[col] = eligible[:keep]
        elif ranked:
            # Seat the collection's best candidate in the terminal listwise call even
            # below the Cohere keep floor. This lets collection_guarantee operate
            # entirely on terminal-reranker scores rather than injecting a Cohere
            # score into an LLM-scored global ranking.
            kept[col] = ranked[:1]

    cap = terminal_candidate_budget
    if cap is None and seats is not None:
        # Seats x collections: the rule already bounds the pool, so never trim it.
        cap = keep * max(active, 1)
    allocation = budget.llm_pool({c: len(v) for c, v in kept.items()}, cap=cap)
    pool: list[RankedChunk] = []
    for col, n in allocation.items():
        pool.extend(kept[col][:n])
    pool.sort(key=lambda r: r.reranker_score, reverse=True)
    _trace_seats(per_collection, kept, allocation, keep, floor=settings.cohere_keep_score_floor)
    logger.info(
        "rerank: llm pool=%d from %d collection(s) (allocation=%s)",
        len(pool), len(allocation), allocation,
    )
    return pool


@stage_trace.guarded
def _trace_seats(
    per_collection: dict[str, list[RankedChunk]], kept: dict[str, list[RankedChunk]],
    allocation: dict[str, int], keep: int, *, floor: float | None,
) -> None:
    """`seat_trim` per collection: who reached the listwise call, and why the rest did
    not: under the keep floor (`below_keep_floor`; a collection with nothing above it
    still seats its best, `seated_below_floor` in `info`), past the collection's seats
    (`beyond_seats`, cutoff = seats), or cut by the global cap (`global_cap`, cutoff =
    the collection's allocation)."""
    trace = stage_trace.current()
    if trace is None:
        return
    for col, ranked in per_collection.items():
        if not ranked:
            continue
        seated = kept.get(col, [])[:allocation.get(col, 0)]
        kept_ids = {r.chunk_id for r in kept.get(col, [])}
        reasons: dict[str, str] = {}
        for r in ranked:
            if r.chunk_id in kept_ids:
                reasons[r.chunk_id] = "global_cap"
            elif floor is not None and r.reranker_score < floor:
                reasons[r.chunk_id] = "below_keep_floor"
            else:
                reasons[r.chunk_id] = "beyond_seats"
        info: dict = {"seats": keep, "allocation": allocation.get(col, 0)}
        if floor is not None and seated and seated[0].reranker_score < floor:
            info["seated_below_floor"] = seated[0].chunk_id
        stage = trace.narrow("seat_trim", ranked, seated, reason="beyond_seats",
                             collection=col, reasons=reasons, info=info)
        cutoffs = {"beyond_seats": keep, "global_cap": allocation.get(col, 0)}
        stage.decisions[:] = [
            dataclasses.replace(d, cutoff=cutoffs.get(d.reason or ""))
            if d.decision == "dropped" else d
            for d in stage.decisions
        ]


@stage_trace.guarded
def _trace_listwise(pool: list[RankedChunk], ranked: list[RankedChunk]) -> None:
    """One global stage over every seated passage: the listwise order, or, when the
    call failed or its answer broke the contract, the upstream order it kept (the
    model drops nothing; its low scores fall to dedup's include floor)."""
    trace = stage_trace.current()
    if trace is None or not pool:
        return
    trace.narrow(
        "listwise", pool, ranked, reason="", opaque=True,
        parents=tuple(s.stage_id for s in trace.stages if s.stage == "named_passages")
        or tuple(s.stage_id for s in trace.stages if s.stage == "seat_trim"),
        info={"fallback": "upstream_order_used"} if ranked is pool else None,
    )


def _rrf_ranked(candidates: list[ChunkCandidate]) -> list[RankedChunk]:
    """Fused candidates as unscored results, in RRF order (the Fastlane routes)."""
    return [
        RankedChunk(
            chunk_id=c.chunk_id, content=c.content, reference=c.reference,
            collection=c.collection, document_id=c.document_id,
            document_title=c.document_title, author=c.author,
            reranker_score=c.rrf_score, include=True, anchor=c.anchor,
            chapter_key=c.chapter_key, position=c.position, annotation=c.annotation,
            unit_label=c.unit_label, voice=c.voice, score_source="rrf",
        )
        for c in candidates
    ]


def _fusion_only(candidates: dict[str, list[ChunkCandidate]]) -> list[RankedChunk]:
    ranked = [r for chunks in candidates.values() for r in _rrf_ranked(chunks)]
    ranked.sort(key=lambda r: r.reranker_score, reverse=True)
    return ranked


def _listwise_only_pool(
    candidates: dict[str, list[ChunkCandidate]], config: RerankConfig,
    terminal_candidate_budget: int | None,
) -> list[RankedChunk]:
    """Each collection's first seats in RRF order, sorted globally by RRF score."""
    per_collection = {col: _rrf_ranked(chunks) for col, chunks in candidates.items()}
    active = sum(1 for chunks in per_collection.values() if chunks)
    if terminal_candidate_budget is not None:
        keep = terminal_candidate_budget
    else:
        assert config.terminal_seats is not None  # FastlaneRerankConfig checks it
        keep = config.terminal_seats.per_collection(active)
    kept = {col: chunks[:keep] for col, chunks in per_collection.items() if chunks}
    allocation = {col: len(chunks) for col, chunks in kept.items()}
    pool = [r for chunks in kept.values() for r in chunks]
    pool.sort(key=lambda r: r.reranker_score, reverse=True)
    _trace_seats(per_collection, kept, allocation, keep, floor=None)
    return pool


def _all_scored_for_guarantee(
    per_collection: dict[str, list[RankedChunk]],
    llm_ranked: list[RankedChunk],
) -> list[RankedChunk]:
    """Candidates eligible for guarantee, all on the terminal LLM score scale.

    ``_llm_pool_from`` seats at least one candidate from every active collection, so
    there is no need to expose never-pooled Cohere scores to the global guarantee.
    """
    return list(llm_ranked)


async def run(
    config: RerankConfig,
    candidates: dict[str, list[ChunkCandidate]],
    query: str,
    quota: int,
    cost_tracker: CostTracker,
    terminal_candidate_budget: int | None = None,
    citations: Any = None,
    two_calls: arrange.ArrangeConfig | None = None,
    names: named_passages.Names | None = None,
) -> tuple[list[RankedChunk], list[RankedChunk]]:
    """Rerank per `config`.

    Returns `(ranked, all_scored)`. `ranked` drives ordering and dedup; `all_scored`
    is the widest scored set available, for `collection_guarantee`. They are the same
    list except in `both` mode.

    `citations` is evaluation only (`citation_retrieval.RerankHook`, #728): None in
    production, where nothing below changes.

    `two_calls`: the listwise call only rates, with its own prompt and reasoning setting,
    because a second call will pick and order the list (`steps/arrange.py`).

    `names`: passages a model named, which join the listwise pool (`steps/named_passages.py`).
    """
    mode = config.mode

    if mode == "fusion_only":
        ranked = _fusion_only(candidates)
        return ranked, ranked
    if mode == "listwise_only":
        pool = _listwise_only_pool(candidates, config, terminal_candidate_budget)
        provider = config.provider()
        ranked = await listwise.rerank_pool(
            pool, query, cost_tracker, provider, step=f"rerank_listwise_{provider.name}",
        )
        _trace_listwise(pool, ranked)
        return ranked, list(ranked)

    per_collection = await rerank_cohere.run_per_collection(
        candidates, query, quota, cost_tracker,
    )
    if citations is not None:
        per_collection = await citations.after_cohere(per_collection, query, quota, cost_tracker)
    all_scored = [c for chunks in per_collection.values() for c in chunks]
    all_scored.sort(key=lambda r: r.reranker_score, reverse=True)

    if mode == "cohere_only":
        # Return every scored candidate, NOT a quota slice. dedup (cosine + a 2-per
        # -source cap) and quota_cap run downstream and can only shrink the list, so
        # slicing to quota here would structurally under-deliver: measured, 6 scored
        # bible chunks clustered in 2 documents yielded 4 final results unsliced and
        # only 2 when sliced to quota first. quota_cap applies the real per-collection
        # limit after dedup has had candidates to work with.
        return all_scored, all_scored

    # both
    pool = _llm_pool_from(per_collection, quota, terminal_candidate_budget, config)
    if citations is not None:
        pool = citations.seat(pool, per_collection)
    provider = config.provider()
    if two_calls is not None:
        provider = two_calls.rater(provider)
    searched = pool
    progress.report("scored", lambda: {"sent": progress.by_collection(searched)})
    if names is not None:
        pool = await names.join(pool)
    progress.report("pooled", lambda: {
        "total": len(pool), "joined": len(pool) - len(searched)})
    terminal_started = time.perf_counter()
    cost_before_terminal = cost_tracker.total_cost()
    ranked = await listwise.rerank_pool(
        pool, query, cost_tracker, provider, step=f"rerank_listwise_{provider.name}",
        **({} if two_calls is None else {"prompt": arrange.rating_prompt}),
    )
    _trace_listwise(pool, ranked)
    if ranked is pool:
        # The call failed. What Cohere scored stands; nothing has judged the named passages.
        ranked = searched
    progress.report("rated", lambda: {"kept": sum(1 for r in ranked if r.include)})
    if terminal_candidate_budget is not None:
        logger.info(
            "focused terminal rerank: candidates=%d duration_seconds=%.3f cost=$%.6f",
            len(pool),
            time.perf_counter() - terminal_started,
            cost_tracker.total_cost() - cost_before_terminal,
        )
    return ranked, _all_scored_for_guarantee(per_collection, ranked)
