import logging
import time
from collections import defaultdict

from fastapi import APIRouter, Depends, HTTPException, Response

from app import corpus_lifecycle, corpus_schema, curated_examples, recent_passages
from app.db import get_pool
from app.deps.auth import get_current_user
from app.models.auth import AuthUser
from app.reader_access import document_access
from app.models.bookmarks import (
    BookmarkChunk,
    BookmarkCreate,
    BookmarkId,
    BookmarkIdsResponse,
    BookmarkListResponse,
    BookmarkNoteUpdate,
    BookmarkResponse,
    BookmarkSource,
)
from app.routes.common import parse_uuid, require_pool
from app.routes.search import passage_extras, source_fields

logger = logging.getLogger(__name__)

router = APIRouter()

# Best-effort guard against accidental/repeated writes within one API process.
# Bookmark writes are cheap, user-scoped, and idempotent; this is not treated as
# a security boundary. A bounded sweep prevents inactive user keys accumulating.
_write_rate_timestamps: dict[str, list[float]] = defaultdict(list)
_WRITE_RATE_LIMIT = 20
_write_rate_check_count = 0

# The most passages one account keeps. GET /bookmarks answers with all of them at once.
_MOST_SAVED = 2000


def _check_write_rate_limit(user_id: str) -> None:
    global _write_rate_check_count
    now = time.time()
    _write_rate_check_count += 1
    if _write_rate_check_count % 100 == 0:
        stale_users = [
            key for key, timestamps in _write_rate_timestamps.items()
            if not timestamps or now - timestamps[-1] >= 60
        ]
        for key in stale_users:
            _write_rate_timestamps.pop(key, None)
    window = [t for t in _write_rate_timestamps[user_id] if now - t < 60]
    _write_rate_timestamps[user_id] = window
    if len(window) >= _WRITE_RATE_LIMIT:
        raise HTTPException(
            status_code=429,
            detail="Too many requests. Try again in a moment.",
            headers={"Retry-After": "60"},
        )
    _write_rate_timestamps[user_id].append(now)


@router.post("/bookmarks", response_model=BookmarkResponse, status_code=201)
async def create_bookmark(
    body: BookmarkCreate,
    user: AuthUser = Depends(get_current_user),
) -> BookmarkResponse:
    """Save a passage: one of a document that opens in full, one a question page shows, or
    one this account's own searches returned. Any other is answered as unknown."""
    chunk_uuid = parse_uuid(body.chunk_id, "chunk_id")

    _check_write_rate_limit(str(user.user_id))
    pool = require_pool(get_pool())

    try:
        shown = set(curated_examples.passage_ids())
        if recent_passages.was_shown(user.user_id, str(chunk_uuid)):
            shown.add(chunk_uuid)

        async def save(schema: corpus_schema.CorpusSchema):
            return await pool.fetchrow(_save_sql(schema), user.user_id, chunk_uuid,
                                       list(shown), _MOST_SAVED)

        row = await corpus_schema.run_with_fallback(save, pool)
    except Exception as exc:
        if exc.__class__.__name__ == "ForeignKeyViolationError":
            raise HTTPException(status_code=404, detail="Chunk not found") from exc
        logger.error("create_bookmark insert failed (%s)", exc.__class__.__name__)
        raise HTTPException(status_code=503, detail="Service temporarily unavailable") from exc
    if not row["allowed"]:
        raise HTTPException(status_code=404, detail="Chunk not found")
    if row["id"] is None:
        raise HTTPException(
            status_code=409,
            detail=f"You have saved {_MOST_SAVED:,} passages, the most an account can keep. "
                   "Remove one to save another.",
        )

    return BookmarkResponse(
        id=str(row["id"]),
        chunk_id=body.chunk_id,
        created_at=row["created_at"].isoformat(),
    )


