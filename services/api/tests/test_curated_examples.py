"""The question pages: the definition, GET /v1/examples/{name}, GET /v1/questions, the
history entry a visit leaves, and the guest reader exception for the documents named."""

import contextlib
import hashlib
import json
import uuid
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi import HTTPException

from app import corpus_schema, curated_examples
from app.routes import examples as route, search
from app.routes.documents import require_document_access
from tests.fake_pool import FakePool
from tests.helpers import guest_request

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
        curated_examples.ExamplePassage(IDS[0], DOC_A, "bible", "Matt 5", _sha(TEXT[IDS[0]]), "Reason A.", expanded=True),
        curated_examples.ExamplePassage(IDS[1], DOC_B, "church-fathers", "Hom. 8", _sha(TEXT[IDS[1]]), "Reason B."),
        curated_examples.ExamplePassage(IDS[2], DOC_B, "summa", "q. 25 a. 8", _sha(TEXT[IDS[2]]), "Reason C."),
    ]
    return curated_examples.Example("test-example", "what-does-it-mean", "What does it mean?", "About meaning.",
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


@contextlib.contextmanager
def _route_reading(rows, example=None):
    """The route with an empty cache over the given passage rows; yields the pool."""
    route._cache.clear()
    pool = MagicMock(fetch=AsyncMock(return_value=rows))
    with (
        patch.object(curated_examples, "get", return_value=example or _example()),
        patch.object(route, "get_pool", return_value=pool),
        patch.object(corpus_schema, "current", AsyncMock(return_value=LIFECYCLE)),
        patch.object(route, "_restore_context", AsyncMock(return_value={})),
        patch.object(route, "document_access", AsyncMock(return_value={})),
        patch.object(search, "fetch_footnotes", AsyncMock(return_value={})),
        patch.object(search, "fetch_headings", AsyncMock(return_value={})),
        patch.object(search.document_facts, "fetch_best_effort", AsyncMock(return_value=({}, None))),
    ):
        yield pool


async def _get(rows, example=None):
    """GET the example with the given passage rows; returns (status or response, pool)."""
    with _route_reading(rows, example) as pool:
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
        assert all(p.content_sha256 and p.reason for p in example.passages)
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
    {"reason": ""},
    {"reason": None},
    {"description": " "},
    {"id": "Bad Id"},
    {"id": "taken-name", "slug": "taken-name"},
])
def test_a_malformed_definition_is_refused(broken):
    passage = {"chunk_id": IDS[0], "document_id": DOC_A, "collection": "bible",
               "reference": "Matt 5", "content_sha256": _sha("x"), "expanded": True, "reason": "Because."}
    second = {**passage, "chunk_id": IDS[1], "expanded": bool(broken.get("expanded_twice"))}
    for key in ("collection", "chunk_id", "content_sha256", "reason"):
        if key in broken:
            passage[key] = broken[key]
    example = {"id": broken.get("id", "ok"), "slug": broken.get("slug", "ok-address"),
               "question": "Q?", "description": broken.get("description", "D."),
               "passages": [passage] if broken.get("one_passage") else [passage, second]}
    with pytest.raises(curated_examples.DefinitionError):
        curated_examples.parse({"examples": [{**example, "id": "taken-name", "slug": "one"}, example]
                                if broken.get("id") == "taken-name" else [example]})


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
    assert all(r.reranker_score is None for r in response.results)
    assert [r.explanation for r in response.results] == ["Reason A.", "Reason B.", "Reason C."]
    assert response.expanded_chunk_id == IDS[0]
    assert response.question == "What does it mean?"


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
    response, pool = await _get(rows)
    assert [r.chunk_id for r in response.results] == [IDS[0], IDS[2]]
    # Its reason goes with it.
    assert [r.explanation for r in response.results] == ["Reason A.", "Reason C."]
    # Only the approved text shows: a passage that moved is not followed to its new place.
    assert pool.fetch.await_count == 1


async def test_fewer_than_two_passages_left_is_404():
    status, _ = await _get([_row(IDS[0]), _row(IDS[1], current=False),
                            _row(IDS[2], searchable=False)])
    assert status == 404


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
    with _route_reading([_row(i) for i in IDS]) as pool:
        await route.get_example("test-example")
        await route.get_example("test-example")
    assert pool.fetch.await_count == 1


async def test_a_page_opens_by_its_id_and_by_its_address():
    # A page loaded before questions had addresses asks for "why-pray".
    example = curated_examples.get("why-pray")
    assert example is not None and curated_examples.get(example.slug) is example
    listed = (await route.list_questions()).questions
    assert (example.id, example.slug) in [(q.id, q.slug) for q in listed]


@pytest.mark.parametrize("hidden, warned", [(4, False), (5, True)])
async def test_a_page_below_six_passages_asks_for_repair(caplog, hidden, warned):
    ids = [f"22222222-0000-0000-0000-{n:012d}" for n in range(10)]
    example = curated_examples.Example("test-example", "a-question", "Q?", "D.", tuple(
        curated_examples.ExamplePassage(i, DOC_A, "bible", "Matt 5", _sha("text"), "R.") for i in ids))
    rows = [_row(i, content="text", current=n >= hidden) for n, i in enumerate(ids)]
    response, _ = await _get(rows, example)
    assert len(response.results) == 10 - hidden
    assert any("NEEDS REPAIR" in m and "/questions/a-question" in m for m in caplog.messages) is warned


# --- the guest reader exception -----------------------------------------------------------

async def _access(doc_id, *, reader_access="full", guest_token=None, in_session=False):
    pool = FakePool()
    pool.conn.fetchval.side_effect = lambda sql, *args: (
        reader_access if "reader_access" in sql else in_session)
    with (
        patch.object(curated_examples, "document_ids", return_value=frozenset({DOC_A})),
        patch("app.routes.documents.get_pool", return_value=pool),
    ):
        try:
            await require_document_access(doc_id, guest_request(guest_token), None)
            return None
        except HTTPException as exc:
            return exc.status_code


async def test_a_document_no_example_names_is_still_refused():
    assert await _access(OTHER_DOC) == 401
    assert await _access(OTHER_DOC, guest_token="g" * 40) == 403


async def test_only_documents_with_an_open_reader_stay_open_if_the_exception_is_the_only_way_in():
    # Naming a document on a question page opens it to guests. Every one named today is
    # either public domain, and so open already, or excerpt-only, and so refused.
    from app import public_domain
    named = curated_examples.document_ids()
    refused = {d for d in named if not public_domain.is_public_domain(d)}
    assert refused < named
    for doc_id in refused:
        with patch.object(route, "get_pool"):
            assert await _named_access(doc_id) == 401


async def _named_access(doc_id):
    pool = FakePool()
    pool.conn.fetchval.side_effect = lambda sql, *args: "excerpt"
    with patch("app.routes.documents.get_pool", return_value=pool):
        try:
            await require_document_access(doc_id, guest_request(None), None)
        except HTTPException as exc:
            return exc.status_code


async def test_an_excerpt_only_example_document_is_still_refused():
    assert await _access(DOC_A, reader_access="excerpt", guest_token="g" * 40) == 403
    assert await _access(DOC_A, reader_access="excerpt") == 401
