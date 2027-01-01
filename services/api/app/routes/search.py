import base64
import binascii
import datetime
import json
import asyncio
import logging
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from fastapi.responses import StreamingResponse

from app import corpus_lifecycle, corpus_schema, curated_examples, recent_passages
from app.config import settings
from app.db import get_pool
from app.footnotes import fetch_footnotes, has_footnotes
from app.headings import fetch_headings
from app.deps.auth import get_current_user
from app.models.auth import AuthUser
from app.reader_access import access_fields, document_access
from app.models.search import (
    AttachedContext,
    ChunkResult,
    ChunkSource,
    ContextPart,
    SearchHistoryResponse,
    SearchRequest,
    SearchResultsResponse,
    SearchSummary,
)
from app.models.text import RequestText
from app.rag.constants import VALID_COLLECTIONS
from app.rag.outcomes import CollectionOutcome, PersistedSearchOutcome
from app.rag.pipeline import run_search_pipeline
from app.rag.search_plan import SearchPlan, SearchPlanError, http_detail, resolve_search_plan
from app.rag.steps import document_facts, fetch_context, stitch
from app.rag.steps.types import RankedChunk
from app.routes.common import parse_uuid, require_pool, seconds_until_utc_midnight
from app.translations import searchable

logger = logging.getLogger(__name__)

router = APIRouter()


# ── Rate limit dependency ─────────────────────────────────────────────────────

async def _resolve_search_plan(body: SearchRequest) -> SearchPlan:
    """Return one normalized plan before rate-limit accounting.

    Declared as a dependency so collection-count failures for focused searches,
    as well as requests with no valid collections, cannot consume an allowance.
    """
    try:
        return resolve_search_plan(
            body.filters.collections, body.quota, body.filters.scope_filters(),
            translation=await searchable(body.filters.translation),
        )
    except SearchPlanError as exc:
        logger.info("search refused: code=%s", exc.code)
        status_code = 400 if exc.code == "no_valid_collections" else 422
        raise HTTPException(status_code=status_code, detail=http_detail(exc)) from exc


async def check_search_rate_limit(
    user: AuthUser = Depends(get_current_user),
    _plan: SearchPlan = Depends(_resolve_search_plan),
) -> None:
    """Rate limit for the search endpoints, on the user_usage counters.

    Depends on _resolve_search_plan so invalid requests are rejected with 422
    before the counter is incremented. Search is the counters' only user since the
    legacy V1 chat API was removed.
    """
    pool = require_pool(get_pool())

    try:
        row = await pool.fetchrow(
            """
            INSERT INTO user_usage (user_id, rate_window_start, rate_count, quota_date, quota_count)
            VALUES ($1, now(), 1, current_date, 1)
            ON CONFLICT (user_id) DO UPDATE SET
                rate_window_start = CASE
                    WHEN now() - user_usage.rate_window_start >= INTERVAL '60 seconds'
                    THEN now() ELSE user_usage.rate_window_start END,
                rate_count = CASE
                    WHEN now() - user_usage.rate_window_start >= INTERVAL '60 seconds'
                    THEN 1 ELSE user_usage.rate_count + 1 END,
                quota_date = current_date,
                quota_count = CASE
                    WHEN user_usage.quota_date < current_date
                    THEN 1 ELSE user_usage.quota_count + 1 END
            RETURNING rate_count, quota_count
            """,
            user.user_id,
        )
    except Exception as exc:
        logger.error("search rate_limit check failed (%s)", exc.__class__.__name__)
        raise HTTPException(status_code=503, detail="Service temporarily unavailable") from exc

    if row["rate_count"] > settings.rate_limit_search_per_minute:
        raise HTTPException(
            status_code=429,
            detail="Search rate limit reached. Try again in a moment.",
            headers={"Retry-After": "60"},
        )
    if row["quota_count"] > settings.daily_search_quota:
        raise HTTPException(
            status_code=429,
            detail="Daily search limit reached. Try again tomorrow.",
            headers={"Retry-After": str(seconds_until_utc_midnight())},
        )


# ── Endpoints ─────────────────────────────────────────────────────────────────

