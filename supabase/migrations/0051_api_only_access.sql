-- Only the API reads and writes these tables. It connects as their owner, which nothing here
-- touches; the browser uses Supabase for signing in alone, and that has a schema of its own.
-- So Supabase's two visitor roles need no rights in `public`, now or for later tables.
SET LOCAL lock_timeout = '2s';

REVOKE ALL ON ALL TABLES IN SCHEMA public FROM PUBLIC, anon, authenticated;
REVOKE ALL ON ALL SEQUENCES IN SCHEMA public FROM PUBLIC, anon, authenticated;
-- By name: ALL FUNCTIONS would take in the vector extension's.
REVOKE ALL ON FUNCTION public.update_updated_at() FROM PUBLIC, anon, authenticated;

-- What later migrations create.
ALTER DEFAULT PRIVILEGES IN SCHEMA public REVOKE ALL ON TABLES FROM anon, authenticated;
ALTER DEFAULT PRIVILEGES IN SCHEMA public REVOKE ALL ON SEQUENCES FROM anon, authenticated;
ALTER DEFAULT PRIVILEGES IN SCHEMA public REVOKE ALL ON FUNCTIONS FROM anon, authenticated;
-- PUBLIC's right to run a new function is built in; only the form without a schema removes it.
ALTER DEFAULT PRIVILEGES REVOKE EXECUTE ON FUNCTIONS FROM PUBLIC;

REVOKE USAGE ON SCHEMA public FROM PUBLIC, anon, authenticated;
