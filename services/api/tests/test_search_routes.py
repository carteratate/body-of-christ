"""Tests for search validation, history, restore, and deletion routes."""
import datetime
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

from app.deps.auth import get_current_user
from app.models.auth import AuthUser
from app.models.search import SearchFilters, SearchRequest
from app.rag.constants import VALID_COLLECTIONS
from app.rag.steps.types import RankedChunk
from app.routes.search import _resolve_search_plan, router

USER_ID = "00000000-0000-0000-0000-000000000001"
SEARCH_ID = "00000000-0000-0000-0000-000000000009"
SEARCH_ID_2 = "00000000-0000-0000-0000-000000000010"
SEARCH_ID_3 = "00000000-0000-0000-0000-000000000011"


def _client() -> TestClient:
    app = FastAPI()
    app.include_router(router, prefix="/v1")
    app.dependency_overrides[get_current_user] = lambda: AuthUser(user_id=USER_ID)
    return TestClient(app)


@pytest.mark.asyncio
async def test_resolve_search_plan_returns_normalized_valid_subset():
    body = SearchRequest(
        query="grace",
        filters=SearchFilters(collections=["bible", "not-a-collection"], translation="CPDV"),
        quota=3,
    )
    result = await _resolve_search_plan(body)
    assert result.collections == ("bible",)


@pytest.mark.asyncio
async def test_resolve_search_plan_keeps_400_when_all_collections_are_invalid():
    body = SearchRequest(
        query="grace",
        filters=SearchFilters(collections=["not-a-collection", "also-invalid"], translation="CPDV"),
        quota=3,
    )
    with pytest.raises(HTTPException) as exc_info:
        await _resolve_search_plan(body)
    assert exc_info.value.status_code == 400


@pytest.mark.asyncio
async def test_resolve_search_plan_keeps_400_when_collections_are_empty():
    body = SearchRequest(
        query="grace",
        filters=SearchFilters(collections=[], translation="CPDV"),
        quota=3,
    )
    with pytest.raises(HTTPException) as exc_info:
        await _resolve_search_plan(body)
    assert exc_info.value.status_code == 400


@pytest.mark.asyncio
async def test_resolve_search_plan_accepts_all_valid():
    body = SearchRequest(
        query="grace",
        filters=SearchFilters(
            collections=list(VALID_COLLECTIONS),
            translation="CPDV",
        ),
        quota=3,
    )
    result = await _resolve_search_plan(body)
    assert set(result.collections) == set(VALID_COLLECTIONS)


def test_focused_search_rejects_multiple_collections_before_rate_limit():
    pool = AsyncMock()
    with patch("app.routes.search.get_pool", return_value=pool):
        response = _client().post(
            "/v1/search",
            json={
                "query": "grace",
                "filters": {"collections": ["bible", "catechism"]},
                "quota": 10,
            },
        )

    assert response.status_code == 422
    pool.fetchrow.assert_not_awaited()


def test_focused_search_rejects_zero_valid_collections_with_422_before_rate_limit():
    pool = AsyncMock()
    with patch("app.routes.search.get_pool", return_value=pool):
        response = _client().post(
            "/v1/search",
            json={
                "query": "grace",
                "filters": {"collections": []},
                "quota": 10,
            },
        )

    assert response.status_code == 422
    pool.fetchrow.assert_not_awaited()


def test_focused_search_normalizes_duplicates_and_reaches_pipeline():
    captured = {}
    pool = AsyncMock()
    pool.fetchrow.return_value = {"rate_count": 1, "quota_count": 1}

    async def fake_pipeline(**kwargs):
        captured.update(kwargs)
        yield {"type": "done", "search_id": "search-1", "result_count": 0}

    with patch("app.routes.search.get_pool", return_value=pool), \
         patch("app.routes.search.run_search_pipeline", fake_pipeline):
        response = _client().post(
            "/v1/search",
            json={
                "query": "grace",
                "filters": {"collections": ["bible", "bible"]},
                "quota": 10,
            },
        )

    assert response.status_code == 200
    assert captured["collections"] == ["bible"]
    assert captured["quota"] == 10
    pool.fetchrow.assert_awaited_once()


