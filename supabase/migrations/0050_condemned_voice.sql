-- Corpus cleanup 5.6a (NPNF2-02): a second passage voice, `condemned`.
--
-- Carter, 9 Dec 2026: the church histories quote whole documents by writers rule A leaves
-- out (Arius's letters, the Arian synods' creeds), which they record rather than refute.
-- Such a passage carries `voice = 'condemned'`, beside 2.4d's `rejected` (a position the
-- document states in order to reject it). Widens chunks_voice_check to allow both.
-- Additive: every row allowed today is still allowed, and no data changes.
--
-- Added NOT VALID, so the swap is catalog-only (milliseconds under ACCESS EXCLUSIVE)
-- rather than a scan of chunks under that lock; the constraint is enforced on every
-- insert and update from the moment it is added, and every existing row satisfied the
-- narrower check it replaces. Validating it later (VALIDATE CONSTRAINT, which does not
-- block reads) is optional.
--
-- The staging schema copies the live constraint (0042's LIKE ... INCLUDING ALL), so
-- staging.chunks is widened the same way when it exists. One DO block, so the file is all
-- or nothing even when run outside a transaction (psql -f). Apply before the stage that
-- writes the first condemned passage.
--
-- lock_timeout, as 0042 and 0043 set it: if a long read holds chunks, the swap fails after
-- 2 s instead of queueing every search behind its ACCESS EXCLUSIVE request; rerun it. Set
-- with set_config(..., true) inside the block, so it holds for the block's own transaction
-- whether or not the file runs inside one.

DO $$
BEGIN
  PERFORM set_config('lock_timeout', '2s', true);
  ALTER TABLE public.chunks DROP CONSTRAINT IF EXISTS chunks_voice_check;
  ALTER TABLE public.chunks
    ADD CONSTRAINT chunks_voice_check
    CHECK (voice IS NULL OR voice IN ('rejected', 'condemned')) NOT VALID;

  IF to_regclass('staging.chunks') IS NOT NULL THEN
    ALTER TABLE staging.chunks DROP CONSTRAINT IF EXISTS chunks_voice_check;
    ALTER TABLE staging.chunks
      ADD CONSTRAINT chunks_voice_check
      CHECK (voice IS NULL OR voice IN ('rejected', 'condemned')) NOT VALID;
  END IF;
END $$;
