"""Guest onboarding: three transferable searches without authentication."""
from __future__ import annotations

import asyncio
import json
import logging
import time
import uuid
from dataclasses import dataclass

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field, field_validator

from app.db import get_pool
from app.deps.auth import get_current_user
from app.guest_identity import client_ip, hash_ip, hash_session_token
from app.models.auth import AuthUser
from app.models.preferences import PreferenceValues, PreferencesResponse
from app.models.search import SearchFilters, SearchQuota
from app.models.text import RequestText
from app.rag.pipeline import run_search_pipeline
from app.rag.search_plan import SearchPlanError, http_detail, resolve_search_plan
from app.routes.common import require_pool
from app.translations import searchable

logger = logging.getLogger(__name__)
router = APIRouter()

# Searches one guest session may run (pre-outreach sprint, workstream 3: was 2). The
# same number caps one IP address a day, so a fresh browser token cannot buy more.
_GUEST_SEARCH_LIMIT = 3
_IP_ABUSE_LIMIT = _GUEST_SEARCH_LIMIT
_background_guest_tasks: set[asyncio.Task[None]] = set()


@dataclass(frozen=True)
class TrialClaim:
    allowed: bool
    claim_id: uuid.UUID | None
    # The session's spent searches counting this one, when allowed (the browser shows
    # how many are left from it); reservations still running elsewhere are not counted.
    searches_used: int | None = None
    # Why a search was refused, when not allowed: the 429's detail. Only
    # "trial_exhausted" is final for the session; the others pass.
    denial: str | None = None


# A reservation not yet completed may still be refunded, unless it is this old (its
# producer died without refunding).
_PENDING_RESERVATION_GRACE = "10 minutes"

# The waits before each try at storing a search about to be shown, and how long one try
# may take. After the last, the guest sees the passages and only the copy for a later
# account is missing.
_STORE_WAITS_SECONDS = (0.0, 1.0)
_STORE_TIMEOUT_SECONDS = 5.0


class TrialStoreUnavailable(RuntimeError):
    pass


class GuestTransferOwnershipLost(RuntimeError):
    """The account-claim path took ownership of an expired guest transfer."""


class GuestSearchRequest(BaseModel):
    query: RequestText = Field(..., min_length=1, max_length=1000)
    filters: SearchFilters
    quota: SearchQuota | None = None  # None: the site picks the amount
    session_token: str = Field(..., min_length=32, max_length=128)

    @field_validator("query")
    @classmethod
    def normalize_query(cls, query: str) -> str:
        query = query.strip()
        if not query:
            raise ValueError("Query must not be blank")
        return query


class ClaimGuestSessionRequest(BaseModel):
    session_token: str = Field(..., min_length=32, max_length=128)
    saved_chunk_ids: list[uuid.UUID] = Field(default_factory=list, max_length=100)
    preferences: PreferenceValues | None = None


class ClaimGuestSessionResponse(BaseModel):
    searches_imported: int
    passages_saved: int
    preferences: PreferencesResponse | None = None


async def cleanup_expired_guest_trials() -> None:
    """Physically remove expired guest research and its cascaded retrievals."""
    pool = get_pool()
    if pool is None:
        return
    try:
        await pool.execute(
            "DELETE FROM guest_trials WHERE created_at < now() - interval '30 days'"
        )
    except Exception as exc:
        logger.warning("expired guest trial cleanup failed (%s)", exc.__class__.__name__)
    try:
        async with pool.acquire() as conn, conn.transaction():
            await _clear_moved_searches(conn)
    except Exception as exc:
        logger.warning("moved guest search cleanup failed (%s)", exc.__class__.__name__)


async def _clear_moved_searches(conn, session_token_hash: str | None = None) -> None:
    """Empty the guest copy of searches that now belong to an account (of one session, or
    of all). The rows stay: they count the guest's searches and name the owner, which is
    all a repeated claim reads."""
    await conn.execute(
        """DELETE FROM guest_trial_retrievals gr USING guest_trials gt
           WHERE gt.id = gr.guest_trial_id AND gt.claimed_at IS NOT NULL
             AND ($1::text IS NULL OR gt.session_token_hash = $1)""",
        session_token_hash,
    )
    await conn.execute(
        """UPDATE guest_trials SET query = NULL, filters = NULL
           WHERE claimed_at IS NOT NULL AND (query IS NOT NULL OR filters IS NOT NULL)
             AND ($1::text IS NULL OR session_token_hash = $1)""",
        session_token_hash,
    )


