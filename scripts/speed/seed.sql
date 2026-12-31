-- Synthetic accounts for the speed bench: heavy (300 searches, 200 saved passages) and light.
\set ON_ERROR_STOP on
-- It replaces every account, so it runs on the bench's own database and no other.
DO $$ BEGIN IF current_database() <> 'tc' THEN RAISE EXCEPTION 'not the bench database'; END IF; END $$;
SET session_replication_role = replica;
DELETE FROM auth.users;
INSERT INTO auth.users(id, email) VALUES
  ('00000000-0000-4000-8000-000000000001','heavy@example.test'),
  ('00000000-0000-4000-8000-000000000002','light@example.test');
DELETE FROM searches; DELETE FROM retrievals; DELETE FROM bookmarks; DELETE FROM reading_progress; DELETE FROM user_preferences;
WITH n AS (SELECT g, CASE WHEN g <= 300 THEN 1 ELSE 2 END u FROM generate_series(1,305) g)
INSERT INTO searches(id, user_id, query, filters, result_count, created_at)
SELECT ('10000000-0000-4000-8000-' || lpad(g::text,12,'0'))::uuid, ('00000000-0000-4000-8000-00000000000'||u)::uuid,
       'What do the Fathers teach about grace, question ' || g,
       '{"collections":["summa","church-fathers","theologians"],"translation":"RSV-2CE","quota":null,"outcome":"success"}'::jsonb,
       20, now() - (g || ' hours')::interval - interval '1 day' FROM n;
CREATE TEMP TABLE picks AS SELECT id, row_number() OVER (ORDER BY md5(id::text)) n FROM chunks WHERE retired_at IS NULL AND anchor IS NOT NULL;
INSERT INTO retrievals(search_id, chunk_id, rank, reranker_score, explanation)
SELECT s.id, p.id, r, 0.5, 'This passage speaks to the question because it explains how grace heals and raises nature, and why it matters for the reader.'
FROM (SELECT id, row_number() OVER (ORDER BY id) k FROM searches) s CROSS JOIN generate_series(1,20) r
JOIN picks p ON p.n = ((s.k * 20 + r) % 5000) + 1;
INSERT INTO bookmarks(user_id, chunk_id, note, created_at)
SELECT '00000000-0000-4000-8000-000000000001', id, CASE WHEN n % 3 = 0 THEN 'A note for the reading group.' END, now() - (n||' hours')::interval
FROM picks WHERE n <= 200;
INSERT INTO bookmarks(user_id, chunk_id, created_at) SELECT '00000000-0000-4000-8000-000000000002', id, now() FROM picks WHERE n <= 3;
INSERT INTO reading_progress(user_id, document_id, chapter_key, updated_at)
SELECT '00000000-0000-4000-8000-000000000001', document_id, chapter_key, now() - (n||' hours')::interval FROM (
  SELECT dc.document_id, dc.chapter_key, row_number() OVER (ORDER BY dc.document_id) n FROM document_chapters dc JOIN documents d ON d.id = dc.document_id
  WHERE dc.ordinal = 1 AND d.reader_access = 'full' AND d.retired_at IS NULL AND EXISTS (SELECT 1 FROM chunks c WHERE c.document_id = d.id)) x WHERE n <= 30;
ANALYZE;
