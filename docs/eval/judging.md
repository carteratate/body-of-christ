# Evaluation platform: subscription-only judging (step 2C)

Map issue #686, step issue #691. The code is `services/api/theoeval/judge/`; the module
docstrings carry each contract in full. Judging runs only on Carter's Claude Code
subscription. It refuses everything else and never falls back to an API key, usage
credits or another provider.

## The command it runs

Every judge request is one fresh, non-interactive Claude Code session. It runs in an empty
temporary directory outside Git (`/tmp/theoeval-judge-*`), and the prompt goes in on stdin.
Its environment holds only `PATH HOME USER LANG LC_ALL LC_CTYPE TERM TMPDIR
CLAUDE_CONFIG_DIR` (whichever of these are set) plus `DISABLE_AUTOUPDATER=1`:

```
claude -p --output-format stream-json --verbose --model claude-opus-5-6 --effort high \
  --safe-mode --tools "" --strict-mcp-config --disable-slash-commands \
  --no-session-persistence --permission-mode dontAsk --permission-prompts none \
  --system-prompt "<rubrics.SYSTEM_PROMPT>"
```

`python -m theoeval.judge command` prints it. `--safe-mode` turns off CLAUDE.md, memory,
skills, plugins, hooks and MCP servers, and leaves the subscription login working. `--bare`
can't be used because it accepts only an API key. `--system-prompt` replaces the default
prompt, so no machine, repo or memory section is sent.

The judge checks each session's `system/init` event before it uses the answer. The session
must have no tools and no MCP servers. Its `apiKeySource` must be `"none"`, which is the
subscription login. It must be on the requested model, with no substitution, and its `modelUsage` must name that model. Any
`modelUsage` provider other than `firstParty` stops the queue.

## Preflight

`theoeval.judge.preflight.preflight()` runs the checks below in order and records each one.
The queue won't dispatch without a passing report for the same command, model and effort.

1. **Environment.** The session gets the allowlisted environment only. Billing and provider
   variables (`ANTHROPIC_*`, `CLAUDE_CODE_USE_*`, `AWS_*`, proxies and the like) are reported
   by name and never passed. A planted canary variable must not reach the session.
2. **Workdir.** The working directory is fresh, empty and outside any Git checkout.
3. **Account.** `CLAUDE_CONFIG_DIR` names the account to judge on, as a full path to a
   directory (`$HOME/.claude-a` or `$HOME/.claude-b`). Unset, the preflight refuses before
   starting any process: `claude` would read `~/.claude`, which may hold another, stale
   login. A relative path or a literal `~` is refused too, since the judge runs in its own
   folder where they would name another directory. The queue then refuses a judge whose
   `CLAUDE_CONFIG_DIR` differs from the one the preflight checked.
4. **Settings.** The named account's and the managed settings set no `apiKeyHelper`, no
   billing variable in `env`, no AWS or GCP auth helper and no non-claude.ai
   `forceLoginMethod`. Managed settings define no hooks, because `--safe-mode` doesn't turn
   those off.
5. **CLI version.** `claude --version` is at least 2.1.295, the first release whose
   rate-limit events report whether usage credits are on.
6. **Login.** `claude auth status --json` shows a `claude.ai` login on `firstParty` with a
   `pro` or `max` plan, read from the directory `CLAUDE_CONFIG_DIR` names (its
   `configDirectory`; a different one refuses). The line names the account as the CLI
   reports it, `<email> (<config directory>)`, so the operator confirms which login pays
   before anything runs. Only the terminal shows the email. The run's
   `judge_preflight.json` and `judge_preflight_failed.json` (local, outside Git, never
   exported) replace it with `<email>` and keep the config directory. The org ID is stored
   only as a 12-character digest.
7. **Extra usage.** No command reports it, so the operator confirms on claude.ai that extra
   usage is off and passes the date they checked (`--extra-usage-off-confirmed`), which must
   be no more than a week old. A clean
   environment alone doesn't guarantee zero spend.
