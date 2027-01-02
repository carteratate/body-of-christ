import json
from typing import Any

import jwt
from fastapi import HTTPException
from jwt.algorithms import ECAlgorithm, RSAAlgorithm

from app.auth import closed_sessions
from app.auth.jwks import JwksUnavailable, get_jwks, last_refresh_failed
from app.config import settings
from app.models.auth import AuthUser


_ALGORITHM_BY_KEY_TYPE = {"RSA": "RS256", "EC": "ES256"}

def _issuer() -> str:
    return f"{settings.supabase_project_url}/auth/v1"


def _find_jwk(jwks: dict[str, Any], kid: str) -> dict[str, Any] | None:
    for key in jwks.get("keys", []):
        if key.get("kid") == kid:
            return key
    return None


def _public_key_from_jwk(jwk: dict[str, Any]) -> Any:
    kty = jwk.get("kty")
    jwk_json = json.dumps(jwk)

    if kty == "RSA":
        return RSAAlgorithm.from_jwk(jwk_json)

    if kty == "EC":
        return ECAlgorithm.from_jwk(jwk_json)

    raise HTTPException(status_code=401, detail="Unsupported signing key type")


async def verified_claims(token: str) -> dict[str, Any]:
    """What `token` says, once its signature, age and session have been checked."""
    try:
        header = jwt.get_unverified_header(token)
    except jwt.PyJWTError:
        raise HTTPException(status_code=401, detail="Invalid token format")

    kid: str | None = header.get("kid")
    alg: str = header.get("alg", "")

    if alg not in _ALGORITHM_BY_KEY_TYPE.values():
        raise HTTPException(status_code=401, detail="Unsupported token algorithm")

    if not kid:
        raise HTTPException(status_code=401, detail="Token missing kid")

    # Try cached JWKS first; refresh once if kid is absent
    try:
        jwk = (_find_jwk(await get_jwks(), kid)
               or _find_jwk(await get_jwks(force_refresh=True), kid))
    except JwksUnavailable as exc:
        raise HTTPException(status_code=503, detail="Service temporarily unavailable") from exc
    if jwk is None:
        if last_refresh_failed():
            # It may be a new key we could not read: not the reader's session at fault.
            raise HTTPException(status_code=503, detail="Service temporarily unavailable")
        raise HTTPException(status_code=401, detail="Unknown signing key")

    try:
        public_key = _public_key_from_jwk(jwk)
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(status_code=401, detail="Invalid signing key")

    try:
        payload: dict[str, Any] = jwt.decode(
            token,
            public_key,  # type: ignore[arg-type]
            # Only this key's own algorithm: PyJWT raises a TypeError, not a refusal, for
            # a token that names the other one.
            algorithms=[_ALGORITHM_BY_KEY_TYPE[jwk["kty"]]],
            audience=settings.supabase_jwt_audience,
            issuer=_issuer(),
        )
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=401, detail="Token expired")
    except jwt.InvalidAudienceError:
        raise HTTPException(status_code=401, detail="Invalid audience")
    except jwt.InvalidIssuerError:
        raise HTTPException(status_code=401, detail="Invalid issuer")
    except jwt.PyJWTError:
        raise HTTPException(status_code=401, detail="Token verification failed")

    user_id: str | None = payload.get("sub")
    if not user_id:
        raise HTTPException(status_code=401, detail="Token missing sub")
    if closed_sessions.is_closed(payload):
        raise HTTPException(status_code=401, detail="Session ended")
    return payload


async def verify_supabase_jwt(token: str) -> AuthUser:
    payload = await verified_claims(token)
    return AuthUser(
        user_id=payload["sub"],
        email=payload.get("email"),
        role=payload.get("role"),
    )
