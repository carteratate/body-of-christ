"""Visitors without an account may read public-domain, full-text documents (public_domain.py).

The rule, enforced in `require_document_access`: the document must be on the generated
public-domain list AND its live row must read `reader_access = 'full'`. Everything else
keeps the old rules: an account, a guest session that retrieved the document, or a
curated example. Reading writes nothing, so it never spends a guest search.
"""
import uuid
from unittest.mock import MagicMock, patch

import pytest
from fastapi import HTTPException
from starlette.requests import Request

from app import corpus_schema, curated_examples, public_domain
from app.routes.documents import _fetch_document, require_document_access
from tests.fake_pool import FakePool

PD_DOC = "11111111-0000-0000-0000-000000000001"
EXAMPLE_DOC = "22222222-0000-0000-0000-000000000002"
OTHER_DOC = "33333333-0000-0000-0000-000000000003"


def _request(guest_token: str | None = None) -> Request:
    headers = [] if guest_token is None else [(b"x-theocorpus-guest-token", guest_token.encode())]
    return Request({"type": "http", "headers": headers})


async def _access(doc_id, *, reader_access="full", guest_token=None, in_session=False):
    pool = FakePool()
    pool.conn.fetchval.side_effect = lambda sql, *args: (
        reader_access if "reader_access" in sql else in_session)
    request = _request(guest_token)
    with (
        patch.object(curated_examples, "document_ids", return_value=frozenset({EXAMPLE_DOC})),
        patch.object(public_domain, "document_ids", return_value=frozenset({PD_DOC})),
        patch("app.routes.documents.get_pool", return_value=pool),
    ):
        try:
            await require_document_access(doc_id, request, None)
            status = None
        except HTTPException as exc:
            status = exc.status_code
    return status, request, pool


async def test_a_public_domain_full_text_document_opens_without_an_account():
    assert (await _access(PD_DOC))[0] is None
    assert (await _access(PD_DOC, guest_token="g" * 40))[0] is None


async def test_a_public_domain_document_that_is_excerpt_only_live_stays_refused():
    # The list alone is never enough: the live row must still say full.
    assert (await _access(PD_DOC, reader_access="excerpt"))[0] == 401
    assert (await _access(PD_DOC, reader_access="excerpt", guest_token="g" * 40))[0] == 403


async def test_a_full_text_document_not_on_the_list_keeps_the_session_rule():
    # e.g. full access under a permission or licence: not public domain, so not opened.
    assert (await _access(OTHER_DOC))[0] == 401
    assert (await _access(OTHER_DOC, guest_token="g" * 40))[0] == 403
    assert (await _access(OTHER_DOC, guest_token="g" * 40, in_session=True))[0] is None


async def test_the_curated_example_still_opens():
    assert (await _access(EXAMPLE_DOC))[0] is None


async def test_a_malformed_id_is_not_opened():
    assert (await _access("not-a-uuid"))[0] == 401


async def test_reading_writes_nothing_so_no_guest_search_is_spent():
    status, _, pool = await _access(PD_DOC, guest_token="g" * 40)
    assert status is None
    pool.conn.execute.assert_not_called()
    pool.conn.executemany.assert_not_called()
    for call in pool.conn.fetchval.call_args_list:
        assert not call.args[0].lstrip().upper().startswith(("INSERT", "UPDATE", "DELETE"))


async def test_redirects_from_an_open_document_lead_only_to_open_documents():
    _, request, _ = await _access(PD_DOC)
    allowed = request.state.example_documents
    assert PD_DOC in allowed and EXAMPLE_DOC in allowed and OTHER_DOC not in allowed


async def test_open_reading_refuses_when_retirement_cannot_be_checked():
    # Without the retirement columns the read could serve withdrawn text: 503 instead.
    with pytest.raises(HTTPException) as raised:
        await _fetch_document(MagicMock(), uuid.UUID(PD_DOC), corpus_schema.LEGACY,
                              example_documents=frozenset({PD_DOC}))
    assert raised.value.status_code == 503
