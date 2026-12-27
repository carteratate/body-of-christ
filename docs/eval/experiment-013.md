# Experiment 013: does the live site give readers lists as good as before the Rerank 5 Pro switch?

**Status, 27 Dec 2026: the plan. Nothing has been bought yet.** The rule below was committed first.

PR #882 replaced Cohere Rerank 4 Pro with Rerank 5 Pro on the live site. Nobody had compared the finished lists. Experiment 012's part 2 did not: it tested Voyage with another way of sharing places, which the site does not use.
This is production against production, with that one pull request as the difference.

## The two sides

| | Before the switch | Live site now |
|---|---|---|
| Code | just before #882 (`8e38d1ce`) | master with #882 (`4ec4cb75`) |
| Reranker | `rerank-v4.0-pro`, sent what the site used to send | `rerank-v5.0-pro`, sent every candidate |
| Cut-off | 0.30 | 0.02 |
| Places per collection | production's rule, 10 to 25 | the same |
| Everything after | the two calls and the later steps | the same |
| Lists | saved by Experiment 012 for "today", not bought again | bought now, through production's own runner |

**Searches:** Experiment 012 part 2's 75, on 45 questions: 45 across nine collections, 15 across three, 15 in one. No amount setting. Both sides start from the same saved search results.

**Judging:** as in Experiment 012 part 2. The two finished lists side by side, both ways round; a choice that flips with the order is undecided. On `fresh-30`'s nine-collection searches, points of 75 from passage grades, reusing the saved ones.

## The rule, committed before anything was bought

Each question counts once: the average of its searches (new wins +1, undecided 0, loses −1), then an exact sign-flip test (`rerank_ab.compare.decide`).

- **Go back to Rerank 4 Pro** if the new lists lose with less than a 1 in 20 chance of luck, or if the 95% range for the difference in points is wholly below zero.
- **Keep Rerank 5 Pro** otherwise. That would not show the two are equal, so the report says how big a drop this test could have missed.

Limits: $4 of provider spending and 5 million Claude subscription tokens. `holdout-25` stays closed.
