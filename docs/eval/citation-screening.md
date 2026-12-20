# Citation-directed retrieval: a staged screening plan

**For Carter. This is a proposal to approve, change or reject. Nothing in it has run.** It
answers the last line of your decisions in #728: "Before executing the full experimental
matrix, propose a staged screening strategy to eliminate unpromising configurations cheaply."

## The idea in one paragraph

In citation-directed retrieval, a model reads the question and names the passages it thinks
answer it, such as "Summa Theologiae I, q. 2, a. 3" or "Augustine, Confessions 10.27". A
fixed resolver then finds each one in the corpus. Without a filter, the full set of
combinations is large:

- **9 ways to ask:** three models (production Luna, Haiku, a frontier model) times three
  amounts of help (A0, A1, A2, below);
- **13 ways to use the answers:**
  - setup 1 alone, with its 4 reranking choices;
  - 2a, resolved passages join the merge;
  - 2b, they join Cohere's input;
  - 2c, they get reserved places in the final rerank.

  2b and 2c each come with caps, and either expand the pool or swap within it;
- run each on enough questions, with repeats, to compare with production.

That is about 117 setups. Most will be clearly worse or no better than a cheaper one long
before a full run, so the plan below drops them in four gates. Each gate costs more per setup
than the last, but runs far fewer setups.

The three amounts of help:
- **A0:** the model's own memory, plus the list of collections and how citations are written.
- **A1:** a short catalogue of the works and authors we hold.
- **A2:** the catalogue plus the top levels of each structured work's contents.

## What each gate costs, in brief

The dollar ranges run from "only Luna or Haiku proposers survive" to "a frontier proposer
at A2 survives".

| Gate | Questions | Setups | Dollars (expected) | Judge requests (subscription) | What it drops |
|---|---|---|---|---|---|
| 0. Offline | fixtures | all 117 | $0 | 0 | broken setups |
| 1. Which proposer? | 10 (smoke-10) | 9 | about $10 | about 30 | proposers that find nothing new |
| 2. Which integration? | 10 | at most 12 | $4 to $8 | about 150 | integrations that hurt results |
| 3. Caps, pool size, reranking | 30 (development-30) | at most 8 | $9 to $22 | about 300 | the worse budget choices |
| 4. Finalists | 100 (full-100), 3 repeats | at most 3 | $27 to $190 | about 1,300 | nothing: it decides |

If every gate keeps its maximum, the whole plan costs about $50 to $230 in dollars and
about 1,800 subscription requests. The full matrix would cost far more. Every setup runs
100 questions 3 times, at about $0.04 to $0.50 per search: roughly $5,000. It also needs
over 35,000 judge requests. The dollar figures are expected spend, at the pinned
production prices of 23 September 2026. As with every paid run, the cap you approve must
cover the worst case: every request retried as often as the code allows, which is many
times the expected figure. `python -m theoeval plan --approval` prints both before
anything runs.

## How the figures were estimated (and why they are estimates)

The catalogue does not exist yet; eval2a is building it. Its size decides most of the
proposer's cost, so these are assumptions, to be replaced by measured sizes before gate 1:

| Help level | Input tokens per question (assumed) | Output tokens (up to about 20 citations) |
|---|---|---|
| A0 | 1,500 | 1,500 |
| A1 | 25,000 | 1,500 |
| A2 | 80,000 | 1,500 |

Prices per million tokens (input / output):
- production Luna (`gpt-5.6-luna`): $0.20 / $1.20;
- Haiku: $1 / $5;
- the frontier model, priced as Opus 5.5 through the API: $4 / $20, plus about 5,000
  thinking tokens billed as output.

On those assumptions, one proposer call costs:

| | A0 | A1 | A2 |
|---|---|---|---|
| Luna | $0.002 | $0.007 | $0.018 |
| Haiku | $0.009 | $0.033 | $0.088 |
| Frontier | $0.14 | $0.23 | $0.45 |