8. **Canary.** One short judge call goes through the exact judge command. Its workdir holds
   a CLAUDE.md with a random token. The call passes only if the session reports no tools, no
   MCP servers, the subscription login and the requested model, and the token appears
   nowhere in the output. The model must also report no instructions beyond the system
   prompt, the canary and the context Claude Code adds itself (below), which catches
   user-level memory as well as the planted file. This is the only check that uses
   subscription capacity.

   **What the judge sees besides our prompt.** Claude Code adds a few lines to every session,
   even with `--safe-mode` and `--system-prompt`: the login's email address, the empty
   workdir, the operating system, the model's name, the date and some general advice on
   files and `curl`. No documented flag removes them on a subscription login (`--bare` does,
   but it needs an API key). They say nothing about the question or the passages.
   `theoeval/judge/cli_context.py` lists each line, and the canary accepts a line only when
   the whole of it matches and its values are this session's own (this account's email, this
   workdir, this machine's platform and OS release, this model, today's date give or take a
   day). Only the shell's name and the knowledge cutoff's month are free, within a fixed form.
   An answer without the line naming the model, or with other fields, fails too: the model
   left something out or put it elsewhere. Anything else fails the check, and
   the lines it didn't recognise are printed and kept in the report's `canary_unrecognised`,
   with email addresses removed. After a Claude Code update rewords its lines, the check
   fails until someone reads the new line and adds it to that file.

   The canary runs once, before a session's first request. Each request after it is checked
   for tools, MCP servers, the login and the model, but isn't asked again what context it
   had. It runs the same command, in the same workdir, with the same environment.

   What must never reach the judge, and the test that holds it:

   | Kept out | Test |
   |---|---|
   | CLAUDE.md, memory, git status, hooks, skills, any unknown line | `test_theoeval_judge_cli_context.py`: `test_anything_added_to_it_fails_and_is_reported`, `test_text_slipped_into_a_known_line_fails` |
   | Judging after such a canary | `test_a_contaminated_session_never_judges` |
   | Earlier requests and answers | `test_every_judge_call_is_a_fresh_session_holding_only_its_own_prompt` |
   | Setup and pipeline names, their models, retrieval scores | the same test, and `test_prompts_carry_no_identity_score_or_rank` in `test_theoeval_judge.py` |

   The date and the workdir's random name differ between sessions, so two gradings of the
   same passage don't get byte-identical input. No effect on grades is expected, and none has
   been measured.

A failed check changes nothing: planned jobs stay pending, and
`python -m theoeval.judge export --run RUN --out FILE` writes them out.

**No paid path.** The judging modules (`theoeval/judge`, `theoeval/calibration`) import no
provider SDK, HTTP client, the API-billed benchmark judge (`app/rag/compare/judge.py`) or
the paid search path; only `backend.py` starts a process; and the environment is read only
to hand the operator's to the preflight and the backend, which pass the allowlist alone.
`tests/test_theoeval_judge.py` checks all of that, that `ClaudeSubscriptionBackend` is the
only backend anything builds, that the queue refuses a backend billing anything else, and
that the child never gets a key or token. A limit, billing event or breach stops the
queue; nothing falls back.

## Queue

`theoeval.judge.queue.JudgeQueue`:

- **Jobs and isolation.** Each job covers one question, and the queue starts at concurrency
  one. `max_jobs` and `max_tokens` are per-run ceilings: a resumed session counts what
  earlier sessions dispatched and used. Each job's worst-case
  tokens are reserved before it is dispatched. Unknown usage counts as the full reservation.
- **Pause.** The queue checks `should_pause()` before each dispatch. The pilot command
  pauses when a file named `PAUSE` is in the run directory.
- **Subscription limit.** A `rate_limit_event` with `rejected` or `credits_required`, or a
  usage-limit result, stops scheduling. In-flight jobs drain, and the report lists the
  remaining jobs and the reset time. A limited try isn't a failed try. Nothing ever buys
  capacity.
- **Billing or isolation breach.** Credits or overage that are on or in use, a rate-limit
  event in a shape the checks don't know, or a session with
  tools, an API key or a different model, all stop
  the queue at once and are recorded as `refused`. The run then refuses any preflight made
  before the breach. A new preflight is not enough to resume either: its attestation is a
  date and cannot show that extra usage was turned off since. Check at claude.ai, then rerun
  with `--refusal-checked STOP`, where STOP is the time the refusal prints. It names that one
  stop, so a flag left in your shell history never acknowledges a later one; it is recorded,
  so each stop needs it once. A prompt that fails the leak check is not a breach: it closes its job
  as unjudgeable (`leak check: …`), which blocks complete scoring.
