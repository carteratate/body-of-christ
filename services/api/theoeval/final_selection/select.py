"""One setup's list for one question, from its frozen candidates.

The steps after the ranking are production's own functions, in production's order
(``app/rag/pipelines/runner.py``): merge near-identical neighbours, limit per work,
guaranteed collections, limit per collection, last-resort minimum. A rule that is off is
skipped and nothing else moves. ``tests/test_theoeval_final_selection.py`` and ``verify``
hold setup B to lists production really displayed.

The one step production lacks is the last, ``display_budget``. For the main comparison
every setup shows as many passages as production did for that question, so a longer list
cannot win or lose by its length. A setup with fewer fit passages stays short: nothing is
padded. Cutting the end of a list would quietly undo the guaranteed collections, so in a
setup that keeps that rule the cut passes over the last passage of each collection.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass, field, replace
from types import SimpleNamespace
from typing import Any
from unittest import mock

from app.rag.pipelines import runner
from app.rag.pipelines import trace as stage_trace
from app.rag.search_plan import _SITE_STEP_QUOTA, FOCUSED_MAX_PASSAGES_PER_SOURCE
from app.rag.steps import collection_guarantee, min_floor, quota_cap, site_choice
from app.rag.steps import dedup as dedup_step
from app.rag.steps.types import RankedChunk

from theoeval.final_selection.arms import COHERE, Arm, Policy
from theoeval.final_selection.freeze import Frozen


FOCUSED_QUOTA = 10


class SelectionError(RuntimeError):
    """The frozen input cannot say what production would have done."""


@dataclass
class Selection:
    arm_id: str
    ranked: list[RankedChunk]    # every candidate, in the setup's order
    natural: list[RankedChunk]   # what the setup's own rules leave
    shown: list[RankedChunk]     # natural, held to the question's matched count
    budget: int | None
    context: dict[str, Any]
    trace: stage_trace.StageTrace
    used_minimum_floor: bool = False
    held_slots: dict[str, list[str]] = field(default_factory=dict)  # a cut passage -> who had its places


class _FrozenVectors:
    """The passage vectors the near-duplicate check asks for, as frozen."""

    def __init__(self, frozen: Frozen) -> None:
        self.vectors = frozen.vectors
        self.prefixed = set(frozen.prefixed)
        self.missing: set[str] = set()

    async def retrieve(self, *, collection_name: str, ids: list[str], **_kw: Any) -> list[Any]:
        self.missing |= set(ids) - set(self.vectors)
        return [SimpleNamespace(id=i, vector=self.vectors[i],
                                payload={"embed_sha256": "frozen"} if i in self.prefixed else {})
                for i in ids if i in self.vectors]


def trim(items: Sequence[RankedChunk], budget: int | None, *, keep_collections: bool) -> list[RankedChunk]:
    """The first ``budget`` items; with ``keep_collections``, drop from the end but never a
    collection's last passage while another can go."""
    if budget is None or len(items) <= budget:
        return list(items)
    if not keep_collections:
        return list(items[:budget])
    left = Counter(c.collection for c in items)
    gone: set[int] = set()
    for i in range(len(items) - 1, -1, -1):
        if len(items) - len(gone) == budget:
            break
        if left[items[i].collection] > 1:
            left[items[i].collection] -= 1
            gone.add(i)
    kept = [c for i, c in enumerate(items) if i not in gone]
    return kept[:budget]  # more collections than places: then the lowest go after all


async def select(frozen: Frozen, arm: Arm, ranked: Sequence[RankedChunk], *, budget: int | None) -> Selection:
    """``arm``'s list. ``ranked`` is its ranking of the frozen pool, best first."""
    if {c.chunk_id for c in ranked} != set(frozen.pool) or len(ranked) != len(frozen.pool):
        raise SelectionError(f"{frozen.case_id}: the ranking is not over the frozen pool")
    floor_at = arm.policy.floor
    ranked = list(ranked) if floor_at is None else [replace(c, include=c.reranker_score >= floor_at) for c in ranked]
    pool = frozen.pool_chunks()
    trace = stage_trace.StageTrace()
    by_collection: dict[str, list[RankedChunk]] = {}
    for c in pool:
        by_collection.setdefault(c.collection, []).append(c)
    for col, chunks in by_collection.items():
        trace.ranked("seat_trim", chunks, collection=col, parents=())
    vectors = _FrozenVectors(frozen)
    token = stage_trace.activate(trace)
    try:
        if arm.ranking != COHERE:
            trace.narrow("listwise", pool, ranked, reason="", opaque=True,
                         parents=tuple(s.stage_id for s in trace.stages if s.stage == "seat_trim"))
        natural, floor = await _shape(frozen, ranked, arm.policy, vectors)
        shown = trim(natural, budget, keep_collections=arm.policy.guarantee)
        trace.narrow("display_budget", natural, shown, reason="display_budget", cutoff=budget)
        context = runner._apply_stitching(shown, frozen.articles())
        runner._trace_attachments(shown, context)
        runner._trace_display(shown)
    finally:
        stage_trace.deactivate(token)
    if vectors.missing:
        # apply_dedup skips the check for a passage without a vector: the list would be wrong
        # without saying so.
        raise SelectionError(f"{frozen.case_id}: no frozen vector for {sorted(vectors.missing)[:3]}")
    if trace.errors:
        raise SelectionError(f"{frozen.case_id}: the trace failed: {trace.errors}")
    return Selection(arm.arm_id, ranked, natural, shown, budget, context, trace, floor,
                     _held_slots(trace, frozen, ranked))


