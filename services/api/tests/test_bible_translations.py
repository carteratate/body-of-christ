"""The Douay-Rheims beside the World English Bible, on a real PostgreSQL.

A World English search must not change when the Douay-Rheims is in the database, and a
Douay-Rheims search must show no World English passage."""
import json
import uuid
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app import corpus_schema, translations
from app.citations import CitationIndex
from app.rag.pipelines import runner
from app.rag.pipelines.registry import PIPELINES
from app.rag.pipeline import _PRODUCTION_PIPELINE
from app.rag.search_plan import resolve_search_plan
from app.rag.steps import bible_translation, degradation, named_passages, retrieve_fts
from app.rag.steps.types import RetrievalPath
from app.routes.translations import router
from tests.helpers import retrieval_row, route_client
from tests.pg_cluster import pool_on
from tests.test_corpus_facts_migration import corpus_cluster

SEED = """
    CREATE TEMP TABLE web (n int, book text, anchor text, reference text, content text);
    INSERT INTO web VALUES
      (1, 'Psalms', 'psalms/22/1', 'Psalms 22:1–5', 'My God, why have you forsaken me? The shepherd wept.'),
      (2, 'Psalms', 'psalms/23/1', 'Psalms 23:1–3', 'The Lord is my shepherd: I shall lack nothing.'),
      (3, 'Psalms', 'psalms/23/4', 'Psalms 23:4–6', 'The shepherd leads me beside still waters.'),
      (4, 'John', 'john/10/11', 'John 10:11–18', 'I am the good shepherd. The good shepherd lays down his life.'),
      (5, 'John', 'john/5/3', 'John 5:3', 'A shepherd verse only this Bible holds.');
"""
WEB_DOCS = """
    INSERT INTO documents (id, collection, title, translation, metadata) VALUES
      (md5('web Psalms')::uuid, 'bible', 'Psalms', 'WEB-C', '{}'),
      (md5('web John')::uuid, 'bible', 'John', 'WEB-C', '{}'),
      (md5('sermons')::uuid, 'church-fathers', 'Sermons', '', '{}');
"""


def web(n: int) -> str:
    return str(uuid.UUID(int=n))


def dr(n: int) -> str:
    return str(uuid.UUID(int=100 + n))


def _web_rows() -> str:
    return SEED + WEB_DOCS + """
    INSERT INTO chunks (id, document_id, position, anchor, chapter_key, reference, content)
      SELECT lpad(to_hex(n), 32, '0')::uuid, md5('web ' || book)::uuid, n, anchor, anchor, reference, content
      FROM web;
    INSERT INTO chunks (id, document_id, position, anchor, reference, content) VALUES
      (lpad(to_hex(50), 32, '0')::uuid, md5('sermons')::uuid, 1, 's/1', 'Sermon 1', 'On the shepherd');
"""


# The Douay-Rheims: 101 covers two World English passages, 102 and 103 share one, 104
# answers John's, and nothing answers John 5:3. 105 is retired and 106 not searchable.
_DR_ROWS = [
    (101, "Psalms", "psalms/21/1", ["psalms/22/1", "psalms/23/1"], "Psalms 21:1–5 (22:1–5)", "O God my God, the shepherd", "true", "NULL"),
    (103, "Psalms", "psalms/22/5", ["psalms/23/4"], "Psalms 22:5–6 (23:5–6)", "And my chalice, O shepherd", "true", "NULL"),
    (102, "Psalms", "psalms/22/4", ["psalms/23/4"], "Psalms 22:4 (23:4)", "The shepherd's rod and staff", "true", "NULL"),
    (104, "John", "john/10/11", ["john/10/11"], "John 10:11–18", "The good shepherd giveth his life for his sheep", "true", "NULL"),
    (105, "John", "john/x", ["john/5/3"], "John 5:3", "A shepherd retired", "true", "now()"),
    (106, "John", "john/y", ["john/5/3"], "John 5:3", "A shepherd hidden", "false", "NULL"),
]


