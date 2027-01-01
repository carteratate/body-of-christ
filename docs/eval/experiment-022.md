# Experiment 022: should the lists be fuller?

**Finished 31 Dec 2026: recommended by its rule.** The judge preferred the fuller lists on 27 of 45 questions and today's on 9. They show 18 passages instead of 16, and about as good on average. [Experiment 023](experiment-023.md) then checked narrow searches and whether the judge simply favours longer lists. Carter put the new sentence on the live site for every search, narrow ones too (31 Dec 2026).

GPT-6.1 Terra may show 20 passages and shows about 16, leaving out strong ones it has read. In past blind comparisons between versions of today's search, the list that was longer by two or more won about 7 times in 10. This was noticed in finished experiments, so it needs its own test.

**One change,** in Terra's instructions:

- Today: "Include every passage that earns its place, and stop there: a shorter list is better than filler."
- New: "Include every passage that directly helps with the question, even when the list is already good. Leave out only those that repeat the list or give mere background."

Terra reads the same passages in the same order as in today's saved searches, at the same setting. The most it may show stays 20.

- **Questions:** the 45 of Experiments 020 and 021.
- **Judging:** the blind judge compares each new list with today's saved one, both ways round. Every passage either list shows is graded.
- **Rule, fixed before buying** (the one used since Experiment 017): recommend it if, over the 45 questions, the judge prefers its lists with less than a 1 in 10 chance of luck, and the 95% range of the difference in passage points is not wholly below zero.
- **Also reported:** how many passages are added, and how good they are. The judge may like long lists more than readers do, which this test cannot settle.
- **Limits:** $1.50 at OpenAI, 3 million Claude subscription tokens.

## Results

$0.93 at OpenAI, 2.56 million Claude subscription tokens. Every answer was usable at the first try.

The judge's choice, by question. "Undecided" is a tie, or a choice that changed when the two lists swapped places.

| | Fuller | Today | Undecided |
|---|---|---|---|
| All 45 | 27 | 9 | 9 |
| The 15 questions new in Experiment 020 | 7 | 5 | 3 |
| The other 30 | 20 | 4 | 6 |

Chance alone would lean as far as the 45 do less than 1 time in 100. The 15 alone could be luck.

| An average list | Today | Fuller | 95% range of the change |
|---|---|---|---|
| Points, of 75 (higher is better) | 67.9 | 68.6 | +0.3 to +1.3 |
| Passages shown | 16.1 | 18.1 | +1.5 to +2.4 |
| Exceptional passages | 5.6 | 5.8 | +0.1 to +0.5 |
| Strong passages | 7.7 | 8.8 | +0.8 to +1.5 |
| Fair passages | 2.8 | 3.3 | +0.2 to +0.9 |
| Weak passages | 0.11 | 0.09 | -0.09 to +0.05 |

- **What was added:** 128 passages came in: 17 exceptional, 75 strong, 35 fair, 1 weak. 40 left: 4 exceptional, 23 strong, 11 fair, 2 weak.
- **There are more good passages, not better ones.** The average grade went from 3.15 to 3.13 of 4. Of the passages beyond the length of today's list, about half are strong or exceptional and half fair.
- **More to read:** about 13% more words, and 6.5 passages from a document already shown instead of 5.2. Near-copies stay rare.
- **The top of the list is as good as before:** the first five passages average the same grade (3.5 of 4).
- **More lists are full:** 22 of 45 show the most allowed, 20, against 5 today.
- **Time and cost:** Terra took 3.1 seconds instead of 2.0 (middle search; slowest 4.9). The price of a search barely moves (about 0.03 cents more).

## Limits

- **The judge may favour length itself.** The whole win comes from the longer lists: at equal length it is 3 to 3. In Experiments 013 to 021 a longer list whose extra passages were on balance only fair or weak still won 21 to 10. Against that, in Experiment 011 longer lists lost, and the judge's reasons name what each added passage contributes. A direct check would be today's lists against the same lists with fair passages added.
- **The points are not independent support:** they rise partly because a list is longer.
- The idea came from finished experiments on these same questions. The 15 least used ones split 7 to 5, which shows nothing alone.
- Each list was made once, today's on 27 Dec and the new ones on 31 Dec.
- Only searches of all nine collections were tested. Narrow searches use the same instructions and often have few passages to choose from, so they could be padded.
- Points cannot be compared with other experiments': they depend on which passages the two lists hold together.