- **Retries.** Retries are capped at `max_tries`. Only invalid output, a backend error and
  an interrupted try count against the cap. Every try's judgments are kept, so `invalid`,
  `uncertain` and `abstained` stay distinct.
- **One queue per run.** A second queue on the same run is refused.
- **Backend errors.** Three errors in a row (`Limits.max_consecutive_errors`) stop the run,
  so a CLI that fails fast isn't called for every job.
- **Restart.** A job is done once it has a terminal event. If a job was dispatched but has
  no outcome when the queue restarts, it is recorded `interrupted` and retried. If all of
  its judgments were written but its event was not, the event is rebuilt from those
  judgments and the job isn't judged again. A try with only some judgments stored is
  `interrupted`.

Run directory files:

- `judge_jobs.jsonl` and `judge_events.jsonl` hold the jobs and their events. They are
  registered with `artifacts.register_append_only`.
- `judgments.jsonl` holds the judgments.
- `provider_spans.jsonl` holds one span per try, billed as `subscription`, with no dollars.
- `judge_preflight.json` holds the passing preflight report of the account that judges the
  run; a failed preflight goes to `judge_preflight_failed.json` instead. A run is judged on
  one account: a passing preflight on another account is refused, because the measurement
  names one account. Finish the run there, after its limit resets. (A run pinned to an
  account that judged nothing yet is freed by deleting its `judge_preflight.json`.)
- `judge_refusal_checked.json` records the last billing or isolation stop you checked (below).
- `judge_queue.json` holds the last queue session's report: how it stopped, what is left or
  exhausted, the tokens it used, and the limits it applied. Each session that finishes
  overwrites it; a refused or crashed session leaves the previous one, which its `at` dates. The
  dashboard reads its retry cap from this file; the job and event files remain the record.

## What the judge sees

The judge sees the question, the rubric, anonymous IDs (`P1`… for passages, `C1`… for
cards, `A1`/`B1`… for the two sides of a preference), the full stored text, the attribution
facts in `hashing.JUDGE_VISIBLE_FACTS` and, for the displayed variant, the attached context.
Retrieved text sits inside `<passage>` and `<context>` fences, and the system prompt treats
it as quoted data.

The judge never sees pipeline or arm names, scores, ranks, costs, survival, overlap,
collections, IDs, hashes or file names. `anonymity.assert_no_leaks` checks every prompt for
the run's identities before it is sent.

Batch order is shuffled with a seed. Set and preference jobs keep display order. A
deterministic sample of preferences swaps sides, and `Judgment.swapped` maps the answer
back to the runner's order.

Retired, moved, removed and held passages are never sent. Excerpt-only passages are sent
whole, as stored. A passage whose text no longer matches its hash is unjudgeable, never
silently replaced.

## Rubrics

The three rubrics are in `rubrics.py`: `passage-v1`, `set-v1` and `preference-v1`. Each
version is its name plus a digest of its exact text, so an edited rubric never reuses a
grade.

## Splitting and validation

Token counts are estimated at 3 UTF-8 bytes per token, which errs toward splitting. Passage
batches are split between intact passages, at most `Budget.max_batch` (default 10) per
batch. A passage that doesn't fit alone with its output headroom is unjudgeable. Sets and
preferences are never split, and a set too large to fit is unjudgeable. Unjudgeable jobs are
stored with `unjudgeable` judgments, and `QueueReport.complete` stays false.

Validation rejects the whole try when:

- the output isn't exactly one JSON object;
- an ID is missing, repeated or unknown;
- a set's cards are out of order, or the first card is labelled anything but `distinct` or
  `none`;
- a grade is outside 0–4, or isn't an integer;
- a grade of 2 or more has no supporting quotation, or the quotation isn't in the passage
  or its context (typography and `…` elisions are normalized);
- a field has the wrong type.

## Pools

Pools live at `$THEOEVAL_HOME/pools/<name>/v<k>.json`, outside any run. Each version is
written once and can only add entries to its parent. An entry is a raw subject hash per
case, with every sighting's provenance and every distinct attached context. Exact
equivalents merge. Nothing merges on similarity alone, so two translations stay two
entries.

