"""Focused tests for responsive bookmark mutations."""

from datetime import datetime, timezone
from unittest.mock import AsyncMock, patch

import asyncpg
from fastapi.testclient import TestClient

from app.routes.bookmarks import _write_rate_timestamps, router
from tests.helpers import route_client


USER_ID = "00000000-0000-0000-0000-000000000001"
CHUNK_ID = "00000000-0000-0000-0000-000000000002"
BOOKMARK_ID = "00000000-0000-0000-0000-000000000003"


def _client() -> TestClient:
    _write_rate_timestamps.clear()
    return route_client(router, USER_ID)


def test_create_bookmark_uses_one_upsert_round_trip():
    pool = AsyncMock()
    pool.fetchrow.return_value = {
        "id": BOOKMARK_ID,
        "created_at": __import__("datetime").datetime.now(__import__("datetime").timezone.utc),
    }
    with patch("app.routes.bookmarks.get_pool", return_value=pool):
        response = _client().post("/v1/bookmarks", json={"chunk_id": CHUNK_ID})

    assert response.status_code == 201
    assert pool.fetchrow.await_count == 1
    assert "ON CONFLICT (user_id, chunk_id)" in pool.fetchrow.await_args.args[0]
    assert "DO UPDATE" in pool.fetchrow.await_args.args[0]


def test_create_bookmark_maps_missing_chunk_to_404():
    pool = AsyncMock()
    pool.fetchrow.side_effect = asyncpg.ForeignKeyViolationError("fk")
    with patch("app.routes.bookmarks.get_pool", return_value=pool):
        response = _client().post("/v1/bookmarks", json={"chunk_id": CHUNK_ID})

    assert response.status_code == 404
    assert response.json()["detail"] == "Chunk not found"


def test_create_bookmark_rejects_invalid_uuid_without_db_call():
    pool = AsyncMock()
    with patch("app.routes.bookmarks.get_pool", return_value=pool):
        response = _client().post("/v1/bookmarks", json={"chunk_id": "bad"})

    assert response.status_code == 422
    pool.fetchrow.assert_not_awaited()


def test_list_bookmarks_is_newest_first():
    pool = AsyncMock()
    pool.fetch.return_value = []
    with patch("app.routes.bookmarks.get_pool", return_value=pool):
        response = _client().get("/v1/bookmarks")

    assert response.status_code == 200
    assert "ORDER BY b.created_at DESC, b.id DESC" in pool.fetch.await_args.args[0]


def test_list_bookmarks_carries_unit_label():
    """A bookmark is the longest-lived surface in the product.

    39.3% of the Summa is objections Aquinas states in order to REFUTE. Without the
    label a bookmarked objection renders as ordinary teaching indefinitely — the same
    gap step 3 closed on the live stream and the search-history restore.
    """
    pool = AsyncMock()
    pool.fetch.return_value = [
        {
            "id": "00000000-0000-0000-0000-0000000000b1",
            "chunk_id": "00000000-0000-0000-0000-0000000000c1",
            "created_at": datetime(2026, 8, 20, tzinfo=timezone.utc),
            "note": None,
            "content": "It would seem that in some cases it is lawful...",
            "reference": "Summa Theologiae, II-II, Question 64, Article 6",
            "anchor": "summa-2-2-64-6",
            "chapter_key": "second-part-question-64",
            "unit_label": "Objection 1",
            "document_id": "00000000-0000-0000-0000-0000000000d1",
            "collection": "summa",
            "document_title": "Summa Theologiae",
            "author": "Thomas Aquinas",
        }
    ]
    with patch("app.routes.bookmarks.get_pool", return_value=pool):
        response = _client().get("/v1/bookmarks")

    assert response.status_code == 200
    body = response.json()
    bookmark = body["bookmarks"][0] if isinstance(body, dict) else body[0]
    assert bookmark["chunk"]["source"]["unit_label"] == "Objection 1"


def test_bookmark_ids_carry_no_passage():
    pool = AsyncMock()
    pool.fetch.return_value = [{"id": BOOKMARK_ID, "chunk_id": CHUNK_ID}]
    with patch("app.routes.bookmarks.get_pool", return_value=pool):
        response = _client().get("/v1/bookmarks/ids")

    assert response.json() == {"bookmarks": [{"id": BOOKMARK_ID, "chunk_id": CHUNK_ID}]}
    sql, user = pool.fetch.await_args.args
    assert "user_id = $1" in sql and "content" not in sql
    assert user == USER_ID


def test_bookmark_ids_need_an_account():
    from fastapi import FastAPI

    app = FastAPI()
    app.include_router(router, prefix="/v1")
    assert TestClient(app).get("/v1/bookmarks/ids").status_code == 401
