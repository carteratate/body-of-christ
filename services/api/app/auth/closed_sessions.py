"""Sessions that ended before their access tokens run out.

Supabase ends a session by deleting it, but a token it signed earlier still verifies until it
expires. When an account's password is removed (app/routes/account.py), every token from
before then is refused, except the session's that removed it."""
from __future__ import annotations

import logging
from typing import Any

from app.db import get_pool

logger = logging.getLogger(__name__)

_closed: dict[str, tuple[int, str]] = {}  # user id: when, and the session that goes on


def close_others(user_id: str, at: int, kept_session: str) -> None:
    _closed[user_id] = (at, kept_session)


def is_closed(claims: dict[str, Any]) -> bool:
    closed = _closed.get(claims["sub"])
    return (closed is not None and claims.get("session_id") != closed[1]
            and claims.get("iat", 0) <= closed[0])


async def load() -> None:
    """Read what this process has not seen: closed by another, or before it started."""
    pool = get_pool()
    if pool is None:
        return
    try:
        rows = await pool.fetch("""
            SELECT id::text, (raw_app_meta_data #>> '{password_removed,at}')::bigint AS at,
                   raw_app_meta_data #>> '{password_removed,session}' AS session
            FROM auth.users WHERE raw_app_meta_data ? 'password_removed'
        """)
    except Exception as exc:
        logger.warning("closed sessions could not be read (%s)", exc.__class__.__name__)
        return
    for row in rows:
        close_others(row["id"], row["at"], row["session"])
