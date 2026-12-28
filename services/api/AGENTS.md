# services/api: backend rules

Repo-wide invariants are in the root `CLAUDE.md`. This file covers what bites inside
`services/api`. The modules named here carry the full contract in their docstrings: read them
before changing the behaviour.

## Schema that may not be applied yet

The API deploys before and after a migration is applied, so a read or write of a new column
or table must keep today's behaviour without it. Once production has the migration, take the
fallback out: the reader outline (0037), contents tree (0040), `reader_access` (0041) and
`result_card_style` (0047) have none any more, and a document whose `reader_access` cannot be
read is refused (503), never opened. Corpus-cleanup objects go through `app/corpus_schema.py`
(`current()`, `run_with_fallback`); a search without the new object must send the SQL it sent
before. `CORPUS_READ_SCHEMA=staging` makes an in-process run read the staging schema; the
server refuses to start with anything but `public`. A staged search also needs Qdrant pointed
at the staged collection: see "Reading a staged corpus" in `datapipeline/README.md`.

## Corpus reads

- Search skips a passage that is not `searchable`, retired, or in a retired document. SQL
  filters on the columns. Qdrant filters on the payload's `searchable` only when the read
  collection has that boolean index (`qdrant_client.searchable_indexed`), because strict mode
  refuses a filter on an unindexed field. `steps/fetch_positions.py` drops vector candidates
  Postgres hides, so keep it filtering; when its lookup fails or is skipped, the Qdrant filter
  is the only guard (see its docstring).
- The reader answers an excerpt-only document with 403 `reader_restricted`
  (`app/reader_access.py`), a removed one with 410 and a tombstone, and a moved one with 404
  and a redirect (`app/corpus_lifecycle.py`). Saved searches and bookmarks keep pointing at
  retired rows and show the tombstone or redirect; reading progress lists only readable
  documents.
- An excerpt-only passage's `source_credit` is the rights holder's required line; for the
  Catechism it is the USCCB notice, verbatim.
- **Curated examples** (`curated_examples.json`, `routes/examples.py`) store no passage text:
  each passage is a chunk ID and document ID with the `reference` and `content_sha256` Carter
  approved. `GET /v1/examples/{slug}` drops a passage that is missing, retired, unsearchable,
  moved or no longer matches its hash, answers 404 below two passages and 503 when visibility
  cannot be checked. `documents._curated_example_document` lets anyone read a document an
  example names while it is `full`, following no redirect out of the example's documents.
  Swapping the example is a data-only change (plus `EXAMPLE_SLUGS` in the web's
  `lib/analytics.ts` for a new slug; a test keeps them equal). A changed passage needs Carter's
  review again.

## Search pipeline

- **A search without scopes must send master's exact Qdrant filter and SQL**
  (`tests/test_collection_scope.py`). Scopes exclude the complement of what was selected
  (`rag/collection_scope.py`), so a document without a genre or issuer is searched under
  every selection.
- The work filter (scopes by document ID) is on only for collections in
  `DOCUMENTS_BY_COLLECTION` (`constants.py`) and the web's `SCOPED_COLLECTIONS`
  (`apps/web/src/lib/collection-scopes.ts`); another collection turns it on with an entry in
  both.
- `GENRES_BY_COLLECTION` is a copy of `datapipeline/registry/genres.py`, kept equal by a test.
- Vector search has no minimum similarity: a 0.50 one hid passages readers should see, so the
  reranker's floors decide relevance (`docs/eval/experiment-015.md`, Carter, 28 Dec 2026).
- Production's seat rule, keyword-match mode, RRF `k`, Qdrant oversampling and models are
  per-pipeline settings on `RetrievalConfig` and `RerankConfig` (`rag/pipelines/`), so an
  evaluation arm can pin one. Defaults live in `config.py`.

## Evaluation

Compare pipelines with `scripts/run_eval_suite.py` (in-process, writes nothing to the
database). Its 80 questions live in `theoeval/suites/cases.jsonl`, and it searches what a
fresh visitor gets (`theoeval/suites/fresh_visitor.json`); `--collections legacy-5 --quota 4`
reproduces the benchmark from before #689. Pipelines with the same retrieval shape share one capture of the candidates
(`rag/compare/shared_runner.py`), each replays its own reranking, and `rag/compare/judge.py`
scores them. A new model or
setting to test is one new registry entry pinning it.

