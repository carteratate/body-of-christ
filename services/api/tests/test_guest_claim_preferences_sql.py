"""The guest claim's preference SQL against a real PostgreSQL: a guest's settings seed
an account that has none, and never replace an account's saved settings (Carter,
20 Dec 2026). The mocked route tests cannot see what ON CONFLICT does."""

import uuid

import asyncpg
import pytest

from app.models.preferences import PreferencesResponse
from app.routes.guest_search import _ACCOUNT_PREFERENCES_SQL, _CLAIM_PREFERENCES_SQL

from tests.pg_cluster import local_cluster

# user_preferences as production has it, reduced to the columns the claim reads and writes.
SCHEMA = """
    CREATE TABLE user_preferences (
        user_id uuid PRIMARY KEY,
        preferred_translation text DEFAULT 'CPDV',
        default_collections text[],
        default_quota int DEFAULT 4,
        last_standard_quota int DEFAULT 4,
        theme text DEFAULT 'dark',
        updated_at timestamptz NOT NULL DEFAULT now(),
        result_card_style text NOT NULL DEFAULT 'tint'
    );
"""
GUEST_DRAFT = ("CPDV", ["bible"], 10, 3)


@pytest.fixture()
def cluster():
    with local_cluster("tc-claim-") as c:
        c.sql(SCHEMA)
        yield c


async def _claim(cluster, user_id, draft=GUEST_DRAFT):
    conn = await asyncpg.connect(host=str(cluster.socket), user="postgres", database="postgres")
    try:
        async with conn.transaction():
            row = await conn.fetchrow(_CLAIM_PREFERENCES_SQL, user_id, *draft)
            if row is None:
                row = await conn.fetchrow(_ACCOUNT_PREFERENCES_SQL, user_id)
        return row
    finally:
        await conn.close()


async def test_a_new_account_takes_the_guests_settings(cluster):
    row = dict(await _claim(cluster, uuid.uuid4()))
    assert (row["preferred_translation"], row["default_collections"],
            row["default_quota"], row["last_standard_quota"]) == GUEST_DRAFT
    assert row["theme"] == "dark"


async def test_a_guests_douay_rheims_moves_into_the_new_account(cluster):
    row = await _claim(cluster, uuid.uuid4(), ("DRA", ["bible"], 3, 3))
    assert PreferencesResponse.from_stored(row).preferred_translation == "DRA"


async def test_an_existing_account_keeps_its_saved_settings(cluster):
    user_id = uuid.uuid4()
    cluster.sql(f"""INSERT INTO user_preferences VALUES
        ('{user_id}', 'WEB-C', '{{catechism,summa}}', 5, 5, 'light')""")
    row = dict(await _claim(cluster, user_id))
    assert row == {"preferred_translation": "WEB-C", "default_collections": ["catechism", "summa"],
                   "default_quota": 5, "last_standard_quota": 5, "theme": "light",
                   "result_card_style": "tint"}
    assert cluster.sql(f"SELECT default_quota FROM user_preferences WHERE user_id = '{user_id}'"
                       ) == [["5"]]


@pytest.mark.parametrize("collections", ["'{encyclicals,canon-law}'", "NULL"])
async def test_an_account_saved_before_the_collection_rename_still_claims(cluster, collections):
    """0046 changed only the column's default, so a row can hold the old keys or NULL.
    The claim reads it as GET /preferences does instead of failing the transfer."""
    user_id = uuid.uuid4()
    cluster.sql(f"""INSERT INTO user_preferences VALUES
        ('{user_id}', 'CPDV', {collections}, 4, 4, 'dark')""")
    response = PreferencesResponse.from_stored(await _claim(cluster, user_id))
    assert response.default_collections  # the defaults stand in for unknown keys
    assert response.default_quota == 4
