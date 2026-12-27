"""The work filter: narrowing a collection to some of its documents (Catechism for now).

`filters.scopes.<collection>.documents` lists the document IDs to search, beside 5.1a's
genres and issuers. It is by document, not genre, because the Catechism of the Catholic
Church and the Roman Catechism share a genre. Only collections in
`DOCUMENTS_BY_COLLECTION` take it; validation, saving and restore are 5.1a's.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest
from qdrant_client.models import (
    FieldCondition, MatchAny,
)

from app.rag import constants
from app.rag.collection_scope import CollectionScope
from app.rag.pipeline import _saved_search_filters
from app.rag.search_plan import SearchPlanError, resolve_search_plan
from tests.helpers import (
    keyword_document_ids, memory_qdrant, route_client, vector_document_ids,
)
from tests.test_corpus_facts_migration import corpus_cluster

WORKS = Path(__file__).resolve().parents[3] / "datapipeline" / "registry" / "works.json"

CCC = "9679c400-d314-5394-b916-f6fc27b50104"
COMPENDIUM = "800373b1-d6c8-5a26-8910-8d1485b224c2"
ROMAN = "c6d78d5e-5f23-5f86-b0ca-97a741e186bf"
NOT_ROMAN = {"catechism": {"documents": [CCC, COMPENDIUM]}}


def test_the_catechism_lists_its_published_documents():
    works = json.loads(WORKS.read_text())
    published = {w["document_id"] for w in works
                 if w["collection"] == "catechism" and w["status"] == "active"}
    assert constants.DOCUMENTS_BY_COLLECTION == {"catechism": published}
    assert published == {CCC, COMPENDIUM, ROMAN}


# --- The plan -----------------------------------------------------------------------

def test_a_work_selection_excludes_the_other_works():
    plan = resolve_search_plan(["catechism", "bible"], 4, NOT_ROMAN)
    [scope] = plan.scopes
    assert scope == CollectionScope("catechism", excluded_documents=frozenset({ROMAN}))
    assert plan.saved_scopes() == {"catechism": {"documents": sorted([CCC, COMPENDIUM])}}


def test_every_work_is_the_whole_collection():
    plan = resolve_search_plan(["catechism"], 4, {
        "catechism": {"documents": [CCC, COMPENDIUM, ROMAN]}})
    assert plan.scopes == ()


def test_a_work_selection_does_not_count_as_a_collection_for_focused_search():
    plan = resolve_search_plan(["catechism"], 10, {"catechism": {"documents": [ROMAN]}})
    assert plan.focused and plan.collections == ("catechism",)


@pytest.mark.parametrize("scopes", [
    {"catechism": {"documents": []}},
    {"catechism": {"documents": ["00000000-0000-0000-0000-000000000000"]}},
    {"catechism": {"documents": ["not-a-uuid"]}},
    # Only the collections with a work filter take one.
    {"papal": {"documents": [CCC]}},
    {"councils": {"documents": [CCC]}},
])
def test_a_bad_work_selection_is_refused(scopes):
    with pytest.raises(SearchPlanError) as raised:
        resolve_search_plan(["catechism", "papal", "councils"], 4, scopes)
    assert raised.value.code == "invalid_document"


def test_the_catechism_takes_no_genre_filter():
    with pytest.raises(SearchPlanError) as raised:
        resolve_search_plan(["catechism"], 4, {"catechism": {"genres": ["catechism"]}})
    assert raised.value.code == "invalid_genre"


def test_a_saved_search_keeps_the_work_selection():
    plan = resolve_search_plan(["catechism"], 4, NOT_ROMAN)
    saved = _saved_search_filters(["catechism"], "CPDV", 4, None, "success", {},
                                  plan.saved_scopes())
    assert saved["scopes"] == {"catechism": {"documents": sorted([CCC, COMPENDIUM])}}


# --- Routes ------------------------------------------------------------------------

@pytest.mark.parametrize("route, path, extra", [
    ("app.routes.search", "/v1/search", {}),
    ("app.routes.guest_search", "/v1/search/guest", {"session_token": "x" * 40}),
])
def test_an_unknown_work_is_a_422_with_its_code(route, path, extra):
    import importlib

    router = importlib.import_module(route).router
    body = {"query": "grace", "quota": 4, **extra, "filters": {
        "collections": ["catechism"], "scopes": {"catechism": {"documents": ["nope"]}}}}
    response = route_client(router).post(path, json=body)
    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "invalid_document"


# --- Retrieval: the filters each path sends -----------------------------------------

def test_the_qdrant_filter_excludes_the_unticked_documents():
    built = CollectionScope("catechism", excluded_documents=frozenset({ROMAN})).to_qdrant_filter()
    assert built.must_not == [
        FieldCondition(key="document_id", match=MatchAny(any=[ROMAN]))]


def test_the_sql_excludes_the_unticked_documents():
    sql, args = CollectionScope(
        "catechism", excluded_documents=frozenset({ROMAN})).to_sql("d", 4)
    assert sql.strip() == "AND d.id <> ALL($4::uuid[])"
    assert args == [[ROMAN]]


# --- Against a real database and an in-memory Qdrant ------------------------------

SEED = f"""
    INSERT INTO documents (id, collection, title, author, metadata, genre) VALUES
      ('{CCC}', 'catechism', 'Catechism of the Catholic Church', NULL, '{{}}', 'catechism'),
      ('{COMPENDIUM}', 'catechism', 'Compendium', NULL, '{{}}', 'compendium'),
      ('{ROMAN}', 'catechism', 'Catechism of the Council of Trent', NULL, '{{}}', 'catechism');
    INSERT INTO chunks (id, document_id, position, anchor, chapter_key, content) VALUES
      ('{CCC[:-3]}c01', '{CCC}', 0, 'p1', 'c1', 'grace and the sacraments of faith'),
      ('{COMPENDIUM[:-3]}c02', '{COMPENDIUM}', 0, 'p1', 'c1', 'grace and the sacraments of faith'),
      ('{ROMAN[:-3]}c03', '{ROMAN}', 0, 'p1', 'c1', 'grace and the sacraments of faith');
"""


@pytest.fixture(scope="module")
def cluster():
    with corpus_cluster("tc-work-filter-", SEED) as running:
        yield running


@pytest.mark.real_corpus_schema
@pytest.mark.parametrize("mode", ["and", "min_match"])
async def test_keyword_search_reads_only_the_ticked_works(cluster, mode):
    async def found(scope):
        return await keyword_document_ids(cluster, scope, "catechism", mode, "grace sacraments")

    assert await found(None) == {CCC, COMPENDIUM, ROMAN}
    assert await found(CollectionScope(
        "catechism", excluded_documents=frozenset({ROMAN}))) == {CCC, COMPENDIUM}
    assert await found(CollectionScope(
        "catechism", excluded_documents=frozenset({CCC, COMPENDIUM}))) == {ROMAN}


# Local mode searches exactly and says so when handed search params.
@pytest.mark.filterwarnings("ignore:Local mode performs exact")
async def test_vector_search_reads_only_the_ticked_works(monkeypatch):
    payloads = [{"collection": "catechism", "document_id": doc, "document_title": doc}
                for doc in (CCC, COMPENDIUM, ROMAN)]
    async with memory_qdrant(monkeypatch, payloads):
        assert await vector_document_ids(CollectionScope("catechism")) == {CCC, COMPENDIUM, ROMAN}
        assert await vector_document_ids(CollectionScope(
            "catechism", excluded_documents=frozenset({ROMAN}))) == {CCC, COMPENDIUM}