def _ip_lock_key(ip_hash: str) -> str:
    """Taken by a reservation and by a refund, so a reservation counts a network's
    searches either before or after a refund, never during one."""
    return f"guest-ip:{ip_hash}"


async def _try_record_trial(ip_hash: str, session_token_hash: str) -> TrialClaim:
    """Atomically reserve one of a session's guest searches, within the IP's daily cap."""
    pool = get_pool()
    if pool is None:
        raise TrialStoreUnavailable
    try:
        async with pool.acquire() as conn:
            async with conn.transaction():
                # Bound retention without requiring a database scheduler. Cascades
                # remove the temporary retrieval rows as well.
                await conn.execute("DELETE FROM guest_trials WHERE created_at < now() - interval '30 days'")
                # Lock both counters in a deterministic order. Locking only the IP
                # lets the same session race through multiple proxy addresses.
                for lock_key in sorted((_ip_lock_key(ip_hash), f"guest-session:{session_token_hash}")):
                    await conn.execute("SELECT pg_advisory_xact_lock(hashtextextended($1, 0))", lock_key)
                row = await conn.fetchrow(
                    f"""
                    WITH used AS (
                        SELECT
                          (SELECT count(*) FROM guest_trials
                           WHERE ip_hash = $1 AND created_at > NOW() - INTERVAL '24 hours') AS ip_used,
                          (SELECT count(*) FROM guest_trials
                           WHERE session_token_hash = $2
                             AND created_at > NOW() - INTERVAL '30 days') AS session_used,
                          (SELECT count(*) FROM guest_trials
                           WHERE session_token_hash = $2
                             AND created_at > NOW() - INTERVAL '30 days'
                             AND (completed_at IS NOT NULL
                                  OR created_at < NOW() - INTERVAL '{_PENDING_RESERVATION_GRACE}'))
                            AS session_spent
                    ), inserted AS (
                        INSERT INTO guest_trials (ip_hash, session_token_hash)
                        SELECT $1, $2 FROM used
                        WHERE used.ip_used < $4 AND used.session_used < $3
                        RETURNING id
                    )
                    SELECT (SELECT id FROM inserted) AS id, ip_used, session_used, session_spent
                    FROM used
                    """,
                    ip_hash,
                    session_token_hash,
                    _GUEST_SEARCH_LIMIT,
                    _IP_ABUSE_LIMIT,
                )
                if row["id"] is not None:
                    # Spent searches and this one: another tab's reservation still
                    # running may yet be refunded, so it is not counted for the browser.
                    return TrialClaim(
                        True, uuid.UUID(str(row["id"])), searches_used=int(row["session_spent"]) + 1,
                    )
                return TrialClaim(False, None, denial=_trial_denial(row))
    except Exception as exc:
        logger.warning("guest trial record failed (%s)", exc.__class__.__name__)
        raise TrialStoreUnavailable from exc


def _trial_denial(row) -> str:
    """The 429 detail for a refused guest search. `trial_exhausted` means this session
    has spent its searches for good; `trial_pending` that a reservation still running
    may yet be refunded; `guest_ip_limit` that this network's daily cap is reached."""
    if row["session_spent"] >= _GUEST_SEARCH_LIMIT:
        return "trial_exhausted"
    if row["session_used"] >= _GUEST_SEARCH_LIMIT:
        return "trial_pending"
    return "guest_ip_limit"


async def _refund_trial(ip_hash: str, claim_id: uuid.UUID) -> None:
    pool = get_pool()
    if pool is None:
        return
    try:
        async with pool.acquire() as conn:
            async with conn.transaction():
                await conn.execute("SELECT pg_advisory_xact_lock(hashtextextended($1, 0))",
                                   _ip_lock_key(ip_hash))
                await conn.execute("DELETE FROM guest_trials WHERE id = $1 AND ip_hash = $2", claim_id, ip_hash)
    except Exception:
        logger.warning("guest trial refund failed")


