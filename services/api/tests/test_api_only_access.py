"""Migration 0051 on real PostgreSQL: only the API's own role has rights in `public`."""

from tests.pg_cluster import local_cluster

# As Supabase sets a project up: both roles get everything, on tables made later too.
SUPABASE_DEFAULTS = """
    CREATE ROLE anon NOLOGIN;
    CREATE ROLE authenticated NOLOGIN;
    GRANT USAGE ON SCHEMA public TO anon, authenticated;
    ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT ALL ON TABLES TO anon, authenticated;
    ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT ALL ON SEQUENCES TO anon, authenticated;
    ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT ALL ON FUNCTIONS TO anon, authenticated;
    CREATE TABLE earlier (id serial PRIMARY KEY);
    CREATE FUNCTION update_updated_at() RETURNS trigger LANGUAGE plpgsql AS 'BEGIN RETURN NEW; END';
"""
LATER = """
    CREATE TABLE later (id serial PRIMARY KEY);
    CREATE FUNCTION later_function() RETURNS int LANGUAGE sql AS 'SELECT 1';
"""
# Tables and sequences, then functions, that either role (or everyone) may use.
RIGHTS = """
    SELECT c.relname FROM pg_class c, LATERAL aclexplode(c.relacl) a
    WHERE c.relnamespace = 'public'::regnamespace
      AND a.grantee IN (0, 'anon'::regrole, 'authenticated'::regrole)
    UNION
    SELECT p.proname FROM pg_proc p
    WHERE p.pronamespace = 'public'::regnamespace
      AND (has_function_privilege('anon', p.oid, 'EXECUTE')
           OR has_function_privilege('authenticated', p.oid, 'EXECUTE'))
    UNION
    SELECT r FROM unnest(ARRAY['anon', 'authenticated']) r WHERE has_schema_privilege(r, 'public', 'USAGE')
"""


def test_only_the_api_has_rights_now_and_on_later_tables():
    with local_cluster("tc-access-") as cluster:
        cluster(SUPABASE_DEFAULTS)
        assert {row[0] for row in cluster(RIGHTS)} >= {"earlier", "update_updated_at", "anon"}

        cluster.migrate("0051_api_only_access.sql")
        cluster(LATER)
        assert cluster(RIGHTS) == []

        # The owner, which the API connects as, keeps everything.
        assert cluster("INSERT INTO later DEFAULT VALUES; SELECT count(*) FROM later;") == [["1"]]
