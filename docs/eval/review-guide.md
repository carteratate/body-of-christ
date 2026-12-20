# The evaluation platform: a review guide for Carter

This guide explains what the evaluation platform is, what has been built, how you can check
each part yourself, and what is not built or not yet proven. It ends with a 15-minute tour
of the dashboard and what each trial evaluation would cost.

Nothing described here has been run for real yet. Every result you can open today comes from
hand-written examples, invented questions or fake providers. The point of the trials at the
end is to change that, one small, capped step at a time.

The plan this follows is issue #686. The operator commands are in `docs/eval/runbook.md` and
the judging rules are in `docs/eval/judging.md`.

## What it is for

TheoCorpus search runs several steps between a question and the cards you see: three kinds of
retrieval, merging, trimming, a Cohere rerank and a final model rerank. Each step costs time
and money, and each can throw away a good passage. The platform answers three questions:

1. **Which search setup gives better results, and is the difference real?**
2. **Where are good passages lost, and was the loss worth it?**
3. **What does each setup cost in time and money?**

It never changes production. It reads the search code, runs it on the side and records what
happened. Choosing a new default stays your decision: the platform shows evidence, it never
ships anything.

## How one search is evaluated, start to finish

The example used throughout is the "prayer" example: one question, *"Why do I need to pray if
God already knows what I need?"*, with twelve real public-domain passages. Everything else
about it (which passages each step returns, the scores, the timings and the grades) was
written by hand, so the arithmetic can be checked by hand.

```
 question ──> search setup ──> recorded steps ──> judge grades ──> scores ──> dashboard
 (the case)   (an "arm")       (what each step    (0-4 for each    (one number  (compare,
                                kept or cut)       passage, and     per setup)   drill down)
                                                   the set as a
                                                   whole)
```

1. **The question.** A *case* is one benchmark question with its intent, its tags and the
   collections it searches. The prayer case searches the Bible, the Summa, the Church Fathers
   and the theologians.
2. **The search setup.** An *arm* is one way of running the search. Arms are named by three
   switches, in this order: HyDE (a model writes a sample answer to search with), Cohere
   rerank, and the final model rerank ("listwise"). So `111` means all three are on, which is
   production. `110` is production without the final rerank. The prayer example has two arms,
   `a111` and `a110`.
3. **The recorded steps.** As the search runs, every step records each passage it kept, cut
   or reordered, and why. For example: *"rank 4 in church-fathers is past the collection trim
   of 3."* Each call to a paid provider is also recorded, with its time and cost. In the
   prayer example, both arms cut Augustine's commentary on the Sermon on the Mount at the
   collection trim, although it is graded 4, the top grade.
4. **The judge.** A model (Claude, on your subscription only, never an API key) reads each
   passage the search found, without knowing which setup found it, and grades how useful it is
   for the question, from 0 (useless) to 4 (excellent). It also grades the set of cards as a
   whole: do they cover different sides of the question, and is the set useful overall? In
   the prayer example these grades are hand-written.
5. **The score.** Each setup gets one score out of 100 per question, built from five parts:

   | Part | Weight | What it asks |
   |---|---:|---|
   | Ranking | 30% | Are the best passages near the top? |
   | Useful passages | 25% | How many strong passages does it show? |
   | Precision | 20% | How much of what it shows is worth reading? |
   | Complement | 15% | Do the cards cover different sides of the question? (the set judge) |
   | Overall | 10% | The set judge's overall grade for the cards. |

   In the prayer example, production (`a111`) scores **75.7** and the setup without the final
   rerank (`a110`) scores **72.3**. Production shows fewer cards, but all of them are worth
   reading, and the hand-written set grades say they cover more sides of the question.
   (These numbers come from hand-written grades. They show the arithmetic, not which setup is
   better.)
6. **The dashboard.** The dashboard shows the scores side by side. It says whether a
   difference is bigger than chance (by resampling the questions), and lets you open any
   number to see exactly which records it came from.

