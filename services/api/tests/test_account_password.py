"""The owner of an address decides on the password its account already had: on real
PostgreSQL, with the tables of Supabase's `auth` schema that this touches."""
import asyncio
import json
import subprocess
import time
from contextlib import asynccontextmanager
from types import SimpleNamespace
from unittest.mock import patch

import asyncpg
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import ec
from httpx import ASGITransport, AsyncClient
from jwt.algorithms import ECAlgorithm

from app import main
from app.auth import closed_sessions, verify
from app.config import settings
from app.main import app
from tests.pg_cluster import local_cluster, pool_on

ANNA = "00000000-0000-0000-0000-00000000000a"
HERS, EARLIER = "00000000-0000-0000-0000-000000000001", "00000000-0000-0000-0000-000000000002"
GOOGLE = {"email": "anna@example.test", "name": "Anna"}
AUTH = f"""
    CREATE SCHEMA extensions; CREATE EXTENSION pgcrypto SCHEMA extensions;
    CREATE SCHEMA auth; CREATE ROLE supabase_auth_admin; GRANT USAGE ON SCHEMA auth TO supabase_auth_admin;
    ALTER DEFAULT PRIVILEGES IN SCHEMA auth GRANT ALL ON TABLES TO supabase_auth_admin;
    CREATE TABLE auth.users (
        id uuid PRIMARY KEY, email text, email_confirmed_at timestamptz DEFAULT now(), deleted_at timestamptz, encrypted_password text, phone text, phone_confirmed_at timestamptz,
        phone_change text, phone_change_token text, email_change text, email_change_token_new text,
        email_change_token_current text, email_change_confirm_status int, confirmation_token text,
        recovery_token text, reauthentication_token text, raw_user_meta_data jsonb,
        raw_app_meta_data jsonb, updated_at timestamptz);
    CREATE TABLE auth.identities (user_id uuid REFERENCES auth.users ON DELETE CASCADE, provider text, identity_data jsonb,
        created_at timestamptz, last_sign_in_at timestamptz);
    CREATE TABLE auth.sessions (id uuid PRIMARY KEY, user_id uuid);
    CREATE TABLE auth.refresh_tokens (user_id varchar, session_id uuid);
    CREATE TABLE auth.mfa_factors (user_id uuid);
    CREATE TABLE auth.one_time_tokens (user_id uuid);
    INSERT INTO auth.users (id, email, encrypted_password, email_change, email_change_token_new, raw_app_meta_data)
        VALUES ('{ANNA}', 'anna@example.test', extensions.crypt('first-one', extensions.gen_salt('bf', 4)), 'm@example.test',
                'pending', '{{"provider": "email", "providers": ["email", "google"]}}');
    INSERT INTO auth.identities VALUES
        ('{ANNA}', 'email', '{{"name": "Mallory"}}', '2026-01-01', '2026-01-01'),
        ('{ANNA}', 'google', '{json.dumps(GOOGLE)}', '2026-02-01', '2026-02-01');
    INSERT INTO auth.sessions VALUES ('{HERS}', '{ANNA}'), ('{EARLIER}', '{ANNA}');
    INSERT INTO auth.refresh_tokens VALUES ('{ANNA}', '{HERS}'), ('{ANNA}', '{EARLIER}');
    INSERT INTO auth.mfa_factors VALUES ('{ANNA}');
    INSERT INTO auth.one_time_tokens VALUES ('{ANNA}');
"""
PASSWORD = "SELECT encrypted_password IS NOT NULL FROM auth.users"

KEY = ec.generate_private_key(ec.SECP256R1())


def token(session: str = HERS, method: str = "oauth", age: int = 5) -> dict[str, str]:
    now = int(time.time())
    signed = jwt.encode(
        {"sub": ANNA, "session_id": session, "amr": [{"method": method, "timestamp": now}],
         "iat": now - age, "exp": now + 600, "aud": settings.supabase_jwt_audience,
         "iss": f"{settings.supabase_project_url}/auth/v1"},
        KEY, algorithm="ES256", headers={"kid": "k"})
    return {"Authorization": f"Bearer {signed}"}


