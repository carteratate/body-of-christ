"""The keys Supabase signs sessions with, refreshed every `supabase_jwks_ttl_seconds`.

A session signed by a key not in the cache asks for a refresh at once, since the key may be
new, and at most once every 30 seconds. When a refresh fails the keys held stay in use."""
import asyncio
import logging
import math
import time
from typing import Any

import httpx

from app.config import settings

logger = logging.getLogger(__name__)

_REFRESH_PAUSE_SECONDS = 30.0

# { "jwks": <raw jwks dict>, "fetched_at": <monotonic float> }
_cache: dict[str, Any] = {}
# Held across the fetch, so one request refreshes and the rest wait for its result.
_lock = asyncio.Lock()
# Bumped when a fetch finishes, whether it succeeded or failed (not when it is cancelled).
# A coroutine that saw a different value before it queued knows a fetch ended while it
# waited, and takes that fetch's outcome instead of fetching again.
_generation = 0
_last_error: Exception | None = None
# When a refresh was last asked for by an unknown key, and when one last failed.
_forced_at = -math.inf
_failed_at = -math.inf


class JwksUnavailable(RuntimeError):
    """No key has been read yet, and reading them failed."""


def _paused(since: float) -> bool:
    return time.monotonic() - since < _REFRESH_PAUSE_SECONDS


def last_refresh_failed() -> bool:
    """Whether the keys held may be behind Supabase's."""
    return _last_error is not None


def _is_stale() -> bool:
    if not _cache:
        return True
    return (time.monotonic() - _cache["fetched_at"]) > settings.supabase_jwks_ttl_seconds


async def _fetch_from_remote() -> dict[str, Any]:
    url = f"{settings.supabase_project_url}/auth/v1/.well-known/jwks.json"
    async with httpx.AsyncClient() as client:
        response = await client.get(url, timeout=10.0)
        response.raise_for_status()
        keys = response.json()
    if not isinstance(keys, dict) or not isinstance(keys.get("keys"), list) or not keys["keys"]:
        raise ValueError("JWKS answer holds no keys")
    return keys


def _usable(force_refresh: bool) -> bool:
    """Whether the keys held answer this call without a fetch."""
    if not _cache:
        return False
    if force_refresh:
        return _paused(_forced_at)
    return not _is_stale() or _paused(_failed_at)


async def get_jwks(force_refresh: bool = False) -> dict[str, Any]:
    """The keys. Raises `JwksUnavailable` only when there are none to answer with."""
    global _generation, _last_error, _forced_at, _failed_at

    # Fast path: no lock needed.
    if _usable(force_refresh):
        return _cache["jwks"]

    seen = _generation
    async with _lock:
        # A fetch may have finished while we waited: take its outcome, good or bad, rather
        # than fetch in turn behind the lock.
        if _generation == seen and not _usable(force_refresh):
            try:
                fresh = await _fetch_from_remote()
            except Exception as exc:
                logger.warning("JWKS refresh failed (%s)", exc.__class__.__name__)
                _last_error, _failed_at = exc, time.monotonic()
            else:
                _cache["jwks"] = fresh
                _cache["fetched_at"] = time.monotonic()
                _last_error, _failed_at = None, -math.inf
            if force_refresh:
                _forced_at = time.monotonic()
            _generation += 1
        if not _cache:
            raise JwksUnavailable from _last_error
        return _cache["jwks"]
