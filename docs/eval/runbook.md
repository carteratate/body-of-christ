# Evaluation platform: local setup and operator runbook

Map issue #686, step 3 issue #693. The code is `services/api/theoeval/`, and the
contracts are in `docs/eval/eval-platform-contracts.md`. Everything below runs offline
and costs nothing unless a section says otherwise.

## What needs Carter

The three smallest real trials, ready to start and rehearsed with stand-ins, are in
`docs/eval/trials.md` (`python -m theoeval trial list|show|rehearse`).

The platform does nothing paid or live on its own. Ask Carter first for:

- **A live retrieval run** (real embeddings, Qdrant, Cohere, HyDE, listwise). This needs
  an experiment budget Carter approves. The plan authorizes none. Show him the
  `plan` output first (below): the manifest, the expected and worst-case spend, and what
  the run can conclude.
- **Judging with a real model.** It runs only on the Claude Code subscription, never on an
  API key, overage or another provider. Confirm with him that subscription capacity can
  be spent before a judge job starts.
- **Production writes, migrations, deployments or a change to search defaults.** None of
  these is ever part of an evaluation.

## Local setup

From a clean checkout, on Linux or macOS with Python 3.11+ and Node 20+:

```sh
cd services/api
python3 -m venv .venv
.venv/bin/pip install -r requirements-dev.lock   # the dev lock includes duckdb for theoeval
```

On the Lenovo, a fresh worktree also needs `~/.local/share/home-server/worktree-setup.sh`.
The API's `.env` is **not** needed for anything offline. Never `source` it: its
`ANTHROPIC_API_KEY` would switch Claude Code to billing that key.

Runs, the cache and exported tables live under `$THEOEVAL_HOME`
(default `~/.local/share/theoeval`). They are never in Git, and the code refuses a
home inside a repository.

## The two-command check (the exit test)

```sh
cd services/api
.venv/bin/python -m theoeval sample      # builds the sample artifacts: fixture run, scores, Parquet
.venv/bin/python -m theoeval dashboard   # read API + dashboard on http://localhost:3100
```

The first `dashboard` run installs the dashboard's packages with `npm ci`. That is the
only network use, and it happens once (`dashboard --dev` also lets Next check for a newer version). To view the dashboard from a phone over Tailscale,
add `--host 0.0.0.0` and open `http://lenovo:3100`. Ctrl-C stops both servers.

## Commands

All commands are `python -m theoeval <command>`; `--help` on any of them lists its options.

