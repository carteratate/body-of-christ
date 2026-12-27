"""Sign-in tokens signed with an EC key, the kind the project's Supabase JWKS publishes."""

import json
import time

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi import HTTPException

from app.auth import verify
from app.config import settings


@pytest.fixture()
def ec_key(monkeypatch):
    """The private key, and the JWKS entry the verifier sees (edit it in place)."""
    private = ec.generate_private_key(ec.SECP256R1())
    jwk = json.loads(jwt.algorithms.ECAlgorithm.to_jwk(private.public_key()))
    jwk.update(kid="ec", alg="ES256", use="sig")

    async def get_jwks(force_refresh: bool = False):
        return {"keys": [jwk]}

    monkeypatch.setattr(verify, "get_jwks", get_jwks)
    return private, jwk


def _claims() -> dict:
    return {
        "sub": "user-1",
        "aud": settings.supabase_jwt_audience,
        "iss": f"{settings.supabase_project_url}/auth/v1",
        "exp": int(time.time()) + 300,
    }


def _token(private) -> str:
    return jwt.encode(_claims(), private, algorithm="ES256", headers={"kid": "ec"})


async def test_a_token_signed_with_the_ec_key_signs_in(ec_key):
    assert (await verify.verify_supabase_jwt(_token(ec_key[0]))).user_id == "user-1"


async def test_an_ec_key_without_coordinates_is_refused(ec_key):
    private, jwk = ec_key
    del jwk["y"]
    with pytest.raises(HTTPException) as caught:
        await verify.verify_supabase_jwt(_token(private))
    assert (caught.value.status_code, caught.value.detail) == (401, "Invalid signing key")
