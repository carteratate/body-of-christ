# Project Rules & Invariants

> This file is the repo-wide agent guidance. The root `AGENTS.md` is a symlink to it: edit
> this file, never a copy (a forked copy once drifted 18 migrations out of date).
>
> Each deploy target has its own rules: **`apps/web/AGENTS.md`** (frontend runtime, styling,
> CSP), **`services/api/AGENTS.md`** (search pipeline, focused search, corpus reads) and
> **`datapipeline/AGENTS.md`** (builds, publishing, corpus data). Claude Code loads one through
> the folder's `CLAUDE.md` only once it reads a file there. **Open each relevant file before
> reviewing or changing code, or running commands, in that area**, including cross-area work.

This repository (body-of-christ) is a Catholic theology RAG search application. The
user-facing product name is **TheoCorpus**.

---

## 0. Commands

```bash
# Frontend (apps/web)
npm run lint           # zero errors is the baseline
npm test               # vitest

# Backend (services/api); `python3` on this machine
python3 -m pytest tests/

# Datapipeline: run_collection.py only dry-runs. Publishing is publish.py stage -> report ->
# apply -> cleanup; every live step needs a PUBLISH_LOCK.json entry and --release.
cd datapipeline && python3 run_collection.py --collection bible --dry-run
cd datapipeline && python3 -m pytest tests -n auto --dist loadscope
```

Read `datapipeline/README.md` before a publish, a rollback or a store repair.

CI (`.github/workflows/ci.yml`) runs only the jobs a PR's paths can affect
(`scripts/ci_changes.sh`), and a skipped job reports success. **When a test starts reading
a file in another area of the repo, add that path to `scripts/ci_changes.sh`**, or CI will
skip the test for PRs that change only that file.

---

## 1. Fixed Architecture (DO NOT CHANGE)

- Monorepo with separate deploy targets:
  - `apps/web`            → Next.js (TypeScript), deployed on Vercel
  - `services/api`        → Python FastAPI, Docker (the same image locally and in prod)
  - `supabase/migrations` → SQL migrations only
  - `datapipeline/`       → standalone Python scripts (run locally/CI, not deployed)
- **Supabase**: Postgres (RLS, FTS via `search_vector`) + Auth.
- **Qdrant**: the vector store. Embeddings live there, NOT in pgvector.
- The frontend NEVER talks directly to the database. ALL client data access goes through FastAPI.
- **The frontend NEVER calls the API host directly from the browser.** All API calls go
  through the Vercel proxy at `apps/web/src/app/v1/[...path]/route.ts`, which forwards using
  the server-side `API_URL` env var. This avoids CORS, keeps the API host private, and lets
  the proxy add `x-internal-secret`.
- **`const API_URL = ""` in `apps/web/src/lib/api.ts` is correct and intentional.** The empty
  string makes every fetch use relative `/v1/...` paths, which hit the proxy. Keep it empty.
- **`NEXT_PUBLIC_API_URL` is used only in `next.config.ts` for CSP headers.** It does not
  control where API calls go. Keep it out of `api.ts`.
- Config via environment variables only. No serverless backend (Lambda, Edge Functions), no
  Kubernetes, no agent frameworks (LangGraph and the like), no pgvector for retrieval.

---

## 2. Authentication & Authorization (CRITICAL)

- Auth via Supabase Auth; the frontend sends the JWT as `Authorization: Bearer <token>`.
- The backend verifies the Supabase JWT (signature, expiration, issuer) and takes `user_id`
  from `sub` (`app/auth/`).
- RLS MUST be enabled on all user-owned tables.
- The Supabase service role key MUST NEVER appear in frontend code.
- **Guests** have no Supabase user: a guest session token grants a search trial of three
  searches (`_GUEST_SEARCH_LIMIT`, also the per-IP daily cap), and
  guest work is claimed into a real account on signup (`POST /v1/guest/claim`). Guest state
  lives in `guest_trials` and `guest_trial_retrievals`; it is never a JWT identity.

---

## 3. API

Product endpoints are under `/v1/...` (`services/api/app/routes/`); `/health`, `/health/db` and
`/health/search` are unversioned. Keep existing request and
response shapes stable: the web and saved searches depend on them.

---

## 4. Data Model

SQL migrations ONLY. Schema changes must be additive. RLS on all user-owned tables.

CI enforces it with `scripts/check_migrations.py`; its docstring gives the exact rules,
including the approval marker lines and the `staging` schema's exemption.

