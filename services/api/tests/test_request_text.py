"""Text a request carries can always be stored: a null character is dropped, broken Unicode is
refused with a 422 in every free-text field, and the refusal itself can always be sent."""
import base64
import datetime
import json
import uuid
from unittest.mock import AsyncMock, patch

import pytest
from fastapi.testclient import TestClient

from app.deps.auth import get_current_user, get_optional_current_user
from app.main import app
from app.models.auth import AuthUser
from app.routes.search import _decode_history_cursor, list_searches
from tests.pg_cluster import pool_on
from tests.test_corpus_facts_migration import corpus_cluster
from tests.test_corpus_lifecycle import SEED, USER_TABLES, _user
from tests.test_question_history import AS_IN_0005

ID = "00000000-0000-0000-0000-000000000001"
TOKEN = "guest-session-token-with-at-least-32-characters"
BAD_TEXT = "\\ud800"  # an unpaired surrogate


@pytest.fixture
def client():
    user = AuthUser(user_id=ID)
    app.dependency_overrides[get_current_user] = lambda: user
    app.dependency_overrides[get_optional_current_user] = lambda: user
    try:
        # A crash in the error handler itself fails the test.
        yield TestClient(app)
    finally:
        app.dependency_overrides.clear()


SEARCH_BODY = '{"query": "grace", "filters": {"collections": ["papal"], %s}}'
BODIES = [
    ("POST", "/v1/search", '{"query": "grace%s", "filters": {"collections": ["bible"]}}'),
    ("POST", "/v1/search", '{"query": "grace", "filters": {"collections": ["bible", "%s"]}}'),
    ("POST", "/v1/search", SEARCH_BODY % '"translation": "%s"'),
    ("POST", "/v1/search", SEARCH_BODY % '"scopes": {"%s": {"genres": ["letter"]}}'),
    ("POST", "/v1/search", SEARCH_BODY % '"scopes": {"papal": {"genres": ["%s"]}}'),
    ("POST", "/v1/search", SEARCH_BODY % '"scopes": {"papal": {"issuers": ["%s"]}}'),
    ("POST", "/v1/search", SEARCH_BODY % '"scopes": {"papal": {"documents": ["%s"]}}'),
    ("POST", "/v1/search/guest",
     '{"query": "grace%s", "session_token": "' + TOKEN + '", "filters": {"collections": ["bible"]}}'),
    ("POST", "/v1/evaluate", '{"query": "grace%s"}'),
    ("POST", "/v1/evaluate/explain",
     '{"query": "grace%s", "scores": [{"collection": "bible", "score": 0.5}]}'),
    ("PATCH", f"/v1/bookmarks/{ID}", '{"note": "mine%s"}'),
    ("POST", "/v1/product-feedback", '{"category": "bug", "message": "long enough to send%s"}'),
    ("POST", "/v1/product-feedback",
     '{"category": "bug", "message": "long enough to send", "route": "/search%s"}'),
    ("PUT", f"/v1/reading-progress/{ID}", '{"chapter_key": "c%s"}'),
    ("PUT", f"/v1/reading-progress/{ID}", '{"chapter_key": "c", "anchor": "a%s"}'),
    ("PUT", "/v1/preferences", '{"preferred_translation": "%s"}'),
    ("PUT", "/v1/preferences", '{"default_collections": ["%s"]}'),
]


@pytest.mark.parametrize(("method", "path", "body"), BODIES)
def test_a_field_refuses_text_that_cannot_be_stored(client, method, path, body):
    spend = AsyncMock()
    with patch("app.routes.guest_search._try_record_trial", spend):
        response = client.request(method, path, content=body % BAD_TEXT,
                                  headers={"content-type": "application/json"})
    assert response.status_code == 422, response.text
    assert response.json()["detail"]
    spend.assert_not_awaited()


def test_a_null_character_is_dropped_from_every_field():
    from app.models.bookmarks import BookmarkNoteUpdate
    from app.models.product_feedback import ProductFeedbackCreate
    from app.models.search import SearchRequest
    from app.routes.guest_search import GuestSearchRequest

    filters = {"collections": ["bi\x00ble"]}
    for request in (SearchRequest(query="gr\x00ace\x00", filters=filters),
                    GuestSearchRequest(query="\x00grace", filters=filters, session_token=TOKEN)):
        assert (request.query, request.filters.collections) == ("grace", ["bible"])
    assert BookmarkNoteUpdate(note="mi\x00ne").note == "mine"
    sent = ProductFeedbackCreate(category="bug", message="long enough\x00 to send")
    assert sent.message == "long enough to send"


@pytest.mark.parametrize("path", ["/v1/search", "/v1/search/guest"])
def test_a_question_of_null_characters_alone_is_blank(client, path):
    body = {"query": "\x00\x00", "filters": {"collections": ["bible"]}, "session_token": TOKEN}
    assert client.post(path, json=body).status_code == 422


@pytest.mark.parametrize("score", ["NaN", "Infinity", "-Infinity"])
def test_a_score_that_is_not_a_number_is_refused(client, score):
    response = client.post(
        "/v1/evaluate/explain", headers={"content-type": "application/json"},
        content='{"query": "grace", "scores": [{"collection": "bible", "score": %s}]}' % score)
    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"] == ["body", "scores", 0, "score"]


def test_an_ordinary_refusal_keeps_fastapis_own_answer(client):
    error = client.post("/v1/evaluate", json={"query": ""}).json()["detail"][0]
    assert error["type"] == "string_too_short" and error["input"] == ""
    assert error["loc"] == ["body", "query"]


@pytest.mark.parametrize("text", ["Qu’est-ce que la grâce ?", "χάρις", "恩典", "🙏", "a\nb\tc", "חֶסֶד"])
def test_every_language_and_line_break_is_still_accepted(text):
    from app.models.bookmarks import BookmarkNoteUpdate
    from app.models.evaluate import EvaluateRequest

    assert EvaluateRequest(query=text).query == text
    assert BookmarkNoteUpdate(note=text).note == text


def _cursor(when: str) -> str:
    return base64.urlsafe_b64encode(f"{when}|{ID}".encode()).decode().rstrip("=")


@pytest.mark.parametrize("when", ["0001-01-01T00:00:00+14:00", "9999-12-31T23:59:59-14:00"])
def test_a_history_cursor_past_the_calendar_is_refused(client, when):
    with patch("app.routes.search.get_pool", return_value=AsyncMock()):
        response = client.get("/v1/searches", params={"cursor": _cursor(when)})
    assert response.status_code == 422
    assert json.loads(response.content)["detail"] == "Invalid history cursor"


def test_a_history_cursor_keeps_its_moment():
    when, search_id = _decode_history_cursor(_cursor("2026-12-31T20:00:00.123456-05:00"))
    assert when == datetime.datetime(2027, 1, 1, 1, 0, 0, 123456, tzinfo=datetime.timezone.utc)
    assert search_id == uuid.UUID(ID)


@pytest.mark.real_corpus_schema
async def test_every_cursor_let_through_can_be_asked_of_the_database():
    with corpus_cluster("tc-cursor-", USER_TABLES, SEED + AS_IN_0005) as cluster:
        async with pool_on(cluster, "app.routes.search"):
            for when, found in (("0001-01-01T00:00:00+00:00", 0), ("9999-12-31T23:59:59+00:00", 1)):
                page = await list_searches(limit=50, cursor=_cursor(when), q=None, user=_user())
                assert len(page.searches) == found
