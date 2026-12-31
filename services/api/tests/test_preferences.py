from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient

from app.routes.preferences import router
from tests.fake_pool import mock_pool
from tests.helpers import route_client


USER_ID = "00000000-0000-0000-0000-000000000001"


def _client() -> TestClient:
    return route_client(router, USER_ID)


def _row(**overrides):
    return {
        "preferred_translation": "CPDV",
        "default_collections": ["bible"],
        "default_quota": 10,
        "last_standard_quota": 5,
        "theme": "dark",
        "result_card_style": "tint",
        **overrides,
    }


def _transactional_pool(*rows):
    conn = AsyncMock()
    conn.fetchrow.side_effect = rows
    pool = mock_pool(conn)
    return pool, conn


def test_get_preferences_returns_last_standard_quota():
    pool = AsyncMock()
    pool.fetchrow.return_value = _row()

    with patch("app.routes.preferences.get_pool", return_value=pool):
        response = _client().get("/v1/preferences")

    assert response.status_code == 200
    assert response.json()["last_standard_quota"] == 5
    assert "last_standard_quota" in pool.fetchrow.await_args.args[0]


def test_partial_update_validates_the_fully_merged_preference_row():
    pool, conn = _transactional_pool(_row())

    with patch("app.routes.preferences.get_pool", return_value=pool):
        response = _client().put(
            "/v1/preferences",
            json={"default_collections": ["bible", "catechism"], "default_quota": 10},
        )

    assert response.status_code == 422
    assert "exactly one collection" in response.json()["detail"]
    assert conn.fetchrow.await_count == 1


def test_a_stored_ten_does_not_refuse_a_wider_choice_from_a_page_that_sends_no_quota():
    from app.models.preferences import PreferencesUpdate
    from app.routes.preferences import _merge_preferences

    merged = _merge_preferences(PreferencesUpdate(default_collections=["bible", "catechism"]), _row())
    assert merged.default_collections == ["bible", "catechism"]
    assert merged.default_quota == merged.last_standard_quota


def test_standard_and_focused_defaults_can_be_saved_and_reloaded_through_the_api():
    saved = _row(default_quota=3, last_standard_quota=3)

    async def fetchrow(query, *args):
        nonlocal saved
        if "INSERT INTO user_preferences" in query:
            saved = {
                "preferred_translation": args[1],
                "default_collections": args[2],
                "default_quota": args[3],
                "last_standard_quota": args[4],
                "theme": args[5],
                "result_card_style": args[6],
            }
        return saved

    conn = AsyncMock()
    conn.fetchrow.side_effect = fetchrow
    pool = mock_pool(conn)
    pool.fetchrow = AsyncMock(side_effect=fetchrow)
    client = _client()

    with patch("app.routes.preferences.get_pool", return_value=pool):
        for quota, last_standard in [(3, 3), (4, 4), (5, 5), (10, 5)]:
            response = client.put("/v1/preferences", json={
                "default_collections": ["bible", "bible"],
                "default_quota": quota,
                "last_standard_quota": last_standard,
                "result_card_style": "plain",
            })
            assert response.status_code == 200
            restored = client.get("/v1/preferences")
            assert restored.status_code == 200
            assert restored.json()["default_quota"] == quota
            assert restored.json()["last_standard_quota"] == last_standard
            assert restored.json()["default_collections"] == ["bible"]
            assert restored.json()["result_card_style"] == "plain"


def _put(stored, **body):
    """What a PUT stores and answers for an account whose row is `stored`."""
    async def fetchrow(query, *args):
        if "INSERT INTO user_preferences" not in query:
            return stored
        return dict(zip(_row(), args[1:], strict=True))

    conn = AsyncMock()
    conn.fetchrow.side_effect = fetchrow
    with patch("app.routes.preferences.get_pool", return_value=mock_pool(conn)):
        response = _client().put("/v1/preferences", json=body)
    assert response.status_code == 200
    return response.json()["preferred_translation"]


def test_a_chosen_bible_is_saved_and_kept_by_later_saves_of_other_settings():
    assert _put(_row(), preferred_translation="DRA") == "DRA"
    assert _put(_row(preferred_translation="DRA"), theme="light") == "DRA"
    assert _put(_row(preferred_translation="DRA"), preferred_translation="WEB-C") == "WEB-C"
    # Nobody is moved to the Douay-Rheims by an old label.
    assert _put(_row(preferred_translation="douay-rheims"), theme="light") == "WEB-C"


# ── Result card style (0047) ─────────────────────────────────────────────────

def test_result_card_style_defaults_to_collection_tint_without_a_row():
    pool = AsyncMock()
    pool.fetchrow.return_value = None

    with patch("app.routes.preferences.get_pool", return_value=pool):
        response = _client().get("/v1/preferences")

    assert response.status_code == 200
    assert response.json()["result_card_style"] == "tint"


def test_other_updates_keep_the_stored_result_card_style():
    pool, conn = _transactional_pool(
        _row(result_card_style="plain"),
        _row(result_card_style="plain", theme="light"),
    )

    with patch("app.routes.preferences.get_pool", return_value=pool):
        response = _client().put("/v1/preferences", json={"theme": "light"})

    assert response.status_code == 200
    assert conn.fetchrow.await_args_list[1].args[7] == "plain"
