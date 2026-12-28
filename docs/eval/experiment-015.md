# Experiment 015: do readers get better lists if the search stops dropping passages under 0.50 similarity?

**Answer, 27 Dec 2026: probably a little better, but not proven, so the rule says keep the cut-off.** Without it, readers saw 37 of the 85 expected Bible passages instead of 28. Luck alone would give a gap that size about 1 time in 16, and the rule asked for less than 1 in 20. The other 75 searches did not get worse.

**Carter's decision, 28 Dec 2026: remove the cut-off anyway.** A 1 in 16 chance of luck is good enough for him, and nothing here shows clear harm.

## What was compared

- **Now:** the live site as it was. The search by meaning drops every passage under 0.50 similarity, in every collection.
- **Without the cut-off:** the same code with that one limit removed.
- Both sides use the same imagined passages for each question. Everything after the search runs separately for each side, so the ranking models' ordinary variation is part of every difference below.
- **75 searches on our usual 45 questions:** 45 across nine collections, 15 across three, 15 in one. Claude Opus compared the two lists side by side, both ways round. If its choice changed with the order, or it called a tie, the search is undecided.
- **30 Bible questions from Experiment 014**, searched across the Bible, Catechism and Church Fathers. They were not judged; we counted how many of the 85 expected passages readers see.

## The rule, committed before anything was bought

Recommend removing the cut-off if both are true (`no_floor.compare.decide`):

| Condition | Result | Met? |
|---|---|---|
| Readers see more expected Bible passages, with less than a 1 in 20 chance of luck | 9 more, 1 in 16 (0.0625) | **No** |
| The judge does not prefer today's lists with less than a 1 in 20 chance of luck | it leans the other way, 39 to 28 | Yes |
| The 95% range for the change in points is not wholly below zero | −0.6 to +1.3 | Yes |

The second and third rows are the two halves of the rule's second condition.

## The expected Bible passages

| Of 85 | Now | Without the cut-off | Only without | Only now |
|---|---|---|---|---|
| Found by the search | 40 | 58 | 18 | 0 |
| Sent on by Cohere | 37 | 50 | 14 | 1 |
| Shown to the reader | 28 | 37 | 13 | 4 |

By question: 8 of 30 got better, 2 worse, 20 unchanged.

**All 13 gained:**

- Nine that today's search never finds: Psalm 22:1-2 (God's silence), Philippians 4:6-7 (worry), 1 Corinthians 7:10-11 (divorce), Genesis 2:18-24 (marriage), Matthew 25:41-46 (hell), Philippians 1:21-23 (death), Mark 10:42-45 (leadership), Psalm 139:13-16 and Luke 1:41-44 (the child in the womb).
- Four that today's search finds but the site did not show this time: Luke 15:4-7, Malachi 2:14-16, Psalm 23:4, Matthew 7:1-5.

**All 4 lost:** Luke 18:1-8 (God's silence), Matthew 14:28-31 (doubt), Ephesians 5:25-32 (marriage), Exodus 20:4-5 (statues). Both sides found all four and sent them on; the final ranking left them out of the new lists.

Without the cut-off the search still misses 27 of the 85.

## The 75 judged searches

| Collections searched | Without the cut-off preferred | Now preferred | Undecided |
|---|---|---|---|
| Nine | 18 | 22 | 5 |
| Three | 13 | 1 | 1 |
| One | 8 | 5 | 2 |
| **All** | **39** | **28** | **8** |

Overall this is no clear preference: counting each question once, luck would give a lean this large 63% of the time.

**Three collections stand out, but treat that as a lead, not a finding.** The rule did not single them out, there are only 15 such searches, and in 4 of the 13 wins the new list shows no passage the cut-off had been hiding. In one of the 15 searches the judge preferred today's list.

Passage grades, on the 30 nine-collection searches of `fresh-30`, average per list:

| | Now | Without | Change (95% range) |
|---|---|---|---|
| Points, of 75 | 66.8 | 67.1 | +0.3 (−0.6 to +1.3) |
| Exceptional passages | 5.5 | 5.6 | +0.2 (−0.2 to +0.6) |
| Strong or exceptional | 12.6 | 12.8 | +0.2 (−0.4 to +0.8) |
| Weak passages | 0.10 | 0.13 | +0.03 (−0.1 to +0.2) |

Weak passages shown went from 3 to 4 across all 30 lists.

**The passages it adds are decent, not outstanding.** On those 30 searches, 28 shown passages were ones the cut-off hides today: 1 exceptional, 13 strong, 14 partly useful, none weak. In today's lists, 36% of passages are exceptional.

## Which collections gain or lose places

Average passages shown per search:

| | Nine: now | Nine: without | Three: now | Three: without |
|---|---|---|---|---|
| Bible | 1.0 | 1.2 | 2.2 | 3.4 |
| Catechism | 2.2 | 2.6 | 5.8 | 6.0 |
| Church Fathers | 2.2 | 2.2 | 8.4 | 9.8 |
| Church law | 0.3 | 0.3 | 1.2 | 1.0 |
| Councils | 2.0 | 1.8 | 2.2 | 2.6 |
| Papal documents | 2.3 | 2.2 | 4.0 | 3.2 |
| Roman Curia | 0.7 | 0.8 | 1.8 | 2.0 |
| Summa | 1.7 | 1.7 | 3.8 | 3.8 |
| Theology & Spirituality | 3.1 | 2.9 | 10.4 | 10.4 |

Each three-collection figure rests on five searches.

## Cost and time

| Search | Cost now | Cost without | Typical wait now | Typical wait without |
|---|---|---|---|---|
| Nine collections | 5.20¢ | 5.21¢ | 14.0 s | 13.9 s |
| Three collections | 3.10¢ | 3.20¢ | 11.1 s | 12.1 s |
| One collection | 1.97¢ | 2.02¢ | 8.3 s | 8.2 s |

Cost is effectively unchanged. Cohere charges the same, because each collection still sends at most about 100 passages. The waits are rough: they add up the steps' times on a home computer that was busy with other work, and they exclude explanations.

## Limits

- One run per side. Repeating it would move these counts, and the main result is near the line.
- The 85 expected passages were drafted by Claude, not by a scholar. They cover only the Bible.
- The judge is an AI model. No person has compared these lists.
- Two searches timed out while the computer was overloaded and were bought again later. The first tries were set aside unread. No search in the results fell back to a simpler method.

Counted spending: $9.51 of $10. About $8.10 is confirmed; the rest is the worst case for interrupted calls. The limit began at $9; Carter raised it to finish the last searches. Judging took 3.5 million Claude subscription tokens of the 5.5 million allowed. `holdout-25` stays closed.
