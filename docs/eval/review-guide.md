# The evaluation platform: a review guide for Carter

This guide explains what the evaluation platform is, what has been built, how you can check
each part yourself, and what is not built or not yet proven. It ends with a 17-minute
dashboard tour and what each trial evaluation would cost.

**Nothing here has run for real yet.** Every result you can open today comes from
hand-written examples, invented questions or fake providers. The trials at the end change
that, one small, capped step at a time.

Related documents:
- the plan: issue #686;
- the commands: `docs/eval/runbook.md`;
- the judge's rules: `docs/eval/judging.md`;
- the trial kit (merged in #730): `docs/eval/trials.md`;
- the citation screening plan (#728): `docs/eval/citation-screening.md`.

*Updated 20 Dec 2026 to the merged work, including your reviews of #744 and #745, and the
whole-platform review's corrections. No paid
run or real subscription trial is approved by this guide: each one waits for you.*

## What needs you

The questions need nothing more from you: the 20 new ones (#700, with your amendments), the
known-failure cases (#744) and the old questions' intents, difficulties and expected-work
checks (#745) are merged as you approved them, and their draft tags are cleared (#756).

1. **Read the final wording of new-018 and new-020** (`services/api/theoeval/suites/new_cases.jsonl`).
   They were rewritten to your amendments, and you haven't seen the final text.
2. **Trial 1.** Choose the account whose subscription usage you can spare (`.claude-a` or
   `.claude-b`), confirm on claude.ai that its extra usage is off, then run the judge on the
   prayer example (#758). This uses 7 subscription requests: a safety check, the pilot's repeat of it, and
   5 judging requests.
3. **Give the go-ahead for trial 3,** the first paid search run. The cap is **$10** (your choice, 21 Dec): about $0.36
   is expected, and the cap only has to cover the worst case of one search ($0.76) to start.
   The run stops cleanly if the cap runs out. Details in `docs/eval/trials.md`.
4. **Decide the targets before any final comparison:**
   - how much quality loss you'd accept for a faster or cheaper setup;
   - how fast is fast enough;
   - how cheap is cheap enough.

   Today the only rule is a fixed tie margin of half a point out of 100.
5. **Four smaller decisions**, listed with their options in the gap list:
   - retire the old benchmark's judge;
   - who writes the 20 unseen "holdout" questions;
   - what budgets to test for the setups without Cohere;
   - when a batch of passages is judged reliably enough (question 10). The proposed default
     is the largest batch whose grades, against judging one passage at a time:
     - agree within one grade at least 95% of the time;
     - disagree badly at most 2% of the time;
     - and keep a weighted kappa no more than 0.05 below one-at-a-time judging's own
       repeat kappa.

     The calibration report already applies it (#750) and names that batch; you confirm it
     or change the rule.

## What it is for

TheoCorpus search runs several steps between a question and the cards you see: three kinds of
retrieval, merging, trimming, a Cohere rerank and a final model rerank. Each step costs time
and money, and each can throw away a good passage. The platform answers three questions:

- Which search setup gives better results, and is the difference real?
- Where are good passages lost, and was the loss worth it?
- What does each setup cost in time and money?

It never changes production. It runs the search code on the side and records what happened.
Choosing a new default stays your decision.

## One search, start to finish

The example is the "prayer" example: one question, *"Why do I need to pray if God already
knows what I need?"*, with twelve real public-domain passages. Everything else in it was
written by hand so that the arithmetic can be checked by hand: what each step returns, the
scores, the timings and the grades.

```
the question
   │
   ▼
a search setup ("arm")
   │
   ▼
recorded steps: what each step kept or cut, and why
   │
   ▼
judge grades: 0-4 per passage, plus the set as a whole
   │
   ▼
scores: one number out of 100 per setup
   │
   ▼
the dashboard: compare, then drill down
```

1. **The question.** A *case* is one benchmark question with its intent, its tags and the
   collections it searches.
2. **The setup.** An *arm* is one way of running the search. It is named by three switches,
   in this order:
   - HyDE: a model writes a sample answer to search with;
   - the Cohere rerank;
   - the final model rerank.

   So `111` (shown as `a111`) has all three on, which is production. `110` is production
   without the final rerank. In the run on fake providers, the arms are `f000`–`f111`, plus
   `control`, which is production's exact configuration.
3. **The recorded steps.** Every step records each passage it kept, cut or reordered, and
   why. Each paid provider call is recorded too, with its time and cost.
   - In the prayer example, both setups cut Augustine's commentary on the Sermon on the
     Mount, although it has the top grade, 4.
   - The reason: "rank 4 in church-fathers is past the collection trim of 3". Only the top
     3 Church Fathers passages go on to the Cohere rerank.
4. **The judge.** Claude, on your subscription only, never an API key, does the grading:
   - each passage the search found gets a grade from 0 (useless) to 4 (excellent), with the
     judge never told which setup found it;
   - the set of cards gets two grades: do the cards cover different sides of the question,
     and how useful is the set overall?

   In the prayer example, these grades are hand-written.
5. **The score.** Each setup gets a score out of 100 per question, from five parts:

   - **Ranking (30%).** Are the best passages near the top? This is measured against the
     best order possible from every passage any setup found.
   - **Useful passages (25%).** How many strong passages it shows. Each extra one adds less
     than the last.
   - **Precision (20%).** How much of what it shows is worth reading.
   - **Variety (15%).** The set grade for covering different sides, scaled to 100.
   - **Usefulness as a whole (10%).** The set grade for overall usefulness, scaled to 100.

   The prayer scores, in the dashboard's standard scoring:
   - **Production (`a111`): 75.7.** It shows fewer cards, all worth reading, and its
     hand-written set grade for covering different sides is higher.
   - **Without the final rerank (`a110`): 71.5.** It does better on Ranking (71.8 against
     67.7) and Useful passages (69.9 against 66.7), because it shows more cards.

   A second scoring version, `position-v1`, gives more credit to useful cards near the top.
   It scores `a110` at 72.3. These grades are invented, so the numbers show the arithmetic,
   not which setup is better.
6. **The dashboard.** It shows the scores side by side and says whether a difference is
   bigger than chance. It tests this by resampling the questions, keeping reworded versions
   of one question together. Every number opens to show the records behind it.

## What was built, and how to check it

Every check runs offline and costs nothing. Run the commands from `services/api` of a
checkout on current master. Use a worktree of your own for this and the trials, and leave the
main checkout where it is (other threads link their `.env` from it, and its branch may be in
use). Once:

```sh
git -C ~/repos/body-of-christ fetch origin
git -C ~/repos/body-of-christ worktree add --detach ~/repos/body-of-christ/.claude/worktrees/trials origin/master
cd ~/repos/body-of-christ/.claude/worktrees/trials
~/.local/share/home-server/worktree-setup.sh      # links services/api/.env, makes the venv
cd services/api && .venv/bin/pip install -r requirements-dev.lock
.venv/bin/python -m theoeval --help
```

The same worktree serves the trials (`docs/eval/trials.md`).

None of the offline commands needs the `.env` (#762).

- **Shared formats and the prayer example (step 0).** These are the record formats every
  part uses, the spending rules (nothing paid unless a run is approved and capped), and the
  fake providers.
  - Check: open `theoeval/fixtures/prayer/spec.json`.
  - Check: run `.venv/bin/python -m theoeval validate`.
- **One complete example, end to end (step 1).** The prayer example goes through the real
  recording, scoring and export code. Then the dashboard opens on it.
  - Check: `.venv/bin/python -m theoeval sample`, then
    `.venv/bin/python -m theoeval dashboard --host 0.0.0.0`.
  - Then open `http://lenovo:3100`. Ctrl-C stops it.
- **Question sets and run plans (step 2A).**
  - **The questions.** The old benchmark's 80 questions are moved over exactly; a
    question's wording is never edited, only replaced by a new case.
  - **Question sets:**
    - smoke-10: a quick check;
    - development-30: for comparing setups;
    - legacy-80: the old benchmark;
    - full-100: everything.
  - **Search situations:** a new visitor's default, the 3, 4 and 5 result settings, focused
    search, and the work, issuer and genre filters.
  - **A dry-run plan** counts the requests before anything is spent.
    `estimated_provider_requests` counts one per search step (HyDE and embedding make several
    calls inside theirs). Each stage's `requests_max` is the most calls in one pass, before
    the providers' own retries and before any search is redone. An interrupted run
    resumes without repeating paid work.
  - Check: `.venv/bin/python -m theoeval plan --suite smoke-10 --pipelines hyde_cohere_luna_seats10t80_ftsminmatch`.
    That pipeline name is production's search setup. The command prints the plan and its cost
    forecast and calls nothing.
- **Recording the real search (step 2B).** With recording on, the production search code
  returns exactly what it returns with recording off; a test holds it to that. All eight
  setups run through the real search code on fakes. A switched-off step makes no call.
  - Check: `.venv/bin/python -m theoeval run --fixture prayer --fastlane`.
- **The judge (step 2C).** Judging runs on your subscription only. Before judging, a
  preflight checks:
  - which account it runs on: every judging command starts with `CLAUDE_CONFIG_DIR=` naming
    it, and the preflight refuses without it (#758);
  - that no API key or billing setting is present;
  - that the judge session has no tools, files or memory;
  - that you confirmed extra usage is off.

  Judging stops at the subscription limit and continues when you rerun the command; it never
  buys capacity. The judge never sees setup names or reranker scores.
  - Check: `.venv/bin/python -m theoeval.judge command` prints the `claude` command, with the
    judge's instructions as a placeholder.
  - Check: `.venv/bin/python -m theoeval.judge pilot --run pilot-prayer-1 --dry-run` plans
    trial 1's five requests. It writes the plan under `$THEOEVAL_HOME` and starts nothing.
- **Scores and the dashboard (step 2D).**
  - The score above, in two versions; the dashboard shows the standard one, `original-v1`.
  - The chance test.
  - Seven views (Citations is the seventh) and a question inspector.
  - Check: the tour below.
  - Check: `.venv/bin/python -m pytest -q tests/test_theoeval_scoring.py` tests the plan's
    worked scoring examples.
- **The commands, the forecast and the paid-run path (step 3).**
  - A paid run refuses to start without a cap, an approver's name and a run name. The name
    is recorded as given; what makes it your approval is that only you run paid commands. It also refuses when the cap can't cover one search at its
    worst. During the run, each call's worst case is set aside before it is sent, so the run never passes the cap.
  - A test blocks the network and runs the offline commands (`sample`, `export`,
    `validate`, `plan`, `run --fixture prayer --fastlane`, `compare`, `losses`, `judge
    command`, `judge --help`, `judge pilot --dry-run`, and every paid-run refusal) to prove
    nothing calls out. `serve` and `dashboard` start servers and are left out; `score`,
    `judge prepare`, calibration and the trial rehearsals have tests of their own.
  - Check: `.venv/bin/python -m theoeval --help`.
  - Check: `.venv/bin/python -m pytest -q tests/test_theoeval_offline.py`.
- **The live runner and the calibration tools (step 4 code, not yet run).**
  - The live runner is what trial 3 uses.
  - The calibration tools measure how consistent the judge is, which is what trial 2 starts.
  - Check: add `--approval --cap 10` to the `plan` command above. It prints the approval
    sheet a paid run would record, `can_start: true`, and how many searches the cap covers at
    their worst. With `--cap 0.5` it prints the refusal.

**Gap fixes.** An audit of the plan against the code found about 30 gaps, listed with their
status in `~/overnight/lanes/eval-gaps.md` on the Lenovo. The code fixes go in small PRs.

Merged:
- an empty result list scores zero instead of being skipped;
- a partly judged question is flagged;
- the trace figures count each question once;
- `theoeval score` scores a run against a saved, versioned set of grades (a pool). Runs are
  compared on the same grades only when they are scored on the same pool version. Each judged
  run gets its own pool by default (`RUN-pool`), and each `prepare` into a shared pool adds a
  new version. So for a comparison: prepare and judge every run into the same `--pool NAME`
  first, then score every run with the last `--pool-version` that `prepare` printed;
- time to the first strong card is measured (PR #720); the Speed page doesn't show it yet;
- judging a captured run (G23, PR #724);
- each stored score carries its chance range (G5, #738);
- Reliability lists where the attached passage changes a passage's grade (G6, #726);
- each step's time and cost in the trace, with repeats kept (G9, #725);
- the corpus checks' passage matcher shared with the evaluation (G20, #741);
- shared work counted once in cost (#740);
- calibration: steady and targeted repeats, and a fixed sample extended to five draws
  (#733); the review's follow-ups (#746, #747), and a proposed batch size (#750);
- a subscription limit always stops the judging queue, even when a record fails to write
  (#754, your item 4);
- each passage keeps two grades where attached material changes how it reads: the grade alone
  for how well the search ranked it, and the grade as shown for what the reader got. They are
  never added together (#752, your item 3).

- **Citation-directed retrieval (#728), offline only.** A model names passages it thinks
  answer the question, and a fixed resolver looks each one up. Nothing here has called a
  real model.
  - **The resolver (#737)** gives one of eight plain outcomes per citation, such as found,
    ambiguous or corpus gap, never a bare "hallucinated".
  - **Its test suite (#742)** has 133 hand-checked citations covering every format, alias,
    range, other numbering, missing work and invalid reference. It runs in CI and sits
    outside the 100 questions. Check: `.venv/bin/python -m theoeval.citation_suite run`.
  - **The catalogue and the proposer (#739).** The catalogue lists what the corpus holds, at
    three levels of help (about 500, 12,300 and 26,600 tokens). Every way of citing it shows
    is checked against the resolver. The proposer runs on stand-in models only.
  - **The setups (#734).** The 13 ways to use the answers run on stand-ins under the same
    checks on what may be shown as normal search. A paid run of one is refused.
  - **The Citations tab (#735)** compares each setup with production.
    Check: `.venv/bin/python -m theoeval sample --citations`, then the dashboard.
  - The plan for testing all this cheaply, gate by gate, is `docs/eval/citation-screening.md`.
- **Exact-reference questions.** Two are in the benchmark: "Romans 8:28" (new-007, in
  smoke-10) and "Summa Theologiae I, q. 2, a. 3" (new-008, in full-100). They are scored on
  their own profile, which asks whether the named passage is shown, how near the top, and
  whether it is correctly attributed, not on the overall score.
- **Known failures (#744).** Nine cases, one for each known retrieval failure, sit outside
  the 100 and are never averaged with them. Each says what a failure looks like on the cards
  or in the trace:
  - a verse inside a longer Bible passage;
  - a verse quoted in old English;
  - the same Father shown twice;
  - the Compendium's question-and-answer form;
  - Aquinas's joint replies;
  - neighbouring canons dropped as duplicates;
  - the per-chapter cap;
  - a curia letter's papal authority;
  - one sample-answer prompt for every theologian.
- **Expected-work checks (#745)** follow your ruling. A check that a named work appears is
  recorded in the Quality view's data, not yet shown on screen. It never lowers the score,
  never adds a problem, never reaches the judge, and is never shown as a retrieval failure.
  Tests hold each of these (#751).

## What is not built, or not yet proven

- **Nothing has run for real.** The judge has never graded a real passage, and the live search
  has never run through the platform. The scoring weights are the plan's starting defaults,
  not checked against real grades.
- **The judge is not calibrated.** The calibration run (about 570 subscription requests)
  measures whether it grades consistently. Until then, treat judge grades as provisional.
- **Judging a captured live run** (gap G23) is built but not yet tried on a real run. Three
  commands, the second of which uses your subscription and is yours to run:
  - `.venv/bin/python -m theoeval.judge prepare --source RUN --run JUDGE_RUN` plans the
    judging of the run's passages. The cards searchers actually saw come first, so that if
    the subscription limit is reached, those are the ones already graded (`--scope displayed`
    plans only them);
  - `CLAUDE_CONFIG_DIR=$HOME/.claude-a .venv/bin/python -m theoeval.judge judge --run
    JUDGE_RUN --extra-usage-off-confirmed YYYY-MM-DD` runs the judging on the account you
    name, after the same safety check as trial 1;
  - `.venv/bin/python -m theoeval score --run RUN --pool POOL --pool-version N` then scores
    the run. `judge prepare` prints this command with the right pool and version; copy it
    from there, because once there is more than one pool, `score` without `--pool` refuses.
    To compare several runs, see "the same grades" above: one pool, the last version.
- **Only a real session can confirm some judge facts:**
  - that the login is your subscription with no API key;
  - that the model is exactly the one requested;
  - that the judge's lockdown flag works in non-interactive mode;
  - the wording of the usage-limit message.

  The preflight refuses on the first three. It can't see the limit message: an unrecognised
  one is treated as a judge error, retried, and the queue stops after three in a row. That
  is safe, but trial 1 is where the real wording is learned.
- **Questions.**
  - The 20 new ones are merged with your amendments (PR #700).
  - There are no unseen holdout questions.
  - The 80 old questions now have an intent and a difficulty, and 11 have an expected-work
    check (#745). None has a full list of expected passages.
- **Dashboard gaps:** browser render time and repricing at today's prices are not measured.
  (Since #755 and #759, a setup that can't be compared gets no rank, only a reason, and after
  `theoeval score` every view grades from the same saved pool as `compare`.)
- **Citation-directed retrieval** has never called a real model. The paid path for a proposer
  call, its price, and one proposal shared across the setups that use it are built (#757).
  There is no live proposer yet, so the run command refuses citation setups until you approve
  one, with gate 1's budget.
- **Experiments not yet possible:**
  - the plan's tests of individual retrieval paths have a switch now (PR #721), not yet used
    in a real run;
  - there are no saved experiment definitions;
  - setups without Cohere use production's step sizes (10, 80 and 25 passages), not sizes
    suited to them.
- **The old benchmark's judge** (`scripts/run_eval_suite.py`) still uses an API key, and shows
  setup names and 300-character excerpts. The new judge replaces it.

## A 17-minute dashboard tour

**Every number in these example runs is made up.** Use them to learn the screens, not to
judge setups.

Build four example runs, then start the dashboard:

```sh
cd services/api

# the prayer example: 2 setups, 1 question
.venv/bin/python -m theoeval sample

# 8 setups over 10 invented questions
.venv/bin/python -m theoeval sample --synthetic

# 8 setups through the real search code on fakes
.venv/bin/python -m theoeval run --fixture prayer --fastlane

# citation setups beside production, on invented questions
.venv/bin/python -m theoeval sample --citations

.venv/bin/python -m theoeval dashboard --host 0.0.0.0
```

Then open `http://lenovo:3100`. If another session already uses port 3100 or 8765, add
`--port 3101 --api-port 8766` (any free pair) and open that port instead.

**Words on the screens.** Every view opens with the question it answers, and every number
has a "What is this?" box. The ones the tour uses:
- **Overall score:** the score out of 100. Its five parts are named as above: Ranking,
  Useful passages, Precision, Variety, Usefulness as a whole.
- **Typical time and slow-case time:** the median time, and the time 95% of searches beat.
- **Best trade-off?:** yes when no other setup is at least as good on score, time and cost
  and better on one; otherwise it names the setups that are.
- **Problems:** rule failures, such as rights or attribution, that rule a setup out on their
  own.
- **Compare with:** the setup every other setup is measured against.

**The tour:**

1. **Runs (1 minute).** The home page lists every run. All four carry the same labels
   ("Practice data", "Made-up grades", "No real calls"), so tell them apart by the start of
   the name:
   - `sample-prayer-…` is the prayer example;
   - `synthetic-…` is the invented questions. There are two of these: the one whose setups
     start with `cite_` is the citation run, used in step 7;
   - `fastlane-prayer-…` is the run through the real search code.

   Open the synthetic run without `cite_` setups first: it compares the eight standard
   setups.
2. **Overview (3 minutes).** The leaderboard ranks the setups by overall score. The chart
   plots the score against time, with cost as the size of each dot.
   - Tap any number to see what it means and how it was computed.
   - A setup that can't be compared (scored on a different set of grades, or not wholly
     graded) gets no rank: it shows "–" with its reason and comes last (#755).
   - A setup missing a score, a time, a cost or complete grades says why in place of an answer
     under "Best trade-off?".
   - The Fastlane run opens with a message saying why its setups can't be compared: it has
     passage grades but no grades for the sets of cards, so it shows what each step did and
     cost, not which setup is better. Its Quality view shows only that message.
3. **Quality (3 minutes).** "The score and its parts" for each setup.
   - "Compared with setup …" shows each setup's difference from the setup chosen in "Compare
     with". That is production (`a111`) in the synthetic run.
   - A range that includes zero means the difference may be chance.
   - The bar "How the overall score is weighted" (on Overview, Quality and Reliability) lets
     you try other weights as a what-if. Nothing is saved, and Reset puts the standard
     weights back.
4. **Search steps (3 minutes).** One setup's steps, in order, with how many strong passages
   went in and came out of each ("What each step did").
   - "Strong passages a step threw away" lists each good passage a step cut, beside what was
     kept instead.
   - In the prayer run, pick `a111` to see the Augustine passage cut at the collection trim.
5. **A question (2 minutes).** Open a question from the Overview's list. You see each setup's
   cards in the order shown, with their grades, and every cut passage, with where it was cut.
   The invented questions' cards have no text; the prayer run's cards show theirs.
6. **Speed and Cost (2 minutes).**
   - Speed shows how long each setup takes. Open one search to see its timeline: steps that
     run at the same time overlap, and the steps marked ★ are the chain that sets the total.
   - Cost shows estimated dollars by setup, step and provider. The judge is listed apart: it
     runs on the subscription, never production dollars.
7. **Citations (2 minutes).** Open the citation run (setups starting `cite_`). For each
   citation setup, against production:
   - the new strong passages it found;
   - what became of each citation;
   - how far its passages got;
   - what a fallback would have done.

   Same-budget and bigger-pool setups are listed apart.
8. **Reliability (1 minute).**
   - "Did the searches finish?": failed and retried searches.
   - "How close each setup's results are to …" the compared setup: how many passages it
     shares with it, whether its first strong card is the same, and the score difference.
   - "Grading": the judging status.

If any screen leaves you unsure what a number means, that is a bug in the dashboard: please
say which one.

## The trials: cost, and what each tells us

The numbers follow eval2b's trial kit (`docs/eval/trials.md`). Trials 1 and 2 use the offline
sample run's prayer question; trial 3 is independent of them. The kit gives the exact
commands, a rehearsal on fakes, and how to stop and undo. The figures below are the
platform's own forecasts, at the pinned production prices of 23 September 2026.

**Trial 1: the judge on the prayer example**
- **What runs:** the safety check (1 short test call), which the pilot repeats, then 5 judge
  requests: 2 batches of passages, 2 sets and 1 comparison.
- **Cost:** subscription only. 7 requests, $0. The plan sets aside about 62,000 tokens for
  them; that is an estimate, not a ceiling, since a request may be tried up to three times
  and the judge's thinking is not counted.
- **It tells us:** whether real judging works on your subscription. Then `theoeval score`
  scores the prayer example against the judge's grades, and the dashboard shows the judge's
  grades in place of the hand-written ones (#759). To see the hand-written ones beside them,
  open a fresh `sample` run.

**Trial 2: the calibration pilot, first question**
- **What runs:** the prayer question from the offline sample run (trial 1's first step).
  About ten passages are judged one at a time and again in a batch of 25, plus two result
  lists (one again in reversed order) and one comparison both ways round.
- **Cost:** subscription only: a safety check and 16 judging requests, at most 48 with
  retries. The kit prints the exact count before anything runs.
- **It tells us:** how long real judge requests take and how many tokens they use, so the
  full calibration (about 570 requests) can be forecast.

**Trial 3: one paid live search run**
- **What runs:** production's setup on the 10 smoke-10 questions.
- **Cost:** about **$0.36** expected, under a **$10 cap**. The worst case is $0.76 for one
  search and $7.59 for all ten, with every provider call's own retries billed; if every search
  were also redone up to five times it would be $45.54, the figure the approval block prints
  as `worst_case_usd` (the forecast block above it prints the $7.59 figure under the same
  name). The cap has to cover only one search's worst case to start; the run stops cleanly at the cap,
  so $10 covers all ten searches at their worst, short of redoing them. Only what is used is spent.
- **It tells us:** that live search runs through the platform, and whether its costs match
  the forecast. Its searches are kept so they can be judged later (see G23 above).

**For later, for comparison:**
- All eight setups on smoke-10: about $1.25 expected. The cap only has to cover one search at
  its worst; `plan --approval` prints how far a given cap goes. Judging: at most 2,160 passages
  (fewer once passages shared between setups are counted once) if only the cards shown are judged (`--scope displayed`), more with every stage's passages,
  and 80 sets.
- Production on development-30: about $1.07 expected.

None of these runs until you say so: a paid run refuses to start without your cap and your
name on it.
