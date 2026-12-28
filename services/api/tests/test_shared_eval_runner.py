from __future__ import annotations

import dataclasses
from unittest.mock import AsyncMock, patch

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


# A value other than the default for every retrieval setting. A new RetrievalConfig field
# fails the test below until it is added here, and then until the pool key includes it.
_OTHER_VALUE = {
    "fts": False, "retrieval_k_override": 12, "rrf_k": 60, "hyde_luna_model": "other-model",
    "hyde_genre_luna_model": "other-model", "hyde_sample": 1, "fts_mode": "min_match",
    "qdrant_oversampling": 2.0, "qdrant_rescore": False,
}
# Paths the shared capture refuses to switch off, or that no shared arm switches off.
_NOT_SHARED = {"hyde", "query"}


async def test_every_retrieval_setting_gets_its_own_pool():
    """Two arms that differ in one setting must never share a cached candidate pool."""
    fields = {f.name for f in dataclasses.fields(PIPELINES["hyde_cohere_luna"].retrieval)}
    assert fields == set(_OTHER_VALUE) | _NOT_SHARED
    ranked = {"bible": [RetrievalPath("hyde", [retrieval_row(0)])]}
    for name, value in _OTHER_VALUE.items():
        base = dataclasses.replace(PIPELINES["hyde_cohere_luna"], name="base")
        with capture_steps(
            vector=AsyncMock(return_value=ranked),
            fts=AsyncMock(return_value={"bible": [retrieval_row(0)]}),
        ), patch.object(shared_runner.fetch_positions, "run", AsyncMock(side_effect=lambda m: m)) as built:
            await shared_runner.capture(
                "q", ["bible"], 4, [base, _variant("hyde_cohere_luna", "arm", **{name: value})])
        assert built.await_count == 2, f"{name} is missing from the pool's shape key"
