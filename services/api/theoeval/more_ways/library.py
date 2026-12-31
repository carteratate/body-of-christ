"""The live library, read only: every place a reference can lead to, and passages by id."""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from functools import lru_cache
from typing import Any

from app.citations import CitationIndex, PassageRow
from app.rag.steps.types import ChunkCandidate
from app.translations import BIBLE_TRANSLATION, document_clause

AT_ONCE = 2_000  # passages one query asks for: tens of thousands at once pass its time limit
_VISIBLE = "c.searchable AND c.retired_at IS NULL AND d.retired_at IS NULL"
PLACES = f"""SELECT c.id::text AS passage_id, d.id::text AS document_id, d.collection, d.title, d.author, coalesce(c.reference, '') AS reference,
    c.chapter_label, c.unit_label, c.position, d.genre, d.issuer FROM chunks c JOIN documents d ON d.id = c.document_id WHERE {_VISIBLE}{document_clause(BIBLE_TRANSLATION)}"""
PASSAGES = f"""SELECT c.id::text AS chunk_id, c.content, c.reference, d.collection, d.id::text AS document_id, d.title AS document_title, d.author,
    c.anchor, c.chapter_key, c.position, c.annotation, c.unit_label, c.voice
    FROM chunks c JOIN documents d ON d.id = c.document_id WHERE c.id = ANY($1::uuid[]) AND {_VISIBLE}"""


async def index() -> CitationIndex:
    from app.db import get_pool

    pool = get_pool()
    assert pool is not None
    async with pool.acquire() as conn, conn.transaction(readonly=True):
        return CitationIndex.from_rows([PassageRow(**dict(r)) for r in await conn.fetch(PLACES)])


async def passages(ids: Iterable[str]) -> dict[str, ChunkCandidate]:
    """The passages search may show, by id. One that is missing is no longer in the library."""
    from app.db import get_pool

    pool = get_pool()
    assert pool is not None
    async with pool.acquire() as conn, conn.transaction(readonly=True):
        wanted = sorted(set(ids))
        rows = [r for n in range(0, len(wanted), AT_ONCE) for r in await conn.fetch(PASSAGES, wanted[n:n + AT_ONCE])]
    return {r["chunk_id"]: ChunkCandidate(**dict(r), rrf_score=0.0) for r in rows}


async def closeness(ids: Sequence[str], vector: Sequence[float]) -> dict[str, float]:
    """Each passage's similarity to the question, from the vectors search itself uses."""
    from app.rag.qdrant_client import get_qdrant_client, read_collection

    client = get_qdrant_client()
    assert client is not None
    points = await client.retrieve(collection_name=read_collection(), ids=list(ids), with_vectors=True, with_payload=False)

    def cosine(v: Any) -> float:
        dot = sum(a * b for a, b in zip(v, vector, strict=True))
        return dot / (sum(a * a for a in v) ** 0.5 * sum(b * b for b in vector) ** 0.5)

    return {str(p.id): cosine(p.vector) for p in points}


@lru_cache(maxsize=16)
def _works(ix: CitationIndex, collections: tuple[str, ...]) -> str:
    from app.citations.catalogue import build
    from theoeval.more_ways.prompts import works_held

    return works_held(build(ix, "A1", collections).text)


def works(ix: CitationIndex, collections: Sequence[str]) -> str:
    """The list of works held in these collections: title and author, a line each."""
    return _works(ix, tuple(sorted(collections)))