def _dr_rows() -> str:
    chunks = ",\n".join(
        f"('{uuid.UUID(int=n)}', md5('dr {book}')::uuid, {n if retired == 'NULL' else -1000000 - n}, '{at}', '{at}', '{ref}', "
        f"'{text.replace(chr(39), chr(39) * 2)}', '{json.dumps({'parallel': links})}', {searchable}, {retired})"
        for n, book, at, links, ref, text, searchable, retired in _DR_ROWS)
    return f"""
    INSERT INTO documents (id, collection, title, translation, metadata) VALUES
      (md5('dr Psalms')::uuid, 'bible', 'Psalms', 'DRA', '{{}}'),
      (md5('dr John')::uuid, 'bible', 'John', 'DRA', '{{}}');
    INSERT INTO chunks (id, document_id, position, anchor, chapter_key, reference, content,
                        metadata, searchable, retired_at) VALUES {chunks};
"""


MODULES = ("app.translations", "app.corpus_schema", "app.rag.steps.retrieve_fts",
           "app.rag.steps.bible_translation", "app.rag.steps.named_passages")


@pytest.fixture(scope="module")
def one_bible():
    with corpus_cluster("tc-one-bible-", _web_rows()) as running:
        yield running


@pytest.fixture(scope="module")
def two_bibles():
    with corpus_cluster("tc-two-bibles-", _web_rows(), _dr_rows()) as running:
        yield running


@pytest.fixture(autouse=True)
def _forget_live():
    translations.forget_live()
    yield
    translations.forget_live()


# --- keyword search ------------------------------------------------------------------------

QUESTIONS = ["shepherd", "good shepherd", "the Lord is my shepherd", "life", "Psalms 23", "nothing here"]


async def _keyword(cluster, question, mode, **kw):
    async with pool_on(cluster, *MODULES):
        return (await retrieve_fts.run(question, ["bible", "church-fathers"], 4, k=10, mode=mode, **kw))


@pytest.mark.real_corpus_schema
@pytest.mark.parametrize("mode", retrieve_fts.FTS_MODES)
async def test_a_world_english_keyword_search_is_the_same_beside_the_douay_rheims(
        one_bible, two_bibles, mode):
    found = 0
    for question in QUESTIONS:
        with patch.object(retrieve_fts, "document_clause", return_value=""):  # the SQL before
            before = await _keyword(one_bible, question, mode)
        assert await _keyword(one_bible, question, mode) == before
        assert await _keyword(two_bibles, question, mode) == before
        found += len(before.get("bible", []))
    assert found > 5


@pytest.mark.real_corpus_schema
async def test_a_douay_rheims_keyword_search_reads_only_its_own_passages(two_bibles):
    found = await _keyword(two_bibles, "shepherd", "min_match", translation="DRA")
    assert {r["id"] for r in found["bible"]} == {dr(n) for n in (1, 2, 3, 4)}
    assert [r["id"] for r in found["church-fathers"]] == [web(50)]


async def test_only_the_bibles_sql_names_a_translation():
    seen = {}

    async def fetch(sql, collection, *args):
        seen[collection] = sql
        return []

    pool = MagicMock(acquire=AsyncMock(return_value=SimpleNamespace(fetch=fetch)), release=AsyncMock())
    with patch.object(retrieve_fts, "get_pool", return_value=pool):
        await retrieve_fts.run("grace", ["bible", "summa"], 4, k=10, mode="min_match")
    assert seen["summa"] == retrieve_fts.build_sql(corpus_schema.LEGACY, "min_match")
    assert "translation" in seen["bible"]


# --- the swap after vector retrieval -------------------------------------------------------


def _paths(*lists):
    return {"bible": [RetrievalPath("hyde", [retrieval_row(n) for n in rows]) for rows in lists],
            "summa": [RetrievalPath("query", [retrieval_row(9)])]}


