"""Which corpus a real run reads: the publication, the vector index and the embedding, read
from the live systems rather than typed in.

A retrieval capture is reused under a key that holds this identity, so a wrong or missing one
lets a search made on an older corpus stand in for a new one. :func:`resolve` therefore reads
all three, checks that they agree, and refuses rather than guess:

- **publication**: the last publish the database says is live, and a digest of every
  searchable passage (id, text, reference, anchor). A repair made in place, without a new
  publish, changes the digest;
- **vector index**: the Qdrant collection the read alias points at, its exact number of
  points, and a digest of its vector settings. A vector or payload edited in place, with the
  number of points unchanged, is not seen here (the database digest sees the passage's text);
- **embedding**: the model and dimensions that embed the question, which must be the ones the
  publish's vectors were made with.

Everything is read-only. :func:`quick` is the cheap part (no digest), for a check around each
search. This module is one of the few that may reach a live system (``LIVE_MODULES`` in
``tests/test_theoeval_offline.py``).
"""

from __future__ import annotations

import json
from collections.abc import Awaitable, Callable
from typing import Any

from theoeval.hashing import sha256
from theoeval.suites.plan import CorpusIdentity

Resolver = Callable[[], Awaitable[CorpusIdentity]]


class IdentityError(RuntimeError):
    """The live corpus cannot be named with certainty; the message says why."""


LIVE_PUBLISH = """
    SELECT id, qdrant_collection, embed_model, embed_dimensions
    FROM public.corpus_publishes
    WHERE applied_at IS NOT NULL AND rolled_back_at IS NULL AND discarded_at IS NULL
    ORDER BY applied_at DESC LIMIT 1
"""
# Search's own rule for a passage it may return (app/corpus_schema.py searchable_sql). The
# digest is made in the database: one short row comes back, not the corpus.
DIGEST = """
    SELECT count(*) AS n,
           md5(string_agg(md5(concat_ws('|', c.id, md5(c.content), c.reference, c.anchor)), '' ORDER BY c.id)) AS h
    FROM public.chunks c JOIN public.documents d ON d.id = c.document_id
    WHERE c.searchable AND c.retired_at IS NULL AND d.retired_at IS NULL
"""


def identity(publish: dict[str, Any] | None, *, alias: str, collection: str, points: int, dims: int | None,
             index_settings: Any, model: str, model_dims: int, digest: str | None) -> CorpusIdentity:
    """The identity these facts make, or an :class:`IdentityError` when they disagree."""
    if publish is None:
        raise IdentityError("the database records no live publish")
    if publish["qdrant_collection"] != collection:
        raise IdentityError(
            f"the database's live publish is {publish['id']} (vectors in {publish['qdrant_collection']}), but "
            f"search reads {alias!r}, which is {collection}. If a publish is under way, wait for it; otherwise "
            "set QDRANT_READ_COLLECTION to production's alias (chunks_live)")
    made_with = (publish["embed_model"], publish["embed_dimensions"])
    if made_with != (model, model_dims) or dims != model_dims:
        raise IdentityError(f"the question would be embedded with {model} at {model_dims} dimensions, but the "
                            f"publish's vectors are {made_with[0]} at {made_with[1]} and the index holds {dims}")
    if points < 1:
        raise IdentityError(f"the vector index {collection} is empty")
    shape = sha256(json.dumps(index_settings, sort_keys=True, default=str))[:8]
    return CorpusIdentity(
        publication=publish["id"] + (f"+{digest[:12]}" if digest else ""),
        vector_index=f"{collection}@{points}:{shape}", embedding_version=f"{model}@{model_dims}")


async def _read(with_digest: bool) -> CorpusIdentity:
    """Through the search's own clients, which must be open (``live.production_providers``)."""
    from app.config import settings
    from app.db import get_pool
    from app.rag.qdrant_client import get_qdrant_client, read_collection, resolve_read_target

    pool, client = get_pool(), get_qdrant_client()
    if pool is None or client is None:
        raise IdentityError("the database or the vector index is not connected")
    try:
        async with pool.acquire() as conn, conn.transaction(readonly=True):
            row = await conn.fetchrow(LIVE_PUBLISH)
            digest = None
            if with_digest:
                await conn.execute("SET LOCAL statement_timeout = '180s'")
                digest = (await conn.fetchrow(DIGEST, timeout=200))["h"]
        collection = await resolve_read_target(client)
        info = await client.get_collection(collection)
        points = (await client.count(collection, exact=True)).count
    except IdentityError:
        raise
    except Exception as exc:
        # The type and Qdrant's own first line only: a connection error can hold a URL.
        raise IdentityError(f"the live corpus could not be read ({type(exc).__name__}). If the vector collection "
                            f"{read_collection()!r} does not exist, set QDRANT_READ_COLLECTION=chunks_live, "
                            "production's alias") from exc
    vectors = info.config.params.vectors
    return identity(
        dict(row) if row is not None else None, alias=read_collection(), collection=collection, points=points,
        dims=getattr(vectors, "size", None),
        index_settings=[info.config.params.model_dump(mode="json"), info.config.hnsw_config.model_dump(mode="json"),
                        info.config.quantization_config.model_dump(mode="json") if info.config.quantization_config else None],
        model=settings.embedding_model, model_dims=settings.embedding_dims, digest=digest)


async def resolve() -> CorpusIdentity:
    """The whole identity, digest included (about half a minute on the live corpus)."""
    return await _read(True)


async def quick() -> CorpusIdentity:
    """The same without the digest: the publication is the publish's name alone."""
    return await _read(False)


def same_quick(full: CorpusIdentity, now: CorpusIdentity) -> bool:
    return (full.publication.split("+")[0], full.vector_index, full.embedding_version) == (
        now.publication.split("+")[0], now.vector_index, now.embedding_version)


def resolve_now() -> CorpusIdentity:
    """:func:`resolve` for a command: opens only the database and the vector index, and closes
    them again."""
    import asyncio

    async def go() -> CorpusIdentity:
        from app.db import close_pool, init_pool
        from app.rag.qdrant_client import close_qdrant, init_qdrant

        try:
            await init_pool()
            init_qdrant()
            return await resolve()
        finally:
            await close_qdrant()
            await close_pool()

    return asyncio.run(go())
