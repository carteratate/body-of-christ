"""The passage-role label must survive every hop from retrieval to ranked output.

39.3% of the Summa is objections Aquinas states in order to REFUTE. The label is the
only thing distinguishing them — `ingest/summa.py` strips the "Objection 1" prefix out
of `content` and into `unit_label`, so a candidate that loses the label along the way
reaches the reranker as bare "It would seem that..." with nothing marking it.

Each hop is tested separately because they fail independently: a field can be selected
but not mapped, mapped but not carried through rerank, carried but not serialised.
"""
from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.rag import pipeline
from app.rag.steps import explain, fetch_positions, retrieve_fts, rrf
from app.rag.steps.rerank_cohere import _as_ranked
from app.rag.steps.types import ChunkCandidate
from tests.fake_pool import FakePool
from tests.helpers import ranked_chunk


def _fts_row(**over):
    row = {
        "id": "c1", "content": "It would seem that...", "reference": "ST I q1 a1",
        "collection": "summa", "document_id": "d1", "document_title": "Summa Theologiae",
        "author": "Thomas Aquinas", "anchor": "a1", "chapter_key": "ck1",
        "position": 1, "annotation": None, "unit_label": "Objection 1",
        "rrf_score": 0.9,
    }
    row.update(over)
    return row


# --- hop 1: the FTS query must ask Postgres for the column ---

def test_fts_query_selects_unit_label():
    from app.corpus_schema import LEGACY

    assert "unit_label" in retrieve_fts.build_sql(LEGACY)


# --- hop 2: RRF builds ChunkCandidate from raw dicts ---

def test_rrf_propagates_unit_label_into_candidates():
    merged = rrf.run({}, {"summa": [_fts_row()]}, quota=4)
    assert merged["summa"][0].unit_label == "Objection 1"


def test_rrf_tolerates_a_missing_unit_label():
    """Most collections have no dialectical structure; absence is normal, not an error."""
    row = _fts_row()
    del row["unit_label"]
    merged = rrf.run({}, {"bible": [dict(row, collection="bible")]}, quota=4)
    assert merged["bible"][0].unit_label is None


# --- hop 3: reranking rebuilds the object; the label must be carried, not dropped ---

def _candidate(unit_label: str | None) -> ChunkCandidate:
    return ChunkCandidate(
        chunk_id="11111111-1111-1111-1111-111111111111",
        content="It would seem that...", reference="ST I q1 a1", collection="summa",
        document_id="d1", document_title="Summa Theologiae", author=None,
        rrf_score=0.9, position=None, unit_label=unit_label,
    )


def test_cohere_rerank_carries_unit_label_onto_the_ranked_chunk():
    assert _as_ranked(_candidate("Objection 1"), 0.8).unit_label == "Objection 1"


def test_listwise_rerank_carries_unit_label():
    from app.rag.steps.llm_rerank.listwise import _as_ranked as listwise_as_ranked
    from app.rag.steps.types import RankedChunk

    ranked = RankedChunk(
        chunk_id="c1", content="It would seem that...", reference="ST I q1 a1",
        collection="summa", document_id="d1", document_title="Summa Theologiae",
        author=None, reranker_score=0.5, unit_label="Objection 1",
    )
    assert listwise_as_ranked(ranked, 0.9, "luna").unit_label == "Objection 1"


# --- hop 4: the reranker prompts must explain what the label MEANS ---

def test_the_rerank_prompt_explains_objection_attribution():
    """The label is inert unless the model knows an objection is not the conclusion."""
    from app.rag.steps.llm_rerank.listwise import _LISTWISE_SYSTEM

    assert "Roles determine attribution" in _LISTWISE_SYSTEM
    assert '"Objection N"' in _LISTWISE_SYSTEM
    assert "not the author's conclusion" in _LISTWISE_SYSTEM
    assert '"I answer that"' in _LISTWISE_SYSTEM


@pytest.mark.parametrize("payload_label, stored_label", [
    # A payload without the label: the Postgres backfill is its only source.
    pytest.param(None, "Objection 1", id="backfills-a-missing-label"),
    # The payload already carries it; the backfill must leave it be.
    pytest.param("Objection 1", "SOMETHING ELSE", id="keeps-the-payloads-label"),
])
async def test_fetch_positions_fills_only_a_missing_unit_label(payload_label, stored_label):
    candidate = _candidate(payload_label)
    pool = FakePool()
    pool.conn.fetch.return_value = [{
        "id": candidate.chunk_id, "position": 7, "annotation": None,
        "chapter_key": "ck1", "unit_label": stored_label,
    }]

    with patch("app.rag.steps.fetch_positions.get_pool", return_value=pool):
        out = await fetch_positions.run({"summa": [candidate]})

    assert out["summa"][0].unit_label == "Objection 1"
    assert out["summa"][0].position == 7


async def test_payload_supplied_label_survives_a_degraded_fetch_positions():
    """With the label in the Qdrant payload, the degraded path keeps it."""
    from app.rag.steps.rerank_docs import llm_card

    with patch("app.rag.steps.fetch_positions.get_pool", return_value=None):
        out = await fetch_positions.run({"summa": [_candidate("Objection 1")]})

    assert out["summa"][0].unit_label == "Objection 1"
    assert "Objection 1" in llm_card(out["summa"][0])


