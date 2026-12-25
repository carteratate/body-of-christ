# Experiment 007: which AI model should do the final ranking?

**Status, 24 Dec 2026: all three stages are done ($3.06). Production is unchanged; the choice is Carter's.**

- **GPT-6.1 Terra ranks better than production's model:** +2.9 points of 100 on 28 questions (95% range +1.5 to +4.3), and the lead
  held when ten of them were asked again. The judge has not yet compared its lists side by side with production's. It is a little quicker,
  and it doubles the cost of a whole search, from about $0.041 to $0.080.
- **GPT-6 Luna without reasoning is the fast, cheap option:** 8 seconds sooner and 15% cheaper a search. Its score is not clearly lower
  (−0.5, −2.4 to +1.2), but it shows fewer collections and probably slightly fewer of the best passages, and the judge leaned
  to production.
- **Claude Haiku 5.5 is not worth taking further:** it probably scores lower than production, costs more than
  GPT-6 Luna and is only one second faster.

See [the results on 30 questions](#stage-2-results-30-questions) and [the repeats](#stage-3-results-the-same-questions-asked-again).

Experiment 006 kept production's rules and prompt. This one changes only the model that scores the candidates, and its reasoning
setting. How to run it: [`model-comparison.md`](model-comparison.md).

## The models

Production's model was read from its own cost log (22 Dec 2026). Prices are dollars per million tokens, from each provider's page on 24 Dec
2026; `catalog.yaml` has the links and the higher rates for very long prompts.

| Model | API name | Reasoning | Read | Written | Reachable now? |
|---|---|---|---|---|---|
| Production | `gpt-5.6-luna` | medium | 0.20 (0.25 when stored) | 1.20 | yes |
| GPT-6 Luna | `gpt-6-luna` | none | 0.10 (0.125) | 0.50 | yes |
| GPT-6 Luna | `gpt-6-luna` | medium | 0.10 (0.125) | 0.50 | yes |
| Claude Haiku 5.5 | `claude-haiku-5-5` | low | 0.10 | 0.50 | yes, since Carter reset the account's limit on 24 Dec |
| GPT-6.1 Terra | `gpt-6.1-terra` | low | 1.00 (1.25) | 5.00 | yes |
| Gemini 3.5 Flash-Lite | `gemini-3.5-flash-lite` | minimal | 0.30 | 2.50 | **no**: there is no Google key |

Google is left out for now (Carter, 24 Dec); one line adds it once a key exists.

**"When stored".** OpenAI charges GPT-5.6 and later 1.25 times the price for a prompt it stores for reuse, which by its pages is every
new long prompt. Stage 1 confirmed it: every OpenAI answer reported its whole prompt as stored. Production's cost log does not count
that, so the final step costs about $0.0107 a search and not the $0.0089 recorded. Nothing in production was changed.

## The questions

Stage 1 uses `screening-10`, chosen on 24 Dec 2026 before any answer: ten open questions of `development-30`, for a mix of kinds and lengths.

| Question | Why |
|---|---|
| `legacy-000` why God allows suffering | broad theology |
| `legacy-002` angels | narrow doctrine |
| `legacy-005` confession | the longest candidate list |
| `legacy-012` Jacob at the Jabbok | a Bible story; the shortest list |
| `legacy-019` distraction in prayer | practical |
| `legacy-048` the death penalty | moral teaching |
| `legacy-053` Paul on faith and works | reading the Bible |
| `new-001` Sunday worship in the second century | history |
| `new-003` Irenaeus on recapitulation | one author |
| `new-009` *Rerum Novarum* and *Centesimus Annus* | two documents compared |

The 25 held-back questions and the other 45 development questions stay untouched.

## The stages

0. **Offline checks.** Done: every step rehearsed on invented data, and the pages checked with real passages.
1. **A first look.** Each model answers the ten questions once, starting with the shortest and the longest. The judge reads whole
   lists only. A model is dropped only if it fails often, or is worse by more than chance and offers no saving that could matter.
2. **All 30 questions** for the promising models and production: 28 averaged, 2 special ones apart. The judge also compares each
   with production side by side, both ways round.
3. **Repeats** for the finalists: the ten `stability-10` questions once or twice more.

Production's model is asked again rather than read from the archive, so every model is timed in the same sitting, taking turns.

## Stage 1 results

Run `exp007-screening`, 24 Dec 2026: 50 requests, all usable at the first try, $0.76. The judge read 50 whole lists (0.89M subscription
tokens); all 746 passages already had grades. Open it at <http://lenovo:3100/runs/exp007-screening/models>.

Quality is out of 100. The change is against production's fresh answers to the same ten questions, one answer each.

| Model | Quality | Change (95% range) | Better / same / worse | Same, equal length | Typical time | Final step, per search |
|---|---|---|---|---|---|---|
| Production: GPT-5.6 Luna, medium | 75.6 | | | | 11.7 s | $0.0107 |
| GPT-6 Luna, none | 76.2 | +0.6 (−1.1 to +2.2) | 6 / 0 / 4 | +0.5 (−1.0 to +1.9) | 5.1 s | $0.0049 (−54%) |
| GPT-6 Luna, medium | 76.2 | +0.6 (−0.9 to +2.1) | 5 / 1 / 4 | +0.8 (−0.3 to +1.9) | 17.6 s | $0.0056 (−48%) |
| Claude Haiku 5.5, low | 76.4 | +0.8 (−1.2 to +2.5) | 5 / 3 / 2 | +0.8 (−1.2 to +2.5) | 4.2 s | $0.0057 (−46%) |
| GPT-6.1 Terra, low | 77.4 | +1.7 (0.0 to +3.5) | 7 / 1 / 2 | +1.4 (+0.2 to +2.7) | 10.5 s | $0.0492 (+360%) |
| Production's saved answers (Experiment 006) | 75.3 | −0.3 (−1.7 to +1.0) | 4 / 2 / 4 | 0.0 (−1.4 to +1.2) | | |

"Equal length" cuts both lists to the shorter one's length and counts the passages alone, because the judge never read the cut lists.

- **No clear difference in quality** for the two cheap, fast models. Their gaps are smaller than the 0.9 production's model once showed
  against itself (on another ten questions, below). Up to about a point worse, or two on the stricter range, is not ruled out.
- **Terra may be a little better.** Its range only just clears zero, and the stricter range, which allows for five comparisons, does not
  (−0.4 to +4.0). It costs 4.6 times as much and would nearly double the cost of a whole search.
- **GPT-6 Luna at medium stops here.** The rule above would keep it: it fails nothing and costs less than production. But without
  reasoning the same model scores the same, 12 seconds sooner and for less, so testing both further would teach little.
- **Whole search, estimated:** about 11.8 s with Haiku and 12.7 s with GPT-6 Luna (none), against 19.3 s; about $0.035 against $0.040.
  These add the measured step to the other steps' usual time and cost. They are not timed searches.

| On average, per question | Production | Production, saved answers | Luna 6, none | Luna 6, medium | Haiku 5.5 | Terra 6.1 |
|---|---|---|---|---|---|---|
| Passages shown | 20.8 | 21.4 | 18.2 | 19.1 | 19.8 | 19.6 |
| Exceptional | 4.3 | 4.5 | 4.2 | 4.4 | 4.0 | 4.6 |
| Strong | 7.3 | 7.0 | 7.4 | 7.6 | 7.2 | 7.5 |
| Supporting | 6.0 | 5.9 | 4.5 | 4.8 | 6.5 | 4.9 |
| Weak | 3.2 | 4.0 | 2.1 | 2.3 | 2.1 | 2.6 |
| Collections shown | 7.6 | 7.8 | 7.0 | 7.2 | 7.4 | 7.6 |
| Best passages first, top 3 (nDCG@3) | 84.1 | 87.2 | 89.1 | 83.4 | 90.4 | 88.0 |

The two production columns differ by luck alone, so a gap of that size in another column means nothing.

**Watch in stage 2:**

- Haiku kept fewer of the exceptional passages it was offered: 61% against production's 68% (change −19 to +3 points: unclear). Its worst
  question was the two encyclicals compared (−5.7).
- GPT-6 Luna without reasoning shows shorter lists: 2.6 fewer passages (−4.4 to −0.9), nearly all supporting or weak ones, and 0.6 fewer
  collections (−1.0 to −0.2). Its worst question was Jacob at the Jabbok (−5.5), where production's own saved answer was also 5.1 lower.
- On the two encyclicals compared, GPT-6 Luna (none) and Terra each showed 6 passages against production's 14, for 1.0 point less.
- Every model's lists held what each question named, except *Rerum Novarum*: it was cut before the final step, so no model could show it.
- Claude Haiku 5.5 and GPT-6.1 Terra, both set to low, used no reasoning on any question. If they start to on others, their time and
  cost will rise.

**Went to stage 2:** GPT-6 Luna without reasoning, Claude Haiku 5.5 and, to learn whether a dearer model buys anything,
GPT-6.1 Terra. GPT-6 Luna at medium stops here.

## Stage 2 results: 30 questions

Run `exp007-stage-2`, 24 Dec 2026: <http://lenovo:3100/runs/exp007-stage-2/models>. The 20 questions not asked in stage 1 took 80 requests and
$1.46; stage 1's answers and grades were used again. The judge read 80 whole lists and 60 pairs of lists, each pair both ways round (5.27M subscription tokens).
All 2,339 passages already had grades. 28 questions are averaged; two special ones are read apart.

| Model | Quality | Change (95% range) | Stricter range | Better / same / worse | Same, equal length |
|---|---|---|---|---|---|
| Production: GPT-5.6 Luna, medium | 77.4 | | | | |
| GPT-6 Luna, none | 76.9 | −0.5 (−2.4 to +1.2) | −2.9 to +1.6 | 12 / 0 / 16 | −0.5 (−2.0 to +0.9) |
| Claude Haiku 5.5, low | 75.6 | −1.8 (−3.6 to −0.1) | −4.1 to +0.3 | 11 / 4 / 13 | −1.4 (−3.0 to +0.2) |
| GPT-6.1 Terra, low | 80.3 | **+2.9 (+1.5 to +4.3)** | +1.2 to +4.6 | 22 / 1 / 5 | +2.8 (+1.7 to +4.0) |

The order is the same under the Balanced weights (−0.5, −1.9, +2.6) and the Reader-focused ones (−0.2, −1.8, +2.5).

**The judge, side by side.** It saw two lists without knowing whose they were, both ways round. A choice that changed with the order counts
for neither.

| Against production | Preferred production | Preferred the other | Tie or changed with the order |
|---|---|---|---|
| GPT-6 Luna, none | 17 | 9 | 2 |
| Claude Haiku 5.5, low | 17 | 8 | 3 |

Either split could still be luck (about 1 chance in 6 and 1 in 9). Terra was not compared
this way: that needs about 2M more subscription tokens and Carter's approval, so its lead rests on the score alone.

**The five parts of the score, and the start of the list**

| | Production | GPT-6 Luna, none | Haiku 5.5 | Terra 6.1 |
|---|---|---|---|---|
| Ranking (nDCG@10) | 78.6 | 74.9 (−3.7, clear) | 74.4 (−4.2, clear) | 83.1 (+4.5, clear) |
| Useful passages | 86.7 | 84.4 (−2.3, clear) | 84.8 (−1.9, clear) | 87.5 (+0.8) |
| Precision | 69.5 | 75.3 (+5.8, clear) | 71.0 (+1.5) | 74.7 (+5.2, clear) |
| Variety | 72.3 | 72.3 | 72.3 | 72.3 |
| Usefulness as a whole | 74.1 | 74.1 | 70.5 (−3.6, clear) | 76.8 (+2.7) |
| Top 3 (nDCG@3) | 83.8 | 83.1 | 83.6 | 88.6 |
| Top 5 (nDCG@5) | 79.7 | 78.2 | 79.8 | 87.5 |

"Clear" means the 95% range excludes zero. It does not allow for the many rows read here.

**Exceptional passages and collections**

| | Production | GPT-6 Luna, none | Haiku 5.5 | Terra 6.1 |
|---|---|---|---|---|
| Exceptional passages shown, of 210 offered | 136 | 131 | 125 | 147 |
| Share shown, averaged by question | 69% | 64% (−4.9: −10.3 to −0.4) | 61% (−7.4: −13.5 to −1.6) | 74% (+5.5: +1.3 to +10.5) |
| Collections shown | 8.0 | 7.3 (−0.8: −1.2 to −0.4) | 7.6 (−0.4: −0.8 to 0.0) | 7.8 (−0.2: −0.5 to +0.1) |
| Collections with a strong or exceptional passage | 5.6 | 5.3 | 5.4 | 5.7 |
| Passages shown | 22.2 | 19.2 | 20.6 | 21.0 |
| Exceptional / strong / supporting / weak or worse | 4.9 / 7.6 / 6.8 / 2.9 | 4.7 / 7.5 / 5.5 / 1.5 | 4.5 / 7.1 / 6.9 / 2.2 | 5.2 / 7.9 / 6.1 / 1.8 |
| New point / backs another / adds detail / repeats / adds nothing | 7.5 / 1.3 / 6.9 / 3.6 / 2.9 | 7.3 / 1.1 / 5.6 / 3.4 / 1.8 | 7.9 / 1.0 / 5.9 / 3.1 / 2.7 | 7.9 / 1.0 / 6.6 / 3.6 / 1.9 |
| Largest share from one work | 13% | 16% | 15% | 15% |
| Cards that need a warning about source or context | 1.4 | 1.2 | 1.5 | 1.3 |

The averaged share leaves out three questions with no exceptional passage on offer. By plain count, only Haiku's drop and Terra's gain are
clear; GPT-6 Luna's is not (−0.2 a question, −0.4 to +0.1).

The collections lost were nearly all weak or supporting material. GPT-6 Luna lost 21 across the 28 questions, and only two held a strong or
exceptional passage, both on the question about Nicaea. For Haiku it was one of 15, for Terra none of 10.

**Why the fast models show fewer passages.** Production drops any passage scored below a fixed mark. GPT-6 Luna scores lower, so that mark cut
890 of its passages against 495 of production's (Haiku 661, Terra 639). The mark was chosen before these models were tried and, as
agreed, not touched.

**Time and cost** (30 questions, each model in turn)

| | Production | GPT-6 Luna, none | Haiku 5.5 | Terra 6.1 |
|---|---|---|---|---|
| Typical time | 13.4 s | 5.3 s | 4.2 s | 10.6 s |
| Slow case (95 of 100 are faster) | 18.1 s | 6.4 s | 6.5 s | 12.2 s |
| Slowest | 19.4 s | 7.1 s | 7.4 s | 13.0 s |
| Whole search, typical, estimated | 21.0 s | 12.9 s | 11.8 s | 18.2 s |
| Final step, per search | $0.0110 | $0.0050 (−54%) | $0.0059 (−47%) | $0.0502 (+356%) |
| Whole search, estimated | $0.0407 | $0.0347 (−15%) | $0.0356 (−13%) | $0.0799 (+96%) |
| 1,000 searches, whole | $41 | $35 | $36 | $80 |
| 10,000 | $407 | $347 | $356 | $799 |
| 100,000 | $4,071 | $3,472 | $3,558 | $7,992 |

The whole-search figures add the measured step to the other steps' usual time and cost; no whole search was timed. Every answer was usable at
the first try: no failure, no fallback, none near production's 60-second limit.

**Which are worth choosing between.** On quality, time and cost together, no model beats another on all three, so all four stay on the
list of possible trades. Haiku stays only for the one second it gains on GPT-6 Luna, at lower quality and a higher price. Production is the middle: Terra beats it on quality and time, the fast two on time and cost.

**Biggest changes in one question**

| | Better | Worse |
|---|---|---|
| GPT-6 Luna, none | Augustine's pears +11.1 | Nicaea and the Bible's books −15.8; `legacy-063` −8.0; Jacob −5.5 |
| Haiku 5.5 | Augustine's pears +6.4; Irenaeus +5.5 | Nicaea −12.0; `legacy-007` −8.5; `legacy-063` −8.2 |
| Terra 6.1 | Nicaea +10.9; Augustine's pears +9.4; `legacy-067` +9.1 | `legacy-058` −5.7; `legacy-006` −3.1 |

- On Nicaea, which rests on a false premise, GPT-6 Luna and Haiku each showed one passage that mentions the council. Production
  showed 6 and Terra 9.
- Leaving out those two extreme questions, the changes are −0.4 (GPT-6 Luna), −1.7 (Haiku) and +2.3 (Terra).
- The ten questions of stage 1 gave +0.6, +0.8 and +1.7. The 18 new ones gave −1.2, −3.2 and +3.5. The first look flattered
  Haiku, and perhaps GPT-6 Luna.
- Haiku reasoned on 1 of the 30 questions and Terra on 5, briefly, so the worry from stage 1 about time and cost did not come true.
- Two sources a question named were never shown by any model: *Rerum Novarum*, cut before this step, and C. S. Lewis, who is not in the corpus.
- **The two special questions.** Romans 8:28 came first with production and Terra, third with GPT-6 Luna, fourth with Haiku. The corpus has no C. S. Lewis,
  so a good answer there shows little: production showed 16 weak passages, three of them misleading. The others showed 3 each, one of
  them misleading for GPT-6 Luna and none for Haiku and Terra.

## Stage 3 results: the same questions asked again

The ten `stability-10` questions, 70 more requests, $0.84. Production, GPT-6 Luna and Haiku answered three times in all, Terra twice: a third
round would have passed the approved cap. These lists are scored on their passages alone (out of 75), so they needed no judging.

| Average of all its answers, against production's | Change (95% range) | Better / same / worse | Its own answers differ by | Passages shared by two answers |
|---|---|---|---|---|
| Production | | | 1.6 points | 67% |
| GPT-6 Luna, none (three) | +0.2 (−1.8 to +2.3) | 5 / 0 / 5 | 3.1 points | 58% |
| Claude Haiku 5.5, low (three) | +0.6 (−1.5 to +2.9) | 4 / 4 / 2 | 1.6 points | 70% |
| GPT-6.1 Terra, low (two) | **+2.8 (+1.6 to +4.1)** | 10 / 0 / 0 | 1.4 points | 78% |

- **Terra's lead is not one lucky answer:** +2.4 with its stage 2 answers and +3.2 with new ones, and ahead on all ten questions on average.
  These ten are among the 28, so this rules out a lucky answer, not a lucky choice of questions.
- **The fast two show no clear difference on these ten questions,** as they did the first time. Their weaker showing in stage 2 comes from other questions,
  which were asked once.
  Their worst one, Nicaea, is among those.
- **GPT-6 Luna changes its mind most:** the same search twice shares 58% of its passages.
- Two answers differ less often than three, so Terra's 1.4 compares with production's 1.3 over two answers, not 1.6.

Runs: `exp007-repeats-two` (all four, two answers) and `exp007-repeats-three` (without Terra).

Over every answer of the experiment, the slow case is 18.1 s for production (50 answers), 12.1 s for Terra (40), 6.6 s for GPT-6 Luna (50)
and 6.0 s for Haiku (50).

## How much is luck?

Production's model has already answered `stability-10` three times. Those lists were all judged, so the size of plain luck is known
(`specs/exp007-same-model.yaml`, 24 Dec 2026, no new cost):

| Against its own first answer | Points | 95% range | Better / same / worse |
|---|---|---|---|
| second answer | +0.9 | −0.3 to +2.3 | 6 / 1 / 3 |
| third answer | +0.1 | −0.7 to +0.8 | 5 / 3 / 2 |

One question moved by 6 points. **So on ten questions, a gap of about a point between two models means nothing.**

## What could make the conclusions wrong

- **Few questions.** Even 28 leave a point or two of doubt, and stage 1's ten made Haiku look better than all 28 do.
- **One fixed mark for every model.** The mark below which a passage is dropped cuts more from the others. A mark set
  for each model might change their results; that is not tested here.
- **The judge is a Claude model.** It may favour Haiku's choices. It grades passages without knowing who picked them, which helps.
- **The prompt was written for production's model.** Another might do better with its own; that is not tested here.
- **These questions are known.** Experiment 006 was read on them, though nothing about these models was tuned on them.
- **Speed varies by hour.** One sitting is one sample. A slow-case time (95 of 100) needs 20 answers, so stage 1 cannot give one.
- **A model added later**, such as Gemini, is not timed in the same sitting. Production's model must then be asked again beside it.
- **Whole-search cost and time are sums.** The other steps' $0.030 rests on only 2 full searches; their 7.6 s rests on 32.