`PoolGrades.grade()` counts a queue judgment only when its try completed
(`JobBook.complete_batches()`). The displayed variant of a passage with no attached context
is its raw grade. It returns the median of the valid draws, keeping every draw. Otherwise
it returns `Unknown(not_in_pool | unjudged | no_valid_draw | unjudgeable)`, never 0.
`coverage()` gives the judged fraction.

## Raw and displayed-context grades

Some cards show a passage with attached material, such as an objection beside its reply.
Such a passage can have two grades:

- **Raw:** the passage alone, as retrieval found it.
- **Displayed-context:** the passage as the reader saw it, with what was attached.

Both are judged blind and stored as separate judgments. Each is the median of its own
draws. Which one a measure uses:

| Measure | Grade | Why |
|---|---|---|
| The pool, R, nDCG@3 and @5, stage and trace figures, recall | raw | They measure retrieval and ranking. The pool's ideal ordering is built from raw grades, so the cards are ranked on the same kind of grade. |
| Y (yield) and P (signal) | displayed-context, when the card had attached material | They measure what the reader got from the cards shown. |
| C and H | set grades | The judge reads the displayed set as shown. |
| Diagnostics beside Q (strong precision, weak burden, hit@k, first strong rank, known recall), the grade histogram and rank curve | raw | They describe what retrieval put on the cards, comparable across arms whatever each attached. |

The rules:
- A card counts once in each measure, so the two grades are never added together or
  averaged into one.
- A card with no attached material has one grade: its raw grade serves everywhere.
- If a card shown with attached material has no valid displayed-context grade (not judged
  yet, or no valid draw), its raw grade stands in for Y and P. The attempt is flagged with
  how many cards this happened to, so the figure is never silently mixed.
- The displayed-context judgments that a score uses are listed among its contributing
  judgments. The Reliability page lists where the two grades differ
  (`judge.context`, #726).

Today's live runs record attached material as stage events (an objection stitched beside
its reply) but give the passage no context hash, so its displayed variant is not judged
yet. Those cards keep their raw grade for Y and P, and the attempt is flagged. When an
attempt records what it attached, only the cards it attached material to take the
displayed-context grade: a card it showed alone keeps its raw grade, even if another arm
showed the same passage with context. A run that records no attachments (the fixtures)
goes by the passage record.

## First real run (Carter)

From `services/api`:

```
.venv/bin/python -m theoeval.judge pilot --run pilot-prayer-1 --dry-run
CLAUDE_CONFIG_DIR=$HOME/.claude-a .venv/bin/python -m theoeval.judge preflight --extra-usage-off-confirmed YYYY-MM-DD
CLAUDE_CONFIG_DIR=$HOME/.claude-a .venv/bin/python -m theoeval.judge pilot --run pilot-prayer-1 --extra-usage-off-confirmed YYYY-MM-DD --max-jobs 1
.venv/bin/python -m theoeval.judge status --run pilot-prayer-1
```

The pilot plans five jobs for the prayer fixture: two passage batches, two sets and one
preference, about 62k worst-case tokens. Rerunning `pilot` with the same `--run` resumes it.

The first run checks facts that only a real session can confirm, because the fakes follow
the documented Agent SDK shapes:

- `claude auth status --json` reports `authMethod: "claude.ai"` and the plan name;
- the init event's `model` is exactly `claude-opus-5-6`;
- `apiKeySource` is `"none"` under the subscription login;
- `--safe-mode` accepts `-p`;
- the rate-limit event's field names, when one comes.

If any of the first four differs, the preflight refuses rather than proceeding. The CLI
sends a rate-limit event only when the limit status changes, so the canary usually sees
none, and it cannot prove the event's field names in advance. What keeps judging off paid
usage is extra usage being off on claude.ai, which `--extra-usage-off-confirmed` records you
checked. The rate-limit checks are a second line: overage on or in use, a `credits_required`
rejection, or an event in a shape they don't know (no `status` of `allowed`,
`allowed_warning` or `rejected`) stops the queue as a billing stop, whether it comes in the
canary or in a job.

## Judging a captured run