| Command | What it does | Live calls |
|---|---|---|
| `validate` | Checks every case, suite, scenario and committed fixture, and that the recorded fresh-visitor search still matches the API | none |
| `plan --suite S --scenario X` | The dry-run plan and budget forecast. Pick arms by code (`--arms 111 110`) or registry pipeline (`--pipelines NAME`). `--repetitions`, `--seed`, `--use-cache`, `--items`, `--json` | none |
| `run --fixture prayer` | An offline fixture run, scored and exported (the same as `sample`) | none |
| `run --fixture prayer --fastlane` | The eight Fastlane arms and production's control through the real runner on fakes (step 3's acceptance run, #705) | none |
| `plan … --approval --cap USD` | Also the pre-run approval from the live runner: the manifest a paid run would record and its cap check (exit 2 until eval2b's `theoeval/live.py` merges) | none |
| `run --suite S … --paid --cap USD --authorized-by NAME --run-id ID` | A live run through eval2b's live runner (#695). Refused (exit 3) without all four flags, with `--max-card-tokens` below its default, when the forecast is unbounded, or when the cap, less what is spent, does not cover the next search's worst case (`start_needs_usd`). It prints the approval, then runs. A cap below the whole plan's worst case is allowed: at the cap it stops (exit 4), exports what it bought and says how many searches it finished. Interrupted, the same command with the same `--run-id` resumes; to go past the cap, start a new `--run-id` with a higher cap, and cached captures are not bought again. **Only with Carter's approval of the cap** | paid providers, up to the cap |
| `compare --runs RUN [RUN2] --baseline ARM --candidate ARM` | Paired per-case score differences and a 95% paired bootstrap interval that resamples whole question families, with its verdict at the 0.5-point tie margin. Cases judged against different pools, or whose pool is not wholly graded, are listed, not compared. `--profile` defaults to `original-v1`, the dashboard's standard profile. It refuses scores of another profile and two runs scored by different scoring versions, and it exits 1 when no question is left to compare | none |
| `score --run RUN [--pool NAME --pool-version K --rubric R]` | Rescore a run against a frozen judgment pool version, graded by every run that judged it (default: the only pool, version and rubric judge jobs used; name one when there are several), so every arm and run compared is scored against the same pool; then re-export its tables. It records the choice in `derived/frozen_pool.json`, and the dashboard's views then score against the same pool version (each view says which); if that pool can no longer be read, the views score nothing and say why | none |
| `losses --run RUN [--stage S]` | Each passage a stage cut, at the stage that lost it (the first cut after it was last kept or added, as the dashboard shows it), with its grades | none |
| `judge …` | The subscription judge queue, the same as `python -m theoeval.judge …` (see `docs/eval/judging.md`). `command`, `status`, `export` and `pilot --dry-run` start nothing; `preflight` and `pilot` use the subscription, so Carter runs them | subscription only, for `preflight` and `pilot` |
| `export RUN`, `serve` | Re-export Parquet, the read API alone | none |
| `dashboard` | The read API and the dashboard | `npm ci` on the first run only |

`python -m theoeval.suites plan` is the same plan without the forecast.

## Reading a plan and its forecast

`plan` prints two blocks:

- **`plan`:**
  - the resolved fresh-visitor search;
  - the arms;
  - cases the scenario does not cover, and why;
  - unique retrieval captures (arms with one retrieval shape share one per case and
    repetition) and how many are already cached;
  - provider requests by stage;
  - the most judge work the plan could need.
- **`forecast`:** dollars at the pinned production rates (`pricing_date`), per stage:
  - `expected_usd` takes each request at a typical size (the `assumptions` block lists
    the sizes);
  - `worst_case_usd` takes each request at the largest size the code allows. Every HTTP
    attempt each client can make is billed: embeddings 4, the LLM calls 3, and Cohere 3
    (the SDK's tries). A paid run does not rely on that count: it meters every HTTP request
    a call sends (`live._Meter`). A retry inside a call charges the call its whole
    reservation, and a request beyond those the call was priced for (Cohere's own 429 loop,
    say) reserves the call's worst case again first, or is never sent. Each stage's `note`
    says where its worst case comes from. It bounds one pass over the plan, with one
    assumption. A listwise card carries a whole passage and its annotation, and the code
    caps neither, so the bound assumes at most `max_listwise_card_tokens` (6,000) per
    card. Before a paid run, check that against the corpus's largest passage, and raise it
    with `--max-card-tokens` if needed;
  - `worst_case_with_reattempts_usd` is that bound times the most attempts recovery
    makes per item, with each retrieval capture that arms share charged once per item
    (a failed item can leave it uncached). It is the most a run could ever cost, not a
    floor for the cap. The cap needs to cover only the next search's worst case
    (`item_worst_max_usd` is the largest), because the run checks it before each search
    and reserves each call's worst case before making it. Below the whole plan's worst
    case, the run stops cleanly at the cap; `cap_covers` says how far the cap reaches;
  - `bounded: false` means some model has no pinned price. Do not run paid until it has
    one;
  - the judge is listed in jobs, at $0 in production dollars, because it runs on the
    subscription.

Example: `plan --suite smoke-10 --pipelines hyde_cohere_luna_seats10t80_ftsminmatch`.
At the September 2026 rates this was about $0.36 expected, $21.09 worst case and $126.54
with re-attempts. The worst case is dominated by the listwise call: production seats 90
cards on a nine-collection search. Run it again for current figures rather than quoting these.

## Suites and scenarios

- **Cases.** The cases live in `theoeval/suites/cases.jsonl` (the 80 legacy questions,
  never edited) and `new_cases.jsonl` (the 20 new ones, once merged).
  - A reworded question is a new case with a new ID, never an edit.
  - Change a case's tags or scenarios freely. Its question text changes only as a new case.
- **Suites.** smoke-10 ⊂ development-30 ⊂ full-100 and legacy-80 ⊂ full-100.
  `validate` fails if a manifest breaks that.
- **Scenarios.** `scenarios.json` holds fresh visitor, quotas 3/4/5, focused, and work,
  issuer and genre filters. One run measures one scenario.
- **A new collection.** Adding or releasing a collection fails the fresh-visitor checks
  until `theoeval/suites/fresh_visitor.json` lists it (root CLAUDE.md §8).

## The legacy runner

`scripts/run_eval_suite.py` still runs the 80 questions against the live services. It
spends money: everything in "What needs Carter" applies to it.

- **Default search.** It searches what a fresh visitor gets.
- **The old benchmark.** `--collections legacy-5 --quota 4` reproduces the pre-#689
  benchmark and reuses its saved retrieval captures (`--artifacts-dir`). Write results to
  a new `--out`.
- **Reports.** `scripts/analyze_eval.py` reads its reports.

## Interruptions and resuming

- **How a run records attempts.** A run appends each attempt as `running` when it starts
  and again when it ends.
- **After a crash, a usage limit or a kill.** `theoeval.suites.recovery.recover(plan,
  attempts)` sorts every item:
  - **done:** completed or degraded;
  - **to run:** never tried, or failed below the retry cap;
  - **orphaned:** still `running` with nothing reserved. Close it as `abandoned`/`interrupted`,
    then retry it as a new attempt with the old one as parent;
  - **blocked:** an open paid reservation. Settle it by hand; nothing resumes until then;
  - **exhausted:** too many failures. Look at it.
- **Resume under the same plan.** The run records its `plan_hash`, and resuming under a
  changed suite, scenario, arm, seed, corpus or default is refused. Start a new run
  instead.
- **One writer.** Resume only when no other process is writing the run.
- **The cache.** `$THEOEVAL_HOME/cache/` holds stage results keyed by their full inputs.
  Deleting it only costs re-computation. A changed corpus, model, setting or code file
  changes the key, so a stale entry is never read.

## Proof of no live calls

`services/api/tests/test_theoeval_offline.py` runs in the CI `api` job:

- It runs every command above except `serve` and `dashboard` (which start servers) in
  process, with provider credentials removed. It refuses socket connects, DNS, httpx (the
  transport of the Anthropic, OpenAI and Cohere SDKs), gRPC channels and every
  subprocess but local `git`. Any attempt fails the test.
- It also checks that no `theoeval` module imports a provider SDK or a database client
  directly. The API's step modules that `plan` imports for their constants do import the
  SDKs, but nothing calls them.

The contracts, slice and suites test files also refuse socket connects, but only this file refuses httpx, gRPC and subprocesses.

## Stopping things

`dashboard` and `serve` stop on Ctrl-C. A dashboard started in the background is a
process group. Stop it by the PID on its port (`ss -ltnp | grep 3100`) rather than with
`pkill -f`, which can match the shell that runs it.