async def _no_explanation(*args, **kwargs):
    return
    yield


def test_a_search_sent_with_an_old_translation_saves_web_c():
    result = MagicMock()
    result.chunks = [RankedChunk(
        chunk_id="00000000-0000-0000-0000-000000000012", content="Grace abounds.",
        reference="Romans 5:20", collection="bible",
        document_id="00000000-0000-0000-0000-000000000013", document_title="Romans",
        author=None, reranker_score=0.9,
    )]
    result.outcome = "success"
    result.collection_outcomes = {"bible": "results"}
    result.delivery_outcome = None
    result.total_cost = 0.0
    result.context = {}
    conn = MagicMock()
    conn.execute = AsyncMock()
    conn.executemany = AsyncMock()
    conn.transaction.return_value = AsyncMock(
        __aenter__=AsyncMock(), __aexit__=AsyncMock(return_value=False))
    pool = MagicMock()
    pool.fetchrow = AsyncMock(return_value={"rate_count": 1, "quota_count": 1})
    pool.acquire.return_value = AsyncMock(
        __aenter__=AsyncMock(return_value=conn), __aexit__=AsyncMock(return_value=False))

    with patch("app.routes.search.get_pool", return_value=pool), \
         patch("app.rag.pipeline.get_pool", return_value=pool), \
         patch("app.rag.pipeline.run_pipeline", AsyncMock(return_value=result)), \
         patch("app.rag.pipeline.stream_explanation", _no_explanation):
        response = _client().post("/v1/search", json={
            "query": "grace",
            "filters": {"collections": ["bible"], "translation": "CPDV"},
            "quota": 3,
        })

    assert response.status_code == 200
    saved = [call for call in conn.execute.await_args_list
             if "INSERT INTO searches" in call.args[0]]
    assert saved, "the search was not saved"
    filters = next(arg for arg in saved[0].args if isinstance(arg, dict))
    assert filters["translation"] == "WEB-C"


def test_delete_search_returns_204_on_success():
    pool = AsyncMock()
    pool.execute.return_value = "DELETE 1"
    with patch("app.routes.search.get_pool", return_value=pool):
        response = _client().delete(f"/v1/searches/{SEARCH_ID}")

    assert response.status_code == 204
    assert "WHERE id = $1 AND user_id = $2" in pool.execute.await_args.args[0]


def test_search_history_returns_an_opaque_next_cursor():
    pool = AsyncMock()
    now = datetime.datetime(2026, 8, 4, 16, 0, tzinfo=datetime.timezone.utc)
    pool.fetch.return_value = [
        {"id": SEARCH_ID, "query": "grace", "filters": {}, "result_count": 3, "created_at": now},
        {"id": SEARCH_ID_2, "query": "hope", "filters": {}, "result_count": 2, "created_at": now - datetime.timedelta(minutes=1)},
        {"id": SEARCH_ID_3, "query": "charity", "filters": {}, "result_count": 1, "created_at": now - datetime.timedelta(minutes=2)},
    ]
    with patch("app.routes.search.get_pool", return_value=pool):
        response = _client().get("/v1/searches?limit=2")

    assert response.status_code == 200
    body = response.json()
    assert [item["id"] for item in body["searches"]] == [SEARCH_ID, SEARCH_ID_2]
    assert body["next_cursor"]
    assert pool.fetch.await_args.args[-1] == 3


def test_search_history_rejects_an_invalid_cursor_without_db_call():
    pool = AsyncMock()
    with patch("app.routes.search.get_pool", return_value=pool):
        response = _client().get("/v1/searches?cursor=not-a-valid-cursor")

    assert response.status_code == 422
    pool.fetch.assert_not_awaited()


