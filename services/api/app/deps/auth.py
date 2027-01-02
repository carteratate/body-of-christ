from typing import Any

from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.auth.verify import verified_claims, verify_supabase_jwt
from app.models.auth import AuthUser

_bearer = HTTPBearer(auto_error=False)


async def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
) -> AuthUser:
    if credentials is None:
        raise HTTPException(status_code=401, detail="Missing authorization header")
    return await verify_supabase_jwt(credentials.credentials)


async def get_google_claims(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
) -> dict[str, Any]:
    """The claims of a session made by signing in with Google, the only such provider there
    is. Supabase writes how each session was made into its tokens."""
    if credentials is None:
        raise HTTPException(status_code=401, detail="Missing authorization header")
    claims = await verified_claims(credentials.credentials)
    if not any(entry.get("method") == "oauth" for entry in claims.get("amr", [])):
        raise HTTPException(status_code=403, detail="Sign in with Google first")
    return claims


async def get_optional_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
) -> AuthUser | None:
    if credentials is None:
        return None
    return await verify_supabase_jwt(credentials.credentials)
