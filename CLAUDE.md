# TheoCorpus

Catholic theology search. `apps/web` (Next.js on Vercel), `services/api` (FastAPI),
`datapipeline` (scripts run by hand), `supabase/migrations`. ESLint, types, tests and CI
enforce the architecture, and their messages say what to do instead. What they cannot catch:

- **The API deploys before its migration is applied.** Code that reads or writes a new
  column or table must keep today's behaviour without it.
- **Keep `/v1` request and response shapes stable.** Pages already open and saved searches
  still use the old ones.
- **Live data needs Carter's explicit approval in the session**: a migration, a publish step,
  a store repair, a paid evaluation run. Read `datapipeline/README.md` first. The Decision log in
  `docs/2026-09-28-corpus-cleanup-plan.md` is settled and lists the standing approvals.
- **Rights.** An excerpt-only document (`reader_access`) never opens in the reader, and its
  `source_credit` stays wherever its text is shown or copied.
- **Generated data is never edited by hand**: `reader_access`, held texts, document facts,
  `collection-scopes.json`, theoeval fixtures. Change the source and rebuild.
- **Changing a search prompt or a `rag/steps/` module changes what readers get** in every
  pipeline that uses it. Test it as an evaluation arm first.

On the Lenovo:

- **Fresh worktree:** run `~/.local/share/home-server/worktree-setup.sh` once before running
  the app or tests in it (add `--datapipeline` for datapipeline work). It links the gitignored
  `.env` files and corpus data from the main checkout.
- **Dev servers:** `uvicorn app.main:app --host 0.0.0.0 --port <api>` and
  `API_URL=http://localhost:<api> npm run dev -- -H 0.0.0.0 -p <web>`.
- **The `.env` files point at the live database and services.** Reading for a test is fine. A
  migration, a datapipeline `--release`, or any other write needs Carter's OK.

Run `scripts/check.sh` before you commit: it runs CI's checks for what you changed.