def test_search_history_cursor_uses_timestamp_and_id_tie_breaker():
    pool = AsyncMock()
    same_time = datetime.datetime(2026, 8, 4, 16, 0, tzinfo=datetime.timezone.utc)
    pool.fetch.side_effect = [
        [
            {"id": SEARCH_ID_3, "query": "three", "filters": {}, "result_count": 1, "created_at": same_time},
            {"id": SEARCH_ID_2, "query": "two", "filters": {}, "result_count": 1, "created_at": same_time},
            {"id": SEARCH_ID, "query": "one", "filters": {}, "result_count": 1, "created_at": same_time},
        ],
        [
            {"id": SEARCH_ID, "query": "one", "filters": {}, "result_count": 1, "created_at": same_time},
        ],
    ]
    with patch("app.routes.search.get_pool", return_value=pool):
        first = _client().get("/v1/searches?limit=2").json()
        second = _client().get(f"/v1/searches?limit=2&cursor={first['next_cursor']}").json()

    assert [item["id"] for item in first["searches"]] == [SEARCH_ID_3, SEARCH_ID_2]
    assert [item["id"] for item in second["searches"]] == [SEARCH_ID]
    second_args = pool.fetch.await_args_list[1].args
    assert second_args[2] == same_time
    assert str(second_args[3]) == SEARCH_ID_2


def test_search_history_query_uses_literal_substring_matching():
    pool = AsyncMock()
    pool.fetch.return_value = []
    with patch("app.routes.search.get_pool", return_value=pool):
        response = _client().get("/v1/searches?q=%25_%5C")

    assert response.status_code == 200
    sql = pool.fetch.await_args.args[0]
    assert "strpos(lower(query), lower($4))" in sql
    assert pool.fetch.await_args.args[4] == "%_\\"


def test_delete_search_missing_row_returns_404():
    pool = AsyncMock()
    pool.execute.return_value = "DELETE 0"
    with patch("app.routes.search.get_pool", return_value=pool):
        response = _client().delete(f"/v1/searches/{SEARCH_ID}")

    assert response.status_code == 404


def test_delete_search_rejects_invalid_uuid_without_db_call():
    pool = AsyncMock()
    with patch("app.routes.search.get_pool", return_value=pool):
        response = _client().delete("/v1/searches/not-a-uuid")

    assert response.status_code == 422
    pool.execute.assert_not_awaited()


def test_restore_reports_missing_historical_results():
    pool = AsyncMock()
    pool.fetchrow.return_value = {
        "id": SEARCH_ID,
        "query": "grace",
        "filters": {"collections": ["bible", "catechism"], "translation": "WEB-C", "quota": 5},
        "result_count": 3,
    }
    pool.fetch.return_value = []
    with patch("app.routes.search.get_pool", return_value=pool):
        response = _client().get(f"/v1/searches/{SEARCH_ID}/results")

    assert response.status_code == 200
    body = response.json()
    assert body["restore_status"] == "results_unavailable"
    assert body["expected_result_count"] == 3
    assert body["results"] == []
    assert body["filters"] == {"collections": ["bible", "catechism"], "translation": "WEB-C", "quota": 5}


def test_restore_of_genuine_empty_search_is_complete():
    pool = AsyncMock()
    pool.fetchrow.return_value = {
        "id": SEARCH_ID,
        "query": "grace",
        "result_count": 0,
    }
    pool.fetch.return_value = []
    with patch("app.routes.search.get_pool", return_value=pool):
        response = _client().get(f"/v1/searches/{SEARCH_ID}/results")

    assert response.status_code == 200
    body = response.json()
    assert body["restore_status"] == "complete"
    assert body["expected_result_count"] == 0