async def _lock_session(conn, session_token_hash: str) -> None:
    """Held to the end of the transaction, so a claim and the search still producing that
    session's results exclude each other. `_try_record_trial` takes the same key."""
    await conn.execute(
        "SELECT pg_advisory_xact_lock(hashtextextended($1, 0))",
        f"guest-session:{session_token_hash}",
    )


async def _persist_guest_results(
    claim_id: uuid.UUID,
    query: str,
    collections: list[str],
    translation: str,
    quota: int | None,
    chunks: list[dict],
    explanations: dict[str, str],
    scopes: dict | None = None,
) -> None:
    pool = get_pool()
    if pool is None:
        raise TrialStoreUnavailable
    async with pool.acquire() as conn:
        async with conn.transaction():
            updated = await conn.execute(
                """UPDATE guest_trials
                   SET query=$2, filters=$3::jsonb, result_count=$4,
                       completed_at=now(), transfer_pending_at=now(),
                       transfer_lease_until=now() + interval '90 seconds'
                   WHERE id=$1 AND claimed_by IS NULL""",
                claim_id,
                query,
                {"collections": collections, "translation": translation, "quota": quota,
                 **({"scopes": scopes} if scopes else {})},
                len(chunks),
            )
            if updated == "UPDATE 0":
                raise GuestTransferOwnershipLost
            if chunks:
                await conn.executemany(
                    """INSERT INTO guest_trial_retrievals
                       (guest_trial_id, chunk_id, rank, reranker_score, explanation)
                       VALUES ($1,$2,$3,$4,$5) ON CONFLICT (guest_trial_id, chunk_id) DO NOTHING""",
                    [
                        (
                            claim_id,
                            uuid.UUID(str(chunk["chunk_id"])),
                            rank,
                            chunk.get("reranker_score"),
                            explanations.get(str(chunk["chunk_id"]), "")[:2000],
                        )
                        for rank, chunk in enumerate(chunks, start=1)
                    ],
                )


async def _try_store(
    claim_id: uuid.UUID, *args, waits: tuple[float, ...] = (0.0,), **kwargs,
) -> bool:
    """`_persist_guest_results`, tried once after each of `waits`; whether it was stored."""
    for wait in waits:
        await asyncio.sleep(wait)
        try:
            async with asyncio.timeout(_STORE_TIMEOUT_SECONDS):
                await _persist_guest_results(claim_id, *args, **kwargs)
            return True
        except GuestTransferOwnershipLost:
            raise
        except Exception as exc:
            logger.warning("guest search not stored (%s)", exc.__class__.__name__)
    return False


async def _settle_unstored_trial(claim_id: uuid.UUID, session_token_hash: str) -> None:
    """Close the reservation of a search that was shown but never stored. It counts as
    used, and it has nothing to move, so it must not keep the session's other searches
    from moving into an account. Best-effort: left open, it stops holding them up after
    `_PENDING_RESERVATION_GRACE`."""
    pool = get_pool()
    if pool is None:
        return
    try:
        async with asyncio.timeout(_STORE_TIMEOUT_SECONDS):
            async with pool.acquire() as conn, conn.transaction():
                await _lock_session(conn, session_token_hash)
                await conn.execute(
                    """UPDATE guest_trials
                       SET completed_at=coalesce(completed_at, now()), transfer_ready_at=now(),
                           transfer_pending_at=NULL, transfer_lease_until=NULL
                       WHERE id=$1 AND session_token_hash=$2
                         AND claimed_by IS NULL AND transfer_ready_at IS NULL""",
                    claim_id, session_token_hash,
                )
    except Exception as exc:
        logger.warning("unstored guest trial not settled (%s)", exc.__class__.__name__)


