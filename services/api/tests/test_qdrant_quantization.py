"""Quantized vector search: every Qdrant query carries `quantization` search params.

Collections a publish creates are int8-quantized with the originals on disk
(`datapipeline/qdrant_schema.py`). The API asks Qdrant to oversample on the int8 copy
and rescore on the originals. The params come from `QDRANT_OVERSAMPLING` and
`QDRANT_RESCORE`, a pipeline can pin either like `rrf_k`, and a collection without
quantization ignores them, so the API can deploy before the first quantized publish.
"""
from __future__ import annotations

import dataclasses
from unittest.mock import AsyncMock, patch

import pytest
from pydantic import ValidationError

from app.config import Settings, settings
from app.rag import qdrant_client
from app.rag.collection_scope import CollectionScope
from app.rag.compare import shared_runner
from app.rag.pipelines import runner
from app.rag.pipelines.registry import PIPELINES, RetrievalConfig
from app.rag.steps import retrieve_vector
from app.rag.steps.types import RankedChunk, RetrievalPath

PRODUCTION = PIPELINES["hyde_cohere_luna_seats10t80_ftsminmatch"]


def _row(i: int) -> dict:
    return {
        "id": f"00000000-0000-0000-0000-{i:012d}", "content": f"chunk {i}",
        "reference": None, "collection": "bible",
        "document_id": "00000000-0000-0000-0000-000000000099", "document_title": "Doc",
        "author": None, "anchor": None, "position": i, "annotation": None,
    }


class _RecordingClient:
    def __init__(self):
        self.calls: list[dict] = []

    async def query_points(self, **kwargs):
        self.calls.append(kwargs)

        class _Response:
            points: list = []
        return _Response()


def _quantization(call: dict):
    return call["search_params"].quantization


def test_defaults_are_oversampling_four_with_rescore():
    assert settings.qdrant_oversampling == 4.0
    assert settings.qdrant_rescore is True
    assert Settings.model_fields["qdrant_oversampling"].default == 4.0
    assert Settings.model_fields["qdrant_rescore"].default is True


def test_oversampling_below_one_is_refused():
    with pytest.raises(ValidationError, match="QDRANT_OVERSAMPLING"):
        Settings.model_validate({**settings.model_dump(by_alias=False),
                                 "qdrant_oversampling": 0.5})
    with pytest.raises(ValueError, match="qdrant_oversampling"):
        RetrievalConfig(qdrant_oversampling=0.5)


def test_production_does_not_pin_the_params():
    """Production follows the settings, so the env can change them without a deploy."""
    assert PRODUCTION.retrieval.qdrant_oversampling is None
    assert PRODUCTION.retrieval.qdrant_rescore is None


async def test_every_vector_query_carries_the_settings(monkeypatch):
    client = _RecordingClient()
    monkeypatch.setattr(qdrant_client, "_searchable_indexed", True)
    monkeypatch.setattr(qdrant_client, "_searchable_checked_at", float("inf"))
    with patch.object(retrieve_vector, "get_qdrant_client", return_value=client):
        await retrieve_vector.run([0.1], {"bible": [[0.2], [0.3]]}, ["bible", "summa"], 4)

    # Two HyDE paths plus the query for the Bible, the query alone for the Summa.
    assert len(client.calls) == 4
    for call in client.calls:
        q = _quantization(call)
        assert (q.oversampling, q.rescore) == (4.0, True)
        assert not q.ignore


async def test_settings_changes_reach_the_query(monkeypatch):
    client = _RecordingClient()
    monkeypatch.setattr(settings, "qdrant_oversampling", 2.0)
    monkeypatch.setattr(settings, "qdrant_rescore", False)
    monkeypatch.setattr(qdrant_client, "_searchable_indexed", True)
    monkeypatch.setattr(qdrant_client, "_searchable_checked_at", float("inf"))
    with patch.object(retrieve_vector, "get_qdrant_client", return_value=client):
        await retrieve_vector.run([0.1], {}, ["bible"], 4)
    q = _quantization(client.calls[0])
    assert (q.oversampling, q.rescore) == (2.0, False)


async def test_explicit_params_override_the_settings(monkeypatch):
    client = _RecordingClient()
    monkeypatch.setattr(qdrant_client, "_searchable_indexed", True)
    monkeypatch.setattr(qdrant_client, "_searchable_checked_at", float("inf"))
    with patch.object(retrieve_vector, "get_qdrant_client", return_value=client):
        await retrieve_vector.run([0.1], {}, ["bible"], 4, oversampling=2.0, rescore=False)
    q = _quantization(client.calls[0])
    assert (q.oversampling, q.rescore) == (2.0, False)


