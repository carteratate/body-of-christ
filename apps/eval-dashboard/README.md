# theoeval dashboard

A local, read-only view of evaluation runs (#686, step 1 #688). It is never deployed and
has no production credentials: it reads only the Parquet tables `theoeval` exports under
`$THEOEVAL_HOME` (default `~/.local/share/theoeval`), through the Python read API in
`services/api/theoeval/readapi.py`.

## From a clean checkout

Once, set up the API's virtualenv as the root README says (`services/api/.venv` with
`requirements-dev.lock`). Node 20 or later must be installed. Then:

```sh
cd services/api
.venv/bin/python -m theoeval sample      # 1. build the sample artifacts (offline, fakes only)
.venv/bin/python -m theoeval dashboard   # 2. open the dashboard: http://localhost:3100
```

The second command needs the npm registry once, for its first `npm ci`; after that nothing
here touches the network. The first command runs the prayer fixture's two arms (`a111`, production's shape, and
`a110`, without the listwise step) through the step 0 contracts into a new run directory,
scores both with the `original-v1` and `position-v1` profiles, and exports the tables. The
second starts the read API on 127.0.0.1:8765, builds this app and serves it on
127.0.0.1:3100. Ctrl-C (or a TERM) stops both. A busy port is refused, never shared.

`--host 0.0.0.0` makes the dashboard reachable from other machines (the read API stays on
127.0.0.1). `--dev` runs `next dev` instead, for working on the app: localhost only, and it
is not offline (Next checks registry.npmjs.org for a newer version whenever a browser
connects, with no switch to stop it).

## What it shows

Every run page has seven views, one tab each, and a run of the final-selection study has more:
Final selection, Models and Thresholds, each once its study is saved. Every number is a button: it opens the figure's
definition, numerator, denominator, scope, version, exclusions and the records it came from.
Double-click a number to open it straight at its records.

- **Overview**: the leaderboard (Q, median and P95 time, cost per attempt, first-attempt
  success, promotion blocks, frontier), Q against a chosen axis with cost as bubble area,
  and the questions.
- **Quality**: Q's components and nDCG@3/@5, the paired bootstrap against the baseline
  (whole question families resampled, seeded), diagnostics (strong precision, weak burden,
  first strong rank, reciprocal rank, known recall, hit@k), displayed grades and mean grade
  by position, categories, collections, regressions, exact-lookup and gap questions under
  their own profiles, and promotion blocks.
- **Trace**: per arm, each stage's survival by grade, selection efficiency against the
  best legal choice, the keep-incoming-top-k bypass and the cost of per-collection caps;
  retrieval paths with their overlap; each strong passage lost beside what was kept in its
  place and what the set judge said of it.
- **Latency**: each arm's distribution, and one attempt's waterfall with its critical path
  (never a sum of parallel spans). What is not recorded is named.
- **Cost**: spend and the estimate at pinned prices, by arm, stage and provider, cost per
  success (failures' cost counts), and the judge's workload kept apart.
- **Reliability**: first-attempt and experienced success, retries, failures, degradations,
  unjudged cards, stability against the baseline, and judge agreement.
- **Judging** (in Reliability): the judge queue (jobs done, left, out of tries and
  unjudgeable, by task; failed tries; subscription limits, refusals and backend-error
  streaks; tokens used), the preflight, every version of every pool under
  `$THEOEVAL_HOME/pools` with what it added and this run's coverage, and the calibration
  agreement report with its forecast. All of it is read from files; nothing starts a judge.
- **Funnel** (top of the question inspector): one search drawn from everything a collection
  holds, through what each search path found, the merge (RRF), the shortlist, Cohere's rerank
  and the AI's pick, to the cards shown: for all collections together and for each one. Bars
  are divided by grade. Hover a step for its counts; click it for every passage it kept or cut,
  with its place in and out, score, reason, the searches that found it and what became of it.
  The counts come from `services/api/theoeval/funnel.py`. The collection sizes are a dated count
  of the live corpus (`theoeval/suites/corpus_counts.json`), refreshed with
  `services/api/scripts/count_corpus_passages.py --write` (one read-only query) after a publish.
- **Final selection** (only on a run of that study, `docs/eval/experiment-006.md`): what the last step of a
  search did with one fixed list of candidates under several setups. The study page compares the
  setups; a question page shows where each grade of passage went, the good ones left out and why,
  and two setups side by side, with a switch that hides every grade.
- **Question inspector**: per arm, the displayed cards with their grades and text, the
  passages it lost, its stage flow, and both profiles' scores. Click a lost passage (or
  focus it and press Enter; arrow keys move, Escape closes) to see the stage that removed
  it, the recorded reason and its path through every stage. A listwise omission says "not
  selected" with no invented reason. Context attached to a card is shown with it: an
  objection card's answer below it, a reply card's objection above it. Text comes from the run's own `texts.jsonl`, then the fixtures', and
  only for live passages; an excerpt-only passage shows its stored passage and says so.

