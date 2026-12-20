"""Citation-directed retrieval: EVALUATION ONLY (#728). No live route reaches it.

A model proposes references ("Summa I q.2 a.3") for the question, a deterministic
resolver maps each to corpus passages, and those passages join the search in one of
four ways. Carter's decisions (#728) set them:

| Mode | Configuration | What the resolved passages do |
|---|---|---|
| ``alone`` | 1 | They are the only candidates; ``downstream`` picks the rerankers after them (none, Cohere, the final LLM, both) |
| ``rrf`` | 2a | They vote in rank fusion as one more path (family ``citation``) |
| ``cohere_pool`` | 2b | They enter Cohere's candidate pool directly |
| ``listwise_seats`` | 2c | They get reserved seats in the final listwise pool, past Cohere's cut |

For 2b and 2c ``placement`` says how they get room:

- ``expand``: the existing pool stays whole and they are added to it (2b: one more Cohere
  call scores the ones Cohere has not seen; 2c: the listwise pool grows);
- ``substitute``: a matched budget. 2b puts them at the head of each collection's list, so
  Cohere's one-unit trim drops the existing tail instead; 2c replaces the pool's
  lowest-scored members one for one (never a collection's only seat).

``cap`` is the most citation passages a search admits, in citation order.

Every path keeps search's guards. A passage reaches no stage unless the resolver called
it eligible, its collection is one the search covers, and ``fetch_positions`` (the same
Postgres visibility check every vector candidate passes) finds it searchable. When that
lookup is skipped, citation passages are dropped (``visibility_unchecked``): no Qdrant
filter stands behind them. Rights are search's: an excerpt-only passage stays eligible.

The model call, the resolver and the passage rows sit behind :class:`CitationSource`,
set for a run with :func:`use_source`. Without one a citation arm refuses to run. The
evaluation supplies a fake from fixtures today; the real source (eval2a's proposer and
resolver) plugs in behind the same port.

Tracing: a ``citations`` stage lists the admitted passages in order, and its ``info``
holds every citation's lifecycle (proposed rank and text, outcome and reason, each
resolved passage and what became of it, whether retrieval found it too) and the fields
for judging a fallback policy afterwards (:data:`FALLBACK_THRESHOLDS`, exact-reference
questions apart). A ``citation_inject`` stage records what injection did to a pool. Later
stages trace the passages as they trace any other, by id.
"""
from __future__ import annotations

import contextlib
import contextvars
import dataclasses
import time
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any, Literal, Protocol

from app.config import settings
from app.rag.pipelines import trace as stage_trace
from app.rag.steps import degradation, fetch_positions
from app.rag.steps.cost_tracker import CostTracker
from app.rag.steps.types import ChunkCandidate, RankedChunk

Mode = Literal["alone", "rrf", "cohere_pool", "listwise_seats"]
Downstream = Literal["none", "cohere", "llm", "both"]
Placement = Literal["expand", "substitute"]
Level = Literal["A0", "A1", "A2"]

MODES: tuple[str, ...] = ("alone", "rrf", "cohere_pool", "listwise_seats")
DOWNSTREAMS: tuple[str, ...] = ("none", "cohere", "llm", "both")
PLACEMENTS: tuple[str, ...] = ("expand", "substitute")
LEVELS: tuple[str, ...] = ("A0", "A1", "A2")

# Carter's thresholds (#728, FALLBACK): would a policy "fall back to ordinary retrieval
# below N resolved passages" have fired on this search?
FALLBACK_THRESHOLDS: tuple[int, ...] = (1, 3, 5, 8)

# A passage rejected before any stage sees it, and why (the lifecycle's `status`).
ADMITTED = "admitted"
OVER_CAP = "over_cap"
DUPLICATE = "duplicate"  # an earlier citation already brought it
OUT_OF_SCOPE = "out_of_scope"  # its collection is not one the search covers
NO_ROW = "no_row"  # the source gave no passage row for it
VISIBILITY_UNCHECKED = "visibility_unchecked"


