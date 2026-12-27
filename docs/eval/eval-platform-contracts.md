# Evaluation platform: shared contracts (step 0)

Map issue #686, step 0 issue #687. The code is `services/api/theoeval/`. It is offline
tooling: the API image copies only `app/`, so none of this is deployed.

## Records

`theoeval/records.py` defines eight record types. Each has a schema version `v`, and a
record from another version is refused on load. Each record is frozen and refuses unknown
fields. A record read from disk must carry `v`; only constructing one in code stamps the
current version.

| Record | What it holds |
|---|---|
| `Case` | A question, how it is searched, and its scoring `profile` (`open`, `exact_lookup` or `gap`). When `collections`, `quota` or `scopes` is left `None`, the run resolves the production default. `focused` follows from quota 10, which requires exactly one collection |
| `Manifest` | A run's identity and everything that decides whether two runs are comparable, including its `ArmConfig`s. A `paid` run also records its cap and who authorized it |
| `Attempt` | One case under one arm and repetition. A retry is a new attempt with a parent. It keeps the runner's terminal facts (`outcome`, `collection_outcomes`, `delivery_outcome`, and quality, latency and cost eligibility as separate flags) and the `displayed_set_hash` that set judgments join on |
| `Passage` | A passage's identity and facts at one corpus version. It holds a content hash, never the text |
| `StageEvent` | What one stage did to one passage. The decision is one of: `kept` (with a rank); `added` (put in by a later stage, such as the collection guarantee, with a reason); `dropped` (with a reason); `merged` (into another passage); `not_selected` (an opaque model omission, with no invented reason); or `attached` (context shown with a card, with its `relation`). `stage_id` and `parent_stage_ids` link stage instances, so fusion names every path it read. `path_label` tells apart the lists within one family (`hyde`, `hyde_1`) |
| `ProviderSpan` | One provider call: monotonic times, retries, usage, and a `billing` of `fake`, `subscription` or `paid`. Only a `paid` span carries dollars |
| `Judgment` | One judge output, with the grades its task needs. `status` keeps valid, invalid, uncertain, unjudgeable and abstained outputs apart, and only a valid one has grades. `context_variant` says whether the judge saw the raw candidate or the displayed card. A set judgment carries per-card `contributions`. A preference judgment names both sets and whether the sides were swapped. `backend: synthetic` marks a grade no model produced |
| `Score` | A derived score. It can be recomputed from judgments and is never the source of truth. An `interval` is paired against `baseline_arm_id`: scoring a run against a frozen pool stores it on each arm's aggregate against the run's last arm (the Quality view's default baseline), computed over the stored scores with the view's method and settings (95%, whole families redrawn, the same draws and seed) |

Hashes that join records are built only by `theoeval/hashing.py`, and each one carries
`RECIPE_VERSION`. The three recipes:
- **A passage as judged:** its text, its judge-visible facts (attribution, voice, date,
  genre) and any attached context.
- **An ordered displayed set:** built from each card's subject hash.
- **A judge request:** the subject, its context variant, the rubric, the model and the effort.

A corrected attribution or a changed text therefore never reuses an old grade.

An attempt is appended as `running` when it starts and again when it ends. Readers use
`artifacts.latest_attempts`. A run appends one `Passage` record per passage and corpus
version, so a writer skips a passage the run already recorded.

A record from another schema version raises `SchemaVersionError`, which is distinct from
the error for a damaged file.

Stage names come from one list, `records.STAGES`, which `StageEvent` and `ProviderSpan`
both check against. A span's `stage_id` names the stage instance it served, so cost and
latency join the trace. A new stage is added to that list.

`ArmConfig` covers the plan's eight architecture arms: `hyde`, `dedicated_rerank` and
`listwise_rerank`, so `code` runs from `000` to `111`. A `pipeline` field can pin a
registry entry, such as production as its own control arm.

## Run directories

`theoeval/artifacts.py` lays out a run like this:

```
$THEOEVAL_HOME/runs/<run_id>/        default ~/.local/share/theoeval; refused inside Git
    manifest.json                    written once, atomically; a run id is never reused
    cases.jsonl  attempts.jsonl  passages.jsonl  stage_events.jsonl  provider_spans.jsonl  judgments.jsonl
                                     append-only, one validated record per line, fsynced;
                                     cases.jsonl (2D) holds each case as the run read it
    derived/<name>.jsonl             recomputable outputs (scores per profile), replaced atomically
    tables/                          Parquet exports queried with DuckDB (theoeval/export.py), replaced whole
```

A final line with no newline was left by a crash mid-write. A read skips it and reports
it, and the next append cuts it off before writing, so a resumed run stays readable. A bad
line anywhere else raises.

## Spending policy

`theoeval/policy.py` defines three run modes:

- **`offline`** (the default) allows only fakes.
- **`subscription`** adds the Claude Code subscription judge, and never a paid provider.
- **`paid`** needs a positive cap and the name of whoever authorized it. Before each paid
  request it reserves that request's worst-case cost, then settles the actual cost afterwards.

`SpendPolicy.from_manifest(manifest, attempts)` rebuilds the policy for a resumed run. It
carries over what the run's attempts already spent. A paid attempt is appended twice: once
with its reservation before dispatch, and again when settled. Only its last record counts. It refuses to start while an attempt
still holds an open reservation, because that request's real cost is unknown.

The plan authorizes no amount, so nothing runs in `paid` today.

## Fakes

`theoeval/fakes.py` has one fake for each provider:

- keyword search;
- Qdrant, for both the query path and the HyDE path;
- HyDE;
- embeddings;
- Cohere;
- the listwise model;
- the judge.

Each fake checks the spend policy, records a fake span, and returns only what the fixture
recorded. Asked anything the fixture doesn't hold, it raises `NotInFixture`. None of them
imports a client library or opens a socket.

These fakes read the fixture, keyed on the question. They don't take the runner's step
signatures (vectors, scopes, `RetrievalPath`s), so step 2B (#690) owns the fakes shaped to
those ports.

## The prayer fixture

`theoeval/fixtures/prayer/` holds the fixture's files:

- `spec.json` is written by hand. It holds the case, two arms (`a111`, the production
  shape, and `a110`, with no listwise step), the three retrieval lists, the Cohere scores,
  the listwise choice, the timings and the grades. **All of it is synthetic.**
- `passages.jsonl` and `texts.jsonl` hold twelve real passages, all from public-domain
  documents with full reader access. They are the curated example's passages without the
  excerpt-only Compendium, plus six found by keyword search. They come from a read-only
  query of the corpus on 20 Dec 2026.
- `stage_events.jsonl`, `attempts.jsonl`, `provider_spans.jsonl` and `judgments.jsonl` are
  generated from the spec:

  ```
  cd services/api && .venv/bin/python -m theoeval.fixture_build prayer
  ```

  A test fails if the committed files differ from what the spec builds.

`theoeval.fixture.load_fixture("prayer")` validates every record and the links between
them, and offers `displayed(attempt)`, `text(passage)` and `passage_grade(passage)`;
`scoring_run.lost_at` names the stage that lost each passage. One example: in both arms the
per-collection trim cuts Augustine's commentary on the Sermon on the Mount, which is graded 4.

The fixture's fusion is simpler than production's. It fuses global lists and sums votes;
production fuses each collection separately, with one best vote per family. Its stages
show the record shapes, not production's exact arithmetic.

The tests are in `services/api/tests/test_theoeval_contracts.py`. They run with the
network blocked and provider credentials removed.

## Step 1: the vertical slice (#688)

```
cd services/api
.venv/bin/python -m theoeval sample      # run, score and export the prayer fixture's two arms
.venv/bin/python -m theoeval dashboard   # read API + apps/eval-dashboard at http://localhost:3100
```

- `theoeval/sample.py` runs a fixture's arms through `fixture_build.trace` with every answer
  from a fake (`FakeProviders`), so each call passes the offline spend policy. It refuses to
  write a run unless the stages each arm called are exactly the ones the spec times: a
  disabled stage makes no call. `fixture_build.build` uses the same `trace` with
  `SpecProviders`, so the committed fixture and a sample run cannot drift.
- `theoeval/scoring_run.py` joins traces and judgments into `scoring.score_open`: a passage's
  grade is the median (low) of its valid raw-context judgments; the pool is every live passage
  an eligible event of a completed, quality-eligible attempt of the case saw, across arms,
  without attached context; an attempt that failed, is not quality-eligible or shows an
  unjudged card is excluded with its reason, never scored, and one whose pool holds nothing
  relevant is flagged for gap analysis. It writes one `Score` per (arm, case) and one per arm,
  averaged over the cases every arm scored (`missing` counts the rest), into
  `derived/scores-<profile>.jsonl`. `pool_version` is `unfrozen:<hash>` until 2C/2D freeze pools.
- `theoeval/export.py` writes one Parquet file per record type, typed from the schema (nested
  values as JSON text, dollars as DECIMAL(38,12)), plus `export.json`. `attempts` holds each
  attempt's last record. DuckDB runs with extension downloads off.
- `theoeval/readapi.py` is the read-only API (GET only, 127.0.0.1, run ids checked against the
  runs root). `/explore` rescores under a profile from the query string with the same code and
  writes nothing. Passage text comes only from the committed fixtures' `texts.jsonl`.
- The dashboard is `apps/eval-dashboard/` (its README covers what it shows). `dashboard` builds
  and serves it, because `next dev` asks registry.npmjs.org for a newer Next whenever a
  browser connects; `--dev` is for working on it, localhost only. CI's `eval-dashboard` job
  lints, typechecks, tests and builds it.
- A lost passage is shown at the first cut after which it was never kept or added again, so a
  passage one retrieval path dropped and another kept is lost where it finally went.

## Suites, scenarios and plans (step 2A)

Map issue #686, step 2A issue #689. The code is `theoeval/suites/`; `python -m
theoeval.suites validate` checks it and `python -m theoeval plan --suite smoke-10`
prints a dry-run plan. Both call nothing.

- **Cases.** `cases.jsonl` holds `legacy-000` to `legacy-079`, `run_eval_suite.py`'s
  questions with their text, index, category and rationale unchanged (a test pins the
  runner's old query hash). `new_cases.jsonl` holds the 20 new cases for the plan's ten
  gaps, two each (`new-001` to `new-020`, tagged `gap:<name>`), with Carter's amendments
  of 20 Dec 2026 (PR #700). full-100 `requires` it. `diagnostics.jsonl` holds, outside the
  100, the prayer example and the correctly spelled controls for the two misspelled cases
  (`diag-spelling-015`, `-016`: only the misspellings corrected, same family). It also holds
  the nine known retrieval failures from the RF list (`kf-*`, tagged `known-failure`, gap
  G21), which the `known-failures` manifest selects (approved by Carter, 20 Dec 2026).
- **Assertions.** `includes_each_work` names a work the displayed cards should include; a
  miss is listed in Quality's `requested_works_missing`, and other sources are never
  penalized (it is not a promotion block). Carter's ruling on #745
  (20 Dec 2026): it is a diagnostic only. It never lowers Q or adds a block, never reaches a
  judge, and is never shown as a retrieval failure (`tests/test_theoeval_expected_works.py`). `within_scope` is for a scoped search's
  collections, documents and works by ID, never a title. No evaluation-only field
  (rationale, intent, category, tags, difficulty, assertions, family) reaches a judge: the
  prompt carries the question alone (`test_no_evaluation_only_field_reaches_a_judge`).
- **Suites.** `manifests/` names smoke-10 ⊂ development-30 ⊂ full-100 and legacy-80 ⊂
  full-100, by explicit IDs or a selection by tags and profiles. A suite outside its
  declared parent does not load.
- **Fresh-visitor defaults.** `fresh_visitor.json` records the search a guest's first
  search sends: all nine collections in the web's order, quota 3. A web test checks it
  against the web's request and `defaults.fresh_visitor()` against the API (guest route
  quota, `resolve_search_plan`, `VALID_COLLECTIONS`), so a new collection fails both until
  the file lists it (under `unreleased` until its release). A signed-in user without saved preferences gets quota 4.
- **Scenarios.** `scenarios.json`: fresh visitor, quotas 3, 4 and 5, focused search, and
  the work, issuer and genre filters. A run measures one scenario (`Manifest.scope`), so
  scenarios are never averaged together. Every resolved search passes through
  `resolve_search_plan`, so a scenario the API would refuse fails at plan time.
- **Plans.** `plan.build_plan` crosses a suite, one scenario, the arms and repetitions into
  one item per attempt, in a seeded order with arms interleaved per case. Equal inputs
  give equal items and `plan_hash`, which the run records in `Manifest.scope`. Arms with
  one retrieval shape share a capture per case and repetition. A registry arm takes its
  pipeline's whole `RetrievalConfig`.
- **Display order.** The web shows one list in the order the stream sends `chunk` events.
  The per-collection toggles only hide cards, so scoring uses the runner's final order.
- **Fingerprints.** `fingerprints.STAGE_INPUTS` fixes each cacheable stage's inputs
  (retrieval, rerank, listwise, postprocess, judgment, score). A missing or undeclared
  input is refused. Stages chain through `parent`, so a republish invalidates retrieval
  and what follows, and a scoring weight invalidates only scores. A judgment is keyed on
  `hashing.request_hash`. Stochastic stages take `draw`, the repetition, so a fresh
  repetition never reads the first draw. `cache.StageCache` stores results by
  fingerprint outside Git, written once.
- **Recovery.** `recovery.recover(plan, attempts)` sorts each item into done, to run,
  orphaned (`running` with nothing reserved: close it as `abandoned`/`interrupted`, then
  retry with it as parent), blocked (an open paid reservation) or exhausted.
  `check_resume` refuses a run recorded under another plan. It assumes one process
  writes the run at a time.

## Tracing the real runner (step 2B)

`runner.run(..., trace=StageTrace())` records what each narrowing did to each passage
(`app/rag/pipelines/trace.py`); `theoeval/trace_adapter.py` turns the trace into
`StageEvent`s (`stage_events`) and a row per stage instance (`stage_summaries`, which
also carries what no passage can: HyDE's vector count, a failed path). Production passes
no trace, and a run with one decides exactly what a run without one decides:
`tests/test_theoeval_tracing.py` holds both to runs recorded from master's runner.

| Stage | Per | Drops (reason) or other decision |
|---|---|---|
| `hyde` | collection | names no passage; `info.vectors` |
| `retrieve:hyde`, `retrieve:query`, `retrieve:fts` | path (`path_label` `hyde`, `hyde_1`, ...) | ranked list; a failed path has `info.failed` |
| `fuse` | collection | `fusion_cutoff` (`cutoff` = RRF top-n) |
| `eligibility` | collection | `not_in_corpus`, `not_searchable` (`eligible` false) |
| `collection_trim` | collection | `cohere_max_pool` (`cohere_unit_budget` before Rerank 5) (`cutoff` = documents sent) |
| `cohere` | collection | reorders; on failure `info.fallback` and `rrf_fallback` scores |
| `seat_trim` | collection | `below_keep_floor`, `beyond_seats`, `global_cap` |
| `listwise` | run | reorders; an omitted card would be `not_selected`; `info.fallback` when the upstream order stood |
| `dedup` | run | `below_include_floor`; a near-duplicate is `merged` into the survivor of its pairs |
| `source_cap` | run | `per_source_cap` (`source_cap` = allowance) |
| `collection_guarantee`, `min_floor` | run | `added` with a reason; `min_floor` records only its picks, not the whole list it read |
| `quota_cap` | run | `quota_cap` (`cutoff` = quota) |
| `attach_context` | card | `attached`, with `attached_to` and `relation` |
| `display` | run | the results in order |

The listwise model scores every card it is given, so no stage emits `not_selected`
today; a low score is dropped at `dedup` under the include floor. Raw scores (G10):
- A vector list's events carry Qdrant's similarity (`score_source` `qdrant_similarity`).
  `_search_vector` collects it only while a trace is active; production's call and rows
  are master's.
- Fusion and every stage after it carry RRF's or the reranker's score.
- Keyword-search events carry ranks only. Reading `ts_rank` would change the SQL
  production sends.

A recorder hook that raises is noted in `StageTrace.errors` without touching the run.

`theoeval/ports.py` fakes the runner's ports at their lowest seams and logs every call,
which is how a test shows that a disabled stage made none. `tests/runner_scenarios.py`
holds the fixed scenarios (ties, failures, partial results, focused search); regenerate
the golden file only from master's runner, as its `__main__` says.

**Fastlane arms.** `registry.FASTLANE_ARMS` holds `000` to `111` (HyDE, Cohere,
listwise) and `registry.FASTLANE_CONTROL` pins production; `fastlane_arm(code)` reads
either. They are not in `PIPELINES`, so nothing outside evaluation can name them. All run
keyword search in `min_match` mode with production's other settings. Without Cohere an
arm uses `FastlaneRerankConfig`: `x00` returns the fused candidates in RRF order
(contract `rrf-order-v1`), and `x01` seats each collection's first
`TerminalSeats(10, 80, 25)` in RRF order, with no score floor, for the listwise call.
`111` equals the control apart from its name, and runs identically on the fakes.

**The offline acceptance run** (`theoeval/fastlane.py`, `run_fastlane`; eval2a's step 3 CLI
calls it as `python -m theoeval run --fixture prayer --fastlane`) runs all eight arms and the control
through the real runner on the prayer fixture's ports, checks that every arm completes
without degrading, that a disabled stage made no call and traced no stage, and that `f111`
decided what the control decided (results, flags, calls, every traced decision), and
only then writes a normal run (attempts, passages, traced stage events, fake spans, the
fixture's synthetic passage grades, empty score records, Parquet tables) for the read API and the
dashboard. What the fixture does not record (per-collection lists, unscored Cohere
passages, listwise scores) is derived as its docstring says. No set judgments exist for
these arms, so the run carries no scores: it shows traces, losses and calls. Its times
come from a fake clock (1 ms a call), so no attempt is latency-eligible.

## Metrics, bootstrap and views (step 2D)

Modules in `services/api/theoeval/`; each figure carries its version.

- **`metrics.py`** (`metrics-v1`): diagnostics beside Q (strong precision, weak burden,
  first strong rank, reciprocal rank, hit@1/3/5/10, known recall); the `exact-v1` profile
  for exact lookups (success 0.5, rank 0.3, citation 0.2, references matched after
  normalising dashes and accents); the gap report; promotion blocks (attribution, voice,
  citation, access, rights, scope), which stop promotion whatever Q says.
- **Only open questions are scored by Q.** `score_run(..., cases=)` excludes the others
  with the reason "{kind} case: not scored by Q (it has its own profile)". Runs now store
  their cases in `cases.jsonl` (append-only).
- **`transitions.py`**: per stage, survival by grade, low grades removed, and selection
  efficiency: gain kept ÷ the best gain reachable from the same input under the same
  per-collection limits (gain 2^g − 1); also the keep-incoming-top-k bypass, the
  unconstrained best and the cap cost. Each lost strong passage is paired with what was
  kept in its place. Each figure is averaged over a question's own instances of the stage (one per collection for a per-collection stage), then macro-averaged over questions where defined; per-collection stages also get per-collection figures. `dedup` and `source_cap` are labelled approximate: their best reachable gain ignores near-duplicate pairs and the per-source allowance (`transitions-v2`).
- **`bootstrap.py`**: a seeded paired bootstrap that resamples whole question families.
  Verdict "candidate better" / "baseline better" only when the interval clears the tie
  margin (0.5 points); otherwise "inconclusive" or "tie".
- **`views.py`**: the six views' data, served at `GET /api/runs/{run}/views/{name}` with
  the profile and baseline as query parameters. Every number is a figure object: value,
  numerator, denominator, scope, version, exclusions, contributing record ids. A latency
  waterfall's critical path follows the chain of waits; parallel spans are never summed.
- **`synthetic.py`**: a seeded all-arm run for the dashboard and tests, never a result.

Known formula behaviour: nDCG's gain for grade 1 is 1, so a trailing grade-1 card raises R
slightly. The negative controls use grade-0 junk; a test pins the grade-1 behaviour.

## Operator commands and the forecast (step 3)

Step 3 issue #693. `theoeval/cli_ops.py` adds `validate`, `plan`, `run`, `judge`, `compare`
and `losses` to `python -m theoeval`, beside step 1's `sample`, `export`, `serve` and
`dashboard`. `theoeval/forecast.py` prices a plan at the pinned production rates, giving an
expected figure, a worst-case bound for one pass, and that bound times the most attempts
per item, with each shared retrieval capture charged once per item. A model with no pinned price makes the forecast unbounded. `tests/test_theoeval_offline.py`
proves the commands make no live call. The runbook is `docs/eval/runbook.md`.

`theoeval score --run RUN [--pool NAME --pool-version K --rubric R]` rescores a run's open
questions against a written pool version (`scoring_run.FrozenPool`: the version's entries,
keyed by subject so exact equivalents are one, live and eligible as this run recorded them,
graded by `judge.pools.PoolGrades`). Grades come from the judgments of every run under the
home whose passage jobs judged that pool, completed tries only; the pool, version and rubric
default to the only ones those jobs used. Every Score then names `<name>/v<k>+<digest>`, the
digest covering the judgments counted, so `compare` pairs only runs graded from the same
version and judgments. An attempt that displayed a passage the version does not hold is
excluded until a new version takes it in. Without a frozen pool, scores keep the run-local
`unfrozen:<hash>` pool. The dashboard's views still score against the run-local pool; once a
run is rescored, `compare` and its derived scores are the frozen figures.

## Judging in the dashboard

`theoeval/judgeview.py` (`judgeview-v1`) reads, never writes: a run's `judge_jobs.jsonl`,
`judge_events.jsonl`, `judge_preflight.json` and (when the queue writes it)
`judge_queue.json`; every `$THEOEVAL_HOME/pools/<name>/v<k>.json`; and the run's
`derived/calibration_agreement.json` and `forecast.md`. It never imports
`theoeval.calibration`: the report is read by its keys (`version`, `validity`,
`passage_repeat`, `passage_vs_single`, `histograms`, `spread`, `set_repeat`, `set_order`,
`preference_repeat`, `side_reversals`, `side_pairs`, `preference_counts`,
`reversal_rate`; agreement tables are `n`, `exact`, `within_one`, `severe`, `kappa`).
Unknown keys are shown by name; a missing `reversal_rate` is computed from its counts.
Without `judge_queue.json` the retry cap is unknown, and "out of tries" is an estimate at
the queue's default, labelled as one. Pool coverage counts only the run's completed tries.

## The paid live run (step 4b, code path only)

`theoeval/live.py` builds the path #695's experiments will take. **Nothing has run it**,
and nothing may run it without a cap Carter approves. `approval(plan, cap_usd=)` is the
sheet for that approval: the dry run, eval2a's forecast, the worst case with re-attempts,
the manifest the run would record, and `can_start` with its refusals.
`run_live(plan, cap_usd=, authorized_by=, run_id=)` runs the plan through the real runner,
tracing on, against production's providers. eval2a's CLI calls both
(`plan ... --approval`, `run ... --paid`).

- **Spend.** Every paid call goes through one of four seams: `embed.run`, `hyde_s25.run`,
  `rerank_cohere._rerank_one_collection` and `listwise.rerank_pool`.
  - Each call is checked and reserved at its worst case first, from eval2a's forecast with
    every retry billed: `worst_usd / requests_max` per call for embedding, Cohere and
    listwise. The one HyDE call per search holds HyDE's whole stage, the genre pick and the
    HyDE passages' embeddings.
  - It is then settled at the cost the tracker recorded. A call that failed, degraded or
    used an unpriced model settles at its full reservation.
  - Each attempt is appended `running`, holding its item's whole worst case, before its
    first call, and appended again when it is settled.
- **Refusals.** These happen before any call:
  - no cap or no authorizer;
  - an unbounded forecast;
  - a cap that, less what is already spent, does not cover the next search's worst case
    (`start_needs_usd`). A cap below the whole plan's worst case is allowed: the run
    stops cleanly at the cap, exports what it bought, and says how far it got
    (`cap_covers`). Every HTTP request a paid call sends is counted at the transport: a
    retry inside the call settles it at its whole reservation, and a request beyond those
    the reservation was priced for reserves the call's worst case again or is never sent.
    A call costing more than its reservation raises `WorstCaseExceeded`, reported apart
    from an ordinary stop at the cap;
  - a plan with no `capture_inputs`;
  - a resume under another plan, cap or authorizer, or with an open reservation.
- **The cap.** Before each item, an item the remaining cap cannot cover is not started,
  and the run raises `BudgetExhausted`. A call that costs more than its reservation is
  recorded; that attempt buys nothing more, and the run stops when it ends. A stopped
  attempt is recorded `abandoned` (reason `budget_exhausted`), so it never counts toward
  recovery's failure limit. Either way the run stays resumable, and a resume counts
  what was already spent.
- **Captures.** `runner.run(retrieved=, on_retrieved=)` (evaluation only) captures one
  search's retrieval and replays it, so the rest of the run is production's path either
  way. The first arm that needs a capture buys it and stores it in `StageCache` under the
  plan's `capture_key`. Every later arm sharing the retrieval shape, and every resume,
  replays it and buys nothing. A capture that recorded a degradation is not cached. A
  replaying attempt is not latency- or cost-eligible: it skipped retrieval's wall clock,
  and its retrieval spend sits with the arm that bought the capture.
- **Shared work counted once (gap O5).** Each paid span records `standalone_cost_usd`
  equal to `cost_usd`. A cached capture also stores the spans that bought it (key
  `theoeval_bought_spans` in its `retrieval` entry, with the buying run in
  `theoeval_bought_run`). A replaying attempt, even one that fails later, writes them as
  its own shared copies: `cache_hit` true, `cost_usd` 0, the same usage and
  `standalone_cost_usd`, and no time of their own. `parent_span_id` is the paid span's id
  when this run bought it, else `<run>/<span id>`.

  The Cost view counts a call once in its stage and provider totals: the paid span, or,
  when that span is not among the view's (an earlier run, a cohort without the buyer),
  the first copy of it. `reused` counts the other copies. Each setup's estimate includes
  the retrieval it reused (`shared`, figure `cost_shared`), as if it ran alone. Money
  spent counts only paid calls. Latency views leave the copies out, and so does the
  overview's call count. A cached span that no longer validates is skipped with a
  warning, never stopping the run. A capture cached before this change has no spans to
  copy.
- **Records.** A run records:
  - attempts with `spend_usd`;
  - paid `ProviderSpan`s with their dollars;
  - traced `StageEvent`s, including a replayed capture's retrieval stages;
  - `Passage` facts from the candidates, with access read from `documents.reader_access`
    (a document it cannot read counts as excerpt-only).
  - every recorded passage's text in the run's own `texts.jsonl` (`{"content_sha256",
    "content"}` per line, ASCII-escaped, each hash once), written before the records that
    name it. That is what calibration's sources and the read API read. Like the records,
    a half-written last line is cut on the next open and skipped by readers. It stays in
    the run folder, local.

  Whatever ends an attempt (a crash included), its spans and a settled record are
  written, so no dollar goes unrecorded and the run stays resumable. Judging is a
  separate step.

## Text and attached context in the dashboard

The read API resolves passage text locally by exact hash: the run's own `texts.jsonl`
first (`{"content_sha256", "content"}` per line, the shape calibration writes), then the
committed fixtures'. A line whose text does not match its hash is never used. Text is shown
only for a `live` passage; an excerpt-only passage shows its whole stored passage and says
so. Anything withheld carries `text_withheld`, the reason. Lifecycle and access are the
passage's as the run recorded them: offline, a passage retired after the run still shows.
Each displayed card lists its `attached` context (stage `attach_context`, decision
`attached`) under the same text rules. `relation` names what the card is, as the runner's
`stitch.attachment_relation` sets it: `answered_by` (the card is an objection; the parts
are the article's answer, shown below it) or `answers` (the card is a reply; the part is
the objection it answers, shown above it). Scoring already leaves attached context out of
the pool.

## Scoring's acceptance checks (G4, G27)

- **Preferences.** `tests/test_theoeval_scoring.py` asserts the plan's intended winner for
  A, B, B reordered, C and D. position-v1 gives every one. original-v1 misses only B, by
  0.23 points, as the plan says it would.
- **Winner sensitivity.** `theoeval/sensitivity.py` reports it: every one-step
  perturbation of either side (an adjacent swap, an appended junk card, the last card
  dropped, or one grade moved by one), the share that flips the winner, and the share
  among layout changes alone. Layout changes keep the pair's pool; a grade change
  rebuilds it. Set grades stay fixed. The report for the plan's cases is pinned as a
  regression detector:
  - B under original-v1 and C under both profiles are fragile: half of all layout
    changes flip them.
  - position-v1 makes B robust to layout. A, B reordered and D never flip on layout.
  - **C is a finding.** The plan calls it a "decisive right", but with its mock set
    grades it wins by 2.9 points, and an added or dropped card flips it. The plan's next
    step for that is to test discounting redundant yield before altering weights.
  - On 300 seeded unseen pairs, layout flips fall as the margin widens. Below one point
    more than 20% flip; at six points or more fewer than 2% do.
- **Not tested here.** "Requested author scope" and whether two witnesses are really
  independent are the set judge's calls. Scoring's part is tested: two distinct passages
  both earn yield, and a repeated one earns once.
- **Fastlane rules.** `tests/test_theoeval_fastlane_rules.py` runs all eight Fastlane arms
  and the control, in a standard and a focused search. In every arm:
  - a passage Postgres hides or lacks is never shown or attached, and the trace says why;
  - voice and role survive reranking;
  - a displayed objection carries its answer;
  - the per-source cap (per work, and per chapter in a focused search), the quota and the
    cosine-duplicate check hold. Each binds in the fixture, so the tests fail when the
    rule does.

## Path-subset arms (#695 experiment 3)

`registry.PATH_ARMS` holds the seven non-empty subsets of production's three retrieval
paths, named by bits for direct vector, HyDE and keyword: `paths_100` is direct vector
alone, and `paths_111` is all three. Plans name them as `paths_<bits>`. Each arm is the
pinned control (`FASTLANE_CONTROL`) except for its paths:
- **Same depth.** Its per-path depth is pinned at the control's three-path value, so
  removing a path never also deepens the others. `paths_111` therefore searches and
  ranks exactly as the control does, which a test checks. Its pinned depth is part of
  its retrieval shape, though, so a plan holding both captures each once. The depth is
  fixed when the registry loads, from that moment's settings.
- **The switch.** The direct-vector path is the new `RetrievalConfig.query` (default on).
  With it off the question is not embedded, and `retrieve_vector.run` gets
  `query_path=False`. Production never sets it, and its calls are master's.
- **Not yet.** Budget sweeps (experiment 5) and native budgets for the arms without
  Cohere (C8) wait for Carter's choice of budgets.

## Citation-directed retrieval arms (#728, evaluation only)

A model proposes references, a deterministic resolver (eval2a's) maps each one to corpus
passages, and those passages join the search. The code is in
`app/rag/steps/citation_retrieval.py`; the arms are `registry.CITATION_ARMS`, resolved by
`citation_arm` (`cite_...`) and `plan.registry_pipeline`, never in `PIPELINES`. Every arm
is production's control except for its `PipelineConfig.citation`.

- **Configuration 1** (`cite_alone_<none|cohere|llm|both>`): the citations are the only
  candidates and nothing is retrieved. The four downstream choices are the Fastlane
  arms' rerank configurations.
- **2a** (`cite_rrf`): the citation list votes in fusion as one more family, applied to
  the fused pool, so a replayed retrieval capture serves it. Two edge differences from
  fusing all four paths at once: a path's top-three passage inside `top_n` is not known
  to be protected, and a cited passage RRF had cut re-enters with its citation vote alone.
- **2b** (`cite_cohere_<expand|sub>`): with `expand`, one more Cohere call scores the
  citation passages Cohere had not seen, and existing scores stand. Its own cost and time
  are in `citation_inject`'s `info.incremental`. With `sub`, they lead each collection's
  list, cut to the number of documents Cohere would have read from the fused list alone,
  so they displace that tail (`info.displaced`): the same number of documents read.
- **2c** (`cite_seats_<expand|sub>`): reserved seats in the listwise pool past Cohere's
  cut. With `expand`, they are added; with `sub`, they replace the lowest-scored seats one
  for one, never a collection's only seat.

`c<cap>` (default 25 for configuration 1, 8 otherwise) is the most citation passages a
search admits, in citation order. The name's last two parts are the catalogue level
(`A0`/`A1`/`A2`) and the proposer model.

**Guards.** A passage is admitted only if:
- the resolver calls it eligible;
- its collection is one the search covers;
- the search's genre, issuer and work scopes do not exclude it. A row must carry
  `genre`/`issuer` when the search excludes either; otherwise it is `scope_unchecked`.
  A known None is never excluded, as in search;
- `fetch_positions` finds it visible, the same check every vector candidate passes. On a
  schema before 0042 that check is only "the row exists".

When the lookup does not run, every citation passage is dropped
(`visibility_unchecked`), since no Qdrant filter stands behind them. An orphan drops only
itself. The cap then takes the first `cap` passages that passed every guard.
Excerpt-only documents stay eligible, as in search.

**Port.** `CitationSource.retrieve(query, collections=, config=, cost_tracker=)` returns
`CitationRetrieval`. Each `CitationRecord` mirrors eval2a's `Resolution`: `passage_ids` in
reading order, `ineligible` with its reasons, and `collections`. It is set for a run with
`citation_retrieval.use_source`. Without a source a citation arm fails at its `citations`
stage. Offline runs use `theoeval.citations.FakeCitationSource`.

**Trace.**
- The `citations` stage lists the admitted passages. Its `info` holds:
  - `lifecycle`: per citation, its rank, raw text, outcome, reason and resolver version,
    plus each passage's status (`admitted`, `over_cap`, `duplicate`, `out_of_scope`,
    `no_row`, `ineligible:<reason>`, `not_searchable`, `not_in_corpus`,
    `visibility_unchecked`, `excluded_by_scope`, `scope_unchecked`) and
    `found_by_retrieval` (a retrieval path found it, read from the trace's path lists when
    tracing, else the fused pool; None in configuration 1, which retrieves nothing);
  - `fallback`: `resolved_eligible` (distinct, inside the collections and scopes),
    `resolved_visible` (of those, visible), `admitted` (after the cap),
    `exact_reference`, and `below_threshold` for 1, 3, 5 and 8 (counted on visible);
  - `proposal`: model, level, usage, latency, catalogue version and prompt hash.
- `citation_inject` records what injection did to a pool (`added` with
  `citation`/`citation_expansion`/`citation_reserved_seat`, `dropped` with
  `citation_substituted` or `fusion_cutoff`).
- Survival at later stages is read by passage id, as for any passage. In configuration 1
  the `citations` stage is the run-wide head, so every later stage descends from it;
  `citation_inject` names it as a parent.

**Not yet** (the next PR, once eval2a's proposer lands):
- the real source;
- the proposer's forecast stage and paid seam (`live._pipeline` refuses citation arms
  until then);
- sharing one proposal across arms through the stage cache;
- writing stage summaries (the lifecycle) into run records.

`shared_runner` and `runner.run_from_candidates` refuse citation arms.

### Running citation arms (#728 PR B)

`theoeval/citation_source.py` answers the arms' `CitationSource` with eval2a's pieces:
`theoeval.proposer.Proposer` names the citations, `app.citations.resolve` (scoped to the
search's collections) turns each into passages, and `CitationSetup.rows` gives each
eligible passage's retrieval row. A row carries `genre` and `issuer` only when the index's
own row knows them (`PassageRow.scope_fields_known`); otherwise both keys are left out, so a
genre- or issuer-scoped search marks the passage `scope_unchecked`. A proposer failure or an
unreadable answer reaches the lifecycle as `proposal.error` (`CitationRetrieval.error`).

`run_live(..., citations=CitationSetup)` runs citation arms; without a setup they are
refused before anything is written. The CLI passes none: no live proposer port exists
until Carter approves one, so `run --paid` refuses a plan naming a citation arm, saying so.

- **Price.** `forecast(citation_tokens=)` adds a `citations` stage, one proposer call per
  citation search: the worst case is the whole catalogue prompt uncached plus the longest
  question the API accepts, and the output cap, times the LLM tries. Without the bound the
  proposer is unpriced, so the approval refuses. `CallBudget.citations` reserves the call.
- **Paid seam.** The call goes through `PaidSession.call("citations", ...)`, reserved at
  its worst case and settled at its usage; a failed call, or an answer without both
  `input` and `output` usage, settles at its whole reservation. Usage is priced as an
  upper estimate: `input`, `cache_read` and `cache_write` at the input price, a Claude cache
  write at double. The port is synchronous and runs in a thread, so the request meter
  patches the sync HTTP clients (`httpx.Client`, `httpx2.Client`) as well as the async ones:
  an SDK retry inside the call is seen and settles it at its reservation.
- **Its bound's assumption.** The prompt bound is `estimate_tokens` (2.5 characters a
  token) on the catalogue, plus the longest question the API accepts. It holds while the
  catalogue is Latin-script text and suite questions stay within the API's 1000 characters,
  as the other stages' bounds already assume.
- **Shared once.** A proposal is cached under stage `proposal`, keyed by the question, the
  model, the level, the collections, the catalogue version, the repetition (`draw`) and
  `prompt`: the prompt version, a hash of the system prompt actually sent, the output cap
  and a hash of `theoeval/proposer.py`, so an edit without a version bump is never served
  an old answer. Every citation arm asking the same thing replays it and writes a
  `cache_hit` copy of the buying span (`<attempt>:shared-proposal-<n>`), as a replayed
  capture does (gap O5); its search is not latency-eligible (reason "citation proposal
  replayed from a shared draw"), since its wall clock left the call out. A failed call is
  not cached; an unreadable answer is that draw's answer and is shared. A damaged entry is
  moved aside (`StageCache.discard`, `.damaged`) and bought again with a warning.
- **Not yet.** `CitationSetup.rows` is called in a thread, ready for a Postgres or Qdrant
  lookup. `fallback.exact_reference` asks the whole index, not only the searched
  collections. A search stopped at the cap during the proposer call is abandoned without a
  summary; its resume writes one.
- **Records.** Each citation search writes eval1's `CitationSummary` (the `citations`
  stage's `info`) to `citation_summaries.jsonl`, which the Citations view reads. Every passage the citations brought in gets its `Passage` record (and its text), even
  when a later stage cut it: its stage events name it, and the judge pool takes every passage
  any stage saw, so a cited passage is pooled and judged blind like the rest
  (`tests/test_theoeval_judge_citations.py`, `test_theoeval_citation_run.py`).

## Plain language in the read API

Every definition from `GET /api/definitions` also carries `label` (words, not letters) and
`plain` (what the figure tells you), from `theoeval/plain.py`; `add_plain` raises at import
when a definition has none. Every view's head adds each arm's `meaning` (its three switches
in words; the production control says so) and `no_comparison`: why no quality can be
compared, in plain words, or null when it can. The question payload's arms carry `meaning`
too. Indicator notes, the frontier note, transition approximations, latency's missing list
and the judging notes are plain sentences.

## Overview filters and the dashboard's type contract

`GET /api/runs/{run}/views/{name}` takes `arms=a,b,…`, a cohort: questions are paired over
those arms only (`score_run` gets a manifest limited to them), while the pool that sets
the ideal still holds every arm's evidence. The Overview also takes `blocked=exclude`,
`cost_cap` (USD per attempt) and `latency_cap` (median ms). Filters apply before the
frontier: each arm carries `filtered_out` (reasons) and a set-aside arm neither joins the
frontier nor dominates. `theoeval.contract_samples` writes samples of every payload the
dashboard reads to `apps/eval-dashboard/src/lib/contract/`; `contract.check.ts` checks the
dashboard's types against them with `tsc`, and `tests/test_theoeval_contract_samples.py`
fails when the API's shape drifts from them. The eval-dashboard CI job runs on changes
under `services/api/theoeval/` too.

## Open for later steps

- **Judgment pools.** Settled by 2C: a `Pool` record (`theoeval/judge/pools.py`) stored
  once per version at `$THEOEVAL_HOME/pools/<name>/v<k>.json`, outside any run. A version
  only adds entries to its parent. `PoolGrades` returns a median grade or `Unknown`, never 0.
  `Score.pool_version` names `<name>/v<k>`. See `docs/eval/judging.md`.

## The citation view (#728, evaluation only)

`GET /api/runs/{run}/views/citations` (`theoeval/citation_view.py`) reports what
citation-directed retrieval added, lost and cost. The dashboard's Citations tab shows it.

**Input.** One `CitationSummary` per citation-arm attempt, in `citation_summaries.jsonl`.
It holds eval2b's `citations` stage `info` unchanged: `lifecycle`, `fallback` and `proposal`,
plus the arm's `mode`, `downstream`, `placement` and `cap`. Later stages are read from the
stage events by passage id, and grades from the judgments. A citation arm is any arm whose
`pipeline` parses as one of eval2b's `cite_...` names (`theoeval/citation_arms.py`).
`summary_from_info(info, attempt_id=, case_id=, arm_id=)` builds the record from that `info`.
The runner should call it wherever it writes stage summaries out. Nothing does yet, so
`python -m theoeval sample --citations` builds a synthetic run that has these records.

**What it counts.**
- **Reference.** "New" and "against production" compare with the comparison setup when it is
  not a citation setup. Otherwise they compare with production's control among the compared
  setups.
- **New strong passages.** Admitted passages graded 3–4 that production did not display for
  the same question. They are split into *never seen* (production's trace never names them)
  and *seen, not shown* (production found and cut them). Each counts once per question.
  Grade-4 passages, and those this setup displayed, are also counted on their own.
- **Outcomes.** Each lookup outcome is counted apart: resolved, ambiguous, unsupported form,
  edition mismatch, corpus gap, not found, ineligible, other. So is each passage status
  before the search used it. Nothing is counted as "hallucinated".
- **Survival.** Each step after the attempt's `citations` stage. eval2b opens that stage
  once, right after fusion and eligibility, for 2a, 2b and 2c, and as the head of
  configuration 1. `citation_inject`, at each mode's own step, is included, because it is
  where the passages the pool lacked come in. Every admitted passage is counted, graded or not, with
  strong passages counted apart.
- **Fallback.** For 1, 3, 5 and 8 visible resolved passages: the questions below each
  threshold, with exact-reference questions counted apart, and the score against
  production if production's score stood in, weighted by the share of a question's
  repetitions that fell below. It is worked out afterwards; no fallback ran.
  Exact-reference questions are also reported on their own: whether a strong cited passage
  came back, and whether it was shown.
- **Breakdowns and costs.** Results by collection and by question category. The cost
  against production covers every span per search, so a setup that skips retrieval is
  credited for it. The view also reports the proposer's own cost and time, its tokens per
  search, the time against production, the share of shown cards that came from
  citations, and the share of searches that finished.
- **Budgets.** Same-budget arms (configuration 1, 2a and `sub`) and bigger-pool arms
  (`expand`) are listed apart, in `budget_groups`, and never ranked together.
