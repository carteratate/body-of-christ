"""A guest's search from its reservation to its account, on a real database with the guest
tables' own migrations."""
import asyncio
import json
import uuid
from unittest.mock import AsyncMock, patch

import pytest
from fastapi import HTTPException

from app.guest_identity import hash_session_token
from app.models.auth import AuthUser
from app.routes import guest_search
from app.routes.guest_search import (
    ClaimGuestSessionRequest, _produce_guest_events, _try_record_trial, claim_guest_session,
    cleanup_expired_guest_trials,
)
from tests.pg_cluster import local_cluster, pool_on

ANN, BEN = (f"00000000-0000-0000-0000-00000000000{n}" for n in "ab")
P1, P2 = (f"00000000-0000-0000-0000-0000000000c{n}" for n in (1, 2))
TOKEN = "guest-session-token-with-at-least-32-characters"
HASH = hash_session_token(TOKEN)

SCHEMA = f"""
    CREATE SCHEMA auth;
    CREATE TABLE auth.users (id uuid PRIMARY KEY);
    INSERT INTO auth.users VALUES ('{ANN}'), ('{BEN}');
    CREATE TABLE chunks (id uuid PRIMARY KEY);
    INSERT INTO chunks VALUES ('{P1}'), ('{P2}');
    CREATE TABLE searches (
        id uuid PRIMARY KEY, user_id uuid NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
        query text NOT NULL, filters jsonb, result_count int, created_at timestamptz NOT NULL);
    CREATE TABLE retrievals (
        id uuid PRIMARY KEY, search_id uuid NOT NULL REFERENCES searches(id) ON DELETE CASCADE,
        chunk_id uuid NOT NULL REFERENCES chunks(id), rank int NOT NULL, reranker_score float,
        explanation text);
    CREATE TABLE bookmarks (user_id uuid NOT NULL, chunk_id uuid NOT NULL REFERENCES chunks(id),
                            UNIQUE (user_id, chunk_id));
"""


@pytest.fixture()
async def db():
    with local_cluster("tc-guest-") as cluster:
        cluster.sql(SCHEMA)
        cluster.migrate("0023_guest_trials.sql", "0026_guest_onboarding_continuity.sql",
                        "0027_guest_transfer_readiness.sql")
        async with pool_on(cluster, "app.routes.guest_search") as pool:
            with patch.object(guest_search, "_STORE_WAITS_SECONDS", (0.0, 0.0)):
                yield pool


async def _search(*events, question="What is grace?") -> list[dict | Exception]:
    """One guest search whose pipeline yields `events`; what the guest was sent."""
    async def pipeline(**_):
        for event in events:
            if isinstance(event, Exception):
                raise event
            yield event

    claim = await _try_record_trial("network", HASH)
    assert claim.allowed
    queue: asyncio.Queue = asyncio.Queue()
    with patch.object(guest_search, "run_search_pipeline", pipeline):
        await _produce_guest_events(
            queue, query=question, collections=["bible"], translation="WEB-C", quota=None,
            ip_hash="network", session_token_hash=HASH, claim=claim)
    sent = []
    while (item := queue.get_nowait()) is not None:
        sent.append(item if isinstance(item, Exception) else json.loads(item[6:]))
    return sent


CHUNKS = ({"type": "chunk", "chunk_id": P1}, {"type": "chunk", "chunk_id": P2})
DONE = {"type": "done", "search_id": None, "result_count": 2}
WHY = {"type": "explanation_delta", "chunk_id": P1, "delta": "Because."}
SHOWN = ["chunk", "chunk", "results_ready", "explanation_delta", "done"]


def _types(sent) -> list[str]:
    return [e["type"] if isinstance(e, dict) else type(e).__name__ for e in sent]


async def _claim(user=ANN, saved=()):
    return await claim_guest_session(
        ClaimGuestSessionRequest(session_token=TOKEN, saved_chunk_ids=list(saved)),
        AuthUser(user_id=user))


async def _used(db) -> int:
    return await db.fetchval("SELECT count(*) FROM guest_trials")