**Migration numbers:** two identity collisions exist, `0026_compare_runs_pricing` /
`0026_guest_onboarding_continuity` and `0027_reading_progress` /
`0027_guest_transfer_readiness`. All four hold live schema; audit the Supabase migration
ledger before renaming any of them. `0035` is reserved for the unmerged studies draft
(branch `draft/studies-schema`) and `0039` is unused; number new migrations after the
highest on master.

**The API deploys before a migration is applied.** API reads and writes that use a new
column or table must keep today's behaviour without it (see `services/api/AGENTS.md`).

**Vectors:** Qdrant owns all vector search. `chunks.content_embedding` and
`chunks.annotation_embedding` are NULL in every row and unused; leave the columns alone
(dropping them reclaims nothing). The API reads the collection or alias that
`QDRANT_READ_COLLECTION` names (production: the alias `chunks_live`, which a publish
switches). Production's Qdrant is the free tier in **strict mode**: it refuses a filter on a
payload field with no index.

**`app/db.py` registers a jsonb codec (`encoder=json.dumps`), so asyncpg serialises jsonb
parameters itself. Never call `json.dumps` on a value bound to a jsonb column from the API**:
that double-encodes it into a jsonb *string*, which reads back fine through the app but makes
the column unqueryable from SQL (0033 repaired 205 such rows). The datapipeline pools register
no codec, so `json.dumps` there is correct.

