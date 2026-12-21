# Citation-directed retrieval: a staged screening plan

**For Carter. This is a proposal to approve, change or reject. Nothing in it has run.** It
answers the last line of your decisions in #728: "Before executing the full experimental
matrix, propose a staged screening strategy to eliminate unpromising configurations cheaply."

**Updated 20 Dec 2026 to the merged work.** Gate 0's offline checks pass (see "What is
built"); the live connection (eval2b) is still to build. The costs use the catalogue's
measured size, not the first guesses: the top of the range fell by about 40%, from $520 to
$310. The low end barely moved, from $90 to $80, because reranking, not the proposer, sets
the cheap gates. Still nothing paid or judged has run, and
no paid run or subscription trial is approved by this page.

## What is built (offline, merged)

- **The resolver** (#737) looks a citation up in the corpus without any model. It gives one
  of eight outcomes: found, ambiguous, unsupported form, edition or numbering mismatch,
  corpus gap, not found, not allowed to be shown, other.
  - Its test suite (#742) has 133 hand-checked citations, one or more for every outcome
    except "other", run in CI and outside the 100 questions:
    - every citation format: Summa, Bible, Catechism, canon law, councils, homilies,
      letters;
    - aliases and Latin titles;
    - ranges;
    - ambiguous names;
    - other numberings: Vulgate psalms, Hartel's Cyprian;
    - missing works and invalid references.

  This is gate 0's hand-made list. On 20,000 real passages cited back to themselves, it
  gives no wrong answer.
- **The catalogue and the proposer** (#739). The catalogue is the list of what we hold, at
  three levels of help:
  - **A0:** about 500 tokens;
  - **A1:** about 12,300;
  - **A2:** about 26,600, measured on the real corpus.

  Every way of citing that A2 shows is checked against the resolver when the catalogue is
  built. The proposer asks for at most 8 citations, and "none" is a good answer. It runs only
  on stand-in models: there is no live connection yet.
- **The setups** (#734). All 13 ways to use the answers run on stand-in providers, with the
  same checks on what may be shown and how it is attributed as normal search. Each setup has
  a name such as `cite_cohere_sub_c5_A2_luna`. A paid run of any citation setup is refused
  until the proposer is priced and you approve it.
- **The Citations view** (#735) is a dashboard tab that reports, against production:
  - new strong passages, split into "never found" and "found but cut";
  - what became of each citation;
  - how far cited passages got;
  - the worked-out fallback;
  - questions that name their passage;
  - time and cost.

  It works on practice data (`python -m theoeval sample --citations`). Nothing writes it
  from a real run yet.
- **Still to build** (eval2b, in progress):
  - the live connection from the resolver and proposer to the search;
  - the proposer's price and its forecast;
  - one proposal shared by every setup that uses it;
  - writing each citation's life into the run's records;
  - running the setups from the run command.

## The idea in one paragraph

In citation-directed retrieval, a model reads the question and names the passages it thinks
answer it, such as "Summa Theologiae I, q. 2, a. 3". A fixed resolver then looks each one up
in the corpus. The ways to set this up multiply quickly:

- **9 ways to ask:** three models times three amounts of help.
  - The models: production Luna, Haiku, and a frontier model.
  - **A0:** the model's own memory, plus the list of collections and how citations are
    written.
  - **A1:** a short catalogue of the works and authors we hold.
  - **A2:** the catalogue plus the top levels of each structured work's contents.
- **13 ways to use the answers** (4 + 1 + 4 + 4):
  - **Setup 1:** the resolved passages alone, with 4 reranking choices: none, Cohere only,
    the final model only, or both.
  - **2a:** they join the merge where the normal search paths' results (keyword, meaning
    and HyDE search, where a model writes a sample answer and the search looks for
    passages like it) are combined into one list.
  - **2b:** they join Cohere's input. Cohere is the first reranker: it reorders the
    candidates and keeps the best few dozen. They either replace some existing candidates (same
    budget) or are added on top (a bigger pool), each with a cap of 5 or 10.
  - **2c:** they get places reserved in the final model's rerank, skipping Cohere, with the
    same four options as 2b. The final model, Luna in production, picks and orders the
    passages you see from Cohere's shortlist.

That is 117 setups. The plan below drops most of them in four cheap gates before any full
comparison. Each gate costs more per setup than the last, but runs far fewer setups.

## Words used here

- **Grade:** the judge's 0–4 score for one passage: 4 exceptional, 3 strong, 2
  supporting, 1 tangential, 0 irrelevant. "Strong" below means 3 or 4.
- **The judge, blind:** a Claude model on your subscription grades passages. It sees the
  question and each passage's text and attribution. It never sees which setup or search
  path found a passage. Up to 10 passages go in one request.
- **Set request:** one judge request that grades the whole list of results a setup showed
  for one question.
- **Pool:** every passage any setup or search step saw for a question, each kept once. The
  judge grades the pool. The quality score's "Ranking" part compares each setup's order with
  the best order of everything graded.
- **Question sets:** smoke-10, development-30 and full-100 are the benchmark's 10, 30 and
  100 questions. Each contains the smaller one, so a later gate re-tests questions an
  earlier gate saw.
- **Quality score:** the platform's 0–100 score for one setup on one question.
- **Tie margin:** half a point (0.5 out of 100).
- **Interval:** the platform resamples the questions many times to show how far a
  difference between two setups could move by chance. The result is a range (the "95%
  interval"). Against production, the platform calls it:
  - **worse:** production is ahead by more than half a point across the whole range;
  - **better:** the setup is ahead by more than half a point across the whole range;
  - **tie:** the whole range lies within half a point either way;
  - **inconclusive:** anything else.
- **Same budget vs. bigger pool:** a same-budget setup keeps production's number of
  candidates and replaces some of them. A bigger-pool setup adds candidates, so it costs
  more, and it is compared on quality for its cost.
- **Controls:** runs kept only for comparison, to show what a choice adds. Here, the A0
  and A1 versions of the best model show what the catalogue adds over the model's memory.
- **Category groups:** the benchmark's question categories gathered into a few groups,
  such as "historical" or "doctrinal", so each group has enough questions to report.
- **Who builds what:** eval2a, eval2b and eval1 are the agent lanes building the other
  parts of #728: the catalogue and resolver, the setups and their records, and the
  dashboard.
- **Exact-reference question:** a question that names its passage, such as "What does
  John 3:16 say?". Citation lookup should almost never miss these, so they are reported
  apart.

## Before gate 1 can start

Done:
- Judging a recorded search run is merged (PR #724). It is how any of these runs gets
  graded.
- Exact-reference questions are in the benchmark (#700): "Romans 8:28" (new-007, in
  smoke-10 and development-30) and "Summa Theologiae I, q. 2, a. 3" (new-008, in full-100).
  Two more, outside the benchmark, are known failures (#744): a verse inside a longer Bible
  passage, and a verse quoted in old English.
- full-100 is complete: the 20 new questions are merged (#700). Only gate 4 uses it.
- The calibration tools are built (#707, with repeats in #733 and the review's follow-ups
  in #746; #747 is in review).

Still needed:
1. The judge calibration has run (about 570 subscription requests; its runbook is in
   `docs/eval/judging.md`), so the batch size and rubric are frozen. The request counts
   below assume 10 passages per request.
2. Trial 3 has recorded production on smoke-10. Gates 1 and 2 compare against it.
3. The category groups are agreed (decision 6). 80 questions spread over about 70
   categories are too thin to report one by one, so results come by category group and
   by collection.
4. eval2b has connected and priced the proposer in the live runner. The worst-case figures
   wait on it.

## What each gate costs, in brief

The dollar ranges run from "only Luna or Haiku proposers survive" to "frontier proposers at
A2 survive at every gate".

| Gate | Questions | Setups | Dollars | Judge requests |
|---|---|---|---|---|
| 0. Offline | fixtures | 117 | $0 | 0 |
| 1. Proposers | 10 | 9 | about $6.50 | 190 |
| 2. Integrations | 10 | ≤ 14 | $5–10 | 160 |
| 3. Caps, reranking | 30 | ≤ 16 | $16–32 | 860 |
| 4. Finalists | 100 × 3 | ≤ 3 + production | $53–260 | 3,600 |
| **Total** | | | **$80–310** | **4,800** |

All figures are expected and approximate. Gate 4's low end assumes three Luna finalists;
with only one finalist it is about $25.

With at most one frontier finalist (decision 3), the top of the range falls from about
$310 to about $190.

The full matrix would cost far more: several thousand dollars and over 37,000 judge
requests. Every setup would run 100 questions three times, at about $0.04 to $0.30 a search.

**The cap you approve is not the expected figure.** (This is the spending cap, not the cap
on cited passages.) A paid run goes one search at a time. Before each search, it checks
that the rest of the cap covers that search at its worst; if not, it stops cleanly there
and keeps what it bought. So a cap must be at least one search's worst case, and, to
finish, enough above the expected figure for the last search to start.
- For production's searches, one search is about $0.76 at its worst (at the September
  prices). A whole smoke-10 run is at most $7.59, or $45.54 if every search were also
  redone up to five times. Trial 3 expects $0.36 and runs under a $5 cap.
- To finish a gate, its cap must cover the gate's expected cost plus the worst case of its
  most expensive search, not just the first one's. Add a margin: a retried or cut-off call
  is charged all that was set aside for that call, and a retry loop can set aside more.
  Trial 3 is the template: $5 is $0.36 expected plus room for about six searches at their
  worst.
- The proposer's worst case is not known until eval2b prices it. It adds to each search's
  worst case, and so to the cap a gate needs.
- Going on after a stop at the cap means a new run, with a new name and cap, and it pays
  again for everything but the stored retrieval (the reranking and, in gates 1 to 3, the
  proposer), even for searches the first run finished. A cap set too low therefore costs
  money, not just time. (After an interruption or a failure, the same run resumes and
  keeps what it bought.)

Once a gate's setups can be named as a plan and the proposer is priced,
`python -m theoeval plan --suite … --pipelines … --approval --cap USD` prints for that
plan: the expected cost, the least a cap needs to start, whether this cap can start (and
why not), and how far it reaches. That last count assumes every search costs as much as
the dearest one at its worst. So a cap that is enough at the expected cost may still show
a count below the plan's number of searches. That is normal: set the cap by the rule
above.

## How the figures were estimated

All dollar figures use the pinned production prices of 23 September 2026. The catalogue's
size sets most of the proposer's cost. It was measured on the real corpus (#739); about
1,000 tokens are added for the instructions and the question. The first version of this
page assumed 1,500, 25,000 and 80,000 tokens.

The sizes were counted with OpenAI's tokenizer. Claude's counts the same text as somewhat
more tokens, so the Haiku and frontier rows' input may be a little low; the generous output
figures below more than make up for it.

| Help level | Input tokens per question (catalogue measured) | Output tokens (assumed) |
|---|---|---|
| A0 | 1,500 | 1,500 |
| A1 | 13,300 | 1,500 |
| A2 | 27,600 | 1,500 |

The proposer asks for at most 8 citations, and it currently caps a call at 800 tokens,
thinking included. eval2b settles the cap and the reasoning effort with the live connection.
So the output and thinking figures here err high.

Prices per million tokens, input / output:
- production Luna (`gpt-5.6-luna`): $0.20 / $1.20;
- Haiku: $1 / $5;
- the frontier model, priced as Opus 5.5 through the API: $4 / $20.

Hidden reasoning ("thinking") bills as output. The assumptions are:
- the frontier model: 5,000 tokens a call;
- Luna: 2,000 tokens a call. The price table notes that Luna's reasoning bills as output.
- Haiku: none.

eval2b's pricing will confirm all three. Any other model, such as a newer Sonnet, needs its
price added to the platform's price table first.

One proposer call then costs:

| | A0 | A1 | A2 |
|---|---|---|---|
| Luna | $0.005 | $0.007 | $0.010 |
| Haiku | $0.009 | $0.021 | $0.035 |
| Frontier (Opus 5.5) | $0.14 | $0.18 | $0.24 |
| Frontier (Sonnet 4.6) | $0.10 | $0.14 | $0.18 |

Sonnet 4.6 ($3 / $15) is the newest Sonnet in the price table.

The frontier rows dominate every total. The A1 and A2 catalogue is the same text in every
call, so the provider's prompt caching could cut its input cost several times over. These
figures assume no caching, so they err high. For comparison, production's own search costs
about $0.036 per question.

**The normal search is shared within one run.**
- Production's retrieval runs once per question and repetition, and every setup in that run
  reuses it. The platform stores the retrieved candidates once (a "capture") and replays
  them for each setup. Each setup pays only for its own reranking, about
  $0.03 per question.
- 2a changes the merge, which comes right after retrieval. The plan assumes eval2b redoes
  only the merge on the stored retrieval. If 2a needs a retrieval of its own, it adds about
  $0.006 a question.
- Gate 2 replays trial 3's stored retrieval of smoke-10 from the platform's store across
  runs, so production is not searched again.
- Gate 3 replays the same 10 questions from the store, and runs production in full only
  for its 20 new questions.
- Gate 4's fresh runs share nothing, so each finalist pays for its whole search.
- Gates 2 and 3 also assume that each proposer's answer is shared across the setups that
  use it. That sharing is eval2b's to build. Without it, every setup calls its own proposer,
  and gate 2 rises to about $26.

**Judge requests are on the subscription, never in dollars.**
- Each passage is judged once per question, however many setups found it.
- Production's own pool must be judged too, not just the new passages. That is about 150
  passages, or 15 requests, per question the first time a question is used. The 150 is an
  assumption based on the platform's figure of about 216 per question for eight setups.
- Some cards show a passage with a short neighbouring passage attached, such as an
  objection beside its reply. Live runs do not record that, so each passage is judged once,
  on its own, not a second time with its neighbour.
- Each request is roughly 10,000 tokens, so 4,800 requests are roughly 48 million tokens
  of subscription use. Trial 2 measures the real figure, and how long a request takes,
  before gate 1.

## Gate 0: offline, on fixtures (free)

**What runs:**
- every setup on the offline fixtures, with stand-in providers that return recorded
  answers;
- the resolver, against a hand-made list of citations with known right answers: found,
  ambiguous, unsupported form, edition or numbering mismatch, corpus gap, not found, not
  allowed to be shown, other;
- the catalogue build, to measure its real size at A0, A1 and A2.

**It drops:**
- setups that fail;
- any setup that lets through a passage that should not be shown: ineligible, retired,
  unsearchable, or outside the search's collections and filters. (Excerpt-only passages may
  be shown, as in search; only the reader is restricted.)
- any setup that loses a passage's attribution.

**Rule to pass:**
- every setup runs;
- the resolver gets every hand-made case right;
- there are no rule breaches;
- the measured catalogue sizes replace the assumptions above, and this page's costs are
  recomputed before gate 1.

**Where it stands (20 Dec):**
- **Done:**
  - the resolver's 133 hand-checked citations pass in CI (#742);
  - every setup runs on stand-ins with no rule breach, and each guard has a test that fails
    when the guard is removed (#734);
  - the catalogue is measured and this page's costs are recomputed (#739).
- **Left:** the same checks through the live connection eval2b is building, still on
  stand-in models.

## Gate 1: which ways of asking find anything new? (about $6.50, about 190 judge requests)

**What runs:** the proposer and resolver alone, with no reranking (setup 1 with neither
reranker). All 9 model and help-level pairs run once, on smoke-10. Production is not run
again: gates 1 and 2 reuse trial 3's production run of smoke-10.

**What is measured, for each pair:**
- citations proposed and resolved;
- each failure reason in its own category, never lumped together as "hallucinated";
- how often the model proposed nothing;
- **new strong passages per question**, counted two ways:
  1. strong passages production never saw at all (not in its pool);
  2. strong passages production saw but did not show, for example ones Cohere or a later
     step that cuts the list to size dropped, which a citation would rescue.

Exact-reference questions and each category group are reported apart. Grade-4 passages are
also counted on their own, beside strong ones.

**Cost:**
- dollars: 10 questions × the 9 proposer calls, about $6.50.
- subscription:
  - production's smoke-10 pool, about 150 requests, unless earlier trial work judged it;
  - production's 10 displayed sets, 10 requests;
  - the resolved passages new to the pool, about 30 requests.

**It drops:** pairs that find nothing new, and pairs no better than a cheaper one.

**Rule to pass:** a pair survives when both hold. The best A2 pair is the one exception: it
needs only rule 1, since you asked to prioritize A2.
1. It finds at least 0.5 new strong passages per question (both kinds together), or at
   least one on 3 or more of the 10 questions.
2. No cheaper pair finds as many, or more. Pairs within one new strong passage of each
   other over the 10 questions count as equal.

Keep at most 3 survivors, ranked by new strong passages per question. If the best A2 pair
survives, it is one of the 3. When two pairs compete for the last place and are within one
passage of each other, the cheaper one takes it. The best model is the model of the top-ranked pair. Its
A0 and A1 runs also go on to gate 2 as controls, as you asked, whether or not they would
survive alone.
- They do not count toward the 3.
- They show whether the catalogue (A1, A2) adds anything over the model's memory (A0).

**If no pair survives:** stop. The report gives the failure categories, so you can tell a
weak idea from a resolver or catalogue problem before you decide anything.

Ten questions are few: only a large effect shows up. So the rules above are deliberately
loose. They drop pairs that find almost nothing, not pairs that are slightly worse.

## Gate 2: which integration helps without clearly hurting? ($5 to $10, about 160 judge requests)

**What runs:** each gate-1 survivor (at most 3) with four integrations. All four use
production's budget, so only the integration changes:
- setup 1 with both rerankers;
- 2a;
- 2b, replacing candidates, with a cap of 5;
- 2c, replacing candidates, with a cap of 5.

This gate tries 2b and 2c only as replacements. An integration that helps only when its
passages are added on top would be dropped before that version is tried. That is the price
of screening cheaply, and gate 3 is where the bigger-pool versions are tried.

The two controls run in one integration chosen in advance: setup 1 with both rerankers.
That shows most plainly what each help level finds. It makes at most 14 setups on smoke-10,
in one run. A control that is the same setup as a survivor's (its A0 or A1 survived gate 1
on its own) runs once. The controls end at gate 2: they have answered their question by
then.

**What is measured:**
- each setup's quality score against production on the same questions, with its interval;
- the new strong passages that reach what is shown, not just the pool;
- where citations were lost;
- added time and cost.

**Cost:**
- dollars: about $0.03 of reranking per setup and question (about $4), plus the proposers'
  calls.
  - $5 with Luna or Haiku proposers;
  - about $10 with frontier proposers;
  - up to about $26 if proposer answers cannot be shared.
- subscription: one set request per setup and question (140), plus about 20 requests for
  new passages.

**It drops:** setups that are clearly worse than production, and setups that show nothing
new.

**Rule to pass:** a setup survives unless one of these holds:
1. Its interval against production says "worse": production is ahead by more than half a
   point across the whole range. On 10
   questions most real differences come out "inconclusive", and those pass: this gate drops
   only clear harm.
2. It shows no new strong passage on any question.
3. It has a severe failure that production does not have: a question where it shows
   nothing graded 2 or more while production shows a 3 or 4.
   - An empty result from setup 1 when the proposer named nothing does not count here. That
     is the "no fallback" case you asked to keep, and the fallback analysis reports it
     instead.

Keep at most 4 setups, ranked by their average difference from production. When two
setups compete for the last place and the platform's verdict between them is "tie" or
"inconclusive", the cheaper one takes it. The controls stop here (decision 5).

## Gate 3: caps, bigger pools and reranking choices ($16 to $32, about 860 judge requests)

**What runs:** the gate-2 survivors only, on development-30, in one run:
- each 2b or 2c survivor in four versions: replacing or adding on top, each with a cap of 5
  or 10;
- each setup-1 survivor in its four reranking choices;
- a 2a survivor once, as it is.

That makes at most 16 setups.

**Cost:**
- dollars:
  - production in full for the 20 new questions, about $0.72. The 10 already seen are
    replayed from the store.
  - Every setup reuses production's retrieval and adds about $0.03 of reranking per
    question, up to about $14.
  - The proposers' calls on 30 questions come on top.

  The totals:
  - about $16 with Luna proposers, $17 with Haiku;
  - about $32 if every frontier pair survives (only three exist).
- subscription:
  - production's pool for the 20 questions not seen yet: about 300 requests;
  - one set request per setup and question, production included: up to 510;
  - new passages: about 50.

**It drops:** the worse caps and reranking choices.

**Rule to pass:** same-budget setups and bigger-pool setups are ranked apart, never in one
list.
- Same budget: keep the 2 best by quality score. Setup 1's reranking choices count here:
  they never use more candidates than production does.
- Bigger pool: compare each with its own same-budget version, question by question. Keep it
  only if its quality gain is "better", not "inconclusive". Its extra cost per question is
  shown beside it.

Keep at most 3 finalists in all: the 2 best same-budget setups and the best bigger-pool
setup, or 3 same-budget setups if no bigger-pool setup qualifies.
- Each group is ranked by average difference from production.
- Cost decides only the last place in a group, between neighbours whose verdict against
  each other is "tie" or "inconclusive". The cheaper one takes it, and the faster one when
  they cost the same.

So an expensive setup that ranks first is kept even when its lead is not certain.

## Gate 4: finalists ($53 to $260, about 3,600 judge requests)

**What runs:** the finalists and production, on full-100, three times each, as fresh,
independent searches. This is the finalist step in the evaluation plan (#686, step 7).

**Cost:**
- dollars: fresh runs share nothing, so each setup pays for its own 300 searches.
  - Production: about $11.
  - Each finalist: the same $11 plus its proposer. At A2 the proposer is about $3 for
    Luna, $11 for Haiku, and $72 for Opus 5.5 (about $54 with Sonnet 4.6).
  - In all:
    - three Luna finalists: about $53;
    - three Haiku finalists: about $76;
    - three frontier finalists at A2: about $260;
    - a single Luna finalist: about $25.
- subscription:
  - production's pool for the 70 new questions: about 1,050 requests;
  - passages new in the repeat runs: about 450;
  - one set request per setup, question and repeat: up to 1,200;
  - one blind side-by-side comparison of each finalist against production, per question
    and repeat, as the evaluation plan asks for finalists: up to 900.

**The report gives:**
- each finalist's difference from production, with its interval;
- how often the side-by-side judge preferred it, with sides swapped on half the
  comparisons so the order cannot decide;
- wins, ties and losses by question;
- results by category group and collection;
- severe failures;
- time, reliability and cost.

**It drops nothing by rule.** It gives you the evidence to decide against the quality
tolerance and the time and cost targets you set before looking; the evaluation plan asks
for those first. A finalist whose interval crosses the tie margin is reported as
inconclusive, not as a win.

**Its limits:**
- The finalists were chosen on questions that full-100 contains, so their result there
  flatters them a little.
- The plan's independent holdout questions do not exist yet. A decision to ship should wait
  for them.

## What is recorded at every gate, for later (free)

**Fallback.** Active fallback stays off, as you decided. Every run records how many
citations resolved for each question. From that, the report shows what a fallback would
have done at 1, 3, 5 and 8 resolved passages, with exact-reference questions apart. This
costs nothing extra.

**The life of each citation:**
- what was proposed, and in what order;
- its outcome and the reason;
- the passage it resolved to;
- whether the normal search also found it;
- how far it got;
- its grade;
- whether it was shown;
- its time and cost.

That record is eval2b's and eval1's part of #728. eval1's Citations view (#735) reads it
and works on practice data. Writing it from a real run is eval2b's work in progress.

## Judging: no special treatment

Resolved passages are judged like every other passage:
- They join the same per-question pool. Each is kept once, by its text and attribution,
  with every place it was seen recorded.
- They are judged in the same blind batches, under the same rubric.
- The judge sees the question and each passage's text and attribution. It never sees the
  path that found the passage, the citation, or its rank.

This is how judging already works for any search step. A test checks that a passage found
only by a citation step is pooled and batched with the others. It also checks that the
passage reaches the judge with its attribution but with no sign of the path. Repeats and
calibration apply to them as to any pooled passage, since neither looks at the path.

## What you would decide

1. **Approve the four gates and their rules, or change them.** The thresholds are proposals:
   - gate 1: 0.5 new strong passages per question;
   - gate 2: drop only setups that are clearly worse or show nothing new;
   - gate 3: same-budget and bigger-pool setups kept apart;
   - the number kept at each gate: 3, then 4, then 3.
2. **The frontier model.** Opus 5.5 through the API is assumed, at $0.24 a call at A2.
   Sonnet 4.6 costs $0.18. With Sonnet, gate 1 costs about $5 instead of $6.50, and a
   frontier finalist about $65 instead of $83. Either way, the frontier model is most of
   every dollar total.
3. **How many frontier finalists.**
   - At most one: gate 4 comes to about $140, and the plan to about $190.
   - Up to three: about $260 and $310.
4. **Spending.** Each gate is at least one paid run of its own, with its own cap and your
   name on it. Going on after a stop at the cap is a new approval.
   Approving this plan approves no money.
5. **How far the controls go.** Proposed: they stop at gate 2, once they have shown
   whether the catalogue helps. Carrying them to gate 4 would add up to two setups at
   each later gate: about $120 and 1,200 judge requests more at gate 4 if the best model
   is the frontier one, far less for Luna or Haiku.
6. **The category groups.** eval2c would propose groups from the categories' shared first
   word (for example, every "historical_..." category in one group), for you to approve
   before gate 1.
7. **Before gate 4:** the largest quality loss against production you would accept, and
   your time and cost targets. The evaluation plan asks for these before any finalist
   results are seen.

About the thresholds in decision 1: no typical rate is known yet. Gate 1 measures it. The
rules are set loose on purpose, so that a good setup is far more likely to go through a
gate than to be dropped by chance.