def test_restore_returns_saved_focused_delivery_reason():
    pool = AsyncMock()
    pool.fetchrow.return_value = {
        "id": SEARCH_ID,
        "query": "grace",
        "filters": {
            "collections": ["bible"],
            "translation": "CPDV",
            "quota": 10,
            "delivery_outcome": "underfilled",
        },
        "result_count": 1,
    }
    pool.fetch.return_value = [{
        "rank": 1,
        "reranker_score": 0.82,
        "explanation": None,
        "chunk_id": "00000000-0000-0000-0000-000000000012",
        "content": "Grace abounds.",
        "reference": "Romans 5:20",
        "position": 1,
        "anchor": None,
        "chapter_key": None,
        "unit_label": None,
        "collection": "bible",
        "document_title": "Romans",
        "author": None,
        "document_id": "00000000-0000-0000-0000-000000000013",
    }]

    with patch("app.routes.search.get_pool", return_value=pool):
        response = _client().get(f"/v1/searches/{SEARCH_ID}/results")

    assert response.status_code == 200
    assert response.json()["delivery_outcome"] == "underfilled"
    assert response.json()["restore_status"] == "complete"


def test_restore_returns_saved_search_and_collection_outcomes():
    pool = AsyncMock()
    pool.fetchrow.return_value = {
        "id": SEARCH_ID,
        "query": "grace",
        "filters": {
            "collections": ["bible", "catechism"],
            "translation": "CPDV",
            "quota": 5,
            "outcome": "degraded_success",
            "collection_outcomes": {
                "bible": "results",
                "catechism": "retrieval_failed",
            },
        },
        "result_count": 0,
    }
    pool.fetch.return_value = []

    with patch("app.routes.search.get_pool", return_value=pool):
        response = _client().get(f"/v1/searches/{SEARCH_ID}/results")

    assert response.status_code == 200
    assert response.json()["outcome"] == "degraded_success"
    assert response.json()["collection_outcomes"] == {
        "bible": "results",
        "catechism": "retrieval_failed",
    }


def test_restore_ignores_outcome_metadata_for_unsaved_collections():
    pool = AsyncMock()
    pool.fetchrow.return_value = {
        "id": SEARCH_ID,
        "query": "grace",
        "filters": {
            "collections": ["bible"],
            "translation": "CPDV",
            "quota": 5,
            "outcome": "degraded_success",
            "collection_outcomes": {
                "bible": "results",
                "private-collection": "retrieval_failed",
            },
        },
        "result_count": 0,
    }
    pool.fetch.return_value = []

    with patch("app.routes.search.get_pool", return_value=pool):
        response = _client().get(f"/v1/searches/{SEARCH_ID}/results")

    assert response.status_code == 200
    assert response.json()["outcome"] == "degraded_success"
    assert response.json()["collection_outcomes"] == {"bible": "results"}


def test_restore_of_an_old_cpdv_search_works_and_returns_its_filters_as_saved():
    # Past searches keep the label they were saved with: they are history, and the web
    # reads an old label as WEB-C when it rebuilds the request.
    pool = AsyncMock()
    pool.fetchrow.return_value = {
        "id": SEARCH_ID,
        "query": "grace",
        "filters": {"collections": ["bible"], "translation": "CPDV", "quota": 3,
                    "outcome": "success", "collection_outcomes": {"bible": "results"}},
        "result_count": 1,
    }
    pool.fetch.return_value = [{
        "rank": 1,
        "reranker_score": 0.82,
        "explanation": None,
        "chunk_id": "00000000-0000-0000-0000-000000000012",
        "content": "Grace abounds.",
        "reference": "Romans 5:20",
        "position": 1,
        "anchor": None,
        "chapter_key": None,
        "unit_label": None,
        "collection": "bible",
        "document_title": "Romans",
        "author": None,
        "document_id": "00000000-0000-0000-0000-000000000013",
    }]

    with patch("app.routes.search.get_pool", return_value=pool):
        response = _client().get(f"/v1/searches/{SEARCH_ID}/results")

    assert response.status_code == 200
    body = response.json()
    assert body["restore_status"] == "complete"
    assert len(body["results"]) == 1
    assert body["filters"]["translation"] == "CPDV"