@router.post("/search")
async def search(
    body: SearchRequest,
    user: AuthUser = Depends(get_current_user),
    plan: SearchPlan = Depends(_resolve_search_plan),
    _: None = Depends(check_search_rate_limit),
) -> StreamingResponse:
    """Stream RAG search results as Server-Sent Events."""
    async def event_stream():
        async for event in run_search_pipeline(
            query=body.query,
            collections=list(plan.collections),
            translation=plan.translation,
            quota=plan.quota,
            user_id=user.user_id,
            search_plan=plan,
        ):
            if event.get("type") == "chunk":
                _remember_shown(user, [event["chunk_id"]])
            yield f"data: {json.dumps(event, default=str)}\n\n"

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


def _remember_shown(user: AuthUser, chunk_ids) -> None:
    """Best-effort: it only lets the reader save what is on their screen."""
    try:
        recent_passages.remember(user.user_id, chunk_ids)
    except Exception as exc:
        logger.warning("shown passages not remembered (%s)", exc.__class__.__name__)


def _encode_history_cursor(created_at: datetime.datetime, search_id: uuid.UUID) -> str:
    raw = f"{created_at.isoformat()}|{search_id}".encode()
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def _decode_history_cursor(cursor: str) -> tuple[datetime.datetime, uuid.UUID]:
    try:
        padded = cursor + "=" * (-len(cursor) % 4)
        raw = base64.urlsafe_b64decode(padded.encode()).decode()
        created_at_raw, search_id_raw = raw.rsplit("|", 1)
        created_at = datetime.datetime.fromisoformat(created_at_raw)
        if created_at.tzinfo is None:
            raise ValueError("cursor timestamp must include a timezone")
        # In UTC here, as the query sends it: a date at the edge of the calendar overflows.
        return created_at.astimezone(datetime.timezone.utc), uuid.UUID(search_id_raw)
    except (ValueError, OverflowError, UnicodeDecodeError, binascii.Error) as exc:
        raise HTTPException(status_code=422, detail="Invalid history cursor") from exc


def _filters_dict(raw) -> dict | None:
    """A stored `filters` value as a dict. The pool decodes jsonb, so a string is a
    double-encoded row."""
    if isinstance(raw, str):
        try:
            raw = json.loads(raw)
        except ValueError:
            return None
    return raw if isinstance(raw, dict) else None


def _question_slug(filters: dict | None) -> str | None:
    """The address of the question page a history entry opens, or None for a search."""
    question_id = (filters or {}).get(curated_examples.HISTORY_KEY)
    page = curated_examples.get(question_id) if isinstance(question_id, str) else None
    return page.slug if page else None


@router.get("/searches", response_model=SearchHistoryResponse)
async def list_searches(
    limit: int = Query(default=50, ge=1, le=50),
    cursor: str | None = Query(default=None, max_length=256),
    q: RequestText | None = Query(default=None, min_length=1, max_length=200),
    user: AuthUser = Depends(get_current_user),
) -> SearchHistoryResponse:
    """Return one cursor-paginated page of the user's search history."""
    pool = require_pool(get_pool())

    cursor_values = _decode_history_cursor(cursor) if cursor else None
    cursor_created_at = cursor_values[0] if cursor_values else None
    cursor_id = cursor_values[1] if cursor_values else None
    normalized_query = q.strip() if q else None
    try:
        rows = await pool.fetch(
            """
            SELECT id, query, filters, result_count, created_at
            FROM searches
            WHERE user_id = $1
              AND ($2::timestamptz IS NULL OR (created_at, id) < ($2, $3::uuid))
              AND ($4::text IS NULL OR strpos(lower(query), lower($4)) > 0)
            ORDER BY created_at DESC, id DESC
            LIMIT $5
            """,
            user.user_id,
            cursor_created_at,
            cursor_id,
            normalized_query,
            limit + 1,
        )
    except Exception as exc:
        logger.error("list_searches query failed (%s)", exc.__class__.__name__)
        raise HTTPException(status_code=503, detail="Service temporarily unavailable") from exc

    has_more = len(rows) > limit
    page_rows = rows[:limit]
    next_cursor = None
    if has_more and page_rows:
        last = page_rows[-1]
        next_cursor = _encode_history_cursor(last["created_at"], last["id"])

    return SearchHistoryResponse(
        searches=[
            SearchSummary(
                id=str(row["id"]),
                query=row["query"],
                filters=filters,
                result_count=row["result_count"],
                created_at=row["created_at"].isoformat(),
                question_slug=_question_slug(filters),
            )
            for row in page_rows
            for filters in (_filters_dict(row["filters"]),)
        ],
        next_cursor=next_cursor,
    )


