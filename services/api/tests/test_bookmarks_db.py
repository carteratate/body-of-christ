"""Which passages an account can save, on a real database: everything it can have on
screen, whatever became of the search or the passage since."""
import contextlib
import uuid
from unittest.mock import patch

import pytest
from fastapi import HTTPException

from app import corpus_schema, curated_examples, recent_passages
from app.models.auth import AuthUser
from app.models.bookmarks import BookmarkCreate
from app.models.search import SearchFilters, SearchRequest
from app.rag.search_plan import resolve_search_plan
from app.routes import bookmarks, search
from app.routes.bookmarks import create_bookmark, delete_bookmark, list_bookmarks
from tests.pg_cluster import pool_on
from tests.test_corpus_facts_migration import corpus_cluster
from tests.test_corpus_lifecycle import (
    COUNCIL, LIVE, P_COUNCIL, P_CURRENT, P_GAP, P_NEW, P_OLD, P_REMOVED, P_TAKER, SEED,
    USER, USER_TABLES,
)
from tests.test_question_history import AS_IN_0005

pytestmark = pytest.mark.real_corpus_schema

BEN = "00000000-0000-0000-0000-0000000000ab"
P_EXCERPT_2 = "00000000-0000-0000-0000-0000000000cb"
P_CLOSED = "00000000-0000-0000-0000-0000000000cc"     # retired, was open; now in COUNCIL
EXCERPTS = f"""
    ALTER TABLE bookmarks ADD UNIQUE (user_id, chunk_id);
    UPDATE documents SET reader_access = 'excerpt' WHERE id = '{COUNCIL}';
    INSERT INTO chunks (id, document_id, position, anchor, content) VALUES
        ('{P_EXCERPT_2}', '{COUNCIL}', 5, 'can/5', 'canon five');
    INSERT INTO chunks (id, document_id, position, anchor, content, retired_at) VALUES
        ('{P_CLOSED}', '{LIVE}', -1000009, 'c9', 'was open', now());
    INSERT INTO corpus_redirects (entity, old_id, old_document_id, old_anchor, new_id,
                                  new_document_id, new_anchor, kind, publish_id)
    VALUES ('passage', '{P_CLOSED}', '{LIVE}', 'c9', '{P_EXCERPT_2}', '{COUNCIL}', 'can/5',
            'moved', 'rel-1');
    DELETE FROM bookmarks;
"""


@pytest.fixture()
async def db(monkeypatch):
    recent_passages._shown.clear()
    bookmarks._write_rate_timestamps.clear()
    with corpus_cluster("tc-saves-", USER_TABLES, SEED + AS_IN_0005 + EXCERPTS) as cluster:
        async with pool_on(cluster, "app.corpus_schema", "app.routes.bookmarks",
                           "app.routes.search") as pool:
            yield pool
    recent_passages._shown.clear()


def _as(user_id: str) -> AuthUser:
    return AuthUser(user_id=user_id)


async def _save(chunk_id: str, user: str = BEN) -> str:
    return (await create_bookmark(BookmarkCreate(chunk_id=chunk_id), user=_as(user))).id


async def _refused(chunk_id: str, user: str = BEN) -> tuple[int, str]:
    with pytest.raises(HTTPException) as refused:
        await _save(chunk_id, user)
    return refused.value.status_code, refused.value.detail


UNKNOWN = (404, "Chunk not found")


async def _searched(db, chunk_id: str, user: str = BEN) -> str:
    search_id = str(uuid.uuid4())
    await db.execute("INSERT INTO searches (id, user_id, query) VALUES ($1, $2, 'q')",
                     search_id, user)
    await db.execute("INSERT INTO retrievals (search_id, chunk_id, rank) VALUES ($1, $2, 1)",
                     search_id, chunk_id)
    return search_id


async def test_a_passage_of_an_open_document_can_be_saved(db):
    assert await _save(P_CURRENT) == await _save(P_CURRENT)  # and saving again is the same save
    assert await db.fetchval("SELECT count(*) FROM bookmarks") == 1


async def test_an_excerpt_is_saved_by_the_account_whose_search_returned_it(db):
    assert await _refused(P_COUNCIL) == UNKNOWN
    await _searched(db, P_COUNCIL)
    await _save(P_COUNCIL)
    assert await _refused(P_EXCERPT_2) == UNKNOWN       # only that passage
    assert await _refused(P_COUNCIL, USER) == UNKNOWN   # and only that account


async def test_an_unknown_passage_is_answered_as_before(db):
    assert await _refused(str(uuid.uuid4())) == UNKNOWN


async def test_a_question_pages_passage_can_be_saved(db):
    with patch.object(curated_examples, "passage_ids",
                      return_value=frozenset({uuid.UUID(P_COUNCIL)})):
        await _save(P_COUNCIL)
        assert await _refused(P_EXCERPT_2) == UNKNOWN


def test_every_question_pages_passages_are_listed():
    named = {p.chunk_id for e in curated_examples.examples().values() for p in e.passages}
    assert {str(i) for i in curated_examples.passage_ids()} == named and named


async def test_one_already_saved_stays_saved_after_its_search_is_gone(db):
    search_id = await _searched(db, P_COUNCIL)
    first = await _save(P_COUNCIL)
    await db.execute("DELETE FROM searches WHERE id = $1", search_id)
    assert await _save(P_COUNCIL) == first


