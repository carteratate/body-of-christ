import asyncio
import contextlib
import dataclasses
from unittest.mock import patch

import asyncpg
import pytest
from fastapi import HTTPException

from app.db import POOL_ACQUIRE_TIMEOUT_SECONDS
from app.models.auth import AuthUser
from app.routes import sources
from app.routes.sources import get_sources
from tests.fake_pool import FakePool


def test_sources_returns_real_document_ids():
    pool = FakePool()
    pool.conn.fetch.side_effect = [[
        {"id": "d-john", "collection": "bible", "title": "John", "author": None,
         "year": None, "translation": "WEB-C", "metadata": None, "chunk_count": 21},
        {"id": "d-clement", "collection": "church-fathers",
         "title": "First Epistle to the Corinthians", "author": "Clement of Rome",
         "year": None, "translation": None, "metadata": None, "chunk_count": 65},
    ], []]
    with (
        patch("app.routes.sources.get_pool", return_value=pool),
        patch.object(sources, "_sources_cache", None),
    ):
        resp = asyncio.run(get_sources(user=AuthUser(user_id="u", email=None)))
    ids = {s.id for s in resp.sources}
    assert ids == {"d-john", "d-clement"}
    cf = [s for s in resp.sources if s.collection == "church-fathers"][0]
    assert ":" not in cf.id   # plain document id, no synthetic "id:author:work"
    assert pool.acquire_timeouts == [POOL_ACQUIRE_TIMEOUT_SECONDS]


# ── The public Library (pre-outreach sprint, workstream 2) ──────────────────────────

def _public_library() -> sources.PublicLibraryResponse:
    """`GET /v1/library`, read back from the bytes it sends."""
    return sources.PublicLibraryResponse.model_validate_json(
        bytes(asyncio.run(sources.get_public_library()).body))


_FULL_METADATA = {
    "council": "Second Vatican Council", "council_number": 21, "document_type": "constitution", "year": 1964,
    "pope": "Pope Paul VI", "genre": "dogmatic-constitution", "form": None,
    "issuer": "ddf", "issuer_label": "Dicastery", "testament": "NT",
    # Internal keys the public contract leaves out:
    "source_file": "sources/councils/lg.html", "source_key": "lg", "card_notes": [],
    "card_version": 3, "card_translator": "x", "anchor_scheme": "para",
    "url": "https://www.vatican.va/lg.html", "source_url": "https://example.org",
    "held_texts": [{"key": "a"}], "held_text_url": "https://example.org/held",
    "gutenberg_ebook": 123, "excluded_paragraphs": [1],
}


def _rows():
    return [
        {"id": "d-lg", "collection": "councils", "title": "Lumen Gentium",
         "author": "Second Vatican Council", "year": 1964, "translation": "Vatican English",
         "metadata": dict(_FULL_METADATA), "chunk_count": 70},
        {"id": "d-ccc", "collection": "catechism", "title": "Catechism of the Catholic Church",
         "author": "Catholic Church", "year": 1997, "translation": None,
         "metadata": {"source_file": "ccc.json"}, "chunk_count": 2865},
    ]


@pytest.fixture(autouse=True)
def _current_corpus_schema(monkeypatch):
    """A database with 0042, as production is: the catalogue reads with the retirement
    filter. (conftest answers LEGACY by default.)"""
    from app import corpus_schema
    monkeypatch.setattr(corpus_schema, "_cached", dataclasses.replace(corpus_schema.LEGACY, retired=True))
    monkeypatch.setattr(corpus_schema, "_cached_at", float("inf"))
    monkeypatch.setattr(sources, "_sources_cache_filtered", False)


@contextlib.contextmanager
def _fresh_public(pool):
    """The routes on `pool`, with nothing cached."""
    with (
        patch("app.routes.sources.get_pool", return_value=pool),
        patch.object(sources, "_sources_cache", None),
        patch.object(sources, "_public_excerpt_ids", None),
    ):
        yield


def test_public_library_does_not_serve_a_cached_list_read_without_the_filter(monkeypatch):
    from app import corpus_schema
    pool = FakePool()
    pool.conn.fetch.side_effect = [_rows(), [{"id": "d-ccc"}], _rows(), [{"id": "d-ccc"}]]
    with _fresh_public(pool), patch.object(sources, "_sources_cache_filtered", False):
        monkeypatch.setattr(corpus_schema, "_cached", corpus_schema.LEGACY)
        asyncio.run(get_sources(user=AuthUser(user_id="u", email=None)))  # cached, unfiltered
        monkeypatch.setattr(corpus_schema, "_cached", dataclasses.replace(corpus_schema.LEGACY, retired=True))
        resp = _public_library()
    assert resp.sources
    assert "retired_at IS NULL" in pool.conn.fetch.await_args_list[2].args[0]


