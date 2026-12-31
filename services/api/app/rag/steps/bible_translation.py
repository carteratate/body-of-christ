"""Swap the World English Bible's passages for the Douay-Rheims's.

The Douay-Rheims has no vectors. Search by meaning finds World English passages, and right
after it each is replaced by the Douay-Rheims passages covering the same verses, so rank
fusion and everything after it reads the text the reader will see. A Douay-Rheims
passage's `metadata.parallel` lists the anchors of the World English passages it covers,
always in the book of the same title. The link is many-to-many: chapters break
differently in the two.

Runs only for a search in the Douay-Rheims; no other search reaches this module. A World
English passage is never shown as the Douay-Rheims: one without a counterpart is dropped,
and when the lookup fails every one is, which is recorded as a failed vector path.
"""
from __future__ import annotations

import logging
from collections.abc import Sequence

import asyncpg

from app import translations
from app.db import POOL_ACQUIRE_TIMEOUT_SECONDS, get_pool
from app.rag.steps import degradation
from app.rag.steps.types import RetrievalPath
from app.translations import BIBLE_TRANSLATION, DOUAY_RHEIMS

logger = logging.getLogger(__name__)

BIBLE = "bible"

# Every visible World English passage asked for, with each visible counterpart; one row
# of NULLs for a passage without any. Both sides use search's visibility rule, so these
# rows need no second check in `fetch_positions`.
_COUNTERPARTS_SQL = f"""
    WITH asked AS MATERIALIZED (
        SELECT c.id, c.anchor, d.title
        FROM chunks c JOIN documents d ON d.id = c.document_id
        WHERE c.id = ANY($1::uuid[]) AND d.collection = '{BIBLE}'
          AND d.translation = '{BIBLE_TRANSLATION}'
          AND c.searchable AND c.retired_at IS NULL AND d.retired_at IS NULL
    ),
    linked AS MATERIALIZED (
        SELECT c.id, d.title AS document_title, d.author, d.collection, covered.anchor
        FROM documents d JOIN chunks c ON c.document_id = d.id
        CROSS JOIN LATERAL jsonb_array_elements_text(c.metadata->'parallel') AS covered(anchor)
        WHERE d.collection = '{BIBLE}' AND d.translation = '{DOUAY_RHEIMS}'
          AND d.title IN (SELECT title FROM asked)
          AND c.searchable AND c.retired_at IS NULL AND d.retired_at IS NULL
    )
    SELECT a.id::text AS asked_id, c.id::text AS id, c.content, c.reference, c.anchor,
           c.chapter_key, c.position, c.annotation, c.unit_label, c.voice,
           c.document_id::text AS document_id, l.document_title, l.author, l.collection
    FROM asked a
    LEFT JOIN linked l ON l.anchor = a.anchor AND l.document_title = a.title
    LEFT JOIN chunks c ON c.id = l.id
    ORDER BY c.position
"""


async def _counterparts(ids: Sequence[str]) -> dict[str, list[dict]]:
    """Each visible World English passage among `ids`, with its Douay-Rheims passages in
    reading order. A connection the pooler had retired is replaced once."""
    pool = get_pool()
    if pool is None:
        raise RuntimeError("no database pool")

    async def read() -> list:
        async with pool.acquire(timeout=POOL_ACQUIRE_TIMEOUT_SECONDS) as conn:
            return await conn.fetch(_COUNTERPARTS_SQL, sorted(set(ids)))

    try:
        rows = await read()
    except (asyncpg.PostgresConnectionError, ConnectionError):
        rows = await read()
    found: dict[str, list[dict]] = {}
    for row in rows:
        fields = dict(row)
        passages = found.setdefault(fields.pop("asked_id"), [])
        if fields["id"] is not None:
            passages.append(fields)
    return found


async def swap_paths(paths: dict[str, list[RetrievalPath]]) -> dict[str, list[RetrievalPath]]:
    """Vector retrieval's output with the Bible's rows in the Douay-Rheims: each list
    keeps its order, and a passage two rows lead to keeps the first's place."""
    ids = [row["id"] for path in paths.get(BIBLE, []) for row in path.rows]
    if not ids:
        return paths
    try:
        found = await _counterparts(ids)
    except Exception as exc:
        logger.warning("bible_translation: lookup failed, Bible vector rows dropped: %s", exc)
        degradation.record(
            "bible_translation", type(exc).__name__, "path_omitted", scope=BIBLE,
            details={"message": str(exc)[:300]})
        return {collection: rows for collection, rows in paths.items() if collection != BIBLE}
    if not any(found.values()):
        # Rolled back since `translations.is_live` last looked: the next search looks again.
        translations.forget_live()
        degradation.record(
            "bible_translation", "no_counterparts", "path_omitted", scope=BIBLE, details={})
        return {collection: rows for collection, rows in paths.items() if collection != BIBLE}

    def swapped(rows: list[dict]) -> list[dict]:
        return list({p["id"]: p for row in rows for p in found.get(row["id"], [])}.values())

    return {**paths, BIBLE: [
        RetrievalPath(family=path.family, rows=swapped(path.rows)) for path in paths[BIBLE]]}


async def swap_ids(ids: Sequence[str]) -> list[str]:
    """`ids` in order, each World English passage replaced by its Douay-Rheims passages.
    Another collection's passage stays."""
    found = await _counterparts(ids)
    return list(dict.fromkeys(
        swapped for i in ids
        for swapped in ([p["id"] for p in found[i]] if i in found else [i])))
