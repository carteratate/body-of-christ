"""Checks several routes make the same way before they touch the database."""
from __future__ import annotations

import datetime
import uuid

import asyncpg
from fastapi import HTTPException


def parse_uuid(value: str, field: str) -> uuid.UUID:
    try:
        return uuid.UUID(value)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=f"Invalid {field}: must be a UUID") from exc


def require_pool(pool: asyncpg.Pool | None) -> asyncpg.Pool:
    """`pool`, or a 503 when there is none. Callers pass their own module's `get_pool()`,
    which is the name tests patch."""
    if not pool:
        raise HTTPException(status_code=503, detail="Service temporarily unavailable")
    return pool


def seconds_until_utc_midnight() -> int:
    """When a daily limit resets (its counter turns over on the database's current_date),
    for Retry-After; at least 1."""
    now = datetime.datetime.now(datetime.timezone.utc)
    midnight = (now + datetime.timedelta(days=1)).replace(
        hour=0, minute=0, second=0, microsecond=0
    )
    return max(1, int((midnight - now).total_seconds()))
