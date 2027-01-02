"""Whose password is it? An account can be made with an address nobody confirmed. When the
address's owner later signs in with Google, Supabase gives them that account, and its
password goes on working. So they decide, once: keep it by entering it, or remove it. The
page knows whom to ask (apps/web/src/lib/supabase/password-question.ts).

This writes to Supabase's own `auth` tables, as its server does when it links Google to an
account whose address was never confirmed (RemoveUnconfirmedIdentities in supabase/auth).
Migration 0052 stops whoever has the password from changing the account's address or its
ways in first."""
import asyncio
from typing import Any

from asyncpg.exceptions import DeadlockDetectedError, LockNotAvailableError
from asyncpg.pool import PoolConnectionProxy
from fastapi import APIRouter, Depends, HTTPException

from app.auth import closed_sessions
from app.db import get_pool
from app.deps.auth import get_google_claims
from app.models.account import PasswordDecision
from app.routes.common import require_pool

router = APIRouter()

_ATTEMPTS = 8

# Other ways in, or the start of one, that whoever had the password could have set up. Not
# every version of Supabase's server has all of these tables.
_OTHER_WAYS_IN = (
    "mfa_factors", "mfa_recovery_code_sets", "webauthn_credentials", "webauthn_challenges",
    "one_time_tokens", "flow_state", "oauth_authorizations", "oauth_consents",
)

# Supabase's server reads these token columns as text: '' is none, and NULL an error.
_FORGET_PASSWORD = """
    UPDATE auth.users u SET
        encrypted_password = NULL,
        phone = NULL, phone_confirmed_at = NULL, phone_change = '', phone_change_token = '',
        email_change = '', email_change_token_new = '', email_change_token_current = '',
        email_change_confirm_status = 0,
        confirmation_token = '', recovery_token = '', reauthentication_token = '',
        raw_user_meta_data = (
            SELECT identity_data FROM auth.identities WHERE user_id = u.id
            ORDER BY last_sign_in_at DESC NULLS LAST LIMIT 1),
        raw_app_meta_data = coalesce(raw_app_meta_data, '{}') || $2,
        updated_at = now()
    WHERE id = $1
"""


@router.post("/account/password", status_code=204)
async def decide_on_password(
    body: PasswordDecision, claims: dict[str, Any] = Depends(get_google_claims),
) -> None:
    for attempt in range(_ATTEMPTS):
        try:
            return await _decide(body, claims["sub"], str(claims["session_id"]))
        except (DeadlockDetectedError, LockNotAvailableError):
            # Supabase's server was renewing one of the sessions.
            await asyncio.sleep(0.05 * attempt)
    raise HTTPException(status_code=503, detail="Service temporarily unavailable")


async def _decide(body: PasswordDecision, user_id: str, session_id: str) -> None:
    async with require_pool(get_pool()).acquire() as conn, conn.transaction():
        # Sessions first, as Supabase's server takes them. Then the account, so that no sign-in
        # is half done: a session it adds after this needs a password it has checked again.
        await conn.execute("SET LOCAL lock_timeout = '500ms'")
        await conn.execute("SELECT 1 FROM auth.sessions WHERE user_id = $1 ORDER BY id FOR UPDATE", user_id)
        await conn.execute("SELECT 1 FROM auth.users WHERE id = $1 FOR UPDATE", user_id)
        if not await conn.fetchval(
            "SELECT EXISTS (SELECT 1 FROM auth.sessions WHERE id = $1 AND user_id = $2)",
            session_id, user_id,
        ):
            raise HTTPException(status_code=401, detail="Session ended")
        if not await conn.fetchval("SELECT encrypted_password <> '' FROM auth.users WHERE id = $1", user_id):
            return  # removed already, from another tab
        if body.action == "keep":
            await _keep(conn, user_id, body.password)
            return
        at = await _remove(conn, user_id, session_id)
    closed_sessions.close_others(user_id, at, session_id)


async def _keep(conn: PoolConnectionProxy, user_id: str, password: str) -> None:
    if not await conn.fetchval(
        "SELECT encrypted_password = extensions.crypt($2, encrypted_password) "
        "FROM auth.users WHERE id = $1", user_id, password,
    ):
        raise HTTPException(status_code=403, detail="That password isn't right")
    await conn.execute(
        "UPDATE auth.users SET updated_at = now(), raw_app_meta_data = "
        "coalesce(raw_app_meta_data, '{}') || '{\"password_kept\": true}' WHERE id = $1", user_id)


async def _remove(conn: PoolConnectionProxy, user_id: str, session_id: str) -> int:
    """Leave Google as the only way in, and this session as the only one. Returns when."""
    await conn.execute("DELETE FROM auth.sessions WHERE user_id = $1 AND id <> $2", user_id, session_id)
    await conn.execute(
        "DELETE FROM auth.refresh_tokens WHERE user_id = $1::text AND session_id IS DISTINCT FROM $2",
        user_id, session_id)
    await conn.execute("DELETE FROM auth.identities WHERE user_id = $1 AND provider <> 'google'", user_id)
    present = await conn.fetch(
        "SELECT table_name::text FROM information_schema.tables "
        "WHERE table_schema = 'auth' AND table_name = ANY($1::text[])", list(_OTHER_WAYS_IN))
    for (table,) in present:
        await conn.execute(f"DELETE FROM auth.{table} WHERE user_id = $1", user_id)
    at = int(await conn.fetchval("SELECT extract(epoch FROM clock_timestamp())") or 0)
    await conn.execute(_FORGET_PASSWORD, user_id, {
        "provider": "google", "providers": ["google"],
        "password_removed": {"at": at, "session": session_id}})
    return at
