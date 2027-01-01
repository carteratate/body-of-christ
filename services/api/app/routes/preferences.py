import logging
from typing import Any, Mapping

from fastapi import APIRouter, Depends, HTTPException

from app.db import get_pool
from app.deps.auth import get_current_user
from app.models.auth import AuthUser
from app.models.preferences import (
    DEFAULT_COLLECTIONS,
    DEFAULT_RESULT_CARD_STYLE,
    PreferencesResponse,
    PreferencesUpdate,
)
from app.routes.common import require_pool
from app.translations import BIBLE_TRANSLATION, canonical_translation

logger = logging.getLogger(__name__)

router = APIRouter()

_DEFAULT_PREFERENCES = PreferencesResponse(
    preferred_translation=BIBLE_TRANSLATION,
    default_collections=DEFAULT_COLLECTIONS,
    default_quota=4,
    last_standard_quota=4,
    theme="dark",
    result_card_style=DEFAULT_RESULT_CARD_STYLE,
)

_COLUMNS = ("preferred_translation, default_collections, default_quota, last_standard_quota, "
            "theme, result_card_style")


def _merge_preferences(body: PreferencesUpdate, current_row: Mapping[str, Any] | None) -> PreferencesResponse:
    # A stored key the API does not know is dropped only when the PUT keeps the stored
    # collections; replacing them makes the stored list irrelevant, quota included.
    if current_row is None:
        current = _DEFAULT_PREFERENCES.model_dump()
    elif body.default_collections is None:
        current = PreferencesResponse.from_stored(current_row).model_dump()
    else:
        current = dict(current_row)
    collections = (body.default_collections if body.default_collections is not None
                   else list(current["default_collections"]))
    quota = body.default_quota if body.default_quota is not None else current["default_quota"]
    if body.default_quota is None and quota == 10 and len(collections) != 1:
        # The web no longer sends a quota: a stored 10 must not refuse a wider choice.
        quota = current["last_standard_quota"]
    try:
        return PreferencesResponse(
            # A stored old label is replaced on any write.
            preferred_translation=(body.preferred_translation
                                   or canonical_translation(current.get("preferred_translation"))
                                   or BIBLE_TRANSLATION),
            default_collections=collections,
            default_quota=quota,
            last_standard_quota=(body.last_standard_quota if body.last_standard_quota is not None else current["last_standard_quota"]),
            theme=(body.theme if body.theme is not None else current["theme"]),
            result_card_style=(body.result_card_style if body.result_card_style is not None
                               else current.get("result_card_style") or DEFAULT_RESULT_CARD_STYLE),
        )
    except ValueError as exc:
        message = exc.errors()[0]["msg"] if hasattr(exc, "errors") else str(exc)
        raise HTTPException(status_code=422, detail=message.removeprefix("Value error, ")) from exc


@router.get("/preferences", response_model=PreferencesResponse)
async def get_preferences(
    user: AuthUser = Depends(get_current_user),
) -> PreferencesResponse:
    """Return user preferences, falling back to defaults if none are set."""
    pool = require_pool(get_pool())
    try:
        row = await pool.fetchrow(
            f"SELECT {_COLUMNS} FROM user_preferences WHERE user_id = $1",
            user.user_id,
        )
    except Exception as exc:
        logger.error("get_preferences query failed (%s)", exc.__class__.__name__)
        raise HTTPException(status_code=503, detail="Service temporarily unavailable") from exc
    return _DEFAULT_PREFERENCES if row is None else PreferencesResponse.from_stored(row)


async def _upsert_preferences(pool, user_id: str, body: PreferencesUpdate):
    async with pool.acquire() as conn:
        async with conn.transaction():
            await conn.execute(
                "SELECT pg_advisory_xact_lock(hashtextextended($1, 0))",
                f"user-preferences:{user_id}",
            )
            current_row = await conn.fetchrow(
                f"SELECT {_COLUMNS} FROM user_preferences WHERE user_id = $1",
                user_id,
            )
            merged = _merge_preferences(body, current_row)
            return await conn.fetchrow(
                f"""
                INSERT INTO user_preferences (user_id, {_COLUMNS})
                VALUES ($1, $2, $3, $4, $5, $6, $7)
                ON CONFLICT (user_id) DO UPDATE SET
                    preferred_translation = EXCLUDED.preferred_translation,
                    default_collections = EXCLUDED.default_collections,
                    default_quota = EXCLUDED.default_quota,
                    last_standard_quota = EXCLUDED.last_standard_quota,
                    theme = EXCLUDED.theme,
                    result_card_style = EXCLUDED.result_card_style,
                    updated_at = now()
                RETURNING {_COLUMNS}
                """,
                user_id,
                merged.preferred_translation,
                merged.default_collections,
                merged.default_quota,
                merged.last_standard_quota,
                merged.theme,
                merged.result_card_style,
            )


@router.put("/preferences", response_model=PreferencesResponse)
async def update_preferences(
    body: PreferencesUpdate,
    user: AuthUser = Depends(get_current_user),
) -> PreferencesResponse:
    """Upsert user preferences, merging with existing values."""
    pool = require_pool(get_pool())

    try:
        row = await _upsert_preferences(pool, user.user_id, body)
    except HTTPException:
        raise
    except Exception as exc:
        logger.error("update_preferences transaction failed (%s)", exc.__class__.__name__)
        raise HTTPException(status_code=503, detail="Service temporarily unavailable") from exc

    return PreferencesResponse(
        preferred_translation=row["preferred_translation"],
        default_collections=list(row["default_collections"]),
        default_quota=row["default_quota"],
        last_standard_quota=row["last_standard_quota"],
        theme=row["theme"],
        result_card_style=row["result_card_style"],
    )