Arms are compared only over the open questions every arm scored; every exclusion is listed
with its reason. Exact-lookup and gap questions are never folded into Q.

Every view starts with the run's indicators (fixture, replay, synthetic judgments, fake
providers, mode).

**Scoring profile**: change a weight, the signal variant or the baseline and every view is
recomputed by the read API from the same judgments with the same code, with no model call:
rankings, intervals and the frontier move together. The profile lives in the URL, so it
follows you between tabs; the panel says EXPLORATORY while it differs from a frozen profile.
Nothing is saved; Reset returns to the frozen profile.

**Judging sample**: `python -m theoeval sample --judging` builds the prayer sample with
step 2C's real job plan and pool, and writes by hand what a queue session could leave: an
invalid try then a valid one, a backend error then a subscription limit, jobs never
dispatched, a second pool version nothing has judged, and a calibration report in the
agreed shape. Its judgments are `synthetic` and repeat the fixture's grades, so scores do
not move.

**Plain words**: the dashboard is read by people who know TheoCorpus but not evaluation
jargon. Every view opens with the question it answers; every figure has a plain `label` and a
one-line `plain` meaning from the read API's definitions (`services/api/theoeval/plain.py`);
the dashboard's own prose (view intros, the setup switches, grades, step names, reasons) is in
`src/lib/plain.ts`. Explanations sit in tap-to-open "What is this?" boxes, never only in a
tooltip. A new figure needs its plain text in `plain.py`, or the read API refuses to start; a
new view, step or control needs its words in `plain.ts`.

**Filters before the frontier**: on the Overview, set aside arms with promotion blocks,
over a cost cap per attempt, or over a median-time cap. A set-aside arm stays in the table
with its reason but neither joins the frontier nor dominates an arm on it. **Compared
arms** limits every view to a cohort: questions are paired over those arms only, while the
judged pool still holds every arm's evidence, so a score does not move with the cohort.
Both live in the URL; Clear drops them.

**Types against the API**: `src/lib/contract/*.json` are samples of the read API's JSON, and
`src/lib/contract.check.ts` checks `types.ts` against them with `tsc`. A Python test fails
when a view's shape drifts from the samples. After changing a view, refresh them:
`cd services/api && .venv/bin/python -m theoeval.contract_samples --write`, then
`npm run typecheck` here.

**Phones**: every view fits a 430 px screen. Wide tables scroll sideways inside their own
box; the page never does.

**Several arms**: `python -m theoeval sample --synthetic [--cases N] [--seed S]` builds a
seeded run of all eight arms over invented questions, with an exact lookup, a gap question,
a failure and its retry, a degraded attempt and a misleading attribution, so every view has
something to show. Its judgments and timings are random and say so.

## Development

```sh
npm run lint && npm run typecheck && npm test
EVAL_API_URL=http://127.0.0.1:8765 npm run dev -- -H 127.0.0.1 -p 3100
```

Server components read the API through `src/lib/api.ts`; client components go through the
GET-only proxy `src/app/api/[...path]/route.ts`, so the browser never reaches the Python
process. Next's telemetry is off in every script.

**Citations** (#728): the Citations tab shows what citation-directed retrieval added against
production: new strong passages, the outcome of each lookup, how far cited passages got,
what a fallback would have done, and the cost. Try it on the synthetic sample:
`python -m theoeval sample --citations`.
