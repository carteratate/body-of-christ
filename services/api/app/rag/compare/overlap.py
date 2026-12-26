# services/api/app/rag/compare/overlap.py
"""Structural overlap analysis across pipeline results. No LLM calls."""
from __future__ import annotations

from dataclasses import dataclass

from app.rag.steps.types import PipelineResult


@dataclass
class OverlapReport:
    shared: list[str]                      # chunk_ids in ALL pipelines
    unique: dict[str, list[str]]           # chunk_ids in exactly one → which pipeline


def run(results: list[PipelineResult]) -> OverlapReport:
    """Compute chunk overlap statistics across pipeline results."""
    if not results:
        return OverlapReport(shared=[], unique={})

    pipeline_chunk_ids = {r.pipeline: {c.chunk_id for c in r.chunks} for r in results}

    all_chunk_ids: set[str] = set()
    for ids in pipeline_chunk_ids.values():
        all_chunk_ids.update(ids)

    n_pipelines = len(results)
    shared: list[str] = []
    unique: dict[str, list[str]] = {}

    for chunk_id in all_chunk_ids:
        pipelines_with_chunk = [
            p for p, ids in pipeline_chunk_ids.items() if chunk_id in ids
        ]
        if len(pipelines_with_chunk) == n_pipelines:
            shared.append(chunk_id)
        elif len(pipelines_with_chunk) == 1:
            unique[chunk_id] = pipelines_with_chunk

    return OverlapReport(shared=shared, unique=unique)
