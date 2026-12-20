# Trial kit: the first three real evaluation runs

This page is for Carter. It gives the three smallest real trials. Each one is ready to
start, and nothing here has been run for real. Each trial lists the exact commands, what
it uses, what you should see, how to stop it and how to undo it. Every step was rehearsed
just before writing this, with stand-ins for the judge and the search providers (see
"Rehearse first" below).

All commands run from `services/api` in your main checkout. Its `.env` link gives the API
its settings, and the code reads that file itself, so never `source` it. `python -m theoeval
trial show N` prints a trial's commands again.

| Trial | What it tells us | What it uses | Rough size |
|---|---|---|---|
| 1 | Whether real judging works end to end, and what the real grades do to the prayer example's scores | your Claude subscription | 7 requests |
| 2 | Whether judging passages in batches of 25 changes their grades, and how big a calibration request really is | your Claude subscription | 17 requests (48 at most with retries) |
| 3 | Whether a live search run works end to end with real providers, and what it really costs | money, under a cap you set | about $0.36 expected, $5 cap |

Trial 2 needs trial 1's first step (the offline sample run). Trial 3 is independent of the
other two.

## Before any real trial: rehearse it

```
.venv/bin/python -m theoeval trial rehearse all
```

This runs every step of all three trials through the same command code, in a throwaway
folder, with stand-ins:

- the `claude` command is a stand-in that answers like the subscription but starts
  nothing and uses nothing;
- the search providers are the fakes the test suite uses;
- the network is blocked, and so is every program except `git`;
- the dashboard step is checked by asking its read API for the run.

It ends with `PASSED` or `FAILED` for each trial and touches nothing in your real runs
folder. A pass means the commands, files and dashboard link up. It says nothing about
real grades or real provider answers: the stand-in's grades are fixed and meaningless.

The two commands a first-time user runs, `sample` and `dashboard`, were also checked from
a fresh clone with `scripts/eval_clean_clone_check.sh` (it installs into a temporary
folder and reads no `.env`).

## Trial 1: judge the prayer example for real, then score it