@dataclass(frozen=True)
class CitationConfig:
    """How one evaluation arm uses citations. Validated so that every field means
    something in its mode."""

    mode: Mode
    downstream: Downstream | None = None
    placement: Placement | None = None
    cap: int = 8
    level: Level = "A2"
    proposer_model: str = "luna"

    def __post_init__(self) -> None:
        if self.mode not in MODES:
            raise ValueError(f"unknown citation mode {self.mode!r}; expected one of {MODES}")
        if (self.mode == "alone") != (self.downstream is not None):
            raise ValueError("`downstream` is for mode 'alone' only, and that mode needs it")
        if self.downstream is not None and self.downstream not in DOWNSTREAMS:
            raise ValueError(f"unknown downstream {self.downstream!r}; expected one of {DOWNSTREAMS}")
        if (self.mode in ("cohere_pool", "listwise_seats")) != (self.placement is not None):
            raise ValueError("`placement` is for modes 'cohere_pool' and 'listwise_seats', which need it")
        if self.placement is not None and self.placement not in PLACEMENTS:
            raise ValueError(f"unknown placement {self.placement!r}; expected one of {PLACEMENTS}")
        if self.cap < 1:
            raise ValueError(f"cap must be at least 1, got {self.cap}")
        if self.level not in LEVELS:
            raise ValueError(f"unknown catalogue level {self.level!r}; expected one of {LEVELS}")
        if not self.proposer_model or "_" in self.proposer_model:
            raise ValueError("proposer_model must be a non-empty name without underscores")


# --- the port ------------------------------------------------------------------------------


@dataclass(frozen=True)
class CitationRecord:
    """One proposed citation and what the resolver made of it (eval2a's ``Resolution``
    field for field: ``passage_ids`` in reading order, ``ineligible`` with reasons,
    ``collections`` for every id either names)."""

    rank: int
    raw: str
    outcome: str
    reason: str | None = None
    version: str | None = None
    passage_ids: tuple[str, ...] = ()
    ineligible: Mapping[str, str] = field(default_factory=dict)
    collections: Mapping[str, str] = field(default_factory=dict)


@dataclass
class CitationRetrieval:
    """What a source returns for one question: the citations in proposed order, a row
    for each eligible resolved passage (the retrieval row shape: id, content, reference,
    collection, document_id, document_title, author, ...), and the proposal's metadata."""

    citations: list[CitationRecord]
    rows: dict[str, dict[str, Any]]
    exact_reference: bool = False
    model: str | None = None
    latency_ms: float | None = None
    usage: dict[str, int] = field(default_factory=dict)
    catalogue_version: str | None = None
    prompt_hash: str | None = None


class CitationSource(Protocol):
    async def retrieve(self, query: str, *, collections: Sequence[str], config: CitationConfig,
                       cost_tracker: CostTracker) -> CitationRetrieval: ...


_SOURCE: contextvars.ContextVar[CitationSource | None] = contextvars.ContextVar(
    "citation_source", default=None)


@contextlib.contextmanager
def use_source(source: CitationSource) -> Iterator[None]:
    """Run citation arms against ``source`` for the duration."""
    token = _SOURCE.set(source)
    try:
        yield
    finally:
        _SOURCE.reset(token)


class NoCitationSource(RuntimeError):
    """A citation arm ran with no source set: it runs only under the evaluation harness."""


# --- one search's citations ----------------------------------------------------------------


@dataclass
class Admitted:
    """The citation passages one search admits, and the record of how it chose them."""

    config: CitationConfig
    candidates: list[ChunkCandidate]  # in citation order, every guard passed, cap applied
    lifecycle: list[dict[str, Any]]
    fallback: dict[str, Any]
    proposal: dict[str, Any]

    @property
    def ids(self) -> list[str]:
        return [c.chunk_id for c in self.candidates]

    def by_collection(self) -> dict[str, list[ChunkCandidate]]:
        out: dict[str, list[ChunkCandidate]] = {}
        for c in self.candidates:
            out.setdefault(c.collection, []).append(c)
        return out


def _candidate(row: Mapping[str, Any], score: float) -> ChunkCandidate:
    # position None on purpose: fetch_positions checks only position-less candidates.
    return ChunkCandidate(
        chunk_id=str(row["id"]), content=row["content"], reference=row.get("reference"),
        collection=row["collection"], document_id=str(row["document_id"]),
        document_title=row["document_title"], author=row.get("author"), rrf_score=score,
        anchor=row.get("anchor"), chapter_key=row.get("chapter_key"), position=None,
        annotation=row.get("annotation"), unit_label=row.get("unit_label"), voice=row.get("voice"),
    )


def _rrf_k(k: int | None) -> int:
    return settings.rrf_k if k is None else k