The frontier column dominates every total. Catalogue caching could cut the A1 and A2 input
cost several times over; the figures above assume no cache, so they err high. For
comparison, production's own search costs about $0.036 per question (the platform's
forecast for smoke-10).

Judging is on the subscription, never in dollars. Each new passage is judged once per
question, however many setups found it: the pool deduplicates exact matches. Each setup's
displayed results cost one set request per question.

## Gate 0: offline, on fixtures (free)

**What runs:**
- every setup on the offline fixtures, with fake providers;
- the resolver against a hand-made list of citations, each with a known right outcome
  (resolved, ambiguous, unsupported form, edition or numbering mismatch, corpus gap, not
  found);
- the catalogue build, to measure its real size in tokens at A0, A1 and A2.

**It drops:** setups that fail, and any that break eligibility, attribution, rights or
retired-passage rules.

**Rule to pass:** all of these must hold:
- every setup runs;
- the resolver gets every hand-made case right;
- no ineligible, excerpt-only or retired passage gets through;
- the measured catalogue sizes replace the assumptions above, and this page's costs are
  recomputed.

## Gate 1: which ways of asking find anything new? (about $10, about 30 judge requests)

**What runs:** setup 1 with no reranking at all (the proposer and the resolver, nothing
else) for each of the 9 model and help-level pairs. It runs once on the smoke-10
questions, beside production's smoke-10 run, which trial 3 records.

**What is measured, for each pair:**
- citations proposed, and how many resolved;
- every outcome in its own category, never lumped together as "hallucinated";
- how often the model proposes nothing.

Then all resolved passages are judged blind with everything else (see "Judging" below).
The figure that matters: **new strong passages per question**, meaning passages graded 3
or 4 that production's search never found. All the counts come apart by collection and
question category. Exact-reference questions are reported separately, because a citation
lookup should be near-perfect on them.

**Cost:**
- dollars: 10 questions × the 9 proposer calls above, about $10. No Cohere or final rerank
  runs.
- subscription: only passages new to the pool are judged, about 250 at an estimated
  overlap, so about 30 requests at a batch of 10. The batch size comes from the
  calibration.

**It drops:** pairs that find nothing new, and pairs no better than a cheaper one.

**Rule to pass:** a pair survives when both of these hold:
1. It finds at least one new strong passage per two questions on average (0.5 per
   question), or at least one on 3 or more of the 10 questions.
2. No cheaper pair finds as many new strong passages or more. Pairs within one new strong
   passage of each other, over the 10 questions, count as equal.

Keep at most the best 3 pairs. For the best model, keep its A0 and A1 runs as controls,
as you asked, even if they would not survive alone. They cost little.

**If no pair survives:** stop. The report says so, with the outcome categories, so you
can tell a weak idea from a resolver or catalogue problem before deciding anything.

## Gate 2: which integration helps without hurting? ($4 to $8, about 150 judge requests)

**What runs:** each surviving proposer (at most 3), with the same search budget as
production, so only the integration changes. Four integrations each:
- setup 1 with both rerankers;
- 2a;
- 2b, swapping within the existing pool;
- 2c, swapping within the existing pool.

That is at most 12 setups on smoke-10. Production's retrieval is recorded once and shared,
and each proposer's answer is shared across its four integrations.

**What is measured:**
- each setup's quality score against production on the same questions;
- the new strong passages that reach the displayed results (not just the pool);
- where citations were lost along the way;
- added time and cost.

**Cost:**
- dollars: one Cohere and one final rerank per setup and question (about $0.03), plus the
  shared proposer calls. About $4, or $8 with a frontier proposer at A2.
- subscription: one set request per setup per question (120), plus the new passages.
  About 150.

**It drops:** integrations that make results worse, and those that add nothing displayed.

**Rule to pass:** a setup survives when all of these hold:
1. Its quality score is **not below production's by more than the tie margin**, 0.5 points
   today, on the 10 questions together.