def test_public_library_needs_no_account():
    route = next(r for r in sources.router.routes if getattr(r, "path", None) == "/library")
    names = {d.call.__name__ for d in route.dependant.dependencies}
    assert "get_current_user" not in names and "get_optional_user" not in names
    # The signed-in list keeps its account requirement.
    signed_in = next(r for r in sources.router.routes if getattr(r, "path", None) == "/sources")
    assert "get_current_user" in {d.call.__name__ for d in signed_in.dependant.dependencies}


def test_public_library_sends_only_the_public_metadata():
    pool = FakePool()
    pool.conn.fetch.side_effect = [_rows(), [{"id": "d-ccc"}]]
    with _fresh_public(pool):
        resp = _public_library()
    by_id = {s.id: s for s in resp.sources}
    lg = by_id["d-lg"]
    assert set(lg.metadata) <= sources.PUBLIC_METADATA_KEYS
    assert lg.metadata["council"] == "Second Vatican Council"
    assert lg.metadata["council_number"] == 21
    assert lg.metadata["document_type"] == "constitution"
    for internal in ("source_file", "source_key", "card_notes", "url", "source_url",
                     "held_texts", "held_text_url", "gutenberg_ebook", "excluded_paragraphs"):
        assert internal not in lg.metadata
    assert lg.held_count == 1
    # A document with only internal metadata sends none.
    ccc = by_id["d-ccc"]
    assert ccc.metadata is None
    # Excerpt-only documents are marked, with their official link.
    assert ccc.reader_access == "excerpt" and lg.reader_access == "full"
    # The serialized response has exactly the public fields.
    assert set(resp.model_dump()["sources"][0]) == {
        "id", "collection", "title", "author", "year", "translation", "metadata",
        "chunk_count", "reader_access", "source_url", "held_count", "open_to_guests",
    }
    # The same query as the signed-in list, so retired documents stay out of both.
    sql = pool.conn.fetch.await_args_list[0].args[0]
    assert sql.startswith(sources._SOURCES_SQL.split("{")[0])
    assert "retired_at IS NULL" in sql


def test_public_library_sends_only_the_full_title_of_a_bibliography():
    sent = sources._public_metadata({
        "source_key": "k", "bibliography": {
            "full_title": "Christology: A Dogmatic Treatise on the Incarnation",
            "publisher": "B. Herder", "supplied_pages": [{"scan": "x", "leaf": 10}]}})
    assert sent == {"bibliography": {
        "full_title": "Christology: A Dogmatic Treatise on the Incarnation"}}
    for none in ({}, {"publisher": "B. Herder"}, {"full_title": None}, "text", None):
        assert sources._public_metadata({"bibliography": none}) is None


def test_public_library_does_not_reach_the_database_while_fresh():
    pool = FakePool()
    pool.conn.fetch.side_effect = [_rows(), [{"id": "d-ccc"}]]
    with _fresh_public(pool):
        first = _public_library()
        pool.conn.fetch.side_effect = AssertionError("no query while the public list is fresh")
        second = _public_library()
    assert first == second
    assert len(pool.acquire_timeouts) == 1


def test_signed_in_library_still_reads_reader_access_every_time():
    pool = FakePool()
    pool.conn.fetch.side_effect = [_rows(), [{"id": "d-ccc"}], [{"id": "d-ccc"}, {"id": "d-lg"}]]
    user = AuthUser(user_id="u", email=None)
    with _fresh_public(pool):
        asyncio.run(get_sources(user=user))
        resp = asyncio.run(get_sources(user=user))
    assert {s.id for s in resp.sources if s.reader_access == "excerpt"} == {"d-ccc", "d-lg"}
    # And the signed-in list keeps its full metadata.
    assert "source_file" in next(s for s in resp.sources if s.id == "d-lg").metadata


def test_public_library_refuses_a_catalogue_read_without_the_retirement_filter(monkeypatch):
    # A failed schema probe reads as before 0042, without the filter: the public list
    # answers 503 rather than show retired documents, and nothing is cached.
    from app import corpus_schema
    monkeypatch.setattr(corpus_schema, "_cached", corpus_schema.LEGACY)
    pool = FakePool()
    pool.conn.fetch.side_effect = [_rows(), [{"id": "d-ccc"}]]
    with _fresh_public(pool):
        with pytest.raises(HTTPException) as err:
            _public_library()
    assert err.value.status_code == 503
    assert "retired_at" not in pool.conn.fetch.await_args_list[0].args[0]