async def admit(config: CitationConfig, query: str, collections: Sequence[str],
                cost_tracker: CostTracker, *, rrf_k: int | None = None,
                retrieved_ids: frozenset[str] = frozenset()) -> Admitted:
    """Ask the source, then admit the eligible resolved passages in citation order: the
    resolver's verdict, the search's collections, the cap, then Postgres's visibility."""
    source = _SOURCE.get()
    if source is None:
        raise NoCitationSource("a citation arm needs a CitationSource (citation_retrieval.use_source)")
    started = time.perf_counter()
    found = await source.retrieve(query, collections=list(collections), config=config,
                                  cost_tracker=cost_tracker)
    lifecycle: list[dict[str, Any]] = []
    status: dict[str, str] = {}
    order: list[str] = []
    eligible_seen: set[str] = set()
    for cit in sorted(found.citations, key=lambda c: c.rank):
        passages = []
        for pid in cit.ineligible:
            passages.append({"id": pid, "collection": cit.collections.get(pid),
                             "status": f"ineligible:{cit.ineligible[pid]}"})
        for pid in cit.passage_ids:
            col = cit.collections.get(pid) or (found.rows.get(pid) or {}).get("collection")
            if pid in cit.ineligible:
                continue  # listed above: the resolver's verdict stands
            if col not in collections:
                state = OUT_OF_SCOPE
            elif pid not in found.rows:
                state = NO_ROW
            elif pid in eligible_seen:
                state = DUPLICATE
            else:
                eligible_seen.add(pid)
                order.append(pid)
                state = ADMITTED if len(order) <= config.cap else OVER_CAP
            status.setdefault(pid, state)
            passages.append({"id": pid, "collection": col, "status": state,
                             "found_by_retrieval": pid in retrieved_ids})
        lifecycle.append({"rank": cit.rank, "raw": cit.raw, "outcome": cit.outcome,
                          "reason": cit.reason, "version": cit.version, "passages": passages})

    admitted_ids = order[:config.cap]
    k = _rrf_k(rrf_k)
    rank_in_col: dict[str, int] = {}
    candidates: list[ChunkCandidate] = []
    for pid in admitted_ids:
        row = found.rows[pid]
        n = rank_in_col[row["collection"]] = rank_in_col.get(row["collection"], 0) + 1
        candidates.append(_candidate(row, 1.0 / (k + n)))

    # The visibility check every vector candidate passes. Its reasons for a drop arrive
    # as pending eligibility notes.
    trace = stage_trace.current()
    before_events = len(degradation.events())
    by_col: dict[str, list[ChunkCandidate]] = {}
    for c in candidates:
        by_col.setdefault(c.collection, []).append(c)
    checked = await fetch_positions.run(by_col) if by_col else {}
    skipped = any(e.stage == "fetch_positions" for e in degradation.events()[before_events:])
    notes = trace.pending_reasons("eligibility") if trace is not None else {}
    kept_ids = set() if skipped else {c.chunk_id for cs in checked.values() for c in cs}
    final = [c for c in candidates if c.chunk_id in kept_ids]
    for pid in admitted_ids:
        if pid not in kept_ids:
            status[pid] = VISIBILITY_UNCHECKED if skipped else notes.get(pid, "not_in_corpus")
    for entry in lifecycle:
        for p in entry["passages"]:
            if p["id"] in status and p["status"] == ADMITTED:
                p["status"] = status[p["id"]]

    resolved = len(order)  # distinct eligible resolved passages, before the cap
    fallback = {
        "resolved_eligible": resolved,
        "admitted": len(final),
        "exact_reference": found.exact_reference,
        "below_threshold": {str(t): resolved < t for t in FALLBACK_THRESHOLDS},
        "citations": len(found.citations),
        "zero_citations": not found.citations,
    }
    proposal = {
        "model": found.model, "level": config.level, "usage": dict(found.usage),
        "latency_ms": found.latency_ms, "catalogue_version": found.catalogue_version,
        "prompt_hash": found.prompt_hash,
        "elapsed_ms": round((time.perf_counter() - started) * 1000, 3),
    }
    return Admitted(config, final, lifecycle, fallback, proposal)


# --- the four ways in ----------------------------------------------------------------------