A traced run (live or replayed) holds no grades. It is judged in a judging run of its own,
which `theoeval score` then reads. From `services/api`:

```
.venv/bin/python -m theoeval.judge prepare --source RUN --run RUN-judge --scope displayed --prefer a111 a110
CLAUDE_CONFIG_DIR=$HOME/.claude-a .venv/bin/python -m theoeval.judge judge --run RUN-judge --extra-usage-off-confirmed YYYY-MM-DD --max-tokens N
.venv/bin/python -m theoeval score --run RUN --pool RUN-pool --pool-version N
```

`prepare` prints the exact `score` command, with the pool version it chose. Name the pool
and version: once a calibration run, a pilot or a second captured run exists under the
home, `score` cannot choose one alone.

- `prepare` makes the pool from every passage any arm, stage or repetition of the source
  saw. It is version 1 of `RUN-pool`, or a new version of the pool `--pool` names, adding
  this run's discoveries. It plans only what this run saw: a shared pool's other entries are
  left to the runs that saw them. A passage another judging run of the pool has graded or
  still has planned is not planned again; its grades count here through the pool. It copies the cases, passages and texts the judge needs
  into the judging run. It plans jobs in this order:
  1. every displayed card;
  2. one set job per displayed set of a completed, quality-eligible attempt (the sets
     scoring reads);
  3. the `--prefer` comparisons;
  4. the rest of the pool.
- The queue runs jobs in planning order, and a retried job goes back to its planned place.
  So a ceiling or the subscription limit leaves
  intermediate passages unjudged, never displayed ones, and scoring labels the
  incomplete pool.
- `--scope displayed` stops after the third group. Running `prepare` again with
  `--scope all` adds the rest to the same run and keeps the same pool version. Jobs a later
  `prepare` adds (new `--prefer` pairs, more repetitions) go after everything already
  planned, so ask for preferences in the first call.
- Attached context is not judged for captured runs yet. A live run records no
  `context_sha256`, so only the raw variant is planned.
- `prepare` and `forecast --run RUN-judge` print the open jobs' forecast by group, and
  write it to `forecast.md`. Jobs out of tries are left out, because the queue will not
  send them. `--pilot` scales the forecast by a judged run's measured usage.
  Nothing is sent until `judge`.
- `judge` runs the preflight, then the queue, with the model and effort the jobs were
  planned with. A `PAUSE` file in the run directory pauses it. Rerun the same command to
  resume.
- The source run must have `texts.jsonl` beside its records; a live run writes one.

### More draws: monitoring and targeted repeats

After a judging run's first draws, `repeat` adds fresh draws. It never replaces a draw:
an entry's grade stays the median of all of them.

```
.venv/bin/python -m theoeval.judge repeat --run RUN-judge --sample 0.1 --draws 3
CLAUDE_CONFIG_DIR=$HOME/.claude-a .venv/bin/python -m theoeval.judge judge --run RUN-judge --extra-usage-off-confirmed YYYY-MM-DD
.venv/bin/python -m theoeval.judge repeats --run RUN-judge
```

- **Monitor** is a seeded random share of the judged entries, chosen without looking at
  grades. Its agreement is the judge-variance figure to quote.
- **Targeted** entries are chosen for their grades:
  - borderline: their draws disagree;
  - influential: displayed by the source, whatever the grade. Every displayed card enters the
    quality score, and re-drawing only the high grades would move displayed grades down.

  Their agreement is biased by that choice, so it is reported apart.
- An entry in both groups counts as monitor. Once sampled, an entry stays monitor in later
  rounds, so the monitor figure never depends on grades. It gets more draws only in a round
  whose sample takes it again (the same seed, at the same rate or higher); other rounds
  leave it alone.
- A new seed or a higher rate can sample an entry that was targeted earlier. Its targeted
  draws then count in the monitor figure too, so keep one seed and rate for a run.
- Draws count within this judging run. A pool judged by two runs (rare: `prepare` leaves a
  subject another run holds to that run) is repeated in each run separately.
- Each chosen entry is brought up to `--draws` valid draws. The number must be odd, so
  the median is a draw.
- Borderline needs at least two draws to disagree, so it first applies in a second round.
  For a borderline-only round, run `repeat --draws 5 --sample 0 --no-influential`. The
  run's seed and rate with `--draws 5` also bring the monitor and influential entries to
  five.