# Local mode searches exactly and says so when handed search params.
@pytest.mark.filterwarnings("ignore:Local mode performs exact")
async def test_a_collection_without_quantization_ignores_the_params(monkeypatch):
    """Today's live collection has no quantization: the same query must return the
    same points with and without the params."""
    from qdrant_client import AsyncQdrantClient, models

    client = AsyncQdrantClient(location=":memory:")
    await client.create_collection(
        "chunks", vectors_config=models.VectorParams(size=4, distance=models.Distance.COSINE))
    await client.upsert("chunks", points=[
        models.PointStruct(id=n, vector=vec, payload={
            "collection": "bible", "document_id": "d", "document_title": "D",
            "content": f"passage {n}"})
        for n, vec in enumerate(([1, 0, 0, 0], [0.9, 0.1, 0, 0], [0.7, 0.3, 0, 0]))
    ], wait=True)
    monkeypatch.setattr(settings, "qdrant_read_collection", "chunks")
    monkeypatch.setattr(qdrant_client, "_searchable_indexed", False)
    monkeypatch.setattr(qdrant_client, "_searchable_checked_at", float("inf"))
    scope = CollectionScope("bible")
    try:
        with patch.object(retrieve_vector, "get_qdrant_client", return_value=client):
            quantized = await retrieve_vector._search_vector(scope, [1, 0, 0, 0], 10, "query")
            plain = await retrieve_vector._search_vector(
                scope, [1, 0, 0, 0], 10, "query",
                models.SearchParams())
    finally:
        await client.close()
    assert [r["id"] for r in quantized] == [r["id"] for r in plain] == ["0", "1", "2"]


def _runner_patches(vector: AsyncMock):
    chunk = RankedChunk(
        chunk_id=_row(1)["id"], content="c", reference=None, collection="bible",
        document_id=_row(1)["document_id"], document_title="Doc", author=None,
        reranker_score=0.9,
    )
    return (
        patch("app.rag.steps.embed.run", new=AsyncMock(return_value=[0.1] * 1536)),
        patch("app.rag.steps.hyde_s25.run", new=AsyncMock(return_value={})),
        patch("app.rag.steps.retrieve_vector.run", new=vector),
        patch("app.rag.steps.retrieve_fts.run", new=AsyncMock(return_value={"bible": []})),
        patch("app.rag.steps.fetch_positions.run",
              new=AsyncMock(side_effect=lambda candidates: candidates)),
        patch("app.rag.steps.rerank_cohere.run_per_collection",
              new=AsyncMock(return_value={"bible": [chunk]})),
        patch("app.rag.steps.llm_rerank.listwise.rerank_pool",
              new=AsyncMock(side_effect=lambda pool, *a, **k: pool)),
    )


@pytest.mark.parametrize("pinned", [(None, None), (2.0, False)])
async def test_the_runner_passes_the_pipelines_params(pinned):
    oversampling, rescore = pinned
    config = dataclasses.replace(PRODUCTION, retrieval=dataclasses.replace(
        PRODUCTION.retrieval, qdrant_oversampling=oversampling, qdrant_rescore=rescore))
    vector = AsyncMock(return_value={"bible": [RetrievalPath("query", [_row(1)])]})
    p = _runner_patches(vector)
    with p[0], p[1], p[2], p[3], p[4], p[5], p[6]:
        await runner.run(config, "grace", ["bible"], quota=4)
    assert vector.await_args.kwargs["oversampling"] == oversampling
    assert vector.await_args.kwargs["rescore"] == rescore


async def test_eval_arms_differing_only_in_params_get_their_own_pools():
    """Two arms that share HyDE but not the search params share one HyDE draw and
    retrieve separately: one pool for both would compare an arm against itself."""
    base = PIPELINES["hyde_cohere_luna"]
    oversampled2 = dataclasses.replace(base, name="os2", retrieval=dataclasses.replace(
        base.retrieval, qdrant_oversampling=2.0))
    unrescored = dataclasses.replace(base, name="norescore", retrieval=dataclasses.replace(
        base.retrieval, qdrant_rescore=False))
    configs = [base, oversampled2, unrescored]
    by_params = {
        (None, None): [_row(i) for i in range(0, 50)],
        (2.0, None): [_row(i) for i in range(100, 150)],
        (None, False): [_row(i) for i in range(200, 250)],
    }

    async def vectors(*_a, oversampling=None, rescore=None, **_kw):
        return {"bible": [RetrievalPath("hyde", by_params[(oversampling, rescore)])]}

    with (
        patch("app.rag.compare.shared_runner.embed.run", new=AsyncMock(return_value=[0.1])),
        patch("app.rag.compare.shared_runner.hyde_s25.run",
              new=AsyncMock(return_value={"bible": [[0.2]]})) as hyde,
        patch("app.rag.compare.shared_runner.retrieve_vector.run",
              new=AsyncMock(side_effect=vectors)) as vector,
        patch("app.rag.compare.shared_runner.retrieve_fts.run",
              new=AsyncMock(return_value={"bible": []})),
        patch("app.rag.compare.shared_runner.fetch_positions.run",
              new=AsyncMock(side_effect=lambda candidates: candidates)),
    ):
        artifacts = await shared_runner.capture("q", ["bible"], 4, configs)

    assert hyde.await_count == 1
    assert vector.await_count == 3

    def ids(name: str) -> set[str]:
        return {c.chunk_id for c in artifacts.candidate_pools[name]["bible"]}

    assert ids(base.name).isdisjoint(ids("os2"))
    assert ids(base.name).isdisjoint(ids("norescore"))
    assert ids("os2").isdisjoint(ids("norescore"))
