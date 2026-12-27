"""Does the replay give what production really displayed?

For a search that already ran, its recorded AI scores go through setup B and the result is
compared with the list that search displayed: the same passages in the same order, and the
same reason for every passage left out. A single difference means the replay is not
production, and nothing downstream should be trusted.
"""

from __future__ import annotations

import dataclasses
from collections.abc import Iterable, Sequence
from typing import Any

from app.config import settings
from app.rag.steps.types import RankedChunk

from theoeval.final_selection.arms import B, BY_ID
from theoeval.final_selection.freeze import Frozen
from theoeval.final_selection.select import select
from theoeval.records import StageEvent
from theoeval.trace_adapter import stage_events

LATE = frozenset({"dedup", "source_cap", "collection_guarantee", "quota_cap", "min_floor", "attach_context", "display"})


def recorded_ranking(frozen: Frozen, events: Iterable[StageEvent]) -> list[RankedChunk]:
    """The recorded listwise order and scores over the frozen pool."""
    seen = {e.passage_id: e for e in events if e.stage == "listwise" and e.output_rank is not None}
    if set(seen) != set(frozen.pool):
        raise ValueError(f"{frozen.case_id}: the recorded ranking covers other passages than the frozen pool")
    out = []
    for pid in sorted(seen, key=lambda p: seen[p].output_rank or 0):
        score = seen[pid].raw_score
        assert score is not None
        out.append(dataclasses.replace(frozen.chunk(pid), reranker_score=score, score_source=seen[pid].score_source or "luna",
                                       include=score >= settings.listwise_include_floor))
    return out


def _decisions(events: Iterable[StageEvent]) -> set[tuple[Any, ...]]:
    return {(e.stage, e.passage_id, e.decision, e.output_rank, e.reason, e.merged_into, e.attached_to)
            for e in events if e.stage in LATE}


async def matches(frozen: Frozen, events: Sequence[StageEvent]) -> dict[str, Any]:
    got = await select(frozen, BY_ID[B], recorded_ranking(frozen, events), budget=None)
    shown = [e.passage_id for e in sorted((e for e in events if e.stage == "display"), key=lambda e: e.output_rank or 0)]
    mine = [c.chunk_id for c in got.shown]
    a, b = _decisions(events), _decisions(stage_events(got.trace, "replay"))
    return {"case_id": frozen.case_id, "displayed": len(shown), "same_list": mine == shown,
            "same_decisions": a == b, "different_decisions": len(a ^ b)}
