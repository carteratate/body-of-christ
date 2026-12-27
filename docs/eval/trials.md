# Trial kit: the first three real evaluation runs

This page is for Carter. It gives the three smallest real trials. Each one is ready to
start, and nothing here has been run for real. Each trial lists the exact commands, what
it uses, what you should see, how to stop it and how to undo it. Every step was rehearsed
just before writing this, with stand-ins for the judge and the search providers (see
"Rehearse first" below).

All commands run from `services/api` in a worktree of your own for the trials, on current
master. Leave the main checkout where it is: other threads link their `.env` from it, and its
branch may be in use. Once:

```sh
git -C ~/repos/body-of-christ fetch origin
git -C ~/repos/body-of-christ worktree add --detach ~/repos/body-of-christ/.claude/worktrees/trials origin/master
cd ~/repos/body-of-christ/.claude/worktrees/trials
~/.local/share/home-server/worktree-setup.sh      # links services/api/.env, makes the venv
cd services/api && .venv/bin/pip install -r requirements-dev.lock
.venv/bin/python -m theoeval --help
```

The setup script also installs the web app's packages, which takes a few minutes. To bring
the worktree up to date later: `git -C ~/repos/body-of-christ fetch origin`, then
`git -C ~/repos/body-of-christ/.claude/worktrees/trials switch --detach origin/master`. Its `.env` link gives the API its settings,
and the code reads that file itself, so never `source` it. `python -m theoeval trial show N`
prints a trial's commands again.

| Trial | What it tells us | What it uses | Rough size |
|---|---|---|---|
| 1 | Whether real judging works end to end, and what the real grades do to the prayer example's scores | your Claude subscription | 7 requests |
| 2 | Whether judging passages in batches of 25 changes their grades, and how big a calibration request really is | your Claude subscription | 17 requests (48 at most with retries) |
| 3 | Whether a live search run works end to end with real providers, and what it really costs | money, under a cap you set | about $0.36 expected, $10 cap |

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
folder. A passing trial's temporary folder is deleted; a failing one's is kept, and its path
printed, so you can look inside. Trial 3's rehearsal reads the checkout's `.env` for
settings (never a key it uses: every provider is a stand-in), so run it from the trials
worktree, whose `.env` is linked. A pass means the commands, files and dashboard link up. It says nothing about
real grades or real provider answers: the stand-in's grades are fixed and meaningless.

The first commands a new user runs (`validate`, `plan`, `plan --approval`, `sample` and
`dashboard`) are checked from a fresh clone with `scripts/eval_clean_clone_check.sh` (it
installs into a temporary folder and reads no `.env`). Offline commands need no `.env`; a
paid run refuses without the real one.

## Trial 1: judge the prayer example for real, then score it

**Words used here.**
- A **pool** is the set of grades a score is computed from (here `prayer-pool`).
- The **safety check** (the "canary") is one tiny request that confirms the judge runs
  under your subscription, with the right model and no tools, before any real judging.
- A request **fails validation** when the judge's answer is malformed or quotes text that
  isn't in the passage; it is retried, and never counted as a grade.