def fuse(merged: dict[str, list[ChunkCandidate]], admitted: Admitted, *, top_n: int,
         rrf_k: int | None = None) -> dict[str, list[ChunkCandidate]]:
    """2a: the citation list joins rank fusion as its own family.

    Applied to the fused pool, so a replayed retrieval capture serves it: a passage the
    citation family also ranks gains 1/(k + rank), a new one enters at that score, and the
    cut is RRF's (``top_n`` by score, plus each path's top three: the originals past
    ``top_n`` are the ones RRF admitted that way). An original RRF had already cut cannot
    return; nothing else differs from fusing the four paths at once."""
    from app.rag.steps.rrf import _PER_STRATEGY_TOP_K

    k = _rrf_k(rrf_k)
    out: dict[str, list[ChunkCandidate]] = {}
    cites = admitted.by_collection()
    for col in dict.fromkeys([*merged, *cites]):
        existing = merged.get(col, [])
        forced = {c.chunk_id for c in existing[top_n:]}
        score = {c.chunk_id: c.rrf_score for c in existing}
        by_id = {c.chunk_id: c for c in existing}
        cite_top: set[str] = set()
        for rank, c in enumerate(cites.get(col, []), 1):
            score[c.chunk_id] = score.get(c.chunk_id, 0.0) + 1.0 / (k + rank)
            by_id.setdefault(c.chunk_id, c)
            if rank <= _PER_STRATEGY_TOP_K:
                cite_top.add(c.chunk_id)
        ranked = sorted(score, key=lambda pid: score[pid], reverse=True)
        selected = set(ranked[:top_n]) | forced | cite_top
        out[col] = [dataclasses.replace(by_id[pid], rrf_score=score[pid])
                    for pid in ranked if pid in selected]
    return out


def lead(merged: dict[str, list[ChunkCandidate]], admitted: Admitted) -> dict[str, list[ChunkCandidate]]:
    """2b, substitute: each collection's citation passages first, then its fused list
    without them, so Cohere's one-unit trim spends the same budget and drops the tail."""
    cites = admitted.by_collection()
    out: dict[str, list[ChunkCandidate]] = {}
    for col in dict.fromkeys([*merged, *cites]):
        first = cites.get(col, [])
        ids = {c.chunk_id for c in first}
        out[col] = [*first, *(c for c in merged.get(col, []) if c.chunk_id not in ids)]
    return out


def _ranked(c: ChunkCandidate) -> RankedChunk:
    """A citation passage that reaches the listwise pool without a Cohere score. Its
    score (0.0) only orders the pool's fallback, where it ranks last."""
    return RankedChunk(
        chunk_id=c.chunk_id, content=c.content, reference=c.reference, collection=c.collection,
        document_id=c.document_id, document_title=c.document_title, author=c.author,
        reranker_score=0.0, include=True, anchor=c.anchor, chapter_key=c.chapter_key,
        position=c.position, annotation=c.annotation, unit_label=c.unit_label, voice=c.voice,
        score_source="citation",
    )