@pytest.fixture
def account(monkeypatch):
    async def keys(force_refresh: bool = False):
        return {"keys": [{**ECAlgorithm.to_jwk(KEY.public_key(), as_dict=True), "kid": "k"}]}

    monkeypatch.setattr(verify, "get_jwks", keys)
    monkeypatch.setattr(settings, "internal_api_secret", None)
    monkeypatch.setattr(closed_sessions, "_closed", {})

    @asynccontextmanager
    async def run():
        with local_cluster("tc-password-") as cluster:
            cluster(AUTH)
            cluster.migrate("0052_account_address_guard.sql")
            async with (pool_on(cluster, "app.routes.account", "app.auth.closed_sessions"),
                        AsyncClient(transport=ASGITransport(app), base_url="http://test") as client):
                async def decide(headers: dict[str, str], **body: str) -> int:
                    return (await client.post("/v1/account/password", json=body, headers=headers)).status_code

                async def me(headers: dict[str, str]) -> int:
                    return (await client.get("/v1/me", headers=headers)).status_code

                yield SimpleNamespace(sql=cluster, decide=decide, me=me)
    return run


async def test_removing_it_leaves_google_as_the_only_way_in(account):
    async with account() as a:
        assert await a.decide(token(), action="remove") == 204
        assert a.sql(PASSWORD) == [["f"]]
        assert a.sql("SELECT provider FROM auth.identities") == [["google"]]
        for table in ("sessions", "refresh_tokens"):
            column = "id" if table == "sessions" else "session_id"
            assert a.sql(f"SELECT {column} FROM auth.{table}") == [[HERS]]
        assert a.sql("SELECT user_id FROM auth.mfa_factors UNION ALL SELECT user_id FROM auth.one_time_tokens") == []
        # NULL in any of these, and Supabase's server could no longer read the account.
        emptied = ("phone_change", "phone_change_token", "email_change", "email_change_token_new", "email_change_token_current",
                   "confirmation_token", "recovery_token", "reauthentication_token")
        assert a.sql(f"SELECT {' || '.join(emptied)} = '', raw_user_meta_data->>'name', "
                     "raw_app_meta_data->>'providers' FROM auth.users") == [["t", "Anna", '["google"]']]


async def test_every_earlier_token_is_refused_at_once_and_after_a_restart(account):
    async with account() as a:
        theirs = token(EARLIER, "password", age=0)
        assert await a.me(theirs) == 200
        assert await a.decide(token(), action="remove") == 204
        assert (await a.me(theirs), await a.me(token())) == (401, 200)
        # Another process, or this one started again.
        closed_sessions._closed.clear()
        assert await a.me(theirs) == 200
        await closed_sessions.load()
        assert (await a.me(theirs), await a.me(token())) == (401, 200)
        # A sign-in of hers after that, on another device.
        a.sql("UPDATE auth.users SET raw_app_meta_data = jsonb_set(raw_app_meta_data, '{password_removed,at}', "
              "to_jsonb((raw_app_meta_data #>> '{password_removed,at}')::bigint - 60))")
        await closed_sessions.load()
        assert await a.me(token(EARLIER, "oauth")) == 200


async def test_keeping_it_takes_the_password_and_ends_nothing(account):
    async with account() as a:
        for wrong in ("", "second-one", "first-one\x00 "):
            assert await a.decide(token(), action="keep", password=wrong) == 403
        assert await a.decide(token(), action="keep", password="first-one") == 204
        assert a.sql(PASSWORD) == [["t"]]
        assert await a.me(token(EARLIER, "password")) == 200
        assert a.sql("SELECT raw_app_meta_data->'password_kept' FROM auth.users") == [["true"]]


async def test_a_page_still_open_after_the_removal_goes_on(account):
    async with account() as a:
        assert await a.decide(token(), action="remove") == 204
        assert await a.decide(token(), action="keep", password="anything") == 204
        assert await a.decide(token(), action="remove") == 204
        assert a.sql(PASSWORD) == [["f"]]


async def test_only_a_living_google_session_may_answer(account):
    async with account() as a:
        assert await a.decide({}, action="remove") == 401
        assert await a.decide(token(EARLIER, "password"), action="remove") == 403
        assert await a.decide(token(EARLIER, "password"), action="keep", password="first-one") == 403
        a.sql(f"DELETE FROM auth.sessions WHERE id = '{HERS}'")
        assert await a.decide(token(), action="remove") == 401
        assert a.sql(PASSWORD) == [["t"]]


async def test_the_server_starts_when_closed_sessions_cannot_be_read():
    with local_cluster("tc-password-") as cluster:
        async with pool_on(cluster, "app.auth.closed_sessions"):
            await closed_sessions.load()
    with patch("app.auth.closed_sessions.get_pool", return_value=None):
        await closed_sessions.load()


