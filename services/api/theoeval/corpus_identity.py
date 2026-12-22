"""Which corpus a real run reads: the publication, the vector index and the embedding, read
from the live systems rather than typed in.

A retrieval capture is reused under a key that holds this identity, so a wrong or missing one
lets a search made on an older corpus stand in for a new one. :func:`resolve` therefore reads
all three, checks that they agree, and refuses rather than guess:

- **publication**: the last publish the database says is live, and a digest of every
  searchable passage (its text and every fact the search reads). A repair made in place, without a new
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

import asyncio
import json
from collections.abc import Awaitable, Callable
from typing import Any

from theoeval.hashing import sha256
from theoeval.suites.plan import CorpusIdentity

Resolver = Callable[[], Awaitable[CorpusIdentity]]


class IdentityError(RuntimeError):
    """The live corpus cannot be named with certainty; the message says why."""


class Unreadable(IdentityError):
    """The live corpus could not be read just now: nothing is known, so nothing is wrong."""


# A publish that only retires passages records no embedding: its vectors are those of the
# publish that built its collection.
LIVE_PUBLISH = """
    WITH live AS (
        SELECT * FROM public.corpus_publishes
        WHERE applied_at IS NOT NULL AND rolled_back_at IS NULL AND discarded_at IS NULL
    ), latest AS (SELECT * FROM live ORDER BY applied_at DESC LIMIT 1),
    built AS (
        SELECT l.embed_model, l.embed_dimensions FROM live l JOIN latest USING (qdrant_collection)
        WHERE l.embed_model IS NOT NULL ORDER BY l.applied_at DESC LIMIT 1
    )
    SELECT latest.id, latest.qdrant_collection,
           coalesce(latest.embed_model, built.embed_model) AS embed_model,
           coalesce(latest.embed_dimensions, built.embed_dimensions) AS embed_dimensions
    FROM latest LEFT JOIN built ON true
"""
# Search's own rule for a passage it may return (app/corpus_schema.py searchable_sql). The
# digest is made in the database: one short row comes back, not the corpus. It covers every
# field the word search, the rerankers' cards, stitching and the scopes read.
DIGEST = """
    SELECT count(*) AS n,
           md5(string_agg(md5(jsonb_build_array(
               c.id, md5(c.content), c.reference, c.anchor, c.position, c.chapter_key, c.unit_label, c.voice,
               md5(c.annotation::text), d.id, d.title, d.author, d.collection, d.genre, d.issuer
           )::text), '' ORDER BY c.id)) AS h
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

    if settings.corpus_read_schema != "public":
        raise IdentityError(f"CORPUS_READ_SCHEMA is {settings.corpus_read_schema!r}: a real run reads the live corpus")
    pool, client = get_pool(), get_qdrant_client()
    if pool is None or client is None:
        raise Unreadable("the database or the vector index is not connected")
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
        raise Unreadable(f"the live corpus could not be read ({type(exc).__name__}). If the vector collection "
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


RETRY_WAITS_S = (2.0, 8.0)


async def patiently(read: Resolver) -> CorpusIdentity:
    """``read``, tried again after a short wait when the corpus could not be read. A corpus that
    was read and disagrees is an answer, never retried."""
    for wait in RETRY_WAITS_S:
        try:
            return await read()
        except Unreadable:
            await asyncio.sleep(wait)
    return await read()


def same_quick(full: CorpusIdentity, now: CorpusIdentity) -> bool:
    return (full.publication.split("+")[0], full.vector_index, full.embedding_version) == (
        now.publication.split("+")[0], now.vector_index, now.embedding_version)


def resolve_now() -> CorpusIdentity:
    """:func:`resolve` for a command: opens only the database and the vector index, and closes
    them again."""
    async def go() -> CorpusIdentity:
        from app.db import close_pool, init_pool
        from app.rag.qdrant_client import close_qdrant, init_qdrant

        try:
            try:
                await init_pool()
                init_qdrant()
            except Exception as exc:
                raise Unreadable(f"the live corpus could not be reached ({type(exc).__name__})") from exc
            return await patiently(resolve)
        finally:
            await close_qdrant()
            await close_pool()

    return asyncio.run(go())