def _save_sql(schema: corpus_schema.CorpusSchema) -> str:
    """Save passage $2 for user $1 if they may, in one statement: `allowed`, and the
    bookmark's `id`, NULL when it was not written. $3 are passages known to have been
    shown, $4 the most an account keeps. One already saved is returned as it is.

    A page can name a passage by the ID it had before a publish moved it, and the list
    shows where it went, so `passage` is the one asked for and each it was redirected to
    (as far as `corpus_lifecycle` follows): one of them shown is enough, and all must be
    open for the document's own access to allow it."""
    moved = ("""
                UNION
                SELECT r.new_id, p.hops + 1
                FROM passage p JOIN corpus_redirects r
                  ON r.entity = 'passage' AND r.old_id = p.id
                WHERE p.hops < 3 AND r.new_id IS NOT NULL""" if schema.redirects else "")
    return f"""
            WITH RECURSIVE passage (id, hops) AS (
                SELECT $2::uuid, 0{moved}
            ), verdict AS (
                SELECT EXISTS (SELECT 1 FROM bookmarks
                               WHERE user_id = $1 AND chunk_id = $2) AS saved,
                       (SELECT count(*) FROM bookmarks WHERE user_id = $1) AS total,
                       EXISTS (SELECT 1 FROM chunks WHERE id = $2) AND (
                           EXISTS (SELECT 1 FROM passage WHERE id = ANY($3::uuid[]))
                           OR EXISTS (SELECT 1 FROM passage p
                                      JOIN retrievals r ON r.chunk_id = p.id
                                      JOIN searches s ON s.id = r.search_id
                                      WHERE s.user_id = $1)
                           OR NOT EXISTS (SELECT 1 FROM passage p
                                          JOIN chunks c ON c.id = p.id
                                          JOIN documents d ON d.id = c.document_id
                                          WHERE d.reader_access IS DISTINCT FROM 'full')
                       ) AS shown
            ), written AS (
                INSERT INTO bookmarks (user_id, chunk_id)
                SELECT $1, $2 FROM verdict WHERE saved OR (shown AND total < $4)
                ON CONFLICT (user_id, chunk_id)
                DO UPDATE SET chunk_id = EXCLUDED.chunk_id
                RETURNING id, created_at
            )
            SELECT verdict.saved OR verdict.shown AS allowed, written.id, written.created_at
            FROM verdict LEFT JOIN written ON true
            """


@router.patch("/bookmarks/{bookmark_id}", response_model=BookmarkResponse)
async def update_bookmark_note(
    bookmark_id: str,
    body: BookmarkNoteUpdate,
    user: AuthUser = Depends(get_current_user),
) -> BookmarkResponse:
    """Update the personal note on a bookmark owned by the authenticated user."""
    bookmark_uuid = parse_uuid(bookmark_id, "bookmark_id")

    _check_write_rate_limit(str(user.user_id))

    pool = require_pool(get_pool())

    try:
        row = await pool.fetchrow(
            """
            UPDATE bookmarks
            SET note = $1
            WHERE id = $2 AND user_id = $3
            RETURNING id, chunk_id, created_at, note
            """,
            body.note,
            bookmark_uuid,
            user.user_id,
        )
    except Exception as exc:
        logger.error("update_bookmark_note failed (%s)", exc.__class__.__name__)
        raise HTTPException(status_code=503, detail="Service temporarily unavailable") from exc

    if row is None:
        raise HTTPException(status_code=404, detail="Bookmark not found")

    return BookmarkResponse(
        id=str(row["id"]),
        chunk_id=str(row["chunk_id"]),
        created_at=row["created_at"].isoformat(),
        note=row["note"],
    )