**What it is.** The prayer example ("Why do I need to pray if God already knows what I
need?") is the dashboard's sample. Its grades today are made-up example grades. This
trial has the real judge (Claude Opus 5.5, through your subscription) grade:
- every passage either search setup found;
- each setup's result list as a whole;
- one side-by-side comparison of the two lists.

Then it rescores the example with those real grades.

**What it uses.** Your subscription only, never money:
- one safety check request (step 3);
- the pilot runs that check again, then makes five judging requests: two passage
  batches, two result lists, one comparison.

That is 7 requests, at most about 62,000 tokens.

**Before you start.** On claude.ai, confirm that extra usage (paid overage) is off, and
note today's date. You pass that date as `--extra-usage-off-confirmed`.

```
.venv/bin/python -m theoeval sample --run-id trial1-sample
.venv/bin/python -m theoeval.judge pilot --run trial1-judge --dry-run
.venv/bin/python -m theoeval.judge preflight --extra-usage-off-confirmed YYYY-MM-DD
.venv/bin/python -m theoeval.judge pilot --run trial1-judge --extra-usage-off-confirmed YYYY-MM-DD
.venv/bin/python -m theoeval.judge status --run trial1-judge
.venv/bin/python -m theoeval score --run trial1-sample --pool prayer-pool
.venv/bin/python -m theoeval dashboard
```

**What you should see.**
1. **`sample`** prints `run trial1-sample: two arms scored…`.
2. **The dry run** prints the plan: `jobs {('passage', True): 2, ('set', True): 2,
   ('preference', True): 1}; worst-case tokens 61788`. Nothing is sent.
3. **`preflight`** prints seven lines that should all start with `ok`:
   environment, workdir, settings, version, auth, extra_usage, canary.
4. **`pilot`** prints the same seven checks, then `stopped: done; dispatched 5 …;
   states {'valid': 5}`.
5. **`status`** prints `valid 5`.
6. **`score`** prints `run trial1-sample rescored against pool prayer-pool/v1+…:
   original-v1 4 score(s), position-v1 4 score(s)`.
7. **The dashboard** (http://localhost:3100): open run `trial1-sample`. Its scores now
   come from the real grades.

**What to look for.**
- **The preflight.** If any line starts with `NO`, stop there: nothing was judged, and the
  line says why. This is the first time the judge meets the real `claude` command, so a few
  facts are confirmed here for the first time:
  - the login reports `claude.ai` and your plan;
  - the session reports exactly `claude-opus-5-5`;
  - no API key is in use;
  - `--safe-mode` works with `-p`.

  If any of these differs, the preflight refuses rather than guessing.
- **The grades.** On the dashboard's question page, read the judge's grade and reason for
  each passage. Do they match your own reading of the passages?
- **The two lists.** Did the scores between the two lists change from the example grades,
  and does the new order seem right to you?

**How to stop.** Press Ctrl-C, or create a file named `PAUSE` in the run's folder
(`~/.local/share/theoeval/runs/trial1-judge/PAUSE`). The queue stops before its next
request. Running the same `pilot` command again resumes where it stopped and never redoes
a finished request. The queue also stops on its own at the subscription's limit, and
reports when the limit resets.

**How to undo.** Nothing outside `~/.local/share/theoeval` changes. Delete these and the
trial is gone:
- `runs/trial1-judge`, `runs/trial1-sample` and `pools/prayer-pool` under that folder.

Subscription requests already used can't be returned.

## Trial 2: the calibration pilot's first question

**What it is.** The judge will later grade thousands of passages, and grading them in
batches is much cheaper than one at a time. Before relying on batches, we need to know
whether batching changes the grades. This trial runs the calibration pilot on one
question, the prayer question:
- each of about ten passages is judged alone, and again in a batch of 25;
- two result lists are judged, one of them again in reversed order;
- one side-by-side comparison is judged both ways round.

The report then says how often the grades agree. Its request sizes also set the forecast
for the full calibration, which you will approve separately.

**What it uses.** Your subscription only:
- one safety check and 16 judging requests;
- a request that fails is retried, up to three tries, so at most 48 requests;
- about 147,000 reserved tokens.

**Needs** trial 1's first step (`sample --run-id trial1-sample`), which is offline.

```
.venv/bin/python -m theoeval.calibration select --name trial2-pilot --sources trial1-sample --questions 1 --require fixture-prayer
.venv/bin/python -m theoeval.calibration prepare --name trial2-pilot --run trial2-judge --batch-sizes 1 25 --repeats 1
.venv/bin/python -m theoeval.calibration judge --run trial2-judge --extra-usage-off-confirmed YYYY-MM-DD
.venv/bin/python -m theoeval.calibration report --run trial2-judge
```

**What you should see.**
1. **`select`** prints `1 questions, 10 pairs, 2 sets, 1 comparisons` and the path of
   `calibration.md`, which lists every passage chosen and why.
2. **`prepare`** prints the forecast table, ending `Total | 16 | 72 | 146,864`, and
   `prepared with 16 jobs, nothing sent`. It suggests a `--max-tokens` ceiling. Add that
   to the `judge` command if you want the queue to stop before passing it.
3. **`judge`** prints the seven `ok` checks, then `stopped: done; dispatched 16 …`.
4. **`report`** prints the agreement tables and writes them to
   `runs/trial2-judge/derived/calibration_agreement.md`.

**What to look for.** Two things in the report:
- whether a passage's grade alone matches its grade in the batch of 25;
- how many requests failed validation.

One question is too few to decide anything. The point is to see real request sizes and
a working report before approving the full calibration (about 570 requests).

**How to stop.** Ctrl-C, or a `PAUSE` file in `runs/trial2-judge`. The same `judge`
command resumes.

**How to undo.** Delete `runs/trial2-judge` and `calibration/trial2-pilot` under
`~/.local/share/theoeval`. `select` refuses to overwrite an existing choice, so delete
`calibration/trial2-pilot` before choosing again.

## Trial 3: one paid live search run on the ten smoke questions

**What it is.** TheoCorpus's real search runs on its first ten benchmark questions, as a
fresh visitor gets it: the default nine collections, three results each. Every step is
recorded:
- what each stage kept and dropped, and why;
- how long each stage took;
- what every provider call cost.

It answers "does a live evaluation run work, and what does it really cost" before any
larger paid experiment.

**What it touches.** It reads production's Qdrant and database, as a search does, and
writes nothing to either. It calls OpenAI (the question embedding, HyDE and the final
rerank) and Cohere (rerank), which costs money. No user sees anything. The run is saved
only in your local runs folder.

**What it costs.**

| | Dollars |
|---|---|
| Expected | about $0.36 (ten searches at about 4 cents each) |
| Worst case of one search | $0.76 |
| Worst case of all ten | $7.59 |
| Worst case if every search were also redone up to five times | $45.54 |

**Why the worst case is so far above the expected cost.** The worst case is not a
prediction. It assumes everything at once, as large as the code allows:
- **Cohere:** every document at its 1,500-token limit, so 5 search units per call instead
  of the usual 1. Every one of the SDK's 3 tries is billed. A 429 "slow down" reply is
  refused before Cohere does any work, and it isn't billed, so it doesn't count.
- **The final rerank:** every card at 6,000 tokens, the longest answer, 3 tries.
- **HyDE and embeddings:** the longest prompts and outputs, with every retry billed.

Step 1 prints each stage's expected and worst figure with this reason beside it.

**The cap.** The cap is a ceiling, not a price, and the run never spends past it:
- **Before each search**, it checks that the rest of the cap covers that search's worst
  case ($0.76). If not, it stops there.
- **Before each call**, it reserves the call's worst case. Afterwards it records what the
  call actually cost.

So the cap only has to cover one search to start. A **$5 cap** covers at least six
searches at their very worst. At the expected 4 cents each, all ten finish with almost all
of the $5 unspent.

If something costs far more than expected, the run stops cleanly at the cap. It prints how
many of the ten searches it finished and what it spent, and exports those results for the
dashboard. A cap is approved once per run: to go further, start a new `--run-id` with a
higher cap, and the retrieval already bought is reused. These figures use the prices
pinned on 2026-09-23. Step 1 prints the current ones: read them before the run.

```
.venv/bin/python -m theoeval plan --suite smoke-10 --pipelines hyde_cohere_luna_seats10t80_ftsminmatch --approval --cap 5
.venv/bin/python -m theoeval run --suite smoke-10 --pipelines hyde_cohere_luna_seats10t80_ftsminmatch --paid --cap 5 --authorized-by Carter --run-id trial3-live
.venv/bin/python -m theoeval dashboard
```

**What you should see.**
1. **`plan`** prints the dry run, the forecast and an approval sheet:
   - `can_start: true`;
   - `start_needs_usd` near 0.76;
   - `cap_covers`: "at least 6 search(es) at their worst…";
   - no refusals;
   - the manifest the run will record, which holds your cap and your name.

   Nothing is sent.
2. **`run`** prints the same approval sheet, then `run trial3-live: 10 items, live`.
3. **The dashboard:** open run `trial3-live`. You will see:
   - each question's results;
   - the trace of what each stage kept;
   - the cost of every provider call.

There are no quality scores yet: this trial runs no judging.

**What to look for.**
- **The cost.** The total should be near the expected figure, not the cap.
- **Degraded searches.** Did any search come back "degraded" (a provider failed and the
  search fell back)? The page says which provider failed.
- **The results.** Do they look like what TheoCorpus shows for the same question today?

**How to stop.** Ctrl-C. The search in progress is recorded as failed, with what it had
spent, and nothing is lost. Running the same `run` command (same `--run-id`, cap and name)
resumes. Earlier spending counts against the cap, and searches already bought are reused,
not bought again. If the cap runs out, the run stops on its own with exit code 4, saying
how far it got.

**How to undo.** Delete `runs/trial3-live` and the `cache` folder under
`~/.local/share/theoeval`. Production was only read. Money spent can't be returned. The
run records every dollar in its provider spans, and the dashboard shows them.

## What none of these trials do

- They decide nothing about production. Trial 3 runs production's search as it is and
  changes no setting.
- They judge nothing on the live run. Judging trial 3's results is a later step.
- Trial 1's scores rest on one question, so they show the method works, not which setup
  is better.