async def _finalize_guest_results(
    claim_id: uuid.UUID,
    session_token_hash: str,
    explanations: dict[str, str],
) -> None:
    """Persist final explanations and make this search atomically claimable."""
    pool = get_pool()
    if pool is None:
        raise TrialStoreUnavailable
    async with pool.acquire() as conn:
        async with conn.transaction():
            await _lock_session(conn, session_token_hash)
            owns_transfer = await conn.fetchval(
                """SELECT EXISTS (
                       SELECT 1 FROM guest_trials
                       WHERE id=$1 AND session_token_hash=$2
                         AND claimed_by IS NULL AND transfer_ready_at IS NULL
                         AND transfer_pending_at IS NOT NULL
                   )""",
                claim_id,
                session_token_hash,
            )
            if not owns_transfer:
                raise GuestTransferOwnershipLost
            if explanations:
                await conn.executemany(
                    """UPDATE guest_trial_retrievals SET explanation=$3
                       WHERE guest_trial_id=$1 AND chunk_id=$2""",
                    [
                        (claim_id, uuid.UUID(chunk_id), text[:2000])
                        for chunk_id, text in explanations.items()
                    ],
                )
            await conn.execute(
                """UPDATE guest_trials
                   SET transfer_ready_at=now(), transfer_failed_at=NULL,
                       transfer_pending_at=NULL, transfer_lease_until=NULL
                   WHERE id=$1 AND session_token_hash=$2 AND completed_at IS NOT NULL
                     AND claimed_by IS NULL AND transfer_pending_at IS NOT NULL""",
                claim_id,
                session_token_hash,
            )


async def _refresh_guest_transfer_lease(claim_id: uuid.UUID, session_token_hash: str) -> bool:
    pool = get_pool()
    if pool is None:
        raise TrialStoreUnavailable
    async with pool.acquire() as conn:
        async with conn.transaction():
            await _lock_session(conn, session_token_hash)
            refreshed = await conn.fetchval(
                """UPDATE guest_trials
                   SET transfer_lease_until=now() + interval '90 seconds'
                   WHERE id=$1 AND session_token_hash=$2
                     AND claimed_by IS NULL AND transfer_pending_at IS NOT NULL
                     AND transfer_ready_at IS NULL
                   RETURNING true""",
                claim_id,
                session_token_hash,
            )
            return bool(refreshed)


async def _mark_guest_transfer_failed(claim_id: uuid.UUID, session_token_hash: str) -> None:
    """Keep displayed results recoverable instead of deleting them on finalize failure."""
    pool = get_pool()
    if pool is None:
        raise TrialStoreUnavailable
    async with pool.acquire() as conn:
        async with conn.transaction():
            await _lock_session(conn, session_token_hash)
            await conn.execute(
                """UPDATE guest_trials SET transfer_failed_at=now()
                                          , transfer_lease_until=NULL
                   WHERE id=$1 AND session_token_hash=$2
                     AND claimed_by IS NULL AND transfer_pending_at IS NOT NULL
                     AND completed_at IS NOT NULL AND transfer_ready_at IS NULL""",
                claim_id,
                session_token_hash,
            )