**`shared_runner.py` caches candidate pools by retrieval shape.** Every per-pipeline retrieval
setting (RRF `k`, keyword mode, oversampling and rescore, the HyDE models and sample) must be
part of that key: leave one out and two arms that differ only in it silently share a pool.
`hyde_cohere_luna_seats10t80_ftsminmatch_hydesample` is production with its own HyDE draw, the
noise floor any HyDE change must clear. Record cost against the model actually called.

**The evaluation platform (#686) is being built in `theoeval/`**, beside `app/` and outside the
image. Its records, run layout, spend policy and fakes are in `docs/eval/eval-platform-contracts.md`.
It is offline by default: a fake refuses a request its fixture lacks, and nothing runs paid
without a cap Carter authorized. Its fixture records are generated (`python -m
theoeval.fixture_build`), so edit `spec.json` and rebuild rather than editing them by hand.
Its stage tracing runs inside `rag/steps/` behind `trace.current()`, which is None in
production: a hook may record but never change what a step decides, and
`tests/test_theoeval_tracing.py` holds traced and untraced runs to master's golden runs.
`runner.run`'s `retrieved` / `on_retrieved` (capture and replay of one search's retrieval)
are for `theoeval/live.py` only; live search passes neither.
`PipelineConfig.citation` and `rerank.run`'s `citations` hook are evaluation only
(#728, `rag/steps/citation_retrieval.py`): None in every `PIPELINES` entry, so production
takes none of their branches. `theoeval/citation_source.py` runs them on eval2a's proposer and
resolver through `live.run_live(citations=)`; nothing passes a live proposer port yet.

## Named passages

While a search without a quota runs, GPT-6.1 Terra names passages it knows, and those the
library holds join what the first ranking call rates, past Cohere (`rag/steps/named_passages.py`,
`PipelineConfig.naming`, Experiment 017). It may only add: late, failed or not yet loaded, the
search goes on without names and records a recovery, never a degradation. The prompt equals the
tested one (`tests/test_named_passages.py`), so changing it needs a new test first; a new
collection needs its line in `named_prompt.HOLDS`. The table of places is held in memory (about
100 MB) and reread after a publish. A replay (`runner.run(retrieved=)`) names nothing, and an
in-process run must call `named_passages.load()` first.

## The amount shown, and focused search

A search without a quota (every new one, root §6) runs `rag/steps/arrange.py` after dedup
instead of the collection guarantee and the quota cap, and dedup merges near-duplicates only.
`PipelineConfig.two_calls` turns it on and pins both calls' settings; the listwise call then
rates with `arrange.rating_prompt`, not `listwise.system_prompt`. Both prompts equal the ones
Experiment 011 tested (`tests/test_arrange.py`), so changing one needs a new test first. A
failed second call is recorded under stage `arrange` and leaves the reader's outcome alone.

`rag/steps/site_choice.py` is the fallback. Its 0.60 cut-off reads the ranking model's scale, so it is skipped for a passage that kept a
Cohere or RRF score because that model failed. `search_costs.quota` stores 0 for such a search.
`theoeval` and `run_eval_suite.py` still replay a fixed quota: they do not measure what readers
get until they learn `quota=None`.

The rest of this section is about a request that still sends a quota.

`rag/search_plan.py` validates a focused plan and sets its budgets: one collection, a terminal
candidate budget of 25, and 4 passages per source instead of 2, where a source is the reader
chapter for the chapter-keyed collections (`rag/dedup.py`, `source_key`). `rag/steps/dedup.py`
carries that cap and is imported in `runner.py`'s parenthesized import block.

The runner changes focused retrieval too (`rag/pipelines/runner.py`): a focused Bible search
uses every HyDE genre, as does a search of the Bible alone without a quota.

`SearchPlanError.code` is stable and routes translate it: `no_valid_collections` is 400,
every other code 422 (the guest route answers 422 for all).

`delivery_outcome` (`complete | underfilled | minimum_floor`) is sent in every `done` event,
but persisted in `searches.filters` only when quota is 10 or absent. On a restore its absence means "not
applicable" for a standard search, and "not recorded" for a focused one (an older search, or
a guest search claimed into an account; the web's `historicalOutcomeUnknown`); neither is a
failure.

## Logging

The app configures stdout JSON logging when it is imported (root §7). Production's
single-process `uvicorn` command is what keeps every line there: with `--workers` or
`--reload`, uvicorn's supervisor never imports the app and logs to stderr, which Railway
labels an error.
