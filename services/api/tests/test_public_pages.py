"""What the public book pages (apps/web `pages/library`) ask of the API beyond the reader:
chapter lengths, and a public Library that closes a retired document at once."""
import uuid
from unittest.mock import AsyncMock, patch

import pytest
from fastapi import HTTPException

from app.routes import documents, sources
from tests.fake_pool import FakePool
from tests.helpers import guest_request

DOC = "11111111-0000-0000-0000-000000000001"


def _doc_row(access="full", collection="church-fathers"):
    return {"id": uuid.UUID(DOC), "collection": collection, "title": "On Prayer", "author": "Ambrose",
            "year": 390, "translation": None, "metadata": {}, "reader_access": access, "cnt": 2,
            "outline_ready": True, "retired": False}


async def _sizes(access="full"):
    pool = FakePool()
    pool.conn.fetch.return_value = [{"chapter_key": "i", "characters": 12}, {"chapter_key": "ii", "characters": 900}]
    with (patch("app.routes.documents.get_pool", return_value=pool),
          patch.object(documents, "_fetch_document", AsyncMock(return_value=_doc_row(access)))):
        return await documents.get_chapter_sizes(DOC, guest_request(None))


async def test_chapter_sizes_in_reading_order():
    sizes = await _sizes()
    assert sizes.document_id == DOC
    assert [(c.chapter_key, c.characters) for c in sizes.chapters] == [("i", 12), ("ii", 900)]


async def test_chapter_sizes_refuse_an_excerpt_only_document():
    with pytest.raises(HTTPException) as err:
        await _sizes("excerpt")
    assert err.value.status_code == 403


def test_chapter_sizes_ask_who_is_reading():
    route = next(r for r in documents.router.routes if getattr(r, "path", "") == "/documents/{doc_id}/chapter-sizes")
    assert documents.require_document_access in [d.call for d in route.dependant.dependencies]


async def test_the_public_library_closes_a_retired_document_without_a_restart():
    # The cached list keeps it until it is read again; the public read marks it closed.
    conn = FakePool().conn
    conn.fetch.return_value = []
    for public, closed in ((True, True), (False, False)):
        with patch.object(sources, "_public_excerpt_ids", None):
            await sources._excerpt_ids(conn, public)
        assert ("retired_at IS NOT NULL" in conn.fetch.await_args.args[0]) is closed