async def test_each_list_keeps_its_order_and_repeats_nothing(two_bibles):
    paths = _paths([4, 3, 5, 2, 1], [1, 4], [5])
    async with pool_on(two_bibles, *MODULES):
        swapped = await bible_translation.swap_paths(paths)
    # 3 gives two passages in reading order, 2 and 1 share one, 5 has none.
    assert [[r["id"] for r in path.rows] for path in swapped["bible"]] == [
        [dr(4), dr(2), dr(3), dr(1)], [dr(1), dr(4)], []]
    assert [path.family for path in swapped["bible"]] == ["hyde"] * 3
    assert swapped["summa"] is paths["summa"]
    row = swapped["bible"][0].rows[0]
    assert row["reference"] == "John 10:11–18" and row["content"].startswith("The good shepherd giveth")
    # Every field fusion reads, and a position, so `fetch_positions` leaves the row alone.
    assert set(retrieval_row(1)) <= set(row) and row["position"] is not None


async def test_a_failed_lookup_drops_the_rows_and_is_recorded(two_bibles):
    degradation.begin_degradation_accounting()
    paths = _paths([4])
    pool = MagicMock(acquire=MagicMock(side_effect=OSError("down")))
    with patch.object(bible_translation, "get_pool", return_value=pool):
        swapped = await bible_translation.swap_paths(paths)
    assert swapped == {"summa": paths["summa"]}
    assert pool.acquire.call_count == 1  # OSError is not a dropped connection
    [event] = degradation.event_dicts()
    assert (event["stage"], event["action"], event["scope"]) == ("bible_translation", "path_omitted", "bible")


async def test_a_rollback_mid_minute_is_recorded_and_looked_up_again(one_bible):
    """The Douay-Rheims was live when last asked and is gone now: nothing is shown as it,
    and the next search asks the database again."""
    degradation.begin_degradation_accounting()
    paths = _paths([4])
    async with pool_on(one_bible, *MODULES):
        with patch.object(bible_translation.translations, "forget_live") as forget:
            swapped = await bible_translation.swap_paths(paths)
    assert swapped == {"summa": paths["summa"]}
    forget.assert_called_once()
    [event] = degradation.event_dicts()
    assert event["action"] == "path_omitted"


async def test_a_dropped_connection_is_tried_once_more(two_bibles):
    async with pool_on(two_bibles, *MODULES) as pool:
        real, calls = pool.acquire, []

        def acquire(**kw):
            calls.append(kw)
            if len(calls) == 1:
                raise ConnectionResetError
            return real(**kw)

        with patch.object(bible_translation, "get_pool", return_value=SimpleNamespace(acquire=acquire)):
            assert await bible_translation.swap_ids([web(4)]) == [dr(4)]
    assert len(calls) == 2


# --- named passages ------------------------------------------------------------------------


async def test_the_table_of_places_holds_one_bible(one_bible, two_bibles):
    indexes = []
    for cluster in (one_bible, two_bibles):
        named_passages.forget()
        async with pool_on(cluster, *MODULES):
            with patch.object(named_passages, "_CHANGED_SQL", "SELECT NULL"):
                await named_passages.load()
        indexes.append(named_passages._index)
    named_passages.forget()
    assert isinstance(indexes[0], CitationIndex)
    held = [{r.passage_id for w in index.works.values() for r in w.rows} for index in indexes]
    assert held[0] == held[1] == {web(n) for n in (1, 2, 3, 4, 5, 50)}


async def test_named_ids_are_swapped_and_other_collections_stay(two_bibles):
    async with pool_on(two_bibles, *MODULES):
        ids = await bible_translation.swap_ids([web(50), web(3), web(5), web(2), web(1)])
        found = await named_passages._passages(ids)
    assert ids == [web(50), dr(2), dr(3), dr(1)]
    assert [c.chunk_id for c in found] == ids


# --- the runner ----------------------------------------------------------------------------


async def _run(plan, swap):
    config = PIPELINES[_PRODUCTION_PIPELINE]
    vector = {"bible": [RetrievalPath("query", [retrieval_row(1)])]}
    seen = SimpleNamespace(rrf=None, start=MagicMock(return_value=None),
                           vector=AsyncMock(return_value=vector), fts=AsyncMock(return_value={}))

    async def rerank(*args, **kwargs):
        return [], []

    def rrf(vec, *args, **kwargs):
        seen.rrf = vec
        return {}

    with (patch("app.rag.steps.embed.run", AsyncMock(return_value=[0.1])),
          patch("app.rag.steps.hyde_s25.run", AsyncMock(return_value={})),
          patch("app.rag.steps.retrieve_vector.run", seen.vector),
          patch("app.rag.steps.retrieve_fts.run", seen.fts),
          patch("app.rag.steps.bible_translation.swap_paths", swap),
          patch("app.rag.steps.named_passages.start", seen.start),
          patch("app.rag.steps.rrf.run", side_effect=rrf),
          patch("app.rag.steps.rerank.run", rerank)):
        await runner.run(config, "q", list(plan.collections), None, search_plan=plan)
    return seen, vector


