"""A runner's stage trace as StageEvent records.

``app.rag.pipelines.trace.StageTrace`` is what the real runner records when an
evaluation passes ``trace=`` (the API image has no ``theoeval``, so the runner speaks
plain dataclasses); this turns one attempt's trace into the platform's records.

``stage_seq`` is the stage instance's place in execution order, counting every instance,
so a stage that named no passage leaves a gap rather than renumbering the rest: HyDE
(its passages are written, not retrieved) and a retrieval path that failed. Their
``stage_id`` still appears among the next stage's ``parent_stage_ids``, and what they
recorded is on the trace's ``info``, which :func:`stage_summaries` returns.
"""

from __future__ import annotations

from typing import Any

from app.rag.pipelines.trace import StageTrace

from theoeval.records import StageEvent

# Passages a stage removed because search may not show them at all, as opposed to
# ranking them out.
_INELIGIBLE_REASONS = frozenset({"not_in_corpus", "not_searchable"})


def stage_events(trace: StageTrace, attempt_id: str) -> list[StageEvent]:
    events: list[StageEvent] = []
    for seq, stage in enumerate(trace.stages):
        for d in stage.decisions:
            events.append(StageEvent(
                attempt_id=attempt_id,
                stage=stage.stage,
                stage_seq=seq,
                stage_id=stage.stage_id,
                parent_stage_ids=stage.parent_ids,
                path=stage.path,  # type: ignore[arg-type]
                path_label=stage.path_label,
                collection=d.collection if d.collection is not None else stage.collection,
                passage_id=d.passage_id,
                input_rank=d.input_rank,
                output_rank=d.output_rank,
                raw_score=d.score,
                score_source=d.score_source,
                eligible=not (d.decision == "dropped" and d.reason in _INELIGIBLE_REASONS),
                decision=d.decision,  # type: ignore[arg-type]
                reason=d.reason,
                merged_into=d.merged_into,
                attached_to=d.attached_to,
                relation=d.relation,
                source_cap=d.source_cap,
                cutoff=d.cutoff,
            ))
    return events


def stage_summaries(trace: StageTrace) -> list[dict[str, Any]]:
    """One row per stage instance, passages or not: what no StageEvent can carry."""
    return [
        {
            "stage_seq": seq, "stage": s.stage, "stage_id": s.stage_id,
            "parent_stage_ids": list(s.parent_ids), "collection": s.collection,
            "path": s.path, "path_label": s.path_label, "passages": len(s.decisions),
            "info": dict(s.info),
        }
        for seq, s in enumerate(trace.stages)
    ]
