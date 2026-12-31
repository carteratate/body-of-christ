"""A question page in a signed-in reader's history, on a real database: one entry per
question, moved to the top by a later visit, deletable, and no search allowance spent."""
import asyncio
from unittest.mock import AsyncMock, patch

import pytest

from app import curated_examples
from app.models.search import ChunkResult
from app.routes import examples
from app.routes.search import delete_search, get_search_results, list_searches
from tests.pg_cluster import pool_on
from tests.test_card_notes_db import P_CANON, P_WORK, SEARCH, SEED
from tests.test_corpus_facts_migration import corpus_cluster
from tests.test_corpus_lifecycle import USER_TABLES, _user

# What 0005 gives these tables and the shared reduced ones leave out.
AS_IN_0005 = """
    ALTER TABLE searches ADD COLUMN created_at timestamptz NOT NULL DEFAULT now();
    ALTER TABLE retrievals DROP CONSTRAINT retrievals_search_id_fkey, ADD CONSTRAINT
        retrievals_search_id_fkey FOREIGN KEY (search_id) REFERENCES searches(id) ON DELETE CASCADE;
"""

pytestmark = pytest.mark.real_corpus_schema


@pytest.fixture()
async def db():
    with corpus_cluster("tc-question-", USER_TABLES, SEED + AS_IN_0005) as cluster:
        async with pool_on(cluster, "app.routes.search", "app.routes.examples",
                           "app.rag.steps.fetch_context") as pool:
            with patch.object(examples, "_shown", AsyncMock(return_value=_page())):
                yield pool


def _page() -> examples.ExampleResponse:
    def result(chunk_id: str, collection: str) -> ChunkResult:
        return ChunkResult.model_validate({
            "chunk_id": chunk_id, "content": "text", "explanation": f"Reason for {collection}.",
            "source": {"collection": collection, "document_title": "T", "author": None,
                       "reference": "R", "document_id": chunk_id, "position": 0, "anchor": "a"}})
    example = curated_examples.get("why-pray")
    assert example is not None
    return examples.ExampleResponse(
        id=example.id, slug=example.slug, question=example.question, description="D.",
        results=[result(P_CANON, "councils"), result(P_WORK, "church-fathers")])


async def _history():
    return (await list_searches(limit=50, cursor=None, q=None, user=_user())).searches


async def test_a_question_is_one_entry_however_often_and_wherever_it_is_opened(db):
    first, second = await asyncio.gather(*(
        examples.record_visit("why-pray", user=_user()) for _ in range(2)))
    assert first.search_id == second.search_id
    entries = await _history()
    assert [e.question_slug is not None for e in entries] == [True, False]
    example = curated_examples.get("why-pray")
    assert example and entries[0].question_slug == example.slug
    assert entries[0].query == example.question and entries[0].result_count == 2
    assert entries[1].id == SEARCH


async def test_a_later_visit_moves_the_entry_to_the_top(db):
    entry = (await examples.record_visit("why-pray", user=_user())).search_id
    await db.execute("UPDATE searches SET created_at = now() - interval '2 days' WHERE id = $1::uuid",
                     entry)
    assert (await _history())[0].id == SEARCH
    assert (await examples.record_visit("why-pray", user=_user())).search_id == entry
    assert [e.id for e in await _history()] == [entry, SEARCH]


async def test_a_deleted_entry_is_gone_until_the_page_is_opened_again(db):
    entry = (await examples.record_visit("why-pray", user=_user())).search_id
    await delete_search(entry, user=_user())
    assert [e.id for e in await _history()] == [SEARCH]
    again = (await examples.record_visit("why-pray", user=_user())).search_id
    assert again != entry and [e.id for e in await _history()] == [again, SEARCH]


async def test_a_page_loaded_before_question_pages_opens_the_entry_as_a_saved_search(db):
    entry = (await examples.record_visit("why-pray", user=_user())).search_id
    saved = await get_search_results(entry, user=_user())
    assert saved.restore_status == "complete"
    assert [r.explanation for r in saved.results] == [
        "Reason for councils.", "Reason for church-fathers."]


async def test_a_withdrawn_question_falls_back_to_the_saved_search(db):
    await examples.record_visit("why-pray", user=_user())
    with patch.object(curated_examples, "get", return_value=None):
        assert (await _history())[0].question_slug is None


async def test_a_later_visit_stores_the_page_as_it_is_now(db):
    entry = (await examples.record_visit("why-pray", user=_user())).search_id
    now = _page().model_copy(update={"question": "Why pray?", "results": _page().results[1:]})
    with patch.object(examples, "_shown", AsyncMock(return_value=now)):
        await examples.record_visit("why-pray", user=_user())
    top = (await _history())[0]
    assert (top.id, top.query, top.result_count) == (entry, "Why pray?", 1)
    saved = await get_search_results(entry, user=_user())
    assert [r.explanation for r in saved.results] == ["Reason for church-fathers."]
