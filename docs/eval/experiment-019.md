# Experiment 019: more room for good passages already found

**Status, 28 Dec 2026: approved by Carter, nothing bought yet.**

Experiment 018 found that about half of the passages the site clearly should have shown were found and rated well, then lost because a step has a fixed number of places. This tests two ways of giving them room.

| | Places before the first ranking call (Luna) | Second ranking call (Terra) reads |
|---|---|---|
| **Today** | Up to 10 per collection | Best 30 |
| **Longer** | Same | Best 60 |
| **Shared** | 90 shared: each collection keeps its best 5, the highest Cohere scores take the rest, at most 20 each | Best 60 |

Everything else is the live site's: searches, Cohere's saved scores, the 0.30 cut-offs, named passages, prompts, models, at most 20 shown, and the best passage of any collection missing from what Terra reads. A collection with nothing over Cohere's cut-off still sends its best one, as today.

**Questions:** the 30 of Experiment 018, nine collections. Today's lists are the saved ones. **Longer** reuses Luna's saved ratings; **shared** needs new ones. Terra answers once for each.

**Judging:** the official rubric, whole lists, every pair of setups, both ways round, blind. Shown passages without a grade are graded.

## The rule, fixed before buying

One setup beats another when the judge prefers its lists with less than a 1 in 10 chance of luck (each question once, `rules.beats`) and the 95% range for the change in points is not wholly below zero.

- Shared beats both others: recommend shared.
- Otherwise, longer beats today: recommend longer.
- Only shared beats today: Carter decides.
- Neither beats today: keep today's site.

## Limits known in advance

- The problem was found, and 60, 90, 5 and 20 were chosen, on these same questions. A winner should be checked on 15 others before going live.
- Shared gets fresh Luna ratings, so some of its difference may be chance.
- Searches of one or three collections are not tested.

Limits: $3 at OpenAI, 6 million Claude subscription tokens, no paid judging, `holdout-25` closed. Commands: `python -m theoeval.more_room --help`.

**Free check, 28 Dec:** run from its saved answers, today's setup rebuilds all 30 saved lists card for card.