async def _run_search(chunk_ids, stored_at_end=None):
    """`POST /v1/search` with a pipeline that sends `chunk_ids`; yields after each event."""
    async def pipeline(**_):
        for chunk_id in chunk_ids:
            yield {"type": "chunk", "chunk_id": chunk_id}
        if stored_at_end:
            await stored_at_end()
        yield {"type": "done", "search_id": None, "persisted": False}

    with patch.object(search, "run_search_pipeline", pipeline):
        response = await search.search(
            SearchRequest(query="q", filters=SearchFilters(collections=["councils"])),
            user=_as(BEN), plan=resolve_search_plan(["councils"], None), _=None)
        async for event in response.body_iterator:
            yield event


async def test_a_result_can_be_saved_while_the_search_is_still_sending(db):
    async with contextlib.aclosing(_run_search([P_COUNCIL, P_EXCERPT_2])) as events:
        await anext(events)
        await _save(P_COUNCIL)
        assert await _refused(P_COUNCIL, USER) == UNKNOWN


async def test_a_result_can_be_saved_when_the_search_could_not_be_stored(db):
    async for _ in _run_search([P_COUNCIL]):
        pass
    await _save(P_COUNCIL)


async def test_results_on_screen_can_be_saved_after_their_search_is_deleted(db):
    search_id = await _searched(db, P_COUNCIL)
    assert (await search.delete_search(search_id, user=_as(BEN))).status_code == 204
    await _save(P_COUNCIL)


async def test_an_excerpt_taken_out_can_be_put_back_after_its_search_is_gone(db):
    search_id = await _searched(db, P_COUNCIL)
    saved = await _save(P_COUNCIL)
    await search.delete_search(search_id, user=_as(BEN))
    recent_passages._shown.clear()  # a restart since
    await delete_bookmark(saved, user=_as(BEN))
    await _save(P_COUNCIL)


async def test_deleting_someone_elses_search_allows_nothing(db):
    search_id = await _searched(db, P_COUNCIL, USER)
    with pytest.raises(HTTPException):
        await search.delete_search(search_id, user=_as(BEN))
    assert await _refused(P_COUNCIL) == UNKNOWN


async def test_a_passage_a_publish_moved_is_saved_by_the_id_on_the_page(db):
    # The page still names P_OLD; the saved results were moved on to P_NEW, or were not.
    await db.execute("UPDATE documents SET reader_access = 'excerpt' WHERE id = $1", LIVE)
    assert await _refused(P_OLD) == UNKNOWN
    await _searched(db, P_NEW)
    await _save(P_OLD)
    shown = (await list_bookmarks(user=_as(BEN))).bookmarks[0]
    assert (shown.status, shown.chunk.content) == ("moved", "renumbered text")
    await _searched(db, P_OLD, USER)
    await _save(P_OLD, USER)


async def test_a_moved_passage_needs_its_new_document_open_too(db):
    assert await _refused(P_CLOSED) == UNKNOWN
    await _searched(db, P_CLOSED)
    await _save(P_CLOSED)


async def test_a_removed_passage_on_the_page_is_still_saved_as_before(db):
    await _save(P_REMOVED)
    assert (await list_bookmarks(user=_as(BEN))).bookmarks[0].status == "removed"
    assert await _refused(P_GAP) == UNKNOWN
    await _searched(db, P_GAP)
    await _save(P_GAP)


async def test_a_database_without_the_lifecycle_tables_answers_the_same(db):
    await db.execute("DROP TABLE corpus_redirects")
    corpus_schema._cached = corpus_schema.CorpusSchema(
        retired=True, searchable=True, facts=True, works=True, tombstones=True, redirects=True)
    corpus_schema._cached_at = float("inf")
    await _save(P_CURRENT)
    assert await _refused(P_COUNCIL) == UNKNOWN
    await _searched(db, P_COUNCIL)
    await _save(P_COUNCIL)


async def test_an_account_keeps_up_to_the_limit_and_can_make_room(db):
    with patch.object(bookmarks, "_MOST_SAVED", 2):
        first = await _save(P_CURRENT)
        await _save(P_NEW)
        status, message = await _refused(P_TAKER)
        assert status == 409 and message.startswith("You have saved 2 passages")
        assert await _save(P_CURRENT) == first         # one already saved is not refused
        assert await _refused(P_COUNCIL) == UNKNOWN    # nor an unknown one answered differently
        await _save(P_TAKER, USER)                     # each account has its own
        await delete_bookmark(first, user=_as(BEN))
        await _save(P_TAKER)
        assert len((await list_bookmarks(user=_as(BEN))).bookmarks) == 2


def test_the_limit_message_reads_as_a_sentence():
    assert f"{bookmarks._MOST_SAVED:,}" == "2,000"


# --- what this process remembers --------------------------------------------------------

@pytest.fixture()
def _empty():
    recent_passages._shown.clear()
    yield
    recent_passages._shown.clear()


@pytest.mark.usefixtures("_empty")
def test_shown_passages_are_forgotten_after_a_day_and_past_the_bound(monkeypatch):
    clock = [0.0]
    monkeypatch.setattr(recent_passages.time, "monotonic", lambda: clock[0])
    recent_passages.remember(USER, [P_CURRENT.upper()])
    clock[0] = recent_passages._KEPT_SECONDS
    assert recent_passages.was_shown(USER, P_CURRENT)
    clock[0] += 1
    assert not recent_passages.was_shown(USER, P_CURRENT)
    recent_passages.remember(USER, [P_NEW])
    assert len(recent_passages._shown) == 1  # the old one is gone, not only ignored

    monkeypatch.setattr(recent_passages, "_MOST_KEPT", 3)
    ids = [str(uuid.UUID(int=n)) for n in range(5)]
    recent_passages.remember(USER, ids)
    assert [recent_passages.was_shown(USER, i) for i in ids] == [False, False, True, True, True]