@dataclass
class RerankHook:
    """2b expand and 2c, inside ``rerank.run``: after Cohere and at the listwise pool."""

    admitted: Admitted
    incremental: CostTracker = field(default_factory=CostTracker)

    @property
    def config(self) -> CitationConfig:
        return self.admitted.config

    async def after_cohere(self, per_collection: dict[str, list[RankedChunk]], query: str,
                           quota: int, cost_tracker: CostTracker) -> dict[str, list[RankedChunk]]:
        """2b expand: one more Cohere call per collection scores the citation passages
        Cohere did not see; the existing scores stand."""
        if self.config.mode != "cohere_pool" or self.config.placement != "expand":
            return per_collection
        from app.rag.steps import rerank_cohere

        unseen = {
            col: [c for c in cands if c.chunk_id not in {r.chunk_id for r in per_collection.get(col, [])}]
            for col, cands in self.admitted.by_collection().items()
        }
        unseen = {col: cands for col, cands in unseen.items() if cands}
        if not unseen:
            return per_collection
        scored = await rerank_cohere.run_per_collection(unseen, query, quota, self.incremental)
        cost_tracker.merge(self.incremental)
        out = dict(per_collection)
        trace = stage_trace.current()
        for col, extra in scored.items():
            before = per_collection.get(col, [])
            out[col] = sorted([*before, *extra], key=lambda r: r.reranker_score, reverse=True)
            if trace is not None:
                _guarded_narrow(trace, before, out[col], col, "citation_expansion",
                                parents=trace.stage_ids("cohere", col))
        return out

    def seat(self, pool: list[RankedChunk], per_collection: dict[str, list[RankedChunk]]) -> list[RankedChunk]:
        """2c: reserved seats in the listwise pool, past Cohere's cut."""
        if self.config.mode != "listwise_seats":
            return pool
        scored = {r.chunk_id: r for rs in per_collection.values() for r in rs}
        in_pool = {r.chunk_id for r in pool}
        joining = [scored.get(c.chunk_id) or _ranked(c)
                   for c in self.admitted.candidates if c.chunk_id not in in_pool]
        out = list(pool)
        if self.config.placement == "substitute" and joining:
            # One for one, lowest score first, never a collection's only seat.
            removable = sorted(out, key=lambda r: r.reranker_score)
            removed: set[str] = set()
            per_col: dict[str, int] = {}
            for r in out:
                per_col[r.collection] = per_col.get(r.collection, 0) + 1
            for r in removable:
                if len(removed) == len(joining):
                    break
                if per_col[r.collection] > 1:
                    removed.add(r.chunk_id)
                    per_col[r.collection] -= 1
            out = [r for r in out if r.chunk_id not in removed]
            joining = joining[:len(removed)]  # a matched budget: no seat to free, no seat
        out = sorted([*out, *joining], key=lambda r: r.reranker_score, reverse=True)
        trace = stage_trace.current()
        if trace is not None:
            _guarded_narrow(trace, pool, out, None,
                            "citation_reserved_seat", dropped="citation_substituted")
        return out


@stage_trace.guarded
def _guarded_narrow(trace: stage_trace.StageTrace, before: Sequence[Any], after: Sequence[Any],
                    collection: str | None, added: str, *, dropped: str = "citation_substituted",
                    parents: Sequence[str] | None = None) -> None:
    trace.narrow("citation_inject", before, after, reason=dropped, added_reason=added,
                 collection=collection, parents=parents or None)


@stage_trace.guarded
def trace_admitted(admitted: Admitted) -> None:
    trace = stage_trace.current()
    if trace is None:
        return
    stage = trace.open("citations", parents=(), head=False, info={
        "mode": admitted.config.mode, "downstream": admitted.config.downstream,
        "placement": admitted.config.placement, "cap": admitted.config.cap,
        "lifecycle": admitted.lifecycle, "fallback": admitted.fallback,
        "proposal": admitted.proposal,
    })
    for rank, c in enumerate(admitted.candidates, 1):
        stage.decisions.append(stage_trace.TracedDecision(
            c.chunk_id, "kept", c.collection, output_rank=rank, score=c.rrf_score,
            score_source="citation"))


@stage_trace.guarded
def trace_pool_change(before: dict[str, list[ChunkCandidate]], after: dict[str, list[ChunkCandidate]],
                      reason: str, added: str) -> None:
    trace = stage_trace.current()
    if trace is None:
        return
    for col in dict.fromkeys([*before, *after]):
        trace.narrow("citation_inject", before.get(col, []), after.get(col, []), reason=reason,
                     added_reason=added, collection=col)


async def apply(config: CitationConfig, merged: dict[str, list[ChunkCandidate]], *, query: str,
                collections: Sequence[str], top_n: int, rrf_k: int | None,
                cost_tracker: CostTracker) -> tuple[dict[str, list[ChunkCandidate]], RerankHook | None]:
    """One search's citations, applied to its fused pool per ``config.mode``. Returns the
    pool the rerankers read and, for 2b expand and 2c, the hook ``rerank.run`` takes."""
    retrieved = frozenset(c.chunk_id for cs in merged.values() for c in cs)
    admitted = await admit(config, query, collections, cost_tracker, rrf_k=rrf_k,
                           retrieved_ids=retrieved)
    trace_admitted(admitted)
    if config.mode == "alone":
        return admitted.by_collection(), None
    if config.mode == "rrf":
        fused = fuse(merged, admitted, top_n=top_n, rrf_k=rrf_k)
        trace_pool_change(merged, fused, "fusion_cutoff", "citation")
        return fused, None
    if config.mode == "cohere_pool" and config.placement == "substitute":
        led = lead(merged, admitted)
        trace_pool_change(merged, led, "citation_substituted", "citation")
        return led, None
    return merged, RerankHook(admitted)
