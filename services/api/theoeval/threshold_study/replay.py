"""One question's list at every cut-off."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, replace
from typing import Any

from app.rag.steps.types import RankedChunk

from theoeval.final_selection.analysis import fate
from theoeval.final_selection.arms import Arm
from theoeval.final_selection.freeze import Frozen
from theoeval.final_selection.select import Selection, select
from theoeval.scoring_run import lost_at
from theoeval.trace_adapter import stage_events

GRID = tuple(round(i / 100, 2) for i in range(96))  # 0.00 to 0.95


@dataclass(frozen=True)
class Step:
    """The list for every cut-off from ``start`` up to the next step's."""

    start: float
    shown: tuple[str, ...]
    why: dict[str, str]              # each passage not shown -> what kept it out
    held_by: dict[str, list[str]]    # ... and which passages had the places it wanted
    guaranteed: tuple[str, ...]      # shown only because their collection had nothing else


def ranking(frozen: Frozen, rows: Sequence[Sequence[Any]]) -> list[RankedChunk]:
    """A run's saved ranking (passage, score, fit) as the selection rules read it."""
    return [replace(frozen.chunk(i), reranker_score=score, include=fit, score_source="saved") for i, score, fit in rows]


def _step(start: float, s: Selection) -> Step:
    events = stage_events(s.trace, "replay")
    cut = {i: fate(e) for i, e in lost_at(events, "replay").items()}
    pool = {c.chunk_id for c in s.ranked}
    return Step(start, tuple(c.chunk_id for c in s.shown), {i: f for i, f in cut.items() if i in pool},
                {i: list(h) for i, h in s.held_slots.items()},
                tuple(e.passage_id for e in events if e.stage == "collection_guarantee" and e.decision == "added"))


async def steps(frozen: Frozen, arm: Arm, ranked: Sequence[RankedChunk], grid: Sequence[float] = GRID) -> list[Step]:
    """Every different list ``arm``'s rules give as the cut-off rises along ``grid``. Only the
    cut-off changes; a cut-off that lets the same passages in gives the same list, so it is
    worked out once."""
    out: list[Step] = []
    before = -1
    for t in grid:
        if (n := sum(c.reranker_score >= t for c in ranked)) != before:
            before = n
            out.append(_step(t, await select(frozen, replace(arm, policy=replace(arm.policy, floor=t)), ranked, budget=None)))
    return out


def at(found: Sequence[Step], cutoff: float) -> Step:
    return next(s for s in reversed(found) if s.start <= cutoff)