def test_restore_keeps_historical_rows_without_outcomes_compatible():
    pool = AsyncMock()
    pool.fetchrow.return_value = {
        "id": SEARCH_ID,
        "query": "grace",
        "filters": {"collections": ["bible"], "translation": "CPDV", "quota": 5},
        "result_count": 0,
    }
    pool.fetch.return_value = []

    with patch("app.routes.search.get_pool", return_value=pool):
        response = _client().get(f"/v1/searches/{SEARCH_ID}/results")

    assert response.status_code == 200
    assert response.json()["outcome"] is None
    assert response.json()["collection_outcomes"] is None


@pytest.mark.parametrize(
    ("outcome", "collection_outcome", "result_count", "rows"),
    [
        ("success", "results", 1, [{
            "rank": 1,
            "reranker_score": 0.82,
            "explanation": None,
            "chunk_id": "00000000-0000-0000-0000-000000000012",
            "content": "Grace abounds.",
            "reference": "Romans 5:20",
            "position": 1,
            "anchor": None,
            "chapter_key": None,
            "unit_label": None,
            "collection": "bible",
            "document_title": "Romans",
            "author": None,
            "document_id": "00000000-0000-0000-0000-000000000013",
        }]),
        ("no_candidates", "no_candidates", 0, []),
    ],
)
def test_restore_returns_saved_success_and_no_candidate_outcomes(
    outcome, collection_outcome, result_count, rows,
):
    pool = AsyncMock()
    pool.fetchrow.return_value = {
        "id": SEARCH_ID,
        "query": "grace",
        "filters": {
            "collections": ["bible"],
            "translation": "CPDV",
            "quota": 5,
            "outcome": outcome,
            "collection_outcomes": {"bible": collection_outcome},
        },
        "result_count": result_count,
    }
    pool.fetch.return_value = rows

    with patch("app.routes.search.get_pool", return_value=pool):
        response = _client().get(f"/v1/searches/{SEARCH_ID}/results")

    assert response.status_code == 200
    assert response.json()["outcome"] == outcome
    assert response.json()["collection_outcomes"] == {"bible": collection_outcome}
    assert response.json()["restore_status"] == "complete"


def test_restore_preserves_document_author_on_result_cards():
    pool = AsyncMock()
    pool.fetchrow.return_value = {
        "id": SEARCH_ID,
        "query": "providence",
        "filters": {"collections": ["summa"]},
        "result_count": 1,
    }
    pool.fetch.return_value = [
        {
            "rank": 1,
            "reranker_score": 0.91,
            "explanation": "Directly relevant",
            "chunk_id": "00000000-0000-0000-0000-000000000012",
            "content": "All things are subject to divine providence.",
            "reference": "Summa Theologiae, First Part, Question 22, Article 2",
            "position": 1,
            "anchor": "summa-1-22-2",
            "chapter_key": "first-part-question-22",
            "unit_label": "Objection 1",
            "collection": "summa",
            "document_title": "Summa Theologiae",
            "author": "Thomas Aquinas",
            "document_id": "00000000-0000-0000-0000-000000000013",
        }
    ]
    with patch("app.routes.search.get_pool", return_value=pool):
        response = _client().get(f"/v1/searches/{SEARCH_ID}/results")

    assert response.status_code == 200
    assert response.json()["results"][0]["source"]["author"] == "Thomas Aquinas"


