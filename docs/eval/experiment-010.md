# Experiment 010: does reasoning help GPT-6 Luna rank, and does any setting match production?

**Status, 25 Dec 2026: done, $1.62 and 14.4M subscription tokens. Reasoning helps: medium is clearly better than production but slower; low and none are faster and not clearly different in quality. Production is unchanged; Carter decides.** Follows [`experiment-007.md`](experiment-007.md), where GPT-6 Luna without
reasoning was much faster than production, scored about the same, and lost 9 to 17 side by side (2 undecided).

Four setups of the final ranking step, with today's prompt, the 0.30 cut-off and the site's rules: GPT-5.6 Luna at medium (production), and
GPT-6 Luna at none, low and medium. One answer each, all bought fresh in one sitting. Spec: `exp010-luna-reasoning`.

## The questions

`fresh-30`: thirty of the 45 development questions no experiment on this step had used. The 25 held-back questions stay closed, so the mix stands for the
100 but no question comes from those 25. Quotas follow the 100's themes, then a seeded random draw:

| | The 100 | `fresh-30` |
|---|---|---|
| What the Church teaches | 26 | 8 |
| Moral questions | 17 | 5 |
| Church, authority, history | 13 | 4 |
| Prayer and pastoral | 12 | 4 |
| Scripture | 9 | 3 |
| Sacraments | 3 | 1 |
| The added special kinds | 20 | 5 (all that were left) |
| Easy / medium / hard | 9 / 59 / 32 | 2 / 18 / 10 |

Missing: the special kinds with none left (short topics, exact references, typology, writers before Nicaea, evidence the corpus lacks).

## How it will be read, fixed before any result

- **Main measure:** whole-list score of 100, each setting against production, with its 95% range and the range corrected for three comparisons.
- **Second:** the judge's side-by-side choice against production, both ways round.
- **Worse than production:** the corrected range lies wholly below zero, or side by side it loses by more than luck would explain (under 1 in 20).
- **Good enough to replace production:** not worse on either, its average is no more than 1 point below, and it is faster.
- **Reasoning is worth its time** only if low or medium beats no reasoning by a clear margin (range above zero) on the whole-list score.
- For no reasoning, the result is also read together with Experiment 007's 28 questions, side-by-side choices included.
- With 30 questions, a difference under about 2 points will probably not be clear.

## Results, 25 Dec 2026

Runs `exp010-searches-1` and `exp010-fresh-30` (<http://lenovo:3100/runs/exp010-fresh-30/models>). 30 searches ($0.79) and 120 answers ($0.83), all usable at
the first try; all 2,446 passages graded. The corpus had moved to batch 16 since Experiments 006 to 009, so these searches are a set of their own.

| | Production | GPT-6 Luna, none | GPT-6 Luna, low | GPT-6 Luna, medium |
|---|---|---|---|---|
| Whole-list score of 100 | 80.9 | 81.2 | 81.9 | 83.0 |
| Change (95%) | | +0.3 (−0.8 to +1.4) | +1.0 (0.0 to +2.0) | **+2.1 (+1.1 to +3.1)** |
| Corrected for three comparisons | | −1.1 to +1.6 | −0.3 to +2.2 | **+0.8 to +3.3** |
| Points from the passages, of 75 | 61.8 | +0.4 (−0.5 to +1.2) | +1.0 (+0.1 to +1.9) | +2.0 (+1.2 to +2.9) |
| Side by side: this one / production / undecided | | 12 / 15 / 3 | 15 / 9 / 6 | 17 / 10 / 3 |
| Typical time, slow case (95 of 100) | 10.8 s, 15.0 s | 4.6 s, 5.2 s | 6.3 s, 9.0 s | 14.5 s, 19.1 s |
| Whole search, estimated | 18.4 s | 12.2 s | 13.9 s | 22.1 s |
| Final step, per search | $0.0113 | $0.0052 | $0.0053 | $0.0059 |
| Passages / collections shown | 24.2 / 8.6 | 21.0 / 7.8 | 21.7 / 7.9 | 21.6 / 7.9 |
| Exceptional / strong / supporting / weak | 5.4 / 7.8 / 7.8 / 3.2 | 5.2 / 7.3 / 6.9 / 1.5 | 5.2 / 7.8 / 6.9 / 1.8 | 5.3 / 8.1 / 6.8 / 1.4 |

Between settings, whole-list score: low over none +0.7 (−0.8 to +2.1); medium over none **+1.8 (+0.6 to +3.1)**; medium over low +1.1 (0.0 to +2.2).
No side-by-side split is beyond luck (chances about 7, 3 and 2 in 10).

**With earlier questions.** None over 58 questions (Experiment 007's 28 added): −0.1 (−1.1 to +0.9); side by side 21 to 32, about 1 chance in 6.
Medium over 40 (stage 1's ten added; worked out afterwards, not in the plan): +1.7 (+0.8 to +2.6). Low had no earlier test of this step.

**By the rule.** None and low may replace production: not worse, no more than a point below, faster. Medium may not, because it is slower, though it is
clearly better. Low does not clearly beat none, so the rule does not show its extra 1.7 seconds to be worth it.

**Limits.** One answer per question and setting; one judge model; these thirty lack five of the special kinds.