def _storing_fails(times: int):
    """`_persist_guest_results` that fails its first `times` calls."""
    real, calls = guest_search._persist_guest_results, []

    async def persist(*args, **kwargs):
        calls.append(args)
        if len(calls) <= times:
            raise OSError("database unavailable")
        return await real(*args, **kwargs)
    return patch.object(guest_search, "_persist_guest_results", persist)


# --- when a search counts ---------------------------------------------------------------

@pytest.mark.parametrize("events", [
    [{"type": "error", "detail": "failed"}],
    [RuntimeError("failed")],
    [CHUNKS[0], {"type": "error", "detail": "failed"}],
    [CHUNKS[0], RuntimeError("failed")],
], ids=["error", "crash", "error-between-passages", "crash-between-passages"])
async def test_a_search_that_fails_before_its_passages_are_shown_is_given_back(db, events):
    assert "chunk" not in _types(await _search(*events))
    assert await _used(db) == 0


async def test_an_empty_search_that_cannot_be_stored_is_given_back(db):
    with _storing_fails(9):
        assert _types(await _search({**DONE, "result_count": 0})) == ["TrialStoreUnavailable"]
    assert await _used(db) == 0


@pytest.mark.parametrize("failures", [1, 2])
async def test_a_search_stored_late_is_shown_and_moves_whole(db, failures):
    with _storing_fails(failures):
        assert _types(await _search(*CHUNKS, DONE, WHY)) == SHOWN
    assert (await _claim(saved=[P2])).model_dump(exclude={"preferences"}) == {
        "searches_imported": 1, "passages_saved": 1}
    rows = await db.fetch("SELECT chunk_id::text, explanation FROM retrievals ORDER BY rank")
    assert [tuple(r) for r in rows] == [(P1, "Because."), (P2, "")]


async def test_a_search_never_stored_is_shown_counts_and_holds_up_no_other(db):
    await _search(*CHUNKS, DONE, WHY, question="First")
    with _storing_fails(9):
        assert _types(await _search(*CHUNKS, DONE, WHY, question="Second")) == SHOWN
    assert await _used(db) == 2
    assert (await _claim()).searches_imported == 1
    assert [r["query"] for r in await db.fetch("SELECT query FROM searches")] == ["First"]


async def test_three_searches_are_all_a_session_gets_stored_or_not(db):
    with _storing_fails(99):
        for _ in range(3):
            await _search(*CHUNKS, DONE)
    assert (await _try_record_trial("network", HASH)).denial == "trial_exhausted"


async def test_an_error_after_the_passages_keeps_them_movable(db):
    sent = _types(await _search(*CHUNKS, DONE, {"type": "error", "detail": "failed"}))
    assert sent == ["chunk", "chunk", "results_ready", "error"]
    assert (await _claim()).searches_imported == 1


async def test_a_stopped_server_leaves_a_shown_unstored_search_settled(db):
    shown = asyncio.Event()

    async def pipeline(**_):
        for event in (*CHUNKS, DONE):
            yield event
        shown.set()
        await asyncio.Event().wait()

    claim = await _try_record_trial("network", HASH)
    with patch.object(guest_search, "run_search_pipeline", pipeline), _storing_fails(9):
        task = asyncio.create_task(_produce_guest_events(
            asyncio.Queue(), query="q", collections=["bible"], translation="WEB-C", quota=None,
            ip_hash="network", session_token_hash=HASH, claim=claim))
        await shown.wait()
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
    assert await _used(db) == 1
    assert (await _claim()).searches_imported == 0


async def test_a_claim_waits_for_a_running_search_but_not_for_an_abandoned_one(db):
    await _search(*CHUNKS, DONE)
    running = (await _try_record_trial("network", HASH)).claim_id
    with pytest.raises(HTTPException) as waiting:
        await _claim()
    assert waiting.value.status_code == 409
    await db.execute("UPDATE guest_trials SET created_at = now() - interval '11 minutes' "
                     "WHERE id = $1", running)
    assert (await _claim()).searches_imported == 1


# --- after the move ---------------------------------------------------------------------