2. It **displays at least one new strong passage** on at least 2 questions.
3. It has **no severe failure** that production does not have: an empty result set, or a
   displayed passage graded 0 where production showed a 3 or 4.

Keep at most 4 setups. Ten questions cannot show that a setup is better, only that it is
not clearly worse. Gate 4 tests "better".

## Gate 3: caps, a bigger pool, and reranking choices ($9 to $22, about 300 judge requests)

**What runs:** the survivors only, on development-30:
- 2b and 2c expand the pool rather than swap within it, with caps of 5 and 10 resolved
  passages;
- if setup 1 survived, its other reranking choices: none, Cohere only, final model only.

At most 8 setups. Matched-budget and expanded-pool results are kept apart on every page:
an expanded pool spends more, so it can only win against production on quality per dollar,
not on quality alone.

**Cost:**
- dollars: about $1.07 per setup for production's part on development-30, plus up to 3
  proposers on 30 questions. About $9, or $22 with a frontier proposer at A2.
- subscription: 30 set requests per setup (240), plus new passages. About 300.

**It drops:** the worse caps and reranking choices.

**Rule to pass:** keep, at most, the best 3 setups by quality. Then drop any setup whose
quality interval overlaps a cheaper or faster survivor's: same results, more cost.

## Gate 4: finalists ($27 to $190, about 1,300 judge requests)

**What runs:** the at most 3 finalists and production, on full-100, three times each,
independently, as the plan's finalist step requires.

**Cost:** fresh runs share nothing, so each setup pays for its own 300 searches. That is
about $11 for production. Each finalist pays the same $11 plus its proposer: about $5 for
Luna or $26 for Haiku at A2, and $135 for the frontier model at A2.
- One Luna finalist: about $27.
- Three finalists, one of them frontier at A2: about $190.

The forecast gives the exact figure for the finalists you choose. Subscription: one set
request per setup, question and repeat (1,200), plus new passages.

The report gives:
- paired differences with 95% intervals that resample whole questions;
- wins, ties and losses;
- regressions by category;
- latency, reliability and cost.

This gate does not drop anything by rule. It gives you the evidence to decide, against the
quality tolerance and the time and cost targets you set before looking (question 5 in the
audit). A setup whose difference is inside the interval is reported as inconclusive, not
as a win.

## What is recorded at every gate, for later (free)

**Fallback.** Active fallback stays off, as you decided. Every run records how many
citations resolved for each question. From that, the report can show what fallback would
have done at thresholds of 1, 3, 5 and 8 resolved passages, with exact-reference questions
apart, at no extra cost.

**The life of each citation:**
- what was proposed, and in what order;
- the outcome and its reason;
- the passage it resolved to;
- whether normal search also found it;
- how far it survived;
- its grade;
- whether it was displayed;
- its time and cost.

That record is eval2b's and eval1's part of #728.

## Judging: no special treatment

Resolved passages are judged exactly like every other passage:
- They join the same per-question pool, deduplicated by exact text, with every place they
  were seen recorded.
- They are judged in the same blind batches. The judge sees the question, the passage
  text and its attribution, never which path found it, the citation, or its rank.
- They are graded by the same rubric.

This is how the existing judging already works for any stage. A test checks that a passage
found only by a citation stage is pooled, judged and graded like the rest, and that its
prompt names no path. Repeats and calibration apply to these passages unchanged.

## What you would decide

1. **Approve the four gates and their rules, or change them.** The thresholds above are
   proposals:
   - gate 1: 0.5 new strong passages per question;
   - gate 2: the 0.5-point tie margin, and 2 questions with a new displayed strong passage;
   - the number of survivors kept at each gate.
2. **The frontier model.** Opus 5.5 through the API is assumed. It is most of every
   dollar total, so a cheaper frontier choice lowers gate 1 the most.
3. **Spending.** Each gate is a separate paid run with its own cap and your name on it.
   Approving this plan approves no money. Gate 1 cannot start before gate 0 passes, the
   catalogue is measured, and trial 3 has recorded production's smoke-10 run.