## What was built, step by step

The plan has five build steps (0 to 3, with step 2 split into four parts) and one experiment
step (4). Steps 0 to 3 are built and merged. Step 4 is the trials, which need you.

Every check below runs offline and costs nothing. Run them from `services/api`, after the
one-time setup in `docs/eval/runbook.md` ("Local setup").

### Step 0: shared definitions and the prayer example

**What it is.** The record formats every part reads and writes. Examples: a recorded step, a
provider call, a judgment, a score. It also has the rules on spending (nothing paid unless a
run is approved and capped), fake providers for tests, and the prayer example.

**Check it yourself.**
- Open `services/api/theoeval/fixtures/prayer/spec.json`: the hand-written example.
- `.venv/bin/python -m theoeval validate` checks every record and question.

### Step 1: one complete example, end to end

**What it is.** The prayer example runs through the real recording, scoring and export code,
with fakes standing in for the providers. Then the dashboard opens on it.

**Check it yourself.**
```sh
.venv/bin/python -m theoeval sample      # builds the example run
.venv/bin/python -m theoeval dashboard   # opens it at http://localhost:3100
```
On the Lenovo, add `--host 0.0.0.0` to `dashboard` and open `http://lenovo:3100` from your
phone or laptop. Ctrl-C stops it.

### Step 2A: the question sets and run plans

**What it is.**
- **The 80 benchmark questions.** The 80 questions from the old benchmark, moved over exactly.
  `cases.jsonl` is never edited; a reworded question becomes a new case.
- **Question sets.** Named subsets, each inside the next: smoke-10, development-30, legacy-80
  and full-100.
- **Search situations ("scenarios").** What a new visitor gets by default, the 3, 4 and 5
  result settings, focused search, and the work, author and genre filters.
- **A dry-run plan.** It lists every search and judge request a run would make, before
  anything is spent.
- **Resuming.** An interrupted run picks up where it stopped, never repeating paid work it
  already has.

**Check it yourself.**
- `.venv/bin/python -m theoeval plan --suite smoke-10 --pipelines hyde_cohere_luna_seats10t80_ftsminmatch`
  prints the plan and its cost forecast. Nothing is called.
- The questions are in `services/api/theoeval/suites/cases.jsonl`.

### Step 2B: recording the real search

**What it is.** The production search code now records every step's decisions when asked to.
With recording on, it returns the same results it returns with recording off; a test holds it
to that. The eight setups (`000` to `111`) run through the real search code with fake
providers. A switched-off step makes no call at all.

**Check it yourself.**
- `.venv/bin/python -m theoeval run --fixture prayer --fastlane` runs all eight setups and
  production through the real search code on fakes.
- The table of recorded steps is in `docs/eval/eval-platform-contracts.md`, "Tracing the
  real runner".

### Step 2C: the judge

**What it is.** The judge runs only on your Claude Code subscription. Before any judging it
runs a preflight, which checks:
- that no API key or billing setting is present;
- that the judge session has no tools, files or memory;
- that extra usage is off (you confirm that on claude.ai and pass the date).

After the preflight:
- **The queue.** Judging stops at the subscription limit and resumes later. It never buys
  capacity.
- **Anonymous passages.** The judge never sees which setup found a passage, the setup names or
  the reranker scores.
- **The rubrics.** There are three: passage grades, set grades, and comparisons between two
  setups' sets.

**Check it yourself.**
- `.venv/bin/python -m theoeval.judge command` prints the exact `claude` command the judge
  runs.
- `.venv/bin/python -m theoeval.judge pilot --run pilot-prayer-1 --dry-run` plans the prayer
  pilot (five requests) and starts nothing.
- Read `docs/eval/judging.md`.

### Step 2D: scores, uncertainty and the dashboard views

**What it is.**
- **Scoring.** The five-part score above, in two versions: `original-v1` and
  `position-v1`. The second gives more credit to useful cards near the top.
