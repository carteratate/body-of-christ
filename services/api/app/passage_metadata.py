"""One key of `chunks.metadata` for a set of passages: the lookup behind
`headings.fetch_headings` and `footnotes.fetch_footnotes`. What it reads is optional, so
it never fails or holds up the response it decorates."""
from __future__ import annotations

import asyncio
from collections.abc import Callable
from logging import Logger


async def fetch_marks(pool, items: list[tuple[str, str]], key: str,
                      check: Callable[[object, str, str], list[dict]], *,
                      timeout: float, logger: Logger, noun: str) -> dict[str, list[dict]]:
    """`metadata->key` of each `(chunk_id, content)`, through `check(value, content,
    chunk_id)`, keyed by chunk id. No pool, a slow lookup or a failed one gives every
    passage none. `pool` may be a pool or a connection."""
    items = [(str(chunk_id), content or "") for chunk_id, content in items]
    none: dict[str, list[dict]] = {chunk_id: [] for chunk_id, _ in items}
    if not items or pool is None:
        return none
    sql = f"""
    SELECT id::text AS id, metadata->'{key}' AS {key}
    FROM chunks WHERE id = ANY($1::uuid[])
"""
    try:
        async with asyncio.timeout(timeout):
            rows = await pool.fetch(sql, sorted(none))
        stored = {str(row["id"]): row[key] for row in rows}
    except Exception as exc:
        logger.warning("%s: query failed (%s); passages shown without %s",
                       key, exc.__class__.__name__, noun)
        return none
    return {chunk_id: check(stored.get(chunk_id), content, chunk_id)
            for chunk_id, content in items}
