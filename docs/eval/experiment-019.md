# Experiment 019: more room for good passages already found

**Answer, 28 Dec 2026: keep today's site. Neither new setup beat it.** Letting Terra read 60 passages instead of 30 left the judge undecided (13 to 12) and lowered the passage points. Adding shared places beat that, and the judge leaned to it over today (16 to 8), but luck could explain the lean and its points were clearly lower than today's. With 30 questions this shows neither is clearly better, not that they are equal. The live site was not changed.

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

## Results

| The judge's choice, 30 questions | For the first | For the second | Undecided | Luck gives a lean this large |
|---|---|---|---|---|
| Today / longer | 12 | 13 | 5 | always |
| Longer / shared | 7 | 22 | 1 | 1 in 123 |
| Today / shared | 8 | 16 | 6 | 1 in 7 |

Undecided: a tie, or a choice that changed with the order the lists were shown in. The rule asked for less than 1 in 10.

| Average list | Today | Longer | Shared |
|---|---|---|---|
| Points of 75 | 67.8 | 66.0 | 66.9 |
| Exceptional | 5.7 | 5.4 | 5.5 |
| Strong | 7.5 | 8.0 | 8.4 |
| Fair | 2.5 | 3.9 | 3.3 |
| Weak or useless | 0.2 | 0.1 | 0.3 |
| Shown | 15.8 | 17.4 | 17.4 |
| Exceptional in the first 3 | 2.2 | 2.0 | 2.1 |

Points against today, 95% range: longer −2.7 to −1.0; shared −1.6 to −0.2. Both are wholly below zero, so both fail that check too. Shared against longer: +0.3 to +1.5.

**By the rule:** shared beats longer, neither beats today, so today's site stays.

## What happened to the 85 real misses

| | Today | Longer | Shared |
|---|---|---|---|
| Reach Terra | 8 | 22 | 35 |
| Shown | 0 | 9 | 19 |

Today's 0 is automatic: these passages were chosen because today's lists lacked them, so any new run would show some. The gain must be read with what was lost. Against today, longer added 15 exceptional passages and dropped 24; shared added 30 and dropped 36. Terra had read all 24 of the first and 35 of the 36, and chose otherwise. "Missed" in Experiment 018 meant worth adding to the list, not better than what was there.

Places still stop many: 63 of the 85 never reached Terra under longer, and 50 under shared. Most lists had room to spare (only 5, 10 and 8 of the 30 lists, in the table's order, held the full 20), so the swapping is Terra's choice, not lack of room in the list.

## By collection, passages shown over the 30 searches (exceptional)

| | Today | Longer | Shared |
|---|---|---|---|
| Bible | 38 (12) | 60 (11) | 46 (12) |
| Catechism | 76 (20) | 82 (21) | 84 (21) |
| Church Fathers | 68 (34) | 62 (28) | 73 (33) |
| Church law | 7 (0) | 14 (0) | 13 (0) |
| Councils | 60 (23) | 63 (24) | 51 (21) |
| Papal | 60 (11) | 67 (9) | 66 (10) |
| Roman Curia | 22 (1) | 23 (1) | 21 (1) |
| Summa | 53 (29) | 66 (27) | 67 (25) |
| Theologians | 90 (40) | 85 (40) | 101 (41) |

**The Bible:** reading 60 raised it from 38 to 60 shown, and sharing took it back to 46. Its exceptional passages stayed level. Councils fell too, 63 to 51.

## Examples

- **Shared better, wealth and the poor:** it added Aquinas on covetousness, 1 Timothy 6 and Chrysostom, which answer "is wanting wealth wrong?". Both judgments preferred it.
- **Shared better, Peter the rock:** it opened with Matthew 16 itself; today's list left it until tenth. (Longer opened with it too.)
- **Shared worse, anger:** it lost Matthew 5 and Aquinas on lack of anger as a vice, and showed two passages off the topic.
- **Shared worse, Francis de Sales on ordinary life:** 20 passages instead of 15, with general definitions ahead of the ones about work and marriage.
- **Longer worse, resurrection of the body:** it dropped CCC 988–991, which defines the phrase asked about, though Terra had read it.

## Cost and time

| Per search | Today | Longer | Shared |
|---|---|---|---|
| Terra's call | 2.05¢ | 3.48¢ | 3.84¢ |
| Terra's time, middle / longest | 2.0 s / 3.4 s | 3.0 s / 3.9 s | 3.0 s / 4.8 s |

Spent: $2.37 of $3 at OpenAI; 4.89 of 6 million Claude subscription tokens (180 comparisons and 7 new grades, all valid). No search fell back. One shared search (excommunication) was asked again, because Terra's first answer listed 22 passages. Today's times were taken a day earlier.

## Limits of the result

- Terra answered once per setup. How much its list changes when it is simply asked again was not measured, so some of the swaps are chance. Longer dropped 117 of today's 474 shown passages though Terra had read every one.
- **Luna's ratings vary.** Of 2,114 passages it rated in both today's and shared's call, 237 (11%) fell on the other side of the 0.30 cut-off. On papal infallibility only 17 passages passed in the saved search, and 64 in the new one. The two calls also held different neighbours, so this is not a pure repeat test.
- About a third of the lost points come from showing more merely fair passages. Most of the loss is a weaker first ten, which has nothing to do with length.
- One AI judge; nine-collection searches only; the same questions the settings were chosen on, which favoured the new setups, and they still did not win.

## What is still open, not approved

**Shared places with Terra still reading 30.** Shared beat longer 22 to 7, though it also had fresh Luna ratings, so not all of that is certainly due to sharing. Worked out from this experiment's saved ratings: 25 of the 85 misses would reach Terra (8 today), and 85 of today's 474 shown passages (18%) would not. It could go either way.
