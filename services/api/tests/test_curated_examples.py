"""Curated example searches (pre-outreach WS5): the definition, GET /v1/examples/{slug},
and the guest reader exception for the documents an example names."""

import hashlib
import json
import uuid
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi import HTTPException
from starlette.requests import Request

from app import corpus_schema, curated_examples
from app.routes import examples as route
from app.routes.documents import require_document_access
from tests.fake_pool import FakePool

LIFECYCLE = corpus_schema.CorpusSchema(retired=True, searchable=True, facts=True,
                                       works=True, tombstones=True, redirects=True)

DOC_A = "aaaaaaaa-0000-0000-0000-000000000001"
DOC_B = "aaaaaaaa-0000-0000-0000-000000000002"
OTHER_DOC = "bbbbbbbb-0000-0000-0000-000000000009"
IDS = ["11111111-0000-0000-0000-000000000001", "11111111-0000-0000-0000-000000000002",
       "11111111-0000-0000-0000-000000000003"]
TEXT = {IDS[0]: "Love your enemies.", IDS[1]: "A Father's homily.", IDS[2]: "I answer that."}


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def _example(**overrides) -> curated_examples.Example:
    passages = [
        curated_examples.ExamplePassage(IDS[0], DOC_A, "bible", "Matt 5", _sha(TEXT[IDS[0]]), expanded=True),
        curated_examples.ExamplePassage(IDS[1], DOC_B, "church-fathers", "Hom. 8", _sha(TEXT[IDS[1]])),
        curated_examples.ExamplePassage(IDS[2], DOC_B, "summa", "q. 25 a. 8", _sha(TEXT[IDS[2]])),
    ]
    return curated_examples.Example("test-example", "What does it mean?",
                                    tuple(overrides.get("passages", passages)))


def _row(chunk_id, *, document_id=None, reference=None, current=True, searchable=True,
         content=None):
    index = IDS.index(chunk_id) if chunk_id in IDS else 0
    return {
        "chunk_id": uuid.UUID(chunk_id), "content": content or TEXT.get(chunk_id, "moved text"),
        "reference": reference or ["Matt 5", "Hom. 8", "q. 25 a. 8"][index], "position": index,
        "anchor": f"a{index}", "chapter_key": "c", "unit_label": None,
        "collection": ["bible", "church-fathers", "summa"][index], "document_title": "T",
        "author": None,
        "document_id": uuid.UUID(document_id or (DOC_A if index == 0 else DOC_B)),
        "current": current, "searchable": searchable,
    }


async def _get(rows, example=None):
    """GET the example with the given passage rows; returns (status or response, pool)."""
    route._cache.clear()
    pool = MagicMock(fetch=AsyncMock(return_value=rows))
    with (
        patch.object(curated_examples, "get", return_value=example or _example()),
        patch.object(route, "get_pool", return_value=pool),
        patch.object(corpus_schema, "current", AsyncMock(return_value=LIFECYCLE)),
        patch.object(route, "_restore_context", AsyncMock(return_value={})),
        patch.object(route, "document_access", AsyncMock(return_value={})),
        patch.object(route, "fetch_footnotes", AsyncMock(return_value={})),
        patch.object(route, "fetch_headings", AsyncMock(return_value={})),
        patch.object(route.document_facts, "fetch_best_effort", AsyncMock(return_value=({}, None))),
    ):
        try:
            return await route.get_example("test-example"), pool
        except HTTPException as exc:
            return exc.status_code, pool


# --- the definition ------------------------------------------------------------------

def test_the_checked_in_definition_parses_and_names_full_examples():
    examples = curated_examples.parse(json.loads(curated_examples.DEFINITION_PATH.read_text()))
    assert examples, "at least one curated example"
    for example in examples.values():
        assert len(example.passages) >= route.MIN_PASSAGES
        # Every passage pins the text Carter approved, so a republish that edits it
        # takes the passage out until it is reviewed again.
        assert all(p.content_sha256 for p in example.passages)
    assert curated_examples.document_ids() == frozenset(
        p.document_id for e in examples.values() for p in e.passages)


@pytest.mark.parametrize("broken", [
    {"slug": "Bad Slug"},
    {"collection": "encyclicals"},
    {"chunk_id": "not-a-uuid"},
    {"content_sha256": "abc"},
    {"content_sha256": None},
    {"expanded_twice": True},
    {"one_passage": True},
])
def test_a_malformed_definition_is_refused(broken):
    passage = {"chunk_id": IDS[0], "document_id": DOC_A, "collection": "bible",
               "reference": "Matt 5", "content_sha256": _sha("x"), "expanded": True}
    second = {**passage, "chunk_id": IDS[1], "expanded": bool(broken.get("expanded_twice"))}
    for key in ("collection", "chunk_id", "content_sha256"):
        if key in broken:
            passage[key] = broken[key]
    example = {"slug": broken.get("slug", "ok"), "question": "Q?",
               "passages": [passage] if broken.get("one_passage") else [passage, second]}
    with pytest.raises(curated_examples.DefinitionError):
        curated_examples.parse({"examples": [example]})


def test_the_malformed_cases_start_from_a_valid_definition():
    passage = {"chunk_id": IDS[0], "document_id": DOC_A, "collection": "bible",
               "reference": "Matt 5", "content_sha256": _sha("x"), "expanded": True}
    example = {"slug": "ok", "question": "Q?",
               "passages": [passage, {**passage, "chunk_id": IDS[1], "expanded": False}]}
    assert len(curated_examples.parse({"examples": [example]})["ok"].passages) == 2


# --- GET /v1/examples/{slug} --------------------------------------------------------------