def _as_chunk(row) -> RankedChunk:
    """A restored database row as a RankedChunk, so `stitch`'s rules apply unchanged.

    Re-stating the role rules here is how live and history drift apart — the bug class
    this project already fixed once.

    `chunk_id`, `document_id` and `position` are all load-bearing: the id both keys the
    result back to its row and locates the passage among its neighbours, and the
    document scopes a `chapter_key` that is only unique within one document.
    """
    return RankedChunk(
        chunk_id=str(row["chunk_id"]), content="", reference=None,
        collection=row["collection"], document_id=str(row["document_id"]),
        document_title="", author=None,
        reranker_score=0.0, position=row["position"],
        unit_label=row["unit_label"], chapter_key=row["chapter_key"],
    )


async def _restore_context(rows) -> dict:
    """chunk_id -> AttachedContext, rebuilt for a saved search.

    Runs the same `stitch` rules over the stored rows, so a reopened search shows the
    card a live search would. `retrievals` deliberately stores only the passage that
    matched, so this is derived rather than persisted — and stays correct if the
    underlying text is later corrected.

    Best-effort, exactly as in the live pipeline: a failure renders the saved search
    without its context, which is what it did before stitching existed.
    """
    # Everything is inside the guard, not just the lookup: the docstring promises a
    # saved search renders without its context rather than failing, and a row shape this
    # did not expect would otherwise escape to get_search_results' handler and turn a
    # cosmetic gap into a 503 on a search that opened fine before this feature existed.
    #
    # The inner budget is what makes that promise true for the DEADLINE as well as for
    # errors. This runs inside the route's 8s bound, and a deadline expiring here raises
    # CancelledError — a BaseException that no `except Exception` catches — so without
    # its own budget a slow context lookup 504s a saved search that would otherwise have
    # rendered. Two seconds is ~75x the measured lookup; overrunning it means the pool is
    # saturated, and then the results matter and the attachment does not.
    try:
        async with asyncio.timeout(_RESTORE_CONTEXT_BUDGET_S):
            return await _build_restore_context(rows)
    except Exception as exc:
        logger.warning("restore context failed (%s)", exc.__class__.__name__)
        return {}


_RESTORE_CONTEXT_BUDGET_S = 2


async def _build_restore_context(rows) -> dict:
    chunks = [_as_chunk(row) for row in rows]
    keys = stitch.articles_needed(chunks)
    if not keys:
        return {}
    articles = await fetch_context.articles(keys)
    return {
        item.chunk.chunk_id: AttachedContext(
            relation=item.relation,
            parts=[ContextPart(content=part.content, reference=part.reference,
                               unit_label=part.unit_label, anchor=part.anchor)
                   for part in item.parts],
        )
        for item in stitch.assemble(chunks, articles)
        if item.is_stitched
    }


_RESTORE_COLUMNS = """c.id AS chunk_id, c.content, c.reference, c.position, c.anchor, c.chapter_key,
                       c.unit_label,
                       d.collection, d.title AS document_title, d.author, d.id AS document_id"""


def _restore_sql(schema: corpus_schema.CorpusSchema) -> str:
    """The saved results. With 0042, each row also says whether its passage is current;
    without it, the SQL is today's."""
    current = (",\n                       c.retired_at IS NULL AND d.retired_at IS NULL AS current"
               if schema.lifecycle else "")
    return f"""
                SELECT r.rank, r.reranker_score, r.explanation,
                       {_RESTORE_COLUMNS}{current}
                FROM retrievals r
                JOIN chunks c ON c.id = r.chunk_id
                JOIN documents d ON d.id = c.document_id
                WHERE r.search_id = $1
                ORDER BY r.rank ASC
                """


# The passages moved results now point at (2.4a).
_RESTORE_PASSAGE_SQL = f"""
    SELECT {_RESTORE_COLUMNS}
    FROM chunks c JOIN documents d ON d.id = c.document_id
    WHERE c.id = ANY($1::uuid[])
"""