async def _produce_guest_events(
    queue: asyncio.Queue[str | Exception | None],
    *,
    query: str,
    collections: list[str],
    translation: str,
    quota: int | None,
    ip_hash: str,
    session_token_hash: str,
    claim: TrialClaim,
    scopes: dict | None = None,
) -> None:
    """Own the paid pipeline lifecycle independently of the browser connection.

    The passages go out together, once the search has completed: until then any failure
    gives the trial back, and from then on the trial is used. A search that cannot be
    stored is shown all the same."""
    refund = False
    shown = False       # the passages have gone to the guest
    stored = False      # and the search can move into an account
    failed = False      # an error event went out after them, so no `done` may follow
    chunks: list[dict] = []
    explanations: dict[str, str] = {}
    done_event: dict | None = None
    last_lease_refresh = time.monotonic()
    to_store = (query, collections, translation, quota, chunks, explanations)
    try:
        async for event in run_search_pipeline(
            query=query,
            collections=collections,
            translation=translation,
            quota=quota,
            user_id=None,
            search_plan=resolve_search_plan(
                collections, quota, scopes, translation=translation),
        ):
            if event.get("type") == "chunk":
                chunks.append(event)
                continue
            if event.get("type") == "explanation_delta":
                chunk_id = str(event.get("chunk_id"))
                explanations[chunk_id] = explanations.get(chunk_id, "") + str(event.get("delta", ""))
                if stored and claim.claim_id is not None and time.monotonic() - last_lease_refresh >= 30:
                    try:
                        if not await _refresh_guest_transfer_lease(claim.claim_id, session_token_hash):
                            raise GuestTransferOwnershipLost
                        last_lease_refresh = time.monotonic()
                    except Exception as lease_exc:
                        logger.warning("guest transfer lease refresh failed (%s)", lease_exc.__class__.__name__)
            elif event.get("type") == "error":
                if shown:
                    failed = True
                else:
                    refund = True
            elif event.get("type") == "done":
                if claim.claim_id is not None:
                    stored = await _try_store(claim.claim_id, *to_store, scopes=scopes,
                                              waits=_STORE_WAITS_SECONDS)
                    if not stored and not chunks:
                        raise TrialStoreUnavailable  # nothing to show: the trial is given back
                shown = True
                for chunk in chunks:
                    await queue.put(f"data: {json.dumps(chunk)}\n\n")
                if claim.claim_id is not None:
                    done_event = event
                    ready = {"type": "results_ready", "result_count": len(chunks)}
                    if claim.searches_used is not None:
                        ready["trial_searches_used"] = claim.searches_used
                    await queue.put(f"data: {json.dumps(ready)}\n\n")
                    continue
            await queue.put(f"data: {json.dumps(event)}\n\n")
        if not refund and claim.claim_id is not None:
            if done_event is None:
                raise RuntimeError("Guest pipeline ended without a completion event")
            stored = stored or await _try_store(claim.claim_id, *to_store, scopes=scopes)
            if stored:
                await _finalize_guest_results(claim.claim_id, session_token_hash, explanations)
            else:
                await _settle_unstored_trial(claim.claim_id, session_token_hash)
            # A browser-visible completion now guarantees a stored search is already
            # transfer-ready; later navigation cannot race account creation.
            if not failed:
                await queue.put(f"data: {json.dumps(done_event)}\n\n")
    except GuestTransferOwnershipLost:
        # Account claim recovered this expired lease first. It now owns the
        # durable copy, so this producer must not finalize or emit `done`.
        logger.info("guest transfer producer lost ownership before finalization")
    except asyncio.CancelledError:
        if stored and claim.claim_id is not None:
            await asyncio.shield(_mark_guest_transfer_failed(claim.claim_id, session_token_hash))
        elif shown and claim.claim_id is not None:
            await asyncio.shield(_settle_unstored_trial(claim.claim_id, session_token_hash))
        else:
            refund = True
        raise
    except Exception as exc:
        if stored and claim.claim_id is not None:
            try:
                await _mark_guest_transfer_failed(claim.claim_id, session_token_hash)
            except Exception as mark_exc:
                logger.error("could not mark guest transfer failure (%s)", mark_exc.__class__.__name__)
        elif shown and claim.claim_id is not None:
            await _settle_unstored_trial(claim.claim_id, session_token_hash)
        else:
            refund = True
        await queue.put(exc)
    finally:
        if refund and claim.claim_id is not None:
            await asyncio.shield(_refund_trial(ip_hash, claim.claim_id))
        await asyncio.shield(queue.put(None))


async def _stream_guest_events(**kwargs):
    """Stream events while allowing server-owned completion after disconnect."""
    queue: asyncio.Queue[str | Exception | None] = asyncio.Queue()
    task = asyncio.create_task(_produce_guest_events(queue, **kwargs))
    _background_guest_tasks.add(task)
    task.add_done_callback(_background_guest_tasks.discard)
    while True:
        item = await queue.get()
        if item is None:
            return
        if isinstance(item, Exception):
            raise item
        yield item


async def drain_guest_search_tasks(timeout_seconds: float = 30.0) -> None:
    """Finish active guest pipelines before search and DB clients are closed."""
    tasks = list(_background_guest_tasks)
    if not tasks:
        return
    done, pending = await asyncio.wait(tasks, timeout=timeout_seconds)
    if pending:
        logger.warning("cancelling %d guest search task(s) after shutdown grace period", len(pending))
        for task in pending:
            task.cancel()
    await asyncio.gather(*done, *pending, return_exceptions=True)