async def _guest_copy(db) -> tuple[int, int, int]:
    """(rows, rows still holding a question or filters, passages)."""
    return tuple(await db.fetchrow(
        """SELECT count(*), count(*) FILTER (WHERE query IS NOT NULL OR filters IS NOT NULL),
                  (SELECT count(*) FROM guest_trial_retrievals) FROM guest_trials"""))


async def test_a_moved_search_leaves_only_the_row_that_counts_it(db):
    for question in ("First", "Second"):
        await _search(*CHUNKS, DONE, WHY, question=question)
    assert await _guest_copy(db) == (2, 2, 4)
    moved = await _claim(saved=[P1])
    assert (moved.searches_imported, moved.passages_saved) == (2, 1)
    assert await _guest_copy(db) == (2, 0, 0)
    saved = await db.fetch("SELECT query, filters FROM searches ORDER BY created_at")
    assert [(r["query"], r["filters"]["collections"]) for r in saved] == [
        ("First", ["bible"]), ("Second", ["bible"])]
    assert await db.fetchval("SELECT count(*) FROM retrievals") == 4
    # Still counted against the session and the network.
    assert (await _try_record_trial("network", HASH)).searches_used == 3


async def test_a_repeated_claim_moves_nothing_and_another_account_is_still_refused(db):
    await _search(*CHUNKS, DONE)
    await _claim()
    again = await _claim(saved=[P1])
    assert (again.searches_imported, again.passages_saved) == (0, 0)
    with pytest.raises(HTTPException) as other:
        await _claim(BEN)
    assert other.value.status_code == 409 and "another account" in other.value.detail
    assert await db.fetchval("SELECT count(*) FROM searches") == 1


async def test_a_claim_that_fails_keeps_the_guest_copy_for_the_retry(db):
    await _search(*CHUNKS, DONE)
    with patch.object(guest_search, "_clear_moved_searches", AsyncMock(side_effect=OSError)):
        with pytest.raises(HTTPException) as failed:
            await _claim()
    assert failed.value.status_code == 503
    assert await _guest_copy(db) == (1, 1, 2)
    assert (await _claim()).searches_imported == 1


async def test_a_search_recovered_from_a_lost_producer_is_cleared_once_moved(db):
    with patch.object(guest_search, "_finalize_guest_results", AsyncMock(side_effect=OSError)):
        await _search(*CHUNKS, DONE)
    assert await _guest_copy(db) == (1, 1, 2)
    assert (await _claim()).searches_imported == 1
    assert await _guest_copy(db) == (1, 0, 0)
    texts = await db.fetch("SELECT explanation FROM retrievals")
    assert all("Explanation unavailable" in r["explanation"] for r in texts)


async def test_a_late_producer_writes_nothing_back_to_a_moved_search(db):
    await _search(*CHUNKS, DONE)
    await _claim()
    trial = await db.fetchval("SELECT id FROM guest_trials")
    with pytest.raises(guest_search.GuestTransferOwnershipLost):
        await guest_search._persist_guest_results(
            trial, "q", ["bible"], "WEB-C", None, [CHUNKS[0]], {})
    assert await _guest_copy(db) == (1, 0, 0)


async def test_cleanup_clears_searches_moved_before_and_nothing_else(db):
    await _search(*CHUNKS, DONE, question="Moved")
    await db.execute("UPDATE guest_trials SET claimed_by = $1, claimed_at = now()", uuid.UUID(ANN))
    await _search(*CHUNKS, DONE, question="Waiting")
    await cleanup_expired_guest_trials()
    assert await _guest_copy(db) == (2, 1, 2)
    await cleanup_expired_guest_trials()  # nothing left to do
    assert await _guest_copy(db) == (2, 1, 2)
    assert await db.fetchval("SELECT query FROM guest_trials WHERE claimed_at IS NULL") == "Waiting"


async def test_a_deleted_accounts_searches_cannot_move_to_another(db):
    await _search(*CHUNKS, DONE)
    await _claim()
    await db.execute("DELETE FROM auth.users WHERE id = $1", uuid.UUID(ANN))
    assert (await _claim(BEN)).searches_imported == 0