- Planned draws that are not judged yet count, so running `repeat` twice before judging
  adds nothing the second time.
- `repeats` writes `derived/repeat_agreement.{md,json}`. It counts every draw of each
  group's entries, the first ones included, and only completed tries.

## Measuring a judging run

`python -m theoeval.judge measure --run RUN` reads the run's records only and prints what
its judging used (`theoeval/judge/measure.py`). It saves the report to
`derived/judge_measure.json`, keeping the `/usage` readings an earlier call recorded when
this one gives none.

- **Time.** The judging's active time, split into sessions wherever nothing was sent for 10
  minutes (a stop at a subscription limit, then a resume), with the waiting between
  sessions shown apart; and the time the requests themselves took. Planning-time records
  are left out.
- **Tokens.** Input, output, prompt-cache writes and reads over this run's own requests,
  and how many requests reported no usage (a try that died mid-call counts here).
- **Requests.** How many were sent for how many jobs and how each ended. A **retry** is a
  request sent again because the previous try failed (invalid output, a backend error, an
  interrupted try); a request stopped at a subscription limit and sent again later is
  counted apart, as waiting.
- **Batching.** Passages per request: for a calibration run by condition (a batch of 1, a
  batch of 25), otherwise by kind of request. A comparison shows two result lists, and
  both count.
- **Reuse.** How many passages this run's searches saw were already graded, or planned, by
  another judging run of the same pool, so this run did not judge them. `prepare` records
  it when it plans the run (`judging_reuse.json`). A calibration or pilot run builds its
  own pool, so it has none. "Graded here" counts only passages whose request finished.
- **The account.** The one the preflight checked: its letter (`a` for `.claude-a`) and its
  folder. A report from before emails were left out also shows its email, masked. `--account` overrides the letter, and the
  report says so when it differs from the preflight's.