@router.post("/search/guest")
async def guest_search(body: GuestSearchRequest, request: Request) -> StreamingResponse:
    try:
        plan = resolve_search_plan(
            body.filters.collections, body.quota, body.filters.scope_filters(),
            translation=await searchable(body.filters.translation),
        )
    except SearchPlanError as exc:
        logger.info("guest search refused: code=%s", exc.code)
        raise HTTPException(status_code=422, detail=http_detail(exc)) from exc

    ip_hash = hash_ip(client_ip(request))
    token_hash = hash_session_token(body.session_token)
    try:
        claim = await _try_record_trial(ip_hash, token_hash)
    except TrialStoreUnavailable as exc:
        raise HTTPException(status_code=503, detail="Guest search is temporarily unavailable.") from exc
    if not claim.allowed:
        raise HTTPException(status_code=429, detail=claim.denial or "trial_exhausted")

    return StreamingResponse(
        _stream_guest_events(
            query=body.query,
            collections=list(plan.collections),
            translation=plan.translation,
            quota=plan.quota,
            scopes=plan.saved_scopes() or None,
            ip_hash=ip_hash,
            session_token_hash=token_hash,
            claim=claim,
        ),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


# Whether a session still has a search that cannot be transferred yet. A reservation past
# its grace that stored nothing never will, so the claim does not wait for it.
_INCOMPLETE_SQL = f"""SELECT EXISTS (
                           SELECT 1 FROM guest_trials
                           WHERE session_token_hash=$1 AND transfer_ready_at IS NULL
                             AND claimed_by IS NULL
                             AND (transfer_pending_at IS NOT NULL
                                  OR created_at > now() - interval '{_PENDING_RESERVATION_GRACE}')
                             AND created_at > now() - interval '30 days'
                       )"""
_PREFERENCE_COLUMNS = ("preferred_translation, default_collections, default_quota, "
                       "last_standard_quota, theme")
_CLAIM_PREFERENCES_SQL = f"""INSERT INTO user_preferences
           (user_id, preferred_translation, default_collections,
            default_quota, last_standard_quota)
       VALUES ($1,$2,$3,$4,$5)
       ON CONFLICT (user_id) DO NOTHING
       RETURNING {_PREFERENCE_COLUMNS}"""
# An account that already has settings also reports its card style; one the claim has just
# created holds only the default, so the browser keeps the style it shows.
_ACCOUNT_PREFERENCES_SQL = (
    f"SELECT {_PREFERENCE_COLUMNS}, result_card_style FROM user_preferences WHERE user_id=$1")


@router.post("/guest/claim", response_model=ClaimGuestSessionResponse)
async def claim_guest_session(
    body: ClaimGuestSessionRequest,
    user: AuthUser = Depends(get_current_user),
) -> ClaimGuestSessionResponse:
    """Atomically transfer one guest session to its newly authenticated owner."""
    pool = require_pool(get_pool())
    token_hash = hash_session_token(body.session_token)
    try:
        async with pool.acquire() as conn:
            async with conn.transaction():
                await _lock_session(conn, token_hash)
                incomplete = await conn.fetchval(_INCOMPLETE_SQL, token_hash)
                if incomplete:
                    # A displayed search whose final explanation transaction failed
                    # remains transferable with an explicit fallback rather than
                    # being deleted or silently imported with blank explanations.
                    failed_trials = await conn.fetch(
                        """SELECT id FROM guest_trials
                           WHERE session_token_hash=$1
                             AND transfer_ready_at IS NULL AND claimed_by IS NULL
                             AND (
                               transfer_failed_at IS NOT NULL
                               OR (
                                 transfer_pending_at IS NOT NULL
                                 AND transfer_lease_until < now()
                               )
                             )
                             AND created_at > now() - interval '30 days'
                           FOR UPDATE""",
                        token_hash,
                    )
                    for failed_trial in failed_trials:
                        await conn.execute(
                            """UPDATE guest_trial_retrievals
                               SET explanation=CASE
                                   WHEN explanation IS NULL OR explanation='' THEN
                                     'Explanation unavailable — please read the passage directly.'
                                   ELSE explanation
                               END
                               WHERE guest_trial_id=$1""",
                            failed_trial["id"],
                        )
                        await conn.execute(
                            """UPDATE guest_trials
                               SET transfer_ready_at=now(), transfer_pending_at=NULL,
                                   transfer_lease_until=NULL
                               WHERE id=$1 AND session_token_hash=$2
                                 AND transfer_ready_at IS NULL AND claimed_by IS NULL""",
                            failed_trial["id"],
                            token_hash,
                        )
                    incomplete = await conn.fetchval(_INCOMPLETE_SQL, token_hash)
                if incomplete:
                    raise HTTPException(status_code=409, detail="Guest search is still completing")
                claimed_owner = await conn.fetchval(
                    """SELECT claimed_by FROM guest_trials
                       WHERE session_token_hash=$1 AND claimed_by IS NOT NULL
                         AND created_at > now() - interval '30 days'
                       ORDER BY claimed_at DESC LIMIT 1""",
                    token_hash,
                )
                if claimed_owner is not None and claimed_owner != uuid.UUID(user.user_id):
                    raise HTTPException(
                        status_code=409,
                        detail="This trial activity was already transferred to another account.",
                    )
                trials = await conn.fetch(
                    """SELECT id, query, filters, result_count, created_at
                       FROM guest_trials
                       WHERE session_token_hash=$1 AND transfer_ready_at IS NOT NULL AND claimed_by IS NULL
                         AND query IS NOT NULL
                         AND created_at > now() - interval '30 days'
                       ORDER BY created_at ASC FOR UPDATE""",
                    token_hash,
                )
                imported = 0
                allowed_chunks: set[uuid.UUID] = set()
                for trial in trials[:_GUEST_SEARCH_LIMIT]:
                    search_id = uuid.uuid4()
                    await conn.execute(
                        """INSERT INTO searches (id,user_id,query,filters,result_count,created_at)
                           VALUES ($1,$2,$3,$4::jsonb,$5,$6)""",
                        search_id, uuid.UUID(user.user_id), trial["query"],
                        trial["filters"],
                        trial["result_count"], trial["created_at"],
                    )
                    retrievals = await conn.fetch(
                        """SELECT chunk_id, rank, reranker_score, explanation
                           FROM guest_trial_retrievals WHERE guest_trial_id=$1 ORDER BY rank""",
                        trial["id"],
                    )
                    allowed_chunks.update(row["chunk_id"] for row in retrievals)
                    if retrievals:
                        await conn.executemany(
                            """INSERT INTO retrievals (id,search_id,chunk_id,rank,reranker_score,explanation)
                               VALUES ($1,$2,$3,$4,$5,$6)""",
                            [(uuid.uuid4(), search_id, row["chunk_id"], row["rank"], row["reranker_score"], row["explanation"]) for row in retrievals],
                        )
                    imported += 1
                requested = set(body.saved_chunk_ids) & allowed_chunks
                for chunk_id in requested:
                    await conn.execute(
                        """INSERT INTO bookmarks (user_id,chunk_id) VALUES ($1,$2)
                           ON CONFLICT (user_id,chunk_id) DO NOTHING""",
                        uuid.UUID(user.user_id), chunk_id,
                    )
                saved_preferences = None
                if body.preferences is not None:
                    # The guest's draft seeds an account that has no saved settings
                    # yet; an existing account keeps its own (Carter, 20 Dec 2026).
                    # Either way the account's settings are returned: the web treats
                    # a claim without them as failed.
                    saved_preferences = await conn.fetchrow(
                        _CLAIM_PREFERENCES_SQL,
                        uuid.UUID(user.user_id),
                        body.preferences.preferred_translation,
                        body.preferences.default_collections,
                        body.preferences.default_quota,
                        body.preferences.last_standard_quota,
                    )
                    if saved_preferences is None:
                        saved_preferences = await conn.fetchrow(
                            _ACCOUNT_PREFERENCES_SQL, uuid.UUID(user.user_id))
                if trials:
                    await conn.execute(
                        """UPDATE guest_trials SET claimed_by=$2, claimed_at=now()
                           WHERE session_token_hash=$1 AND claimed_by IS NULL
                             AND transfer_ready_at IS NOT NULL
                             AND created_at > now() - interval '30 days'""",
                        token_hash, uuid.UUID(user.user_id),
                    )
                    # In the same transaction: the copy goes only once the move is made.
                    await _clear_moved_searches(conn, token_hash)
        return ClaimGuestSessionResponse(
            searches_imported=imported,
            passages_saved=len(requested),
            # An existing account's stored row may predate today's collection keys
            # (0046 changed only the default): read it as GET /preferences does.
            preferences=(PreferencesResponse.from_stored(saved_preferences)
                         if saved_preferences else None),
        )
    except HTTPException:
        raise
    except Exception as exc:
        logger.error("guest session claim failed (%s)", exc.__class__.__name__)
        raise HTTPException(status_code=503, detail="Could not transfer guest activity") from exc
