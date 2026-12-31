"""The Bible translation a search or a preference names.

`WEB-C`, the World English Bible, Catholic Edition, is the default. `DRA`, the Douay-Rheims
(Challoner revision), is the reader's own choice. `CPDV` (the 0006 column default) and
`douay-rheims` were labels for translations the corpus did not hold; old browsers, saved
drafts and stored preferences still send them, so both are read as `WEB-C`: nobody is
switched to the Douay-Rheims without choosing it.

Whether the Douay-Rheims can be searched is read from the database (`is_live`), so a
publish or a rollback needs no deploy. A search that asks for it while it is not live runs
and is saved as `WEB-C` (`searchable`).

Any query that reads Bible documents without naming them by ID must say which Bible it
means (`document_clause`): both hold the same books under the same titles.
"""
from __future__ import annotations

import asyncio
import logging
import time

from app.db import get_pool

logger = logging.getLogger(__name__)

BIBLE_TRANSLATION = "WEB-C"
DOUAY_RHEIMS = "DRA"
DOUAY_RHEIMS_NAME = "Douay-Rheims Bible (Challoner revision)"
OLD_TRANSLATION_ALIASES = frozenset({"CPDV", "douay-rheims"})


def canonical_translation(value: object) -> str | None:
    """`WEB-C` for `WEB-C` or an old alias, `DRA` for `DRA`; None for anything else."""
    if value == DOUAY_RHEIMS:
        return DOUAY_RHEIMS
    if isinstance(value, str) and (value == BIBLE_TRANSLATION or value in OLD_TRANSLATION_ALIASES):
        return BIBLE_TRANSLATION
    return None


def document_clause(translation: str, alias: str = "d") -> str:
    """An `AND …` clause on the documents alias that keeps one Bible's documents.

    It leaves the other Bible out instead of asking for this one. Postgres multiplies the
    odds of `collection = 'bible'` and of a translation, though every Bible document has
    both, so `translation = 'DRA'` makes it expect no documents and read every passage of
    every book: up to 10 s a keyword search against 0.2 (measured on the whole library)."""
    other = BIBLE_TRANSLATION if translation == DOUAY_RHEIMS else DOUAY_RHEIMS
    return f"\n      AND {alias}.translation IS DISTINCT FROM '{other}'"


_LIVE_SQL = f"""
    SELECT EXISTS (
        SELECT 1 FROM documents d JOIN chunks c ON c.document_id = d.id
        WHERE d.collection = 'bible' AND d.translation = '{DOUAY_RHEIMS}'
          AND d.retired_at IS NULL AND c.retired_at IS NULL AND c.searchable)
"""
_LIVE_TTL_S = 60.0
_LIVE_TIMEOUT_S = 3.0
_live: bool = False
_live_until: float = 0.0


async def is_live() -> bool:
    """Whether the Douay-Rheims can be searched, asked at most once a minute. Raises when
    the database cannot say."""
    global _live, _live_until
    if time.monotonic() < _live_until:
        return _live
    pool = get_pool()
    if pool is None:
        raise RuntimeError("no database pool")
    async with asyncio.timeout(_LIVE_TIMEOUT_S):
        _live = bool(await pool.fetchval(_LIVE_SQL))
    _live_until = time.monotonic() + _LIVE_TTL_S
    return _live


async def searchable(translation: str) -> str:
    """The translation a search runs with: the one asked for, or `WEB-C` when that is the
    Douay-Rheims and it is not live or nobody can say."""
    if translation != DOUAY_RHEIMS:
        return BIBLE_TRANSLATION
    try:
        if await is_live():
            return DOUAY_RHEIMS
        reason = "not live"
    except Exception as exc:
        reason = f"check failed: {type(exc).__name__}"
    logger.warning("search asked for %s, running %s (%s)", DOUAY_RHEIMS, BIBLE_TRANSLATION, reason)
    return BIBLE_TRANSLATION


def forget_live() -> None:
    global _live, _live_until
    _live, _live_until = False, 0.0