async def test_a_world_english_search_makes_the_calls_it_always_made():
    swap = AsyncMock()
    seen, vector = await _run(resolve_search_plan(["bible"], None), swap)
    swap.assert_not_awaited()
    assert seen.rrf is vector
    assert "translation" not in seen.fts.await_args.kwargs | seen.start.call_args.kwargs


async def test_a_douay_rheims_search_swaps_before_fusion_and_asks_qdrant_the_same():
    swapped = {"bible": [RetrievalPath("query", [retrieval_row(2)])]}
    seen, vector = await _run(
        resolve_search_plan(["bible"], None, translation="DRA"), swap := AsyncMock(return_value=swapped))
    swap.assert_awaited_once_with(vector)
    assert seen.rrf is swapped
    assert seen.fts.await_args.kwargs["translation"] == "DRA"
    assert seen.start.call_args.kwargs == {"translation": "DRA"}
    english, _ = await _run(resolve_search_plan(["bible"], None), AsyncMock())
    assert seen.vector.await_args == english.vector.await_args


# --- whether it is live --------------------------------------------------------------------


async def test_a_publish_and_a_rollback_are_noticed_within_a_minute(two_bibles, monkeypatch):
    now = 1000.0
    monkeypatch.setattr(translations, "time", SimpleNamespace(monotonic=lambda: now))
    async with pool_on(two_bibles, *MODULES) as pool:
        assert await translations.searchable("DRA") == "DRA"
        await pool.execute("UPDATE documents SET retired_at = now() WHERE translation = 'DRA'")
        try:
            assert await translations.is_live()  # the cached answer
            now += translations._LIVE_TTL_S
            assert await translations.searchable("DRA") == "WEB-C"
        finally:
            await pool.execute("UPDATE documents SET retired_at = NULL WHERE translation = 'DRA'")
        now += translations._LIVE_TTL_S
        assert await translations.is_live()


async def test_a_search_is_in_the_default_bible_when_nobody_can_say():
    down = MagicMock(fetchval=AsyncMock(side_effect=OSError("down")))
    with patch.object(translations, "get_pool", return_value=down):
        assert await translations.searchable("DRA") == "WEB-C"
        assert await translations.searchable("WEB-C") == "WEB-C"
        assert down.fetchval.await_count == 1  # the default asks nothing
        response = route_client(router, None).get("/v1/bible-translations")
    assert response.status_code == 503


async def test_the_endpoint_lists_what_a_search_can_use(one_bible, two_bibles):
    from app.routes.translations import get_bible_translations

    for cluster, live in ((one_bible, ["WEB-C"]), (two_bibles, ["WEB-C", "DRA"])):
        translations.forget_live()
        async with pool_on(cluster, *MODULES):
            assert (await get_bible_translations()).translations == live


# --- saved searches and bookmarks ----------------------------------------------------------


@pytest.mark.real_corpus_schema
async def test_a_saved_passage_reopens_in_the_bible_it_was_saved_from(two_bibles):
    """`retrievals` and `bookmarks` hold passage IDs, and each Bible has its own."""
    from app.routes.search import _RESTORE_PASSAGE_SQL

    async with pool_on(two_bibles, *MODULES) as pool:
        rows = await pool.fetch(_RESTORE_PASSAGE_SQL, [uuid.UUID(web(4)), uuid.UUID(dr(4))])
        documents = {str(r["chunk_id"]): await pool.fetchval(
            "SELECT translation FROM documents WHERE id = $1", r["document_id"]) for r in rows}
    assert documents == {web(4): "WEB-C", dr(4): "DRA"}
