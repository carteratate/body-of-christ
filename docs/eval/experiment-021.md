# Experiment 021: does the final model choose better if it thinks first?

**Finished 31 Dec 2026: no. Keep Terra at low.** With more thinking it left out more good passages. The judge preferred today's lists on 27 of 45 questions and the new ones on 10. The live site does not change.

GPT-6.1 Terra reads about 30 passages and picks the reader's list. It runs at "low" reasoning, and its answers are typically 45 tokens long, barely more than the list itself: it picks almost without thinking. "Medium" was never tested.

**One change:** Terra runs at medium. It gets the same request as in today's saved searches: same passages, same order, same instructions.

- **Questions:** the 45 of Experiment 020.
- **Judging:** the blind judge compares each new list with today's saved one, both ways round. Every passage either list shows is graded.
- **Rule, fixed before buying** (the one used since Experiment 017): recommend it if, over the 45 questions, the judge prefers its lists with less than a 1 in 10 chance of luck, and the 95% range of the difference in passage points is not wholly below zero.
- **Waiting time** is reported beside the result and is Carter's to weigh. The site gives up on Terra after 20 seconds and uses its own rule. Here Terra gets 60, and answers slower than 20 are counted.
- **Limits:** $3 at OpenAI, 3.5 million Claude subscription tokens.

## Results

$1.00 at OpenAI, 2.33 million Claude subscription tokens. Every answer was usable at the first try.

The judge's choice, by question. "Undecided" is a tie, or a choice that changed when the two lists swapped places.

| | Terra thinks | Today | Undecided |
|---|---|---|---|
| All 45 | 10 | 27 | 8 |
| The 15 questions new in Experiment 020 | 5 | 7 | 3 |
| The other 30 | 5 | 20 | 5 |

Chance alone would lean as far as the 45 do less than 1 time in 100.

| An average list | Today | Terra thinks | 95% range of the change |
|---|---|---|---|
| Points, of 75 (higher is better) | 68.1 | 67.3 | -1.2 to -0.4 |
| Exceptional passages | 5.6 | 5.3 | -0.5 to 0 |
| Strong passages | 7.7 | 7.1 | -0.8 to -0.3 |
| Fair passages | 2.8 | 2.7 | -0.2 to +0.2 |
| Passages shown | 16.1 | 15.2 | -1.3 to -0.5 |

- **It shortened the lists without making them better.** 97 passages left the lists, 73 of them strong or exceptional: three in four, only slightly less than the four in five of today's whole lists. Of the 56 that came in, 34 were strong or exceptional.
- **The loss is in the shorter lists.** Where the new list was shorter (30 questions) the judge chose today's 21 times and the new one 4. Where it was as long or longer (15), 6 each. This split was made after seeing the results. It does not show that medium chooses worse at equal length.
- **On the 15 newer questions alone** the difference could be luck.
- **It did think, and was slower:** 437 tokens in a middling answer instead of 45, and 8.5 seconds (middle search) instead of 2.0. The slowest took 12, so none passed the site's limit of 20.

## Limits

- Each list was made once, today's on 27 Dec and the new ones on 31 Dec.
- Only "medium" with today's instructions was tested, on searches of all nine collections.
- Points here cannot be compared with other experiments': they depend on which passages the two lists hold together.
- The saved runs' own model list says Terra ran at low on both sides; each saved answer records the true setting.
