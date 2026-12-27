from __future__ import annotations

import dataclasses
from unittest.mock import AsyncMock

from app.rag.compare import shared_runner
from app.rag.pipelines.registry import PIPELINES
from app.rag.steps.types import RetrievalPath
from tests.helpers import capture_steps, retrieval_row


def _variant(base: str, name: str, **retrieval) -> object:
    """A registry pipeline with some retrieval fields changed, under its own name."""
    config = PIPELINES[base]
    return dataclasses.replace(
        config, name=name,
        retrieval=dataclasses.replace(config.retrieval, **retrieval),
    )


async def test_capture_runs_shared_remote_steps_once_and_derives_pipeline_depths():
    configs = [
        _variant("hyde_cohere_haiku", "shallow", retrieval_k_override=12),
        PIPELINES["hyde_cohere_haiku"],
        PIPELINES["hyde_cohere_luna"],
    ]
    ranked = [retrieval_row(i) for i in range(50)]
    with capture_steps(
        vector=AsyncMock(return_value={"bible": [RetrievalPath("hyde", ranked)]}),
        fts=AsyncMock(return_value={"bible": ranked}),
    ) as steps:
        artifacts = await shared_runner.capture("q", ["bible"], 4, configs)

    assert steps.vector.await_count == 1
    assert steps.fts.await_count == 1
    assert len(artifacts.candidate_pools["shallow"]["bible"]) == 12
    assert len(artifacts.candidate_pools["hyde_cohere_haiku"]["bible"]) == 50
    assert (
        [c.chunk_id for c in artifacts.candidate_pools["hyde_cohere_haiku"]["bible"]]
        == [c.chunk_id for c in artifacts.candidate_pools["hyde_cohere_luna"]["bible"]]
    )


def test_shared_artifact_round_trip_preserves_candidates():
    artifact = shared_runner.SharedArtifacts(
        query="q",
        collections=["bible"],
        quota=4,
        candidate_pools={},
        cost_breakdown={"embed": 0.1},
        total_cost=0.1,
        duration_s=1.2,
        degradations=[],
        degradation_events=[],
    )
    restored = shared_runner.SharedArtifacts.from_dict(artifact.to_dict())
    assert restored == artifact


async def test_capture_does_not_share_one_pool_across_differing_rrf_k():
    """Pools are cached by retrieval shape; `rrf_k` has to be part of that shape.

    Two arms differing only in `k` produce differently ordered merges, so reusing
    one cached pool for both would hand the replay identical candidates and make
    the comparison measure nothing. Fails while the cache key omits `rrf_k`:
    both arms get the byte-identical pool the first one computed.
    """
    configs = [
        PIPELINES["hyde_cohere_luna"],
        _variant("hyde_cohere_luna", "hyde_cohere_luna_rrf60", rrf_k=60),
    ]
    # Rank the same chunks differently per path so k actually reorders the merge:
    # one path's top hit competes with deep agreement from the other two.
    vector_ranked = [retrieval_row(i) for i in range(50)]
    fts_ranked = [retrieval_row(i) for i in reversed(range(50))]
    with capture_steps(
        vector=AsyncMock(return_value={"bible": [RetrievalPath("hyde", vector_ranked)]}),
        fts=AsyncMock(return_value={"bible": fts_ranked}),
    ):
        artifacts = await shared_runner.capture("q", ["bible"], 4, configs)

    at_20 = artifacts.candidate_pools["hyde_cohere_luna"]["bible"]
    at_60 = artifacts.candidate_pools["hyde_cohere_luna_rrf60"]["bible"]
    assert [c.rrf_score for c in at_20] != [c.rrf_score for c in at_60]