**Rights:** `documents.reader_access` is `excerpt` for a document whose rights are not
cleared: its passages stay in search, but the reader refuses it (403 `reader_restricted`), and
every surface that would open the reader links to the official source instead, when the
document has one. It is derived from `datapipeline/rights_inventory.json`, never edited by
hand. The USCCB requires its notice on any use of the US English *Catechism of the Catholic
Church*: keep it wherever that text is shown or copied. Papal documents
held for permission (only English is Carlen's 1981 translation) are retired, not deleted; see
`docs/adr/0001-retire-papal-documents-without-public-domain-english.md`.
The one reader exception for a visitor with no account or trial is the curated example: a
document `services/api/app/curated_examples.json` names opens while it is `full`
(`services/api/AGENTS.md`).

**Retired corpus rows** (`retired_at`, tombstones, redirects) must never be shown as search
results: keep every search path filtering out passages that are not `searchable`, retired, or
in a retired document (how, and the guards' limits: `services/api/AGENTS.md`).

**Any write that changes chunks' structure** (a migration, a repair, a restore) must call
`refresh_document_outline` for each document it touches and keep its `document_contents`
tree current; see `datapipeline/AGENTS.md`.

---

## 5. Search pipeline

- `rag/pipeline.py` owns the **SSE contract and DB side-effects only**; `rag/pipelines/runner.py`
  owns the **compute**; `rag/pipelines/registry.py` names the configurations. Production is
  `_PRODUCTION_PIPELINE` in `pipeline.py`. Changing a *step* in `rag/steps/` affects every
  configuration that uses it.
- **`rag/search_plan.py` resolves one validated `SearchPlan` before the pipeline runs.** It is
  the single place that normalizes collections and decides who picks the amount (§6).
- **The pipeline spans three LLM providers** (OpenAI, Anthropic, Cohere): do not assume
  Anthropic-only. Read `config.py` for the configurable models and the provider modules for
  fixed ones (the Cohere rerank model is a constant in `rag/steps/rerank_cohere.py`).
- Streaming order, signed in: `chunk` events as soon as ranking completes, then the search
  persists, then `done`, then explanations stream per chunk (`explanation_delta`).
  Explanations arriving after `done` is normal and the frontend depends on it. Guest
  (`routes/guest_search.py`): `chunk` events, then `results_ready` once the results are
  stored, then the explanations, then `done` once the search can be transferred to an
  account. Both clients decode the stream in `apps/web/src/lib/search-stream.ts`, which
  rejects unknown event types: add a new event or field there in the same change.

Retrieval, reranking, evaluation and their per-pipeline axes: `services/api/AGENTS.md`.

---

## 6. How many passages a search shows

**The site picks the amount; readers pick collections** (Carter, 26 Dec 2026). The web sends no
quota, so `SearchPlan.quota` is `None` (`site_chooses`). One model call rates the candidates
and a second picks up to 20 and orders them (`rag/steps/arrange.py`, Experiment 011): how to
choose is in its prompt, not in code limits. The candidates are what search found plus passages
a model names (`rag/steps/named_passages.py`, Experiment 017). **The list's order need not follow
`reranker_score`**, so never re-sort results by it or show it as a rank.

When the second call gives no usable list, `rag/steps/site_choice.py` stands in: up to 20
passages rated 0.60 or more, best first; at least 5 when that many pass the reranker's floor;
and one place for a selected collection that would otherwise be missing, if it has a passage
above that floor. No limit per work or per collection. Evidence: `docs/eval/experiment-011.md`
and `docs/eval/site-choice.md`.

A quota (`3, 4, 5, 10`) is still accepted, for pages loaded before the change and for
evaluation. **Quota 10 is "focused": it requires exactly one collection** and changes retrieval
shape. The invariant is enforced in one place, `resolve_search_plan()`: take
`SearchPlan.focused` rather than re-deriving it from a quota int. `user_preferences` keeps its
two quota columns and their constraints; nothing reads them to run a search. A genre, issuer
or work selection is not a collection.

---

## 7. Coding Standards

- Backend: FastAPI + Pydantic, structured logging, no secrets logged.
- API logs go to **stdout**, one JSON object per line (`app/logging_setup.py`). Railway labels
  anything on stderr an error, so add no handlers that write there.
- Frontend: TypeScript, HTTP calls centralized in `src/lib/api.ts`, no DB SDK in the frontend.
- Lint is zero errors, and leave no new warnings in files you touch: ESLint for the web,
  `ruff check services/api datapipeline scripts` for Python.
- `services/api/app` is type-checked by basedpyright against
  `services/api/.basedpyright/baseline.json`: CI fails only on new errors. When you fix some,
  run `basedpyright --writebaseline` in `services/api` and commit the smaller baseline.
- Python dependencies are locked. Edit `services/api/pyproject.toml` or
  `datapipeline/requirements.txt`, then run `scripts/lock_python_deps.sh` (needs uv) and commit
  the regenerated `requirements*.lock`; CI fails when a lock is out of date.
- `scripts/pip_audit.sh` audits both locks: in CI only when a PR changes a lock, where any
  finding blocks, and daily in `.github/workflows/audit.yml`. For a finding, upgrade the
  package, or, if it cannot apply, add its ID to the script's `IGNORE` with the reason.

---

## 8. Collections

- **Source of truth:** `services/api/app/rag/constants.py` (`VALID_COLLECTIONS`). The frontend
  mirror is `apps/web/src/lib/collections.ts`, which also translates old keys a browser may
  still hold (`LEGACY_COLLECTIONS`); the web never sends an old key.
- A collection in the web's `UNRELEASED_COLLECTIONS` (and in `constants.py`) is accepted by the API and labelled wherever a
  stored result names it, but not offered until its documents are published.
- **To add one:** update `constants.py`, sync `collections.ts`, add a
  `--color-collection-*` token in `globals.css` (both themes), register its build in
  `datapipeline/publication.py` (`SOURCE_ADAPTERS`, which `publish.py` offers), and add a
  migration extending `documents_collection_check` on `public.documents` and, when it exists,
  `staging.documents` (as 0049 does). Keep it in the web's `UNRELEASED_COLLECTIONS` until its documents
  are published; the release PR moves it into the web's `COLLECTIONS` and adds it to the
  collection list and count in the `/evaluate` prompt (`routes/evaluate.py`). The evaluation's
  `services/api/theoeval/suites/fresh_visitor.json` mirrors both lists (`unreleased`, then
  `collections`); tests on both sides fail until it does.

---

## Active work: corpus cleanup

Phase 5 of the corpus cleanup is under way; the publish thread runs batches one at a time.
Each live step needs its lock-file PR. It also needs Carter's approval when it runs, except
what the Decision log's standing entry "Publishing: windows, lock PRs and batches" already
approves (read it before a publish step). Start from the
"Start here" section of `docs/2026-09-28-corpus-cleanup-plan.md`; its Decision log is
settled, and work specifications are in `docs/corpus-cleanup/`.

---

## Agent skills

### Issue tracker

Issues and specifications are tracked in GitHub Issues for `carteratate/body-of-christ`. See `docs/agents/issue-tracker.md`.

### Triage labels

Use the default Matt Pocock triage labels. See `docs/agents/triage-labels.md`.

### Domain docs

Use the single-context documentation layout. See `docs/agents/domain.md`.
