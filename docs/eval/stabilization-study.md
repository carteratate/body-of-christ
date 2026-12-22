# The stabilization study: how much do results move when nothing changed?

The first real experiment after Trials 1 to 3. Ask the same question twice and TheoCorpus can
show different passages. Until we know by how much, and why, we can't tell a better setup from
a lucky run. This study measures that, and says which step causes it. It changes nothing in
production.

**Status: prepared, not run.** Step 2 costs money and step 5 uses the Claude subscription.
Each needs Carter's go-ahead, after Trials 1 to 3 have worked.

## What is compared

Ten questions (`smoke-10`), searched by two setups: production, and production without HyDE
(`paths_101`). Each question is retrieved afresh **3 times**, and each of those retrievals is
reranked **3 times**: 10 × 2 × 3 × 3 = 180 searches.

| Source of change | How it is isolated |
|---|---|
| **Rerankers** | the three rerankings of one retrieval: everything before them is identical |
| **Retrieval** | the three fresh retrievals, beyond what the rerankers explain |
| **HyDE** | retrieval's movement with HyDE, minus its movement without |
| **Whole search** | rerankers and retrieval together: what a user would see |
| **Judge** | the same shown passages graded again, in fresh requests |

Two measures:
- **passages in common** between repeats, after the merge, before the final rerank and as shown.
  This needs no judge. If the passages sent to the final rerank barely move and the shown ones
  do, the final rerank is the cause; if both move, Cohere already is.
- **shown quality**, 0 to 100, from the grades and order of the shown passages. It isn't the
  platform's score: it says nothing about what was missed. For repeats of one question that
  doesn't matter, and it cuts the judging to the passages shown.

`--exhaustive` is included because it adds no cost: the same searches can then also show what
the earliest stages lose (`exhaustive.md`).

## What it costs

| Step | Expected | Limit |
|---|---|---|
| Searches (step 2) | about **$5.53** | the $10 cap; the run stops by itself there and keeps what it has |
| First grading (step 5) | roughly 40 to 100 judge requests; step 3 prints the real number | `--max-tokens`, set from step 3's forecast |
| Two more gradings (step 7) | twice the first | the same |

The searches' absolute worst case is $126.70, with every call at its largest and retried to the
limit. The cap makes that impossible to reach. If the cap stops the run early, the later repeats are
the ones missing and the analysis uses what is there.

## The commands

From `services/api` in the trials worktree. `ACCOUNT` is the judging account chosen for Trial 1.

```
# 1. The bill and the live corpus. Buys nothing.
QDRANT_READ_COLLECTION=chunks_live .venv/bin/python -m theoeval plan --suite smoke-10 --pipelines hyde_cohere_luna_seats10t80_ftsminmatch paths_101 --repetitions 3 --replicas 3 --exhaustive --approval --cap 10 --resolve-corpus
# 2. PAID: the 180 searches.
QDRANT_READ_COLLECTION=chunks_live .venv/bin/python -m theoeval run --suite smoke-10 --pipelines hyde_cohere_luna_seats10t80_ftsminmatch paths_101 --repetitions 3 --replicas 3 --exhaustive --paid --cap 10 --authorized-by Carter --run-id stabilization
# 3. Passages in common (no judge needed), then the judging forecast. Sends nothing.
.venv/bin/python -m theoeval variability --run stabilization
.venv/bin/python -m theoeval.judge prepare --source stabilization --run stabilization-judge --scope displayed --no-sets
# 4. SUBSCRIPTION: one small test request.
CLAUDE_CONFIG_DIR=ACCOUNT .venv/bin/python -m theoeval.judge preflight --extra-usage-off-confirmed YYYY-MM-DD
# 5. SUBSCRIPTION: the first grading. It stops at a limit; the same command resumes.
CLAUDE_CONFIG_DIR=ACCOUNT .venv/bin/python -m theoeval.judge judge --run stabilization-judge --max-tokens N --extra-usage-off-confirmed YYYY-MM-DD
# 6. A first look. With one grading the figures still hold some judge noise.
.venv/bin/python -m theoeval variability --run stabilization --judged stabilization-judge --without-hyde paths_101
# 7. SUBSCRIPTION, a separate decision: two more gradings, then step 6 again.
.venv/bin/python -m theoeval.judge prepare --source stabilization --run stabilization-judge --scope displayed --no-sets --repetitions 3
CLAUDE_CONFIG_DIR=ACCOUNT .venv/bin/python -m theoeval.judge judge --run stabilization-judge --max-tokens N --extra-usage-off-confirmed YYYY-MM-DD
```

`N` is the token ceiling: take it from the forecast printed just before. The queue stops there. It counts the
whole judging run, so step 7's must cover the first grading too.

Step 7 is needed for the answer, not an extra. A repeat that shows other passages also meets other
grading errors, so with one grading the judge's noise looks like the search's. Two or more gradings
let the report count only the movement they agree on.

The searches also hold the early losses. To judge a sample of them (a separate decision):
`.venv/bin/python -m theoeval.judge prepare-losses --source stabilization --run stabilization-losses --arm hyde_cohere_luna_seats10t80_ftsminmatch`

## What we decide from it

- **How many questions and repeats a real comparison needs.** The report turns the measured
  noise into the smallest difference between two setups that could be real, for 10 and 100 questions.
- **What to steady first.** The largest source is the one worth work. HyDE dominating suggests
  fixing or averaging its drafts; the final rerank dominating suggests looking at its shuffled
  input; the judge dominating means grading more than once, not changing the search.

Decide in advance, and apply only after step 7: a source counts as the main cause only if its 95% range lies above the other
sources' estimates. Otherwise the answer is "not separated yet", and more questions are needed.

## Limits

- Ten questions give wide ranges. This finds large effects, not fine ones.
- The run is one process on one day. Ties in the merge are broken in an order that is fixed within
  a process, so changes between processes are not seen, nor is drift in the providers' models.
- "HyDE" includes how its text shifts the lists that reach the merge. The rerankers may also be
  less steady on some retrievals than others; that part counts as the rerankers'.
- One judge model grades everything. Repeating it shows how steady it is, not how right.