async def passage_extras(pool, rows):
    """What stored passage rows show beyond their text: footnotes, headings (issue #445)
    and facts (2.4a), the first two by chunk id. Each lookup is best-effort and bounded,
    and the three run together."""
    notes, marks, (facts, _) = await asyncio.gather(
        fetch_footnotes(pool, [
            (str(row["chunk_id"]), row["content"]) for row in rows
            if has_footnotes(row["collection"], row["document_title"])
        ]),
        fetch_headings(pool, [(str(row["chunk_id"]), row["content"]) for row in rows]),
        document_facts.fetch_best_effort(pool, [str(row["chunk_id"]) for row in rows]),
    )
    return notes, marks, facts


def source_fields(row, content: str | None, access, facts) -> dict:
    """A stored passage row as the `source` fields every card shares
    (`models.search.PassageSource`): reader access, source link and credit (#265, 2.4e),
    then the facts and passage fields (2.4a), whose author, from the document or its work,
    replaces the row's."""
    passage = facts.get(str(row["chunk_id"]))
    card_access = access_fields(access, row["document_id"], row["unit_label"],
                                chunk_id=row["chunk_id"], content=content)
    return {
        "collection": row["collection"],
        "document_title": row["document_title"],
        "author": row["author"],
        "reference": row["reference"],
        "document_id": str(row["document_id"]),
        "anchor": row["anchor"],
        "chapter_key": row["chapter_key"],
        "unit_label": row["unit_label"],
        **card_access,
        **(passage.source_fields(card_access["source_credit"]) if passage else {}),
    }


def saved_source(row, content: str | None, access, facts) -> ChunkSource:
    """A stored passage row (`_RESTORE_COLUMNS`) as the `source` a result card reads.
    Shared by history restore and the curated examples (`routes/examples.py`)."""
    return ChunkSource(position=row["position"], **source_fields(row, content, access, facts))