def test_restore_preserves_unit_label_on_result_cards():
    """A restored search must mark an objection the same way the live stream does.

    The live SSE `chunk` event carries `source.unit_label`; if restore dropped it,
    reopening a saved search would present a passage Aquinas states in order to
    refute as though it were his teaching — the exact failure this field exists to
    prevent, reintroduced on a different code path.
    """
    pool = AsyncMock()
    pool.fetchrow.return_value = {
        "id": SEARCH_ID,
        "query": "is it lawful to kill the innocent",
        "filters": {"collections": ["summa"]},
        "result_count": 1,
    }
    pool.fetch.return_value = [
        {
            "rank": 1,
            "reranker_score": 0.42,
            "explanation": None,
            "chunk_id": "00000000-0000-0000-0000-000000000014",
            "content": "It would seem that in some cases it is lawful...",
            "reference": "Summa Theologiae, II-II, Question 64, Article 6",
            "position": 3,
            "anchor": "summa-2-2-64-6",
            "chapter_key": "second-part-question-64",
            "unit_label": "Objection 1",
            "collection": "summa",
            "document_title": "Summa Theologiae",
            "author": "Thomas Aquinas",
            "document_id": "00000000-0000-0000-0000-000000000013",
        }
    ]
    with patch("app.routes.search.get_pool", return_value=pool):
        response = _client().get(f"/v1/searches/{SEARCH_ID}/results")

    assert response.status_code == 200
    assert response.json()["results"][0]["source"]["unit_label"] == "Objection 1"


def test_restore_timeout_returns_bounded_gateway_timeout():
    pool = AsyncMock()
    pool.fetchrow.side_effect = TimeoutError
    with patch("app.routes.search.get_pool", return_value=pool):
        response = _client().get(f"/v1/searches/{SEARCH_ID}/results")

    assert response.status_code == 504
    assert response.json()["detail"] == "Saved search took too long to load"


def test_restore_without_0042_is_unchanged():
    """Corpus cleanup 2.4a: on a database without 0042 the restore runs today's SQL and
    returns today's response, plus the new optional fields at their defaults."""
    pool = AsyncMock()
    pool.fetchrow.return_value = {
        "id": SEARCH_ID, "query": "providence", "filters": {"collections": ["bible"]},
        "result_count": 1,
    }
    row = {
        "rank": 1, "reranker_score": 0.5, "explanation": "Relevant",
        "chunk_id": "00000000-0000-0000-0000-000000000012", "content": "In the beginning",
        "reference": "Gen 1:1", "position": 0, "anchor": "gen/1/1", "chapter_key": "gen/1",
        "unit_label": None, "collection": "bible", "document_title": "Genesis",
        "author": None, "document_id": "00000000-0000-0000-0000-000000000013",
    }
    pool.fetch.return_value = [row]
    with patch("app.routes.search.get_pool", return_value=pool):
        response = _client().get(f"/v1/searches/{SEARCH_ID}/results")

    sql = pool.fetch.await_args_list[0].args[0]
    assert "retired_at" not in sql and "corpus_" not in sql
    # No resolution or facts queries; the headings lookup (issue #445) is best-effort.
    assert [c for c in pool.fetch.await_args_list
            if "metadata->'headings'" not in c.args[0]] == pool.fetch.await_args_list[:1]
    assert response.status_code == 200
    body = response.json()
    result = body["results"][0]
    added_source = {k: result["source"].pop(k)
                    for k in ("facts", "language", "passage_note", "passage_author", "voice",
                              "text_source", "text_status", "official_latin_url", "card")}
    added_result = {k: result.pop(k) for k in ("status", "tombstone", "redirect")}
    assert added_source == dict.fromkeys(added_source)
    assert added_result == {"status": "current", "tombstone": None, "redirect": None}
    assert body == {
        "search_id": SEARCH_ID, "query": "providence", "filters": {"collections": ["bible"]},
        "results": [{
            "chunk_id": row["chunk_id"], "content": "In the beginning",
            "source": {
                "collection": "bible", "document_title": "Genesis", "author": None,
                "reference": "Gen 1:1", "document_id": row["document_id"], "position": 0,
                "anchor": "gen/1/1", "chapter_key": "gen/1", "unit_label": None,
                "reader_access": "full", "source_url": None, "source_credit": None,
            },
            "reranker_score": 0.5, "explanation": "Relevant", "context": None,
            "footnotes": [],
            "headings": [],
        }],
        "restore_status": "complete", "expected_result_count": 1,
        "delivery_outcome": None, "outcome": None, "collection_outcomes": None,
    }
