# Experiment 007: which AI model should do the final ranking?

**Status, 24 Dec 2026: stage 1 is done ($0.76). Stage 2 waits for Carter's approval.** On ten questions no model ranks
clearly better or worse than production's. Two of them take less than half the time and cost about half as much; being about a point
worse is not ruled out. See [Stage 1 results](#stage-1-results).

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
3. **Repeats** for the finalists: the ten `stability-10` questions twice more. The size is settled after stage 1.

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

**Going to stage 2 (proposed):** GPT-6 Luna without reasoning, Claude Haiku 5.5 and, to learn whether a dearer model buys anything,
GPT-6.1 Terra. GPT-6 Luna at medium stops here.

## How much is luck?

Production's model has already answered `stability-10` three times. Those lists were all judged, so the size of plain luck is known
(`specs/exp007-same-model.yaml`, 24 Dec 2026, no new cost):

| Against its own first answer | Points | 95% range | Better / same / worse |
|---|---|---|---|
| second answer | +0.9 | −0.3 to +2.3 | 6 / 1 / 3 |
| third answer | +0.1 | −0.7 to +0.8 | 5 / 3 / 2 |

One question moved by 6 points. **So on ten questions, a gap of about a point between two models means nothing.**

## What could make the conclusions wrong

- **Few questions.** Stage 1 can show a large gap or a broken model, not a small difference. Even 28 questions leave about a point or two of doubt.
- **The judge is a Claude model.** It may favour Haiku's choices. It grades passages without knowing who picked them, which helps.
- **The prompt was written for production's model.** Another might do better with its own; that is not tested here.
- **These questions are known.** Experiment 006 was read on them, though nothing about these models was tuned on them.
- **Speed varies by hour.** One sitting is one sample. A slow-case time (95 of 100) needs 20 answers, so stage 1 cannot give one.
- **A model added later**, such as Gemini, is not timed in the same sitting. Production's model must then be asked again beside it.
- **Whole-search cost and time are sums.** The other steps' $0.030 rests on only 2 full searches; their 7.6 s rests on 32.
