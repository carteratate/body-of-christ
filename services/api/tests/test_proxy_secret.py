"""The API answers only its own web server, and does not start in production unable to
tell."""
from unittest.mock import AsyncMock, patch

import pytest
from fastapi.testclient import TestClient

from app import main
from app.config import settings

SECRET = "s3cret-value"


@pytest.fixture()
def client(monkeypatch):
    monkeypatch.setattr(settings, "internal_api_secret", SECRET)
    return TestClient(main.app)


@pytest.mark.parametrize(("sent", "status"), [
    (SECRET.encode(), 200), (None, 401), (b"", 401), (b"s3cret", 401),
    (b"\xff\xfe\x80", 401), (SECRET.encode() + b"x", 401),
])
def test_only_the_exact_secret_is_let_in(client, sent, status):
    headers = [] if sent is None else [(b"x-internal-secret", sent)]
    assert client.get("/v1/questions", headers=headers).status_code == status


def test_health_needs_no_secret(client):
    assert client.get("/health").status_code == 200


@pytest.mark.parametrize("secret", [None, ""])
async def test_production_does_not_start_without_the_secret(monkeypatch, secret):
    monkeypatch.setattr(settings, "internal_api_secret", secret)
    monkeypatch.setattr(settings, "app_env", "production")
    opened = AsyncMock()
    with patch.object(main, "init_pool", opened), pytest.raises(RuntimeError, match="INTERNAL_API_SECRET"):
        async with main.lifespan(main.app):
            pass
    opened.assert_not_awaited()


@pytest.mark.parametrize(("env", "secret"), [("production", "x"), ("development", None)])
async def test_it_starts_with_the_secret_or_outside_production(monkeypatch, env, secret):
    monkeypatch.setattr(settings, "internal_api_secret", secret)
    monkeypatch.setattr(settings, "app_env", env)
    monkeypatch.setattr(main, "_search_readiness", lambda: {"database": True})
    with (patch.object(main, "init_pool", AsyncMock()), patch.object(main, "close_pool", AsyncMock()),
          patch.object(main, "get_pool", return_value=None)):
        async with main.lifespan(main.app):
            pass


def test_a_stray_final_slash_is_not_found_and_never_redirected(client):
    headers = {"x-internal-secret": SECRET.encode()}
    for path in ("/v1/questions/", "/v1/sources%2F", "/health/"):
        answer = client.get(path, headers=headers, follow_redirects=False)
        assert answer.status_code == 404 and "location" not in answer.headers


def test_no_route_ends_in_a_slash():
    """None needed the redirect: every address the web calls is the route's own."""
    assert not [p for p in main.app.openapi()["paths"] if p.endswith("/")]