@asynccontextmanager
async def supabase_server(a):
    """A transaction of Supabase's own server, committed on leaving."""
    connection = await asyncpg.connect(host=str(a.sql.socket), user="postgres", database="postgres")
    try:
        async with connection.transaction():
            await connection.execute("SET LOCAL lock_timeout = '300ms'")
            yield connection
    finally:
        await connection.close()


async def test_it_waits_for_a_session_being_renewed_and_is_not_in_its_way(account):
    async with account() as a:
        async with supabase_server(a) as server:
            await server.execute("SELECT 1 FROM auth.sessions WHERE id = $1 FOR UPDATE", EARLIER)
            removal = asyncio.create_task(a.decide(token(), action="remove"))
            await asyncio.sleep(0.1)
            await server.execute("UPDATE auth.users SET updated_at = now()")
            await asyncio.sleep(0.7)  # longer than the removal waits at a time
            assert not removal.done()
        assert await removal == 204
        assert a.sql("SELECT id FROM auth.sessions") == [[HERS]]


async def test_a_sign_in_under_way_leaves_no_session_behind(account):
    async with account() as a:
        async with supabase_server(a) as server:
            await server.execute("SELECT 1 FROM auth.users FOR UPDATE")
            removal = asyncio.create_task(a.decide(token(), action="remove"))
            await asyncio.sleep(0.2)
            await server.execute("INSERT INTO auth.sessions VALUES (gen_random_uuid(), $1)", ANNA)
        assert await removal == 204
        assert a.sql("SELECT id FROM auth.sessions") == [[HERS]]


async def test_every_process_learns_of_it_at_start_up_and_again(account):
    async with account() as a:
        assert await a.decide(token(), action="remove") == 204
        rounds = 0

        async def next_round(_seconds: float) -> None:
            nonlocal rounds
            assert await a.me(token(EARLIER, "password", age=0)) == 401
            closed_sessions._closed.clear()
            rounds += 1
            if rounds == 2:
                raise asyncio.CancelledError

        with patch("app.main.asyncio.sleep", next_round), pytest.raises(asyncio.CancelledError):
            await main._db_keepalive()


async def test_an_account_keeps_its_address_and_takes_only_its_own_google(account):
    async with account() as a:
        def refused(statement: str) -> str:
            result = subprocess.run(a.sql.psql_args(), input=statement, capture_output=True, text=True, timeout=30)
            assert result.returncode != 0, statement
            return result.stderr

        assert "keeps its address" in refused("UPDATE auth.users SET email_change = 'other@example.test'")
        a.sql("UPDATE auth.users SET updated_at = now()")  # what was pending before does not lock the account
        other = f"INSERT INTO auth.identities VALUES ('{ANNA}', 'google', '{{\"email\": \"m@example.test\"}}', now(), now())"
        assert "has another address" in refused(other)
        a.sql(other.replace("m@", "Anna@"))

        as_supabase = "SET ROLE supabase_auth_admin; "
        assert "keeps its ways in" in refused(as_supabase + "DELETE FROM auth.identities WHERE provider = 'email'")
        # An invited account nobody confirmed, a soft deletion, and a deletion.
        a.sql(f"{as_supabase}BEGIN; UPDATE auth.users SET email_confirmed_at = NULL; DELETE FROM auth.identities; ROLLBACK")
        a.sql(f"{as_supabase}BEGIN; UPDATE auth.users SET email_change = 'hash', deleted_at = now(); ROLLBACK")
        a.sql(f"{as_supabase}BEGIN; DELETE FROM auth.users; ROLLBACK")

        # A password change that was under way during the removal, then one well after it.
        assert await a.decide(token(), action="remove") == 204
        # Another sign-in with Google, which had read the account before, writes back what it read.
        a.sql("""UPDATE auth.users SET raw_app_meta_data = '{"providers": ["email", "google"]}'""")
        put_back = "UPDATE auth.users SET encrypted_password = 'x'"
        assert "just been removed" in refused(put_back)
        a.sql("UPDATE auth.users SET raw_app_meta_data = jsonb_set(raw_app_meta_data, '{password_removed,at}', "
              "to_jsonb((raw_app_meta_data #>> '{password_removed,at}')::bigint - 31))")
        a.sql(put_back)