- **Whether a difference is real.** It resamples whole question families, so near-duplicate
  questions don't count twice.
- **The views.** Six of them (Overview, Quality, Trace, Latency, Cost, Reliability), plus a
  question inspector.

Every number on the dashboard opens to show how it was computed and which records it came
from.

**Check it yourself.**
- The tour below.
- `.venv/bin/python -m pytest -q tests/test_theoeval_scoring.py` checks the plan's worked
  scoring examples.

### Step 3: putting it together

**What it is.**
- **The commands.** `validate`, `plan`, `run`, `compare`, `score`, `losses`, `judge`,
  `sample` and `dashboard`.
- **The forecast.** It puts a dollar figure on a plan.
- **A paid-run path.** It refuses to start without a cap you approved, the approver's name
  and a run name. It stops at the cap.
- **A test that proves nothing calls out.** It blocks the network and subprocesses and runs
  every command.

**Check it yourself.**
- `.venv/bin/python -m theoeval --help`
- `.venv/bin/python -m theoeval losses --run <a sample run>` lists every passage a step cut,
  with its grade. A sample run's name is printed by `sample`.
- `.venv/bin/python -m pytest -q tests/test_theoeval_offline.py` is the no-live-calls proof.

### Later fixes from the gap audit

An audit of the plan against the code found about 30 gaps. The code ones are being fixed in
small pull requests:
- an empty result list scores zero instead of being skipped;
- a partly judged question is flagged and not ranked;
- the trace figures count each question once;
- scores can be pinned to a frozen set of judge grades (`theoeval score`);
- the latency milestones are separated.

The list and its status are in `~/overnight/lanes/eval-gaps.md` on the Lenovo.

## What is not built, or not yet proven

Be sceptical of anything not on this list too. This is what we know:

- **Nothing has run for real.**
  - The judge has never judged a real passage.
  - The live search has never been run through the platform.
  - Every grade you can see is hand-written or invented.
  - The scoring weights are the plan's starting defaults. They are not yet checked against
    real judge grades.
- **Some judge facts can be confirmed only by a real session.** The preflight refuses if any
  of these differs:
  - that the subscription login reports no API key;
  - that the model is exactly the one requested;
  - the names of the fields in the usage-limit message.
- **The judge is not calibrated.** The calibration run (about 570 subscription requests)
  measures whether the judge grades consistently, and how many passages it can grade at once.
  It has not run. Until it does, treat judge grades as provisional.
- **The 20 new questions** are in PR #700, waiting for your read. Until it merges, the
  full-100 question set is unavailable.
- **There is no holdout set.** All questions are "development" questions. The plan wants 20
  unseen ones later.
- **No decision rules yet.** There are no targets for quality loss, latency or cost. The only
  rule is a fixed half-point tie margin. You should set these before any finalist
  comparison.
- **Setups without Cohere** reuse production's seat budgets, so they are compared at equal
  budget only, not at budgets suited to them.
- **Some dashboard gaps.**
  - The dashboard scores each run against its own grades, not against a frozen set of judge
    grades. The `score` and `compare` commands do use the frozen set.
  - Browser render time and repricing at today's prices are listed as missing.
  - Live runs record paid calls only, so "time to first backend result" is unavailable for
    them.
- **The old benchmark's judge** (`scripts/run_eval_suite.py`) still uses an API key and shows
  the judge setup names and 300-character excerpts. The new judge replaces it. Whether to
  retire the old one is your decision (question C6 in the gap list).

## A 15-minute dashboard tour

Build three example runs, then open the dashboard:

```sh
cd services/api
.venv/bin/python -m theoeval sample                  # the prayer example: 2 setups, 1 question
.venv/bin/python -m theoeval sample --synthetic      # 8 setups over 10 invented questions
.venv/bin/python -m theoeval run --fixture prayer --fastlane   # 8 setups through the real search code, no grades
.venv/bin/python -m theoeval dashboard --host 0.0.0.0
```

