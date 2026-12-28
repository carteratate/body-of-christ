# Experiment 015: do readers get better lists if the search stops dropping passages under 0.50 similarity?

**Status, 27 Dec 2026: the plan. Nothing has been bought yet.** Carter approved it, with the rule below.

- **Now:** the live site as it is. **Without the cut-off:** the same code with that one limit removed, in every collection.
- Both sides use the same imagined passages for each question, because those change on every run.
- **75 searches on our usual 45 questions** (45 across nine collections, 15 across three, 15 in one), judged side by side, both ways round. Points of 75 on 30 of the nine-collection ones.
- **The 30 Bible questions of Experiment 014** across the Bible, Catechism and Church Fathers: how many of the 85 expected passages readers see. Not judged.

## The rule, committed before anything was bought

Recommend removing the cut-off if both are true (`no_floor.compare.decide`):

1. Readers see more of the expected Bible passages, with less than a 1 in 20 chance of luck (exact sign-flip test, each question counted once).
2. The other 75 searches do not get worse: the judge does not prefer today's lists with less than a 1 in 20 chance of luck, and the 95% range for the change in points is not wholly below zero.

Otherwise, keep it. Nothing goes live without Carter's yes.

Limits: $9 and 5.5 million Claude subscription tokens. `holdout-25` stays closed.
