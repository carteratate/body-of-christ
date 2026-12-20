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
claude -p --output-format stream-json --verbose --model claude-opus-5-5 --effort high \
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
3. **Settings.** The user and managed settings set no `apiKeyHelper`, no billing variable in
   `env`, no AWS or GCP auth helper and no non-claude.ai `forceLoginMethod`. Managed
   settings define no hooks, because `--safe-mode` doesn't turn those off.
4. **CLI version.** `claude --version` is at least 2.1.295, the first release whose
   rate-limit events report whether usage credits are on.
5. **Login.** `claude auth status --json` shows a `claude.ai` login on `firstParty` with a
   `pro` or `max` plan. The org ID is stored only as a 12-character digest, and the email is
   never read.
6. **Extra usage.** No command reports it, so the operator confirms on claude.ai that extra
   usage is off and passes the date they checked (`--extra-usage-off-confirmed`), which must
   be no more than a week old. A clean
   environment alone doesn't guarantee zero spend.
7. **Canary.** One short judge call goes through the exact judge command. Its workdir holds
   a CLAUDE.md with a random token. The call passes only if the session reports no tools, no
   MCP servers, the subscription login and the requested model, and the token appears
   nowhere in the output. The model must also report no instructions beyond the system
   prompt and the canary, which catches user-level memory as well as the planted file. This is the only check that uses subscription capacity.

A failed check changes nothing: planned jobs stay pending, and
`python -m theoeval.judge export --run RUN --out FILE` writes them out.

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
- **Billing or isolation breach.** Credits or overage that are on or in use, or a session with
  tools, an API key or a different model, all stop
  the queue at once and are recorded as `refused`. The run then refuses any preflight made
  before the breach. A prompt that fails the leak check is not a breach: it closes its job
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
- `judge_preflight.json` holds the preflight report.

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

## First real run (Carter)

From `services/api`:

```
.venv/bin/python -m theoeval.judge pilot --run pilot-prayer-1 --dry-run
.venv/bin/python -m theoeval.judge preflight --extra-usage-off-confirmed YYYY-MM-DD
.venv/bin/python -m theoeval.judge pilot --run pilot-prayer-1 --extra-usage-off-confirmed YYYY-MM-DD --max-jobs 1
.venv/bin/python -m theoeval.judge status --run pilot-prayer-1
```

The pilot plans five jobs for the prayer fixture: two passage batches, two sets and one
preference, about 62k worst-case tokens. Rerunning `pilot` with the same `--run` resumes it.

The first run checks facts that only a real session can confirm, because the fakes follow
the documented Agent SDK shapes:

- `claude auth status --json` reports `authMethod: "claude.ai"` and the plan name;
- the init event's `model` is exactly `claude-opus-5-5`;
- `apiKeySource` is `"none"` under the subscription login;
- `--safe-mode` accepts `-p`;
- the rate-limit event's field names.

If any of these differs, the preflight refuses rather than proceeding.
