from dataclasses import replace

import pytest

from config import settings
import writers.qdrant as qd
from writers.qdrant import collection_filter


def test_collection_filter_targets_payload_collection():
    f = collection_filter("church-fathers")
    cond = f.must[0]
    assert cond.key == "collection"
    assert cond.match.value == "church-fathers"


def test_live_alias():
    assert settings.QDRANT_LIVE_ALIAS == "chunks_live"


def test_write_collection_has_no_default(monkeypatch):
    monkeypatch.setattr(qd, "settings", replace(settings, QDRANT_WRITE_COLLECTION=None))
    with pytest.raises(SystemExit, match="QDRANT_WRITE_COLLECTION"):
        qd.write_collection()


def test_write_collection_is_the_one_named(monkeypatch):
    monkeypatch.setattr(qd, "settings", replace(settings, QDRANT_WRITE_COLLECTION="chunks-r1"))
    assert qd.write_collection() == "chunks-r1"
    assert qd.scan_collection() == "chunks-r1"


def test_a_dry_run_reads_what_users_search_when_nothing_is_named(monkeypatch):
    monkeypatch.setattr(qd, "settings", replace(settings, QDRANT_WRITE_COLLECTION=None))
    assert qd.scan_collection() == "chunks_live"


async def test_collection_payloads_reads_every_page_of_one_collection():
    """A payload repair reads through this: missing a page, it would report drifted points
    as unvectorised, and unfiltered it would compare rows with other collections' points."""
    from uuid import UUID

    from qdrant_client import AsyncQdrantClient
    from qdrant_client.models import Distance, PointStruct, VectorParams

    client = AsyncQdrantClient(location=":memory:")
    await client.create_collection("live", vectors_config=VectorParams(
        size=1, distance=Distance.COSINE))
    summa = [str(UUID(int=n)) for n in range(1, 1102)]          # more than one page
    await client.upsert("live", points=[
        PointStruct(id=i, vector=[1.0], payload={"collection": "summa", "content": i,
                                                 "author": "Aquinas"}) for i in summa]
        + [PointStruct(id=str(UUID(int=9999)), vector=[1.0], payload={"collection": "bible"})])
    assert await qd.collection_payloads(client, "live", "summa", ["content"]) == {
        i: {"content": i} for i in summa}