Then open `http://lenovo:3100`.

1. **Runs (1 minute).** The home page lists every run. Each has a label saying what it is:
   the hand-written example, the synthetic run, or the run on fake providers. Open the
   synthetic run first; it is the only one with enough questions to compare setups.
2. **Overview (3 minutes).** The leaderboard ranks the setups by score. The chart plots
   score against time, with cost as the size of each dot.
   - Tap any number to see how it was computed.
   - A setup that is worse than another on score, time and cost together is "dominated".
   - "Not comparable" means its questions were not all fully judged.
   - What good looks like: production (`111`) near the top, and the cheaper setups below it
     or slower.
3. **Quality (3 minutes).** The five parts of the score for each setup. "Against the
   baseline" shows each setup's difference from production, with a range.
   - A range that includes zero means the difference may be chance.
   - You can change the weights to see what would happen if you cared more about one part.
     Nothing is saved, and Reset puts the standard weights back.
4. **Trace (3 minutes).** One setup's steps, in order, with how many strong passages went in
   and came out of each.
   - "Strong passages lost" lists each good passage a step cut, beside what was kept instead.
   - What good looks like: the trims losing few strong passages.
   - Open the prayer run's Trace for `a111` to see the Augustine passage cut at the
     collection trim.
5. **A question (2 minutes).** From the Overview's question list, open one question.
   - You see each setup's cards in the order shown, with grades, the passage text, and every
     passage that was cut and where.
6. **Latency and Cost (2 minutes).**
   - Latency shows how long each setup takes. Open one attempt to see its timeline: steps
     that run in parallel overlap, and the critical path is the chain that sets the total.
   - Cost shows the estimated dollars per setup, per step and per provider. The judge always
     shows $0 in production dollars, because it runs on the subscription.
   - In example runs, all of these numbers are made up.
7. **Reliability (1 minute).**
   - Failed and retried attempts.
   - How often the best passage stays the same across repeats.
   - The judging status: which grades are complete, and any paused or refused judging.

If any screen leaves you unsure what a number means, that is a bug in the dashboard: please
say which one.

## What each trial would cost, and what it would tell us

Eval2b is preparing the trial kit (`docs/eval/trials.md`): exact commands, a rehearsal on
fakes, and how to stop and undo each trial. The figures below come from the platform's own
forecasts. Dollar amounts use the pinned production prices of 23 September 2026.

| Trial | What runs | Cost | What it tells us |
|---|---|---|---|
| 1. The judge on the prayer example | The preflight, then 5 judge requests: 2 batches of passages, 2 sets and 1 comparison | Subscription only: 5 requests, at most about 62,000 tokens. $0 | Whether real judging works end to end on your subscription, and how the judge's grades compare with the hand-written ones |
| 2. The calibration pilot, first question | One real question's passages, judged alone and in a batch of 25, plus its sets | Subscription only: roughly 15 to 20 requests. The trial kit gives the exact count; it needs a captured search (trial 3) as its source | How long real judge requests take and how many tokens they use, so the full calibration (about 570 requests) can be forecast |
| 3. One paid live search set | Production's setup on the 10 smoke questions, under a cap you set | Expected about **$0.36**. Worst case **$21.09**, and **$126.54** if every request is retried as often as the code allows. A cap of a few dollars stops it long before the worst case. Judging its results: about 270 passages and 10 sets, on the subscription | That live search runs through the platform and its costs are what the forecast says. With judging, the first real scores for production |

**For later, for comparison:**
- **All eight setups on the 10 smoke questions:** about $1.25 expected, $82 worst case, $506
  with retries. Judging: about 2,160 passages and 80 sets.
- **Production on development-30:** about $1.07 expected.

None of these runs until you say so: a paid run refuses to start without your cap and your
name on it.