@pytest.mark.parametrize("error", [
    RuntimeError("db down"), asyncpg.UndefinedColumnError("reader_access"),
], ids=["read-failure", "database-without-the-column"])
def test_public_library_refuses_when_reader_access_cannot_be_read(error):
    # Excerpt-only documents would read as full text and offer a signup they can't keep.
    pool = FakePool()
    pool.conn.fetch.side_effect = [_rows(), error]
    with _fresh_public(pool):
        with pytest.raises(HTTPException) as err:
            _public_library()
    assert err.value.status_code == 503


def test_public_library_marks_only_public_domain_full_text_documents_open_to_guests():
    from app import public_domain
    pool = FakePool()
    pool.conn.fetch.side_effect = [_rows(), [{"id": "d-ccc"}]]
    ids = [r["id"] for r in _rows()]
    with _fresh_public(pool), patch.object(public_domain, "document_ids", return_value=frozenset(ids)):
        resp = _public_library()
    for s in resp.sources:
        # Listed as public domain, yet only the full-text ones open; d-ccc is excerpt-only.
        assert s.open_to_guests == (s.reader_access == "full"), s.id
    assert any(s.open_to_guests for s in resp.sources)
    assert not next(s for s in resp.sources if s.id == "d-ccc").open_to_guests
    with _fresh_public(pool):
        pool.conn.fetch.side_effect = [_rows(), [{"id": "d-ccc"}]]
        with patch.object(public_domain, "document_ids", return_value=frozenset()):
            assert not any(s.open_to_guests for s in _public_library().sources)


def test_signed_in_library_can_leave_out_the_metadata_no_page_reads():
    pool = FakePool()
    pool.conn.fetch.side_effect = [_rows(), [{"id": "d-ccc"}], [{"id": "d-ccc"}]]
    user = AuthUser(user_id="u", email=None)
    with _fresh_public(pool):
        full = asyncio.run(get_sources(user=user))
        short = asyncio.run(get_sources(user=user, metadata="library"))
    for whole, trimmed in zip(full.sources, short.sources, strict=True):
        assert trimmed.metadata == sources._public_metadata(whole.metadata)
        assert trimmed.model_dump(exclude={"metadata"}) == whole.model_dump(exclude={"metadata"})
    # The cached list itself is untouched.
    assert "source_file" in next(s for s in full.sources if s.id == "d-lg").metadata


def test_public_library_is_built_once_and_again_as_soon_as_a_document_closes():
    from tests.helpers import route_client

    pool = FakePool()
    pool.conn.fetch.side_effect = [_rows(), [{"id": "d-ccc"}], [{"id": "d-ccc"}],
                                   [{"id": "d-ccc"}, {"id": "d-lg"}]]
    builds = []
    build = sources._public_library
    client = route_client(sources.router, user_id=None)
    with _fresh_public(pool), patch.object(
            sources, "_public_library", lambda library: builds.append(1) or build(library)):
        first = client.get("/v1/library")
        assert first.headers["content-type"] == "application/json"
        assert first.headers["cache-control"] == "private, no-cache"
        # Exactly what FastAPI would have sent from the model.
        assert first.json() == build(asyncio.run(sources._library(public=True))).model_dump(mode="json")
        again = client.get("/v1/library", headers={"if-none-match": first.headers["etag"]})
        assert (again.status_code, again.content) == (304, b"")
        sources._public_excerpt_ts -= sources._PUBLIC_EXCERPT_TTL  # a minute later: unchanged
        assert client.get("/v1/library").content == first.content
        assert len(builds) == 1
        sources._public_excerpt_ts -= sources._PUBLIC_EXCERPT_TTL  # and then one has closed
        closed = client.get("/v1/library", headers={"if-none-match": first.headers["etag"]})
    assert closed.status_code == 200 and closed.headers["etag"] != first.headers["etag"]
    assert {s["id"] for s in closed.json()["sources"] if s["reader_access"] == "excerpt"} == {
        "d-ccc", "d-lg"}
    assert len(builds) == 2


def test_public_library_that_cannot_be_checked_is_refused_though_one_was_built():
    pool = FakePool()
    pool.conn.fetch.side_effect = [_rows(), [], RuntimeError("db down")]
    with _fresh_public(pool):
        _public_library()
        sources._public_excerpt_ts -= sources._PUBLIC_EXCERPT_TTL
        with pytest.raises(HTTPException) as err:
            _public_library()
    assert err.value.status_code == 503