async def test_an_unknown_slug_is_404_without_reading_the_corpus():
    with patch.object(route, "get_pool") as get_pool:
        with pytest.raises(HTTPException) as caught:
            await route.get_example("no-such-example")
    assert caught.value.status_code == 404
    get_pool.assert_not_called()


async def test_the_example_returns_its_passages_in_order_without_scores():
    response, pool = await _get([_row(i) for i in reversed(IDS)])
    assert [r.chunk_id for r in response.results] == IDS
    assert [r.content for r in response.results] == [TEXT[i] for i in IDS]
    assert all(r.reranker_score is None and r.explanation is None for r in response.results)
    assert response.expanded_chunk_id == IDS[0]
    assert response.question == "What does it mean?"


async def test_only_the_listed_chunk_ids_are_ever_read():
    _, pool = await _get([_row(i) for i in IDS])
    assert pool.fetch.await_count == 1
    sql, ids = pool.fetch.await_args.args
    assert "c.id = ANY($1::uuid[])" in sql
    assert sorted(str(i) for i in ids) == sorted(IDS)


@pytest.mark.parametrize("change", [
    {"current": False},            # retired, or its document retired
    {"searchable": False},
    {"reference": "Matt 6"},
    {"content": "Edited text."},
    {"document_id": OTHER_DOC},
    "missing",
])
async def test_a_changed_or_withdrawn_passage_is_dropped(change):
    rows = [_row(i) for i in IDS]
    if change == "missing":
        rows.pop(1)
    else:
        rows[1] = _row(IDS[1], **change)
    response, _ = await _get(rows)
    assert [r.chunk_id for r in response.results] == [IDS[0], IDS[2]]


async def test_fewer_than_two_passages_left_is_404():
    status, _ = await _get([_row(IDS[0]), _row(IDS[1], current=False),
                            _row(IDS[2], searchable=False)])
    assert status == 404


async def test_a_retired_passage_is_dropped_not_followed():
    # Only the approved text shows: a passage that moved is not followed to its new place.
    rows = [_row(IDS[0]), _row(IDS[1], current=False), _row(IDS[2])]
    response, pool = await _get(rows)
    assert [r.chunk_id for r in response.results] == [IDS[0], IDS[2]]
    assert pool.fetch.await_count == 1


async def test_without_visibility_checks_the_example_is_unavailable_and_not_cached():
    route._cache.clear()
    pool = MagicMock(fetch=AsyncMock(return_value=[_row(i) for i in IDS]))
    with (
        patch.object(curated_examples, "get", return_value=_example()),
        patch.object(route, "get_pool", return_value=pool),
        patch.object(corpus_schema, "current", AsyncMock(return_value=corpus_schema.LEGACY)),
    ):
        with pytest.raises(HTTPException) as raised:
            await route.get_example("test-example")
    assert raised.value.status_code == 503
    assert pool.fetch.await_count == 0 and "test-example" not in route._cache


async def test_the_response_is_cached():
    route._cache.clear()
    pool = MagicMock(fetch=AsyncMock(return_value=[_row(i) for i in IDS]))
    with (
        patch.object(curated_examples, "get", return_value=_example()),
        patch.object(route, "get_pool", return_value=pool),
        patch.object(corpus_schema, "current", AsyncMock(return_value=LIFECYCLE)),
        patch.object(route, "_restore_context", AsyncMock(return_value={})),
        patch.object(route, "document_access", AsyncMock(return_value={})),
        patch.object(route, "fetch_footnotes", AsyncMock(return_value={})),
        patch.object(route, "fetch_headings", AsyncMock(return_value={})),
        patch.object(route.document_facts, "fetch_best_effort", AsyncMock(return_value=({}, None))),
    ):
        await route.get_example("test-example")
        await route.get_example("test-example")
    assert pool.fetch.await_count == 1


# --- the guest reader exception -----------------------------------------------------------

def _request(guest_token: str | None = None) -> Request:
    headers = [] if guest_token is None else [(b"x-theocorpus-guest-token", guest_token.encode())]
    return Request({"type": "http", "headers": headers})


async def _access(doc_id, *, reader_access="full", guest_token=None, in_session=False):
    pool = FakePool()
    pool.conn.fetchval.side_effect = lambda sql, *args: (
        reader_access if "reader_access" in sql else in_session)
    with (
        patch.object(curated_examples, "document_ids", return_value=frozenset({DOC_A})),
        patch("app.routes.documents.get_pool", return_value=pool),
    ):
        try:
            await require_document_access(doc_id, _request(guest_token), None)
            return None
        except HTTPException as exc:
            return exc.status_code


async def test_an_example_document_opens_for_a_visitor_without_an_account():
    assert await _access(DOC_A) is None
    assert await _access(DOC_A, guest_token="g" * 40) is None


async def test_a_document_no_example_names_is_still_refused():
    assert await _access(OTHER_DOC) == 401
    assert await _access(OTHER_DOC, guest_token="g" * 40) == 403


async def test_an_excerpt_only_example_document_is_still_refused():
    assert await _access(DOC_A, reader_access="excerpt", guest_token="g" * 40) == 403
    assert await _access(DOC_A, reader_access="excerpt") == 401


async def test_the_example_reader_refuses_when_retirement_cannot_be_checked():
    # A failed schema probe answers LEGACY: an example visitor's read is a 503, not text
    # that might have been withdrawn.
    import app.routes.documents as documents
    with pytest.raises(HTTPException) as raised:
        await documents._fetch_document(MagicMock(), uuid.UUID(DOC_A), corpus_schema.LEGACY,
                                        example_documents=frozenset({DOC_A}))
    assert raised.value.status_code == 503
