# Experiment 010: does reasoning help GPT-6 Luna rank, and does any setting match production?

**Status, 25 Dec 2026: planned. Nothing has been bought or judged.** Follows [`experiment-007.md`](experiment-007.md), where GPT-6 Luna without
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
