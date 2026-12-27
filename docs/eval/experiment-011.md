# Experiment 011: does a second model call that arranges the list beat the live site?

**Status, 26 Dec 2026: part 1 is built and rehearsed. Carter approved the prompts, up to $2 and about 2M subscription tokens the same day.**

One model call rates every candidate; a second reads the best together and decides which to show and in what order.
Part 1 is a quick look on `development-30`, questions we already know. Part 2, on other questions, happens only if part 1 says so.

| | First call | What picks and orders the list |
|---|---|---|
| A. Live site | GPT-6 Luna, medium, production's prompt | the site's code (`rag/steps/site_choice.py`, [`site-choice.md`](site-choice.md)) |
| B | GPT-6 Luna, no reasoning, `direct-v1` | GPT-6.1 Terra, low |
| C | the same answer as B | GPT-6 Luna, medium |

All three read the same frozen candidates (`exp006`), laid out in the same order. The first call of B and C uses Experiment 009's
`direct-v1`, which only rates: production's prompt also chooses and arranges, and that is now the second call's job (Carter, 26 Dec). Its saved first answers are used
(`exp009`), and ten of A's (`exp007`). **Shortlist for B and C:** near-duplicates merged as on the
site, the best 30 the first call scored 0.30 or more, plus the best such passage from any collection still missing. The second call
sees no scores, and B and C read the cards in the same seeded order. The code checks only for known positions, no repeats and 1 to 20 passages. An
unusable answer is asked for once more; then the list is what the site's code makes of the first call's scores, and it is counted.

Check on A: `python -m theoeval.two_calls check-live` rebuilds the live rule on the 58 questions of `site-choice.md` and gives its averages exactly (19.1 cards, 14.3 strong, 6.0 exceptional, 0.8 weak).

Check on the shortlist (`check-shortlist`, 28 open questions, after near-duplicates are merged): with `direct-v1` it keeps 195 of 210 exceptional
passages (92.9%), with production's prompt 191 (91.0%). The limit set beforehand was 90%.

## How part 1 is read, fixed before any answer was bought

- The 28 open questions count; `new-007` and `new-019` are read apart.
- First the saved passage grades, free. One prompt revision is allowed, on these questions only.
- The judge then compares the better of B and C with A, whole lists, both ways round. Better means more points of 75; within half a point, C, the cheaper.
- **Go on to part 2:** the judge prefers the new lists on at least 5 more questions than the live ones, and points are not clearly lower (95% range not wholly below zero).
- **Stop:** they win no more questions than they lose, or points are clearly lower. **In between:** Carter decides.

A pass is a reason for part 2, not proof: the questions are familiar, the prompt may be revised on them, and all search nine collections.

## Commands

`python -m theoeval.two_calls --help` from `services/api`. The second call's text is in `theoeval/two_calls/arrange.py`.