async def merged(ranked: list[RankedChunk], vectors: _FrozenVectors, **cap: Any) -> list[RankedChunk]:
    """Production's merging of near-duplicates, and its limit per work unless ``cap`` lifts it."""
    with (mock.patch("app.rag.dedup.get_qdrant_client", lambda: vectors),
          mock.patch("app.rag.dedup.read_collection", lambda: "frozen")):
        return await dedup_step.run(ranked, **cap)


async def _shape(frozen: Frozen, ranked: list[RankedChunk], policy: Policy,
                 vectors: _FrozenVectors) -> tuple[list[RankedChunk], bool]:
    if policy.chooser == "listed":  # merged, picked and ordered before it got here (``theoeval.two_calls``)
        final = [c for c in ranked if c.include]
        if (now := stage_trace.current()) is not None:
            now.narrow("second_call", ranked, final, reason="not_chosen")
        return final, False
    if policy.chooser == "site":  # what the runner does for a search without a quota
        deduped = await merged(ranked, vectors, per_source_cap=max(1, len(ranked)))
        final = chosen = site_choice.run(deduped, list(frozen.collections))
        if not final and ranked:
            final = min_floor.run(ranked, _SITE_STEP_QUOTA, focused=len(frozen.collections) == 1)
        runner._trace_result_shaping(ranked, deduped, chosen, chosen, final, None)
        return final, bool(final) and final is not chosen
    # Ten passages is production's focused search: one collection, and 4 per work instead of 2.
    focused = frozen.quota == FOCUSED_QUOTA
    if focused and len(frozen.collections) != 1:
        raise SelectionError(f"{frozen.case_id}: ten passages need exactly one collection")
    cap = {"focused": True, "per_source_cap": FOCUSED_MAX_PASSAGES_PER_SOURCE} if focused else {}
    if not policy.source_cap:
        cap["per_source_cap"] = len(ranked) + 1
    deduped = await merged(ranked, vectors, **cap)
    guaranteed = (collection_guarantee.run(deduped, ranked, list(frozen.collections))
                  if policy.guarantee else deduped)
    capped = quota_cap.run(guaranteed, frozen.quota) if policy.quota else guaranteed
    final, floor = capped, False
    if not final and ranked:
        final = min_floor.run(ranked, frozen.quota, **({"focused": True} if focused else {}))
        floor = bool(final)
    runner._trace_result_shaping(ranked, deduped, guaranteed, capped, final, frozen.quota)
    return final, floor


def _held_slots(trace: stage_trace.StageTrace, frozen: Frozen, ranked: list[RankedChunk]) -> dict[str, list[str]]:
    """For a passage a rule cut: the passages that already had the places it wanted."""
    from app.rag.dedup import chapter_grain_collections, source_key

    chunks = {c.chunk_id: c for c in ranked}
    out: dict[str, list[str]] = {}
    for stage in trace.stages:
        kept = [d.passage_id for d in stage.decisions if d.decision in ("kept", "added")]
        if stage.stage == "source_cap":
            grain = chapter_grain_collections([chunks[d.passage_id] for d in stage.decisions],
                                             focused=frozen.quota == FOCUSED_QUOTA)
            for d in stage.decisions:
                if d.decision == "dropped":
                    key = source_key(chunks[d.passage_id], grain)
                    out[d.passage_id] = [k for k in kept if source_key(chunks[k], grain) == key]
        elif stage.stage == "quota_cap":
            for d in stage.decisions:
                if d.decision == "dropped":
                    out[d.passage_id] = [k for k in kept if chunks[k].collection == chunks[d.passage_id].collection]
        elif stage.stage == "dedup":
            for d in stage.decisions:
                if d.decision == "merged" and d.merged_into:
                    out[d.passage_id] = [d.merged_into]
    return out