**What it is.** The prayer example ("Why do I need to pray if God already knows what I
need?") is the dashboard's sample. Its grades today are made-up example grades. This
trial has the real judge (Claude Opus 5.6, through your subscription) grade:
- every passage either search setup found;
- each setup's result list as a whole;
- one side-by-side comparison of the two lists.

Then it rescores the example with those real grades.

**What it uses.** Your subscription only, never money:
- one safety check request (step 3);
- the pilot runs that check again, then makes five judging requests: two passage
  batches, two result lists, one comparison.

That is 7 requests. The plan sets aside about 62,000 tokens for them: an estimate, not a
ceiling, since a request may be tried up to three times and thinking is not counted.

**Before you start.**
- **Choose the account.** Every judging command starts with `CLAUDE_CONFIG_DIR=`, naming
  the login that pays in subscription usage: `$HOME/.claude-a` or `$HOME/.claude-b`. Use
  the one whose usage you can spare. Without it the preflight refuses, because a plain
  shell's `claude` reads `~/.claude`, which may be a third, stale login.
- **Extra usage.** On claude.ai, signed in as that account, confirm that extra usage (paid
  overage) is off, and note today's date. You pass that date as
  `--extra-usage-off-confirmed`.

```
.venv/bin/python -m theoeval sample --run-id trial1-sample
.venv/bin/python -m theoeval.judge pilot --run trial1-judge --dry-run
CLAUDE_CONFIG_DIR=$HOME/.claude-a .venv/bin/python -m theoeval.judge preflight --extra-usage-off-confirmed YYYY-MM-DD
CLAUDE_CONFIG_DIR=$HOME/.claude-a .venv/bin/python -m theoeval.judge pilot --run trial1-judge --extra-usage-off-confirmed YYYY-MM-DD
.venv/bin/python -m theoeval.judge status --run trial1-judge
.venv/bin/python -m theoeval.judge measure --run trial1-judge --before S/W --after S/W
.venv/bin/python -m theoeval score --run trial1-sample --pool prayer-pool
.venv/bin/python -m theoeval dashboard --host 0.0.0.0
```

**What you should see.**
1. **`sample`** prints `run trial1-sample: two arms scored…`.
2. **The dry run** prints the plan, ending `jobs {('passage', True): 2, ('set', True): 2,
   ('preference', True): 1}; worst-case tokens 61788`. Nothing is sent.
3. **`preflight`** prints eight lines that should all start with `ok`: environment,
   workdir, account, settings, version, auth, extra_usage, canary. The `auth` line names
   the account as `claude` itself reports it: `claude.ai login <email> (<config
   directory>), max plan`. **Confirm the email is the account you chose** before going on.
4. **`pilot`** prints the same eight checks, then `stopped: done; dispatched 5 …;
   states {'valid': 5}`.
5. **`status`** prints `valid 5`.
5a. **`measure`** prints what the judging used, one line each: time, tokens, requests and
   retries, passages per request, reuse, and the account's usage before and after. For
   `--before` and `--after`, type `/usage` in a Claude session on the same account just
   before step 4 and just after it, and give each reading as `SESSION/WEEK` percent (for
   example `12/30`). The readings are account-wide, so keep other work off that account
   while the trial runs.
6. **`score`** prints `run trial1-sample rescored against pool prayer-pool/v1+…:
   original-v1 4 score(s), position-v1 4 score(s)`.
7. **The dashboard** (`dashboard --host 0.0.0.0`, then http://lenovo:3100 from your phone or
   laptop): open run `trial1-sample`. After `score`, the dashboard grades from the judge's
   pool (#759). Overview, Quality, Reliability and Citations each say, in a line under the
   tabs, "Scored against a fixed set of graded passages, 'prayer-pool' (version 1)" (before
   `score` it says the run's own grades), and the question page shows the judge's grades in
   place of the hand-written ones. If port 3100 or 8765 is taken by another session, add
   `--port 3101 --api-port 8766` (any free pair) and open that port instead. Each time, the
   command builds the dashboard before serving it (the first time it also installs its
   packages), which takes a minute or two; the link works once it prints `Ready`.

**What to look for.**
- **The preflight.** If any line starts with `NO`, stop there: nothing was judged, and the
  line says why. This is the first time the judge meets the real `claude` command, so a few
  facts are confirmed here for the first time:
  - the login reports `claude.ai`, your plan and the account you named;
  - the session reports exactly `claude-opus-5-6`;
  - no API key is in use, so nothing is billed to an account;
  - `--safe-mode` works with `-p` (it is what stops the judge from using tools or your
    files while it grades).

  If any of these differs, the preflight refuses rather than guessing.
- **The grades.** On the dashboard's question page, read the judge's grade for each passage;
  each grade's reason is in `runs/trial1-judge/judgments.jsonl` under
  `~/.local/share/theoeval` (the `justification` field). Do they
  match your own reading of the passages?
- **The two lists.** Did the scores between the two lists change from the example grades,
  and does the new order seem right to you?

**How to stop.** Press Ctrl-C, or create a file named `PAUSE` in the run's folder
(`~/.local/share/theoeval/runs/trial1-judge/PAUSE`). The queue stops before its next
request. Running the same `pilot` command again resumes where it stopped and never redoes
a finished request. The queue also stops on its own at the subscription's limit, and
reports when the limit resets.

**How to undo.** Delete these under `~/.local/share/theoeval` and the trial is gone:
- `runs/trial1-judge`, `runs/trial1-sample`, `runs/pilot-prayer-1` (left by the review guide's
  dry-run check) and `pools/prayer-pool`.

Delete all of them together: a pool's planned but unrun requests make a later `prepare`
skip those passages.

Outside that folder, each judging command (the preflight and the pilot) leaves an empty
working folder, `/tmp/theoeval-judge-…`, where the judge ran; delete them too if you like.

Subscription requests already used can't be returned.

## Trial 2: the calibration pilot's first question

**What it is.** The judge will later grade thousands of passages, and grading them in
batches is much cheaper than one at a time. Before relying on batches, we need to know
whether batching changes the grades. This trial runs the calibration pilot on one
question, the prayer question (`fixture-prayer` is that question's name in the sample run):
- each of about ten passages is judged alone, and again in a batch of 25;
- two result lists are judged, one of them again in reversed order (to see whether the
  order the judge reads them in changes its grade);
- one side-by-side comparison is judged both ways round.

The report then says how often the grades agree. Its request sizes also set the forecast
for the full calibration, which you will approve separately.

**What it uses.** Your subscription only:
- one safety check and 16 judging requests;
- a judging request that fails is retried, up to three tries in all, so at most 48 judging
  requests and the safety check;
- at most about 147,000 tokens. That is what the requests are allowed to use, the sum of
  each one's limit; the real use is lower.

**Needs** trial 1's first step (`sample --run-id trial1-sample`), which is offline.

```
.venv/bin/python -m theoeval.calibration select --name trial2-pilot --sources trial1-sample --questions 1 --require fixture-prayer
.venv/bin/python -m theoeval.calibration prepare --name trial2-pilot --run trial2-judge --batch-sizes 1 25 --repeats 1
CLAUDE_CONFIG_DIR=$HOME/.claude-a .venv/bin/python -m theoeval.calibration judge --run trial2-judge --extra-usage-off-confirmed YYYY-MM-DD
.venv/bin/python -m theoeval.calibration report --run trial2-judge
.venv/bin/python -m theoeval.judge measure --run trial2-judge --before S/W --after S/W
```

**What you should see.**
1. **`select`** prints `1 questions, 10 pairs, 2 sets, 1 comparisons` and the path of
   `calibration.md`, which lists every passage chosen and why.
2. **`prepare`** prints the forecast table, ending `Total | 16 | 72 | 146,864`, and
   `prepared with 16 jobs, nothing sent`. It suggests a `--max-tokens` ceiling. Add that
   to the `judge` command if you want the queue to stop before passing it.
3. **`judge`** prints the eight `ok` checks (check the `auth` line's email again), then `stopped: done; dispatched 16 …`.
4. **`report`** prints the agreement tables and writes them to
   `runs/trial2-judge/derived/calibration_agreement.md`.
5. **`measure`** prints the same usage report as in trial 1 (take the `/usage` readings
   around step 3). These two reports are the first real numbers for what judging costs the
   subscription, before any larger calibration or citation experiment.

**What to look for.** Two things in the report:
- whether a passage's grade alone matches its grade in the batch of 25;
- how many requests failed validation.

One question is too few to decide anything. The point is to see real request sizes and
a working report before approving the full calibration (about 570 requests).

**How to stop.** Ctrl-C, or a `PAUSE` file in `runs/trial2-judge`. The same `judge`
command resumes.

**How to undo.** Delete `runs/trial2-judge`, `calibration/trial2-pilot` and
`pools/calibration-trial2-pilot-trial2-judge` under `~/.local/share/theoeval`, and the
`/tmp/theoeval-judge-…` working folder the judge command leaves. `select` refuses to overwrite an existing choice, so delete
`calibration/trial2-pilot` before choosing again.

## Trial 3: one paid live search run on the ten smoke questions

**What it is.** TheoCorpus's real search (the setup named
`hyde_cohere_luna_seats10t80_ftsminmatch` is today's production search) runs on the
`smoke-10` suite, ten varied questions (five of the 80 old benchmark questions and five
of the new ones), as a fresh visitor gets it:
the default nine collections, three results each. Every step is
recorded:
- what each stage kept and dropped, and why;
- how long each stage took;
- what every provider call cost.

It answers "does a live evaluation run work, and what does it really cost" before any
larger paid experiment.

**Words used here.**
- **HyDE** writes a short imagined answer to the question and searches with it as well as
  with the question.
- **Cohere** reorders each collection's candidates; it bills in **search units** (about one
  per call of up to 100 documents).
- The **final rerank** is the language model that picks the results from the candidates;
  each candidate is a **card** (the passage and its note).
- A **retrieval capture** is the candidates a search found, saved so that another run can
  reuse them without paying for the embedding and HyDE again.
- A **try** is one HTTP request. Each provider's SDK retries a failed request a few times on
  its own (3 tries in all for Cohere and the language models, 4 for embeddings).

**What it touches.** It reads production's Qdrant and database, as a search does, and
writes nothing to either. It calls OpenAI (the question embedding, HyDE and the final
rerank) and Cohere (rerank), which costs money. No user sees anything. The run is saved
only in your local runs folder.

**Which corpus.** `QDRANT_READ_COLLECTION=chunks_live` in the commands names the vectors
production reads. This checkout's `.env` does not name them, and the code's old default no longer
exists, so without it the commands refuse. The run reads the corpus's identity itself before it
buys anything, checks it after every search, and checks it fully at the end. If a publish or a
repair happens meanwhile, it stops, and that session's searches are left out of every score
and never reused. Don't publish while it runs.

**What it costs.** These figures are from before the switch to Rerank 5 (27 Dec 2026), which bills by the token, not by search units.

| | Dollars |
|---|---|
| Expected | about $0.36 (ten searches at about 4 cents each) |
| Worst case of one search | $0.76 |
| Worst case of all ten | $7.59 |
| Worst case if every search were also redone up to five times | $45.54 |

**Why the worst case is so far above the expected cost.** The worst case is not a
prediction. It assumes everything at once, as large as the code allows:
- **Cohere:** every document at its 1,500-token limit, so 5 search units per call instead
  of the usual 1, and every one of the SDK's 3 tries billed.
- **The final rerank:** every card at 6,000 tokens, the longest answer, 3 tries.
- **HyDE and embeddings:** the longest prompts and outputs, with every retry billed.

Step 1 prints each stage's expected and worst figure with this reason beside it.

**The cap.** The cap is a ceiling, not a price. Three checks keep the run under it:
- **Before each search**, the rest of the cap must cover that search's worst case (about
  $0.76). If it doesn't, the run stops there.
- **Before each call**, the call's worst case is set aside from the cap, priced for every
  try the SDK may make.
- **Every HTTP request is counted** as it leaves. If an SDK retried inside a call, the call
  is charged its whole set-aside amount, because only the last reply reports what was used.
  A request beyond the tries the call was priced for (a retry loop, say) must first set
  aside the call's worst case again; if the cap can't cover that, the request is never
  sent.

What the run records is therefore never less than what the providers can bill, and it
never passes the cap. The one thing that could break this is a provider charging more for a
request than its published price for that request's size; if a call ever reports more than
its worst case, the run stops at once and says so plainly ("the bound the cap relies on was
wrong"), and you should check the provider's bill.

So the cap only has to cover one search to start. A **$10 cap** (Carter, 21 Dec
2026) covers all ten searches at their very worst ($7.59). At the expected 4 cents each, all ten
finish with almost all of the $10 unspent.

If something costs far more than expected, the run stops cleanly at the cap (exit code 4).
It prints how many of the ten searches it finished and what it spent, and exports those
results for the dashboard. A cap is approved once per run. To go further, start a new
`--run-id` with a new cap. That run starts all ten searches again: it reuses the retrieval
already bought, but pays again for Cohere and the final rerank (most of each search's
cost), even for searches the first run finished. The total spent is the first run's spend
plus whatever the second run spends. These figures use the prices
pinned on 2026-09-23. Step 1 prints the current ones: read them before the run.

```
QDRANT_READ_COLLECTION=chunks_live .venv/bin/python -m theoeval plan --suite smoke-10 --pipelines hyde_cohere_luna_seats10t80_ftsminmatch --approval --cap 10 --resolve-corpus
QDRANT_READ_COLLECTION=chunks_live .venv/bin/python -m theoeval run --suite smoke-10 --pipelines hyde_cohere_luna_seats10t80_ftsminmatch --paid --cap 10 --authorized-by Carter --run-id trial3-live
.venv/bin/python -m theoeval dashboard --host 0.0.0.0
```

**What you should see.**
1. **`plan`** reads the live corpus first (about half a minute, read-only), then prints the dry
   run, the forecast and an approval sheet:
   - `corpus`: the live publish and a digest of its passages, the vector collection and its size,
     and the embedding model. The run records these and refuses if they have changed since;
   - `can_start: true`;
   - `start_needs_usd` near 0.76;
   - `cap_covers`: "the whole plan at its worst, though not every possible re-attempt";
   - no refusals;
   - the manifest the run will record, which holds your cap and your name.

   Nothing is sent.
2. **`run`** prints the same approval sheet, then `run trial3-live: 10 items, live`.
3. **The dashboard** (http://lenovo:3100 from your phone or laptop, not the `0.0.0.0`
   address it prints): open run `trial3-live`. You will see:
   - each question's results;
   - the trace of what each stage kept;
   - the cost of every provider call.

There are no quality scores yet: this trial runs no judging.

**What to look for.**
- **The cost.** The total should be near the expected figure, not the cap.
- **Degraded searches.** Did any search come back "degraded" (a provider failed and the
  search fell back, as production does)? The page says which provider failed.
- **Provider calls.** Each one is recorded with its cost. A call whose usage is unknown
  (`usage_known: false`: it was retried or cut off) is charged its whole worst case.
- **The results.** Do they look like what TheoCorpus shows for the same question today?

**How to stop.** Ctrl-C. The search in progress is recorded as failed, and nothing is
lost. A call cut off mid-flight is recorded at its whole set-aside amount, since its real
cost is unknown, and that counts against the cap if you resume. Running the same `run` command (same `--run-id`, cap and name)
resumes. Earlier spending counts against the cap, and searches already bought are reused,
not bought again. If the cap runs out, the run stops on its own with exit code 4, saying
how far it got.
Searches from a run you stopped don't count towards any score until you resume it, because the
corpus is checked in full only at the end. If a check can't reach the database, the run stops
and says so: run the same command again, and nothing is bought twice.

**How to undo.** Delete `runs/trial3-live` under `~/.local/share/theoeval`. The `cache`
folder beside it holds the retrieval this run bought, shared with every other live run:
delete it too only if no other live run needs it (today none does). Production was only read. Money spent can't be returned. The
run records every dollar in its provider spans, and the dashboard shows them.

## What none of these trials do

- They decide nothing about production. Trial 3 runs production's search as it is and
  changes no setting.
- They judge nothing on the live run. Judging trial 3's results is a later step.
- Trial 1's scores rest on one question, so they show the method works, not which setup
  is better.