- **The account's usage.** The `/usage` readings (this 5-hour session and the week) before
  and after, pasted with `--before` and `--after` as `SESSION/WEEK`, or taken from the
  hourly log (`--usage-log ~/overnight/usage/log.csv`, for the preflight's account unless `--account` names another). They are account-wide:
  other work on the account between the readings counts too. A figure that went down means
  the session or week reset in between, and the report says that figure tells nothing. The
  hourly log is too coarse for a run of minutes: paste readings for the trials.

Trials 1 and 2 end with this step, so the smallest pilots give the first real figures for
what judging costs the subscription.

## Calibration (step 4a, #694)

The code is `services/api/theoeval/calibration/`. It is offline except for `judge`, and the
real run is Carter's. Every command is run from `services/api`.

### What it judges

`select` chooses ten varied questions: one per category family in turn, deterministic for
a seed. `--require` names a case that must be included, such as the pilot's question. For
each question it picks about ten passages from a captured run. Then it takes two displayed
sets, the first of which is also judged reversed as an order probe, and one comparison
between two arms' sets. That gives about 100 pairs, 20 sets and 10 comparisons.

Pairs cover the strata the plan names:

- `late`: shown at position 6 or lower, or cut after fusion;
- `archaic`: dated before 1700, a proxy for archaic language;
- `rejected_voice`: an objection or a reported voice;
- `duplicate_translation`: shares a reference with different text;
- `independent_testimony`: an early witness with another early author in the same question;
- `displayed` and `cut`.

Nothing is chosen by grade. The manifest page (`calibration.md`) lists every choice and its
reason, and any shortfall.

A source run is a captured run directory, and it is refused without `texts.jsonl` beside its records: one
`{"content_sha256", "content"}` per line, checked against its hash. A live capture must
write it; the fixtures already do.

### The plan

`prepare` creates a `subscription` run with every job pending. Each passage pair is judged
alone and in batches of 5, 10 and 25, with three fresh repeats each. Batches never mix
questions, so the b25 batches are filled with other passages from the same question's runs.
Those fillers are judged too, but agreement uses the pairs only. Sets are judged in display
order, and the probes reversed. Comparisons are judged with both sides, so side reversals
are measured. Passages are judged raw, without attached context. That is about 570
requests, each of which can be retried up to three times. `calibration.md` in the run lists
the fillers.

### Forecast first

`prepare` prints `forecast.md`: requests, passages shown, and reserved tokens by condition.
The reservation is the queue's per-job estimate, not a hard bound, because thinking is not
budgeted.

With `--pilot RUN`, expected tokens come from a per-task fit of the pilot's usage: a fixed
cost per call plus a part that grows with the job, times the pilot's tries per job. The page
says when a task was measured at one job size only, or not at all. In that case it uses
the high end. It also says how many jobs fall outside the sizes the pilot measured. Their
high end is the larger of the fit and the worst measured ratio. A pilot that judges single passages and batches, and a set, gives the best
forecast. The plan gives the subscription no token allowance. Usage windows appear only when
you pass `--tokens-per-window` from experience. The forecast also suggests a `--max-tokens`
ceiling.

### Runbook

1. Capture the source runs (step 3), with `texts.jsonl`. Pilot one representative question
   with a one-question calibration. Batch sizes 1 and 25 give the forecast both ends of
   the job sizes it will predict, and the model and effort come from `prepare`:
   ```
   .venv/bin/python -m theoeval.calibration select --name pilot-1 --sources SRC --questions 1 --require CASE
   .venv/bin/python -m theoeval.calibration prepare --name pilot-1 --run pilot-1-run --batch-sizes 1 25 --repeats 1
   CLAUDE_CONFIG_DIR=$HOME/.claude-a .venv/bin/python -m theoeval.calibration judge --run pilot-1-run --extra-usage-off-confirmed YYYY-MM-DD
   ```
2. Choose the calibration and read `$THEOEVAL_HOME/calibration/cal-1/calibration.md`:
   ```
   .venv/bin/python -m theoeval.calibration select --name cal-1 --sources SRC [SRC ...] --require CASE
   ```
3. Prepare the run and read the forecast. Nothing is sent yet.
   ```
   .venv/bin/python -m theoeval.calibration prepare --name cal-1 --run cal-1-run --pilot pilot-1-run
   ```
4. Judge, with the forecast's ceiling. The queue pauses at the subscription limit or when a
   `PAUSE` file is in the run directory. Rerun the same command to resume.
   ```
   CLAUDE_CONFIG_DIR=$HOME/.claude-a .venv/bin/python -m theoeval.calibration judge --run cal-1-run --extra-usage-off-confirmed YYYY-MM-DD --max-tokens N
   ```
5. Report:
   ```
   .venv/bin/python -m theoeval.calibration report --run cal-1-run
   ```
   This writes `derived/calibration_agreement.{md,json}`. The JSON carries `"version": "agreement-v1"`
   and `reversal_rate`, the keys the dashboard reads; bump the version when a key changes:
   - exact and within-one agreement, severe disagreements and quadratic-weighted kappa,
     for repeats under each batch size and for each batch size against b1;
   - grade histograms and spread;
   - set grades in display order against reversed;
   - preference side reversals and repeat agreement;
   - validity counts per condition.

   Only completed tries count. Agreement measures consistency, not validity.
6. If capacity allows, extend a fixed sample to five draws. The plan asks for it, and the
   sample is chosen without looking at grades:
   ```
   .venv/bin/python -m theoeval.calibration extend --run cal-1-run --sample 20 --to 5
   ```
   Judge again, then report. The sample's figure (`passage:b1:x5`) counts all five draws.
   Every other figure keeps its three repeats.
7. Freeze the rubric, context policy, batch size and scoring profile from the report.
   Choose the largest batch whose agreement with b1 holds. That decision is Carter's.
   The report's "Batch size" section proposes one (`batch_choice` in the JSON). A size holds
   when, against b1, within-one agreement is at least 95%, severe disagreements are at most
   2%, and its kappa is at most 0.05 below b1's repeat kappa. The proposal is the largest
   size that holds with every smaller size holding too. A size with jobs still to judge does
   not hold yet, and while b1 is unfinished no size does. A finished size is compared on
   the pairs it has, so an unjudgeable pair does not keep it waiting. A size with jobs
   that ran out of tries without a valid result does not hold: the judge failed there. The kappa baseline is b1's
   own three-draw repeat kappa. These are the defaults of Carter question 10, to be
   confirmed.
