---
name: sol-loop
description: Sol loop. Use whenever the user asks for a sol loop, or for Sol to review a change or PR — an Opus 5.6 subagent reviews, you fix its findings, and the loop repeats until the reviewer would merge it.
---

# sol-loop

Get a change or PR into shape before the user looks at it. An Opus 5.6
subagent is the only reviewer; you are the author. Each round it reviews, you
fix what holds up, and it checks again.

The loop keeps its old name, but do not use Sol or the `codex` CLI for it, or
fall back to them (Carter, 22 Dec 2026).

The user is not in the loop. Fix, decline, and dispute findings yourself; the
user reviews once, at the end, from your report.

Fix the cause, not the reported scenario: state the rule the code should
follow, make the smallest change that makes it hold, and check the
neighbouring cases that rule covers. Stay out of code the finding does not
touch, and don't be scared to push back.

## Budget

- Default: 3 rounds total. Round 1 is full. Later rounds check only
  changed code and open findings.
- Extend to 5 only for security, permissions, auth, data loss, or
  state/concurrency, while a blocker or should stays open with evidence. Or when
  the user asks.
- Stop early if a round returns only nits. Declined nits and comment,
  doc, or format-only fixes need no new round.
- One reviewer only. It must not start subagents or reviewers.
- Up to 3 loops per change. Each agreement is followed by a fresh review of
  the whole diff (step 6); if it finds a blocker or should, it is round 1 of
  the next loop, with the round budget reset.
- Keep a ledger: id, severity, outcome, usage per round from the subagent's
  completion notice. Never guess it. Number rounds across loops (r1, r2, ...) and note where each
  loop starts and its reviewer's agent ID.

## 1. Scope

Run `git status --short`. Do not stash, discard, or include unrelated
changes. Limit review to the change paths if they separate cleanly.
Otherwise stop and ask; this is the one question allowed, and it comes before
round 1.

Find the base after `git fetch origin`:

- PR: `gh pr view <n> --json baseRefName,headRefOid`. Check out the branch
  only if clean. Confirm `HEAD` is the PR head, or ahead only by this
  change. Base: `git merge-base HEAD origin/<baseRefName>`.
- Local: `git merge-base HEAD origin/<default-branch>`. No remote: a base
  the user names, or `HEAD` for uncommitted changes only.

The change is base to working tree in those paths, with untracked files.
Use one diff command all rounds. State intent and out-of-scope in 1-2
sentences. Run the covering checks the repo's `CLAUDE.md` / `AGENTS.md` names.
Do not send code this change breaks. Note missing or pre-failing checks in the
brief.

## 2. Start the reviewer

Make a run directory (your scratchpad, else `mktemp -d`). Every round writes
`briefN.md` and `rN.md` (the reviewer's reply), and you keep `ledger.md` there,
so the loop survives context compaction.

Round 1: call the Agent tool with `subagent_type: general-purpose`,
`model: opus` and the brief below. Give it the brief only, not your own view of
the change. Opus must resolve to Opus 5.6 (`claude-opus-5-6`): the reviewer
states its model in its reply, and if it is another one, stop and report. Save
its agent ID in the ledger.

Later rounds go to the same reviewer with SendMessage, addressed to that ID.

Wait for its completion notice. Do not poll, and do not edit scoped files while
it runs.

The reviewer shares your permissions, so read-only is a rule, not a sandbox.
After each round, `git status --short` and `git rev-parse HEAD` must match what
they were before. If it changed files, stop and report; never keep its edits.

An error, an empty reply, or a reply without a verdict is not approval. Re-run
that round once. If it fails again, start a fresh reviewer with the round 1
brief plus the ledger. If that fails too, report the blocker.

Round 1 brief:

```
Review only. Do not edit, commit, push, comment on PRs, or start subagents.
Repo: <abs path> Base: <sha> Intent: <intent> Out of scope: <scope> Checks: <results>
See: git diff <base> [-- <paths>]; git status --short (read untracked).
You own this codebase and you are the one who merges. Read surrounding code.
Find bugs, broken callers, mismatch with intent.
Skip style unless it hides a bug. Hold to the smallest change. Flag code,
tests, or guards the intent does not need. Other paths, rare cases, small
perf, extra compat: nits. Exception: in code that writes or publishes data
(migrations, publish, rollback, store repair), failure and recovery paths are
in intent.
blocker = intended case wrong. should = real bug callers will hit, in intent. nit = rest.
Would you merge this code as it stands? Answer that first.
Reply:
MODEL: your exact model ID
VERDICT: MERGE or CHANGES
S1 [blocker|should|nit] <file>:<line> <claim>. Fix: <suggestion> (stable ids)
```

## 3. Answer findings

You fix; the reviewer never does. Check each finding and severity yourself. Another
path, rare case, or small cost is a nit, whatever label it came with, except
a failure or recovery path in code that writes or publishes data.

- Agree: smallest fix that makes the rule hold. Prefer delete or narrow over
  new lock, cache, helper, or option. Before sending, check the cases next
  to the reported one that the fix changes (a new guard: what else does it
  refuse?). Add one focused test that fails without the fix, if intent needs
  it.
- Disagree: say why, with evidence (file:line, test, output).
- Out of scope or nit: decline in one line. List as follow-up.

Update the ledger. Re-run checks and `git diff --shortstat <base>`. If
review grew the diff, cut first. Do not agree just to end the loop.

## 4. Next round

Start one only if budget remains and a blocker or should is open, behavior code
changed, or the MERGE verdict does not cover the current behavior diff. Message
the same reviewer. Send the ledger (`fixed:` / `disagree:` / `declined:` +
evidence), the same base diff command, and the change since last round. Tell
it: open ids and changed code only. Mark each old id `resolved` or
`still open: <reason>`, then answer again: would you merge this code now?

## 5. End of a loop

Agreed: MERGE on the current behavior diff, no blocker or should open,
no concern of your own. Go to step 6. Stuck: an item stays disputed after
two replies, or budget ends. Go to step 7 with no fresh review. Do not ask
the user mid-loop; put both sides in the report, 2-3 lines each, and the
user decides. Budget end is not approval.

## 6. Fresh review

A returning reviewer checks its own findings; it does not re-read the whole
change. Before shipping, a new one reads all of it.

Skip this step if the loop agreed in its round 1 and behavior code has not
changed since: that round was already a fresh full review.

Otherwise start a new subagent (not a message to the old one) with the round 1
brief: same base and diff command, current checks, no ledger. Verify it as any
round (model, `git status`).

- MERGE, or nits only: ship (step 7).
- A blocker or should: this review is round 1 of the next loop. Save its
  agent ID and continue at step 3. When a finding repeats one you
  declined, dispute it with the earlier reason; the round 2 brief carries the
  ledger.
- Stop and report instead of starting the loop if it would be loop 4. Say
  whether the cause looks like diff size or missing test coverage.

## 7. Ship and report

Do not push during the loop. Push after agreement only if the user asked
to push, ship, or update the PR. If you push to a PR, add above the model
blurb:

`Reviewed with sol-loop: <L> loops, <N> rounds with Opus 5.6 subagents. Fresh review: would merge`.

Under it, list
each declined or disputed finding with its one-line reason, so a later reviewer
sees what was weighed.

Report: loops and rounds, each fresh review's verdict, the model, what
the review changed, diff size before/after, fixed and declined findings with reasons,
disputes with both sides, usage per round, pushed or not.

---

Adapted from `skills/sol-loop` in [t3dotgg/tstack](https://github.com/t3dotgg/tstack),
MIT License, Copyright (c) 2026 Theo Browne.