@router.get("/bookmarks", response_model=BookmarkListResponse)
async def list_bookmarks(
    user: AuthUser = Depends(get_current_user),
) -> BookmarkListResponse:
    """Return all bookmarks for the authenticated user."""
    pool = require_pool(get_pool())

    try:
        # Retired rows are joined on purpose and resolved (2.4a): a bookmark whose
        # passage left the corpus is marked, never dropped, and keeps its note.
        async def saved(schema: corpus_schema.CorpusSchema):
            found = await pool.fetch(_list_sql(schema), user.user_id)
            return found, await corpus_lifecycle.resolve_saved(
                pool, found, schema, _BOOKMARK_PASSAGE_SQL)

        rows, (resolutions, targets) = await corpus_schema.run_with_fallback(saved, pool)
        shown = corpus_lifecycle.shown_rows(rows, resolutions, targets)
        access = await document_access(
            pool, {row["document_id"] for row in [*rows, *shown.values()]})
    except Exception as exc:
        logger.error("list_bookmarks query failed (%s)", exc.__class__.__name__)
        raise HTTPException(status_code=503, detail="Service temporarily unavailable") from exc

    notes, marks, facts = await passage_extras(pool, list(shown.values()))

    def chunk(row, display) -> BookmarkChunk:
        source_row = display if display is not None else row
        return BookmarkChunk(
            # A removed passage shows no text (Carter, 9 Nov 2026).
            content=display["content"] if display is not None else "",
            footnotes=notes.get(str(display["chunk_id"]), []) if display is not None else [],
            headings=marks.get(str(display["chunk_id"]), []) if display is not None else [],
            source=BookmarkSource(**source_fields(
                source_row, display["content"] if display is not None else None, access, facts)),
        )

    bookmarks = []
    for row in rows:
        resolution = resolutions.get(str(row["chunk_id"]), corpus_lifecycle.CURRENT)
        bookmarks.append(BookmarkResponse(
            id=str(row["id"]),
            chunk_id=str(row["chunk_id"]),
            created_at=row["created_at"].isoformat(),
            note=row["note"],
            chunk=chunk(row, shown.get(str(row["chunk_id"]))),
            status=resolution.status,
            tombstone=resolution.tombstone,
            redirect=resolution.redirect,
        ))
    return BookmarkListResponse(bookmarks=bookmarks)


@router.get("/bookmarks/ids", response_model=BookmarkIdsResponse)
async def list_bookmark_ids(user: AuthUser = Depends(get_current_user)) -> BookmarkIdsResponse:
    """Which passages the user has saved, without the passages: what a result card needs to
    show itself as saved."""
    pool = require_pool(get_pool())
    try:
        rows = await pool.fetch("SELECT id, chunk_id FROM bookmarks WHERE user_id = $1",
                                user.user_id)
    except Exception as exc:
        logger.error("list_bookmark_ids query failed (%s)", exc.__class__.__name__)
        raise HTTPException(status_code=503, detail="Service temporarily unavailable") from exc
    return BookmarkIdsResponse(bookmarks=[
        BookmarkId(id=str(row["id"]), chunk_id=str(row["chunk_id"])) for row in rows])


def _list_sql(schema: corpus_schema.CorpusSchema) -> str:
    """The user's bookmarks. With 0042, each row also says whether its passage is
    current; without it, the SQL is today's."""
    current = (",\n                   c.retired_at IS NULL AND d.retired_at IS NULL AS current"
               if schema.lifecycle else "")
    return f"""
            SELECT b.id, b.chunk_id, b.created_at, b.note,
                   {_BOOKMARK_COLUMNS}{current}
            FROM bookmarks b
            JOIN chunks c ON c.id = b.chunk_id
            JOIN documents d ON d.id = c.document_id
            WHERE b.user_id = $1
            ORDER BY b.created_at DESC, b.id DESC
            """


_BOOKMARK_COLUMNS = """c.content, c.reference, c.anchor, c.chapter_key, c.unit_label,
                   c.document_id,
                   d.collection, d.title AS document_title, d.author"""

# The passages moved bookmarks now point at (2.4a).
_BOOKMARK_PASSAGE_SQL = f"""
    SELECT c.id AS chunk_id, {_BOOKMARK_COLUMNS}
    FROM chunks c JOIN documents d ON d.id = c.document_id
    WHERE c.id = ANY($1::uuid[])
"""


@router.delete("/bookmarks/{bookmark_id}")
async def delete_bookmark(
    bookmark_id: str,
    user: AuthUser = Depends(get_current_user),
) -> Response:
    """Delete a bookmark owned by the authenticated user."""
    bookmark_uuid = parse_uuid(bookmark_id, "bookmark_id")

    _check_write_rate_limit(str(user.user_id))
    pool = require_pool(get_pool())

    try:
        chunk_id = await pool.fetchval(
            "DELETE FROM bookmarks WHERE id = $1 AND user_id = $2 RETURNING chunk_id",
            bookmark_uuid,
            user.user_id,
        )
    except Exception as exc:
        logger.error("delete_bookmark query failed (%s)", exc.__class__.__name__)
        raise HTTPException(status_code=503, detail="Service temporarily unavailable") from exc

    if chunk_id is None:
        raise HTTPException(status_code=404, detail="Bookmark not found")
    # The card may still be on screen, and its Save button must work again.
    recent_passages.remember(str(user.user_id), [str(chunk_id)])

    return Response(status_code=204)
