"""Security and data-integrity tests for POST /v1/labels."""

from unittest.mock import AsyncMock, patch

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.deps.auth import get_current_user
from app.models.auth import AuthUser
from app.routes.labels import router
from tests.fake_pool import mock_pool


USER_ID = "00000000-0000-0000-0000-000000000001"
SEARCH_ID = "00000000-0000-0000-0000-000000000002"
CHUNK_ID = "00000000-0000-0000-0000-000000000003"
LABEL_ID = "00000000-0000-0000-0000-000000000004"


def _app() -> FastAPI:
    app = FastAPI()
    app.include_router(router, prefix="/v1")

    async def user() -> AuthUser:
        return AuthUser(user_id=USER_ID)

    app.dependency_overrides[get_current_user] = user
    return app


def _body(label: str = "up") -> dict[str, str]:
    return {"chunk_id": CHUNK_ID, "search_id": SEARCH_ID, "label": label}


def test_label_uses_canonical_persisted_rank():
    conn = AsyncMock()
    conn.fetchval = AsyncMock(side_effect=[SEARCH_ID, 7])
    conn.fetchrow = AsyncMock(return_value={"id": LABEL_ID})

    with patch("app.routes.labels.get_pool", return_value=mock_pool(conn)):
        response = TestClient(_app()).post("/v1/labels", json=_body())

    assert response.status_code == 201
    assert response.json() == {"label_id": LABEL_ID}
    assert conn.fetchrow.await_args.args[-2:] == ("up", 7)
    assert "DO UPDATE SET label" in conn.fetchrow.await_args.args[0]  # changing a thumb replaces it


def test_foreign_or_missing_search_is_rejected():
    conn = AsyncMock()
    conn.fetchval = AsyncMock(return_value=None)
    with patch("app.routes.labels.get_pool", return_value=mock_pool(conn)):
        response = TestClient(_app()).post("/v1/labels", json=_body())
    assert response.status_code == 404
    assert response.json()["detail"] == "Search not found"
    conn.fetchrow.assert_not_awaited()


def test_chunk_not_in_search_is_rejected():
    conn = AsyncMock()
    conn.fetchval = AsyncMock(side_effect=[SEARCH_ID, None])
    with patch("app.routes.labels.get_pool", return_value=mock_pool(conn)):
        response = TestClient(_app()).post("/v1/labels", json=_body())
    assert response.status_code == 404
    assert response.json()["detail"] == "Retrieval not found"
    conn.fetchrow.assert_not_awaited()


def test_no_pool_returns_sanitized_503():
    with patch("app.routes.labels.get_pool", return_value=None):
        response = TestClient(_app()).post("/v1/labels", json=_body())
    assert response.status_code == 503
    assert response.json()["detail"] == "Service temporarily unavailable"


def test_database_error_returns_sanitized_503():
    conn = AsyncMock()
    conn.fetchval = AsyncMock(side_effect=Exception("password secret in DB failure"))
    with patch("app.routes.labels.get_pool", return_value=mock_pool(conn)):
        response = TestClient(_app(), raise_server_exceptions=False).post("/v1/labels", json=_body())
    assert response.status_code == 503
    assert response.json()["detail"] == "Service temporarily unavailable"
    assert "password" not in response.text