# --- hop 0: the Qdrant payload mapping (fed by the step-2 payload reconcile) ---

def test_retrieve_vector_maps_unit_label_from_the_payload():
    """Mutation-undetected before this test existed. This is the hop the payload
    reconcile exists to feed: post-reconcile the label arrives here, not via the
    Postgres backfill."""
    import asyncio

    from app.rag.steps import retrieve_vector

    point = MagicMock()
    point.id = "55555555-5555-5555-5555-555555555555"
    point.payload = {
        "content": "It would seem that...", "collection": "summa",
        "document_id": "d1", "document_title": "Summa Theologiae",
        "reference": "ST I q1 a1", "unit_label": "Objection 1",
    }
    response = MagicMock()
    response.points = [point]
    client = AsyncMock()
    client.query_points = AsyncMock(return_value=response)

    with patch("app.rag.steps.retrieve_vector.get_qdrant_client", return_value=client):
        out = asyncio.run(retrieve_vector.run([0.1], {}, ["summa"], quota=4))

    assert out["summa"][0].rows[0]["unit_label"] == "Objection 1"


# --- final hop: the live SSE stream the user actually sees, and the explanation, the only
# place attributed prose is generated ---

async def test_a_live_search_sends_the_unit_label_to_the_card_and_the_explanation():
    """`retrievals.explanation` is persisted and re-served forever, so an explanation
    written as though an objection were Aquinas' teaching is durable, not transient."""
    explained = []

    async def stream_explanation(*args, **kwargs):
        explained.append(kwargs["unit_label"])
        yield "Because."

    result = MagicMock(
        chunks=[ranked_chunk(chunk_id="00000000-0000-0000-0000-000000000001",
                             collection="summa", unit_label="Objection 1")],
        outcome="success", collection_outcomes={"summa": "results"}, context={}, total_cost=0.0)
    with patch("app.rag.pipeline.run_pipeline", AsyncMock(return_value=result)), \
         patch("app.rag.pipeline.get_pool", return_value=None), \
         patch("app.rag.pipeline.stream_explanation", stream_explanation):
        events = [event async for event in pipeline.run_search_pipeline(
            query="grace", collections=["summa"], translation="WEB-C", quota=3, user_id=None)]

    [chunk] = [event for event in events if event["type"] == "chunk"]
    assert chunk["source"]["unit_label"] == "Objection 1"
    assert explained == ["Objection 1"]


def test_explain_prompt_explains_the_inversion_and_the_locator_exception():
    from app.rag.steps.explain import _EXPLAIN_SYSTEM

    assert "PASSAGE ROLE" in _EXPLAIN_SYSTEM
    assert "REFUTE" in _EXPLAIN_SYSTEM
    assert "locator" in _EXPLAIN_SYSTEM


@pytest.mark.parametrize("content, reference, collection, query, unit_label, header", [
    pytest.param("It would seem that...", "ST II-II q64 a6", "summa",
                 "is it lawful to kill the innocent", "Objection 1",
                 "Passage (ST II-II q64 a6 — Objection 1):", id="marks-the-role"),
    # Non-Summa references end with their label ("Can. 33"); repeating it is noise.
    pytest.param("The Christian faithful are bound...", "Code of Canon Law, Can. 33",
                 "church-law", "what does canon 33 require", "Can. 33",
                 "Passage (Code of Canon Law, Can. 33):",
                 id="omits-a-label-the-reference-already-contains"),
])
async def test_explain_header_carries_the_role_and_leaves_the_passage_text_alone(
    content, reference, collection, query, unit_label, header,
):
    """The role must not be appended to the passage, or the model may read it as part
    of the source text it is asked to be faithful to."""
    client = MagicMock()
    client.chat.completions.create = AsyncMock(side_effect=RuntimeError("stop after capture"))

    with patch.object(explain, "_client", client):
        async for _ in explain.stream(content, reference, collection, query,
                                      unit_label=unit_label):
            pass

    user = client.chat.completions.create.await_args.kwargs["messages"][1]["content"]
    assert header in user
    assert user.endswith(content)


def test_cohere_document_omits_a_redundant_role():
    from app.rag.steps.rerank_docs import cohere_document

    candidate = ChunkCandidate(
        chunk_id="c1", content="The Christian faithful...",
        reference="Code of Canon Law, Can. 33", collection="church-law",
        document_id="d1", document_title="Code of Canon Law",
        author=None, rrf_score=0.9, unit_label="Can. 33",
    )
    assert cohere_document(candidate) == "[Code of Canon Law, Can. 33] The Christian faithful..."


def test_cohere_only_pipelines_are_segmented_for_the_document_change():
    """cohere_document now injects the label, so Cohere's INPUT changed. Without a
    marker, pre- and post-change hyde_cohere runs both record None and pool."""
    from app.rag.steps.rerank import RerankConfig, contract_version

    assert contract_version(RerankConfig(use_cohere=True, llm_provider=None)) is not None