@router.get("/searches/{search_id}/results", response_model=SearchResultsResponse)
async def get_search_results(
    search_id: str,
    user: AuthUser = Depends(get_current_user),
) -> SearchResultsResponse:
    """Return stored chunk results for a completed search."""
    # Validate that search_id is a well-formed UUID
    search_uuid = parse_uuid(search_id, "search_id")

    pool = require_pool(get_pool())

    try:
        async with asyncio.timeout(8):
            # Keep the server bound below the browser timeout. A saturated pool
            # or stalled database must not leave History loading indefinitely.
            search_row = await pool.fetchrow(
                "SELECT id, query, filters, result_count FROM searches WHERE id = $1 AND user_id = $2",
                search_uuid,
                user.user_id,
            )
            if search_row is None:
                raise HTTPException(status_code=404, detail="Search not found")
            # Retired rows are joined on purpose and resolved below (2.4a): a saved
            # result whose passage left the corpus is marked, never dropped.
            async def saved(schema: corpus_schema.CorpusSchema):
                found = await pool.fetch(_restore_sql(schema), search_uuid)
                return found, await corpus_lifecycle.resolve_saved(
                    pool, found, schema, _RESTORE_PASSAGE_SQL)

            rows, (resolutions, targets) = await corpus_schema.run_with_fallback(saved, pool)
            shown = corpus_lifecycle.shown_rows(rows, resolutions, targets)
            # Inside the timeout on purpose: these are more round trips on the same
            # pool, and the block exists so a saturated pool cannot leave History
            # loading indefinitely. Outside it, a stall here would hang the request
            # past the 8s bound with nothing to stop it.
            context = await _restore_context(list(shown.values()))
            access = await document_access(
                pool, {row["document_id"] for row in [*rows, *shown.values()]})
    except HTTPException:
        raise
    except TimeoutError as exc:
        logger.warning("get_search_results timed out: search=%s", search_id)
        raise HTTPException(status_code=504, detail="Saved search took too long to load") from exc
    except Exception as exc:
        logger.error("get_search_results query failed (%s)", exc.__class__.__name__)
        raise HTTPException(status_code=503, detail="Service temporarily unavailable") from exc

    # Outside the restore deadline: optional notes must never turn a restore into a
    # 504. Each lookup bounds itself, so the wait is the slowest one's.
    notes, marks, facts = await passage_extras(pool, list(shown.values()))
    saved_filters = _filters_dict(search_row.get("filters"))
    filters = saved_filters or {}

    def source(row, content: str | None) -> ChunkSource:
        return saved_source(row, content, access, facts)

    results = []
    for row in rows:
        chunk_id = str(row["chunk_id"])
        resolution = resolutions.get(chunk_id, corpus_lifecycle.CURRENT)
        display = shown.get(chunk_id)
        results.append(ChunkResult(
            chunk_id=chunk_id,
            # A removed passage shows no text (Carter, 9 Nov 2026): its tombstone gives
            # the title, author, reference and reason instead.
            content=display["content"] if display is not None else "",
            source=(source(display, display["content"]) if display is not None
                    else source(row, None)),
            reranker_score=row["reranker_score"],
            explanation=row["explanation"],
            context=context.get(str(display["chunk_id"])) if display is not None else None,
            footnotes=notes.get(str(display["chunk_id"]), []) if display is not None else [],
            headings=marks.get(str(display["chunk_id"]), []) if display is not None else [],
            status=resolution.status,
            tombstone=resolution.tombstone,
            redirect=resolution.redirect,
        ))

    expected_count = int(search_row["result_count"] or 0)
    restore_status = (
        "complete"
        if len(results) == expected_count
        else "results_unavailable"
    )
    if restore_status != "complete":
        logger.warning(
            "restore incomplete: search=%s expected=%d available=%d",
            search_id,
            expected_count,
            len(results),
        )

    delivery_outcome = (
        filters.get("delivery_outcome")
        if filters.get("quota") in (None, 10)
        and filters.get("delivery_outcome") in {"complete", "underfilled", "minimum_floor"}
        else None
    )
    try:
        outcome = PersistedSearchOutcome(filters.get("outcome"))
    except (TypeError, ValueError):
        outcome = None
    saved_collections = {
        collection for collection in filters.get("collections", [])
        if isinstance(collection, str) and collection in VALID_COLLECTIONS
    }
    raw_collection_outcomes = filters.get("collection_outcomes")
    collection_outcomes = None
    if outcome is not None and isinstance(raw_collection_outcomes, dict):
        collection_outcomes = {}
        for collection, value in raw_collection_outcomes.items():
            if collection not in saved_collections:
                continue
            try:
                collection_outcomes[collection] = CollectionOutcome(value)
            except (TypeError, ValueError):
                continue

    return SearchResultsResponse(
        search_id=search_id,
        query=search_row["query"],
        filters=saved_filters,
        results=results,
        restore_status=restore_status,
        expected_result_count=expected_count,
        delivery_outcome=delivery_outcome,
        outcome=outcome,
        collection_outcomes=collection_outcomes,
    )


@router.delete("/searches/{search_id}", status_code=204)
async def delete_search(
    search_id: str,
    user: AuthUser = Depends(get_current_user),
) -> Response:
    """Delete a search (and its retrievals, via cascade) owned by the user."""
    search_uuid = parse_uuid(search_id, "search_id")

    pool = require_pool(get_pool())

    # Its results may still be on screen, where each can be saved.
    try:
        rows = await pool.fetch(
            """SELECT r.chunk_id FROM retrievals r JOIN searches s ON s.id = r.search_id
               WHERE s.id = $1 AND s.user_id = $2""", search_uuid, user.user_id)
        _remember_shown(user, [row["chunk_id"] for row in rows])
    except Exception as exc:
        logger.warning("delete_search: results not remembered (%s)", exc.__class__.__name__)

    try:
        result = await pool.execute(
            "DELETE FROM searches WHERE id = $1 AND user_id = $2",
            search_uuid,
            user.user_id,
        )
    except Exception as exc:
        logger.error("delete_search query failed (%s)", exc.__class__.__name__)
        raise HTTPException(status_code=503, detail="Service temporarily unavailable") from exc

    # asyncpg returns "DELETE N" where N is the number of rows deleted
    deleted_count = int(result.split()[-1])
    if deleted_count == 0:
        raise HTTPException(status_code=404, detail="Search not found")

    return Response(status_code=204)
