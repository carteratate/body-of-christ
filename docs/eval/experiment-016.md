# Experiment 016: does the final step leave out great passages it should show?

**Answer, 27 Dec 2026: mostly no. Leave the final step alone.** On 30 nine-collection searches, GPT-6.1 Terra left out 56 passages graded exceptional. Two blind readers agreed that only 9 were clearly worth adding. The rest mostly repeated something already in the list.

## How it was checked

- **Data:** Experiment 012's complete records of today's final step on the 30 `fresh-30` questions. Experiment 015 did not save the order in which passages were shown to the ranking models, so it could not be used. No new searches and no API money.
- **Where they went:** 246 exceptional passages reached GPT-6 Luna, 224 reached Terra, 168 were shown. The 22 that never reached Terra were near-duplicates or ranked past 30th. Luna rated none of them under 0.30.
- **The blind reading:** for the 16 questions where Terra left out something exceptional, some passages were taken out of the list and mixed with the left-out ones: 56 left out, 41 exceptional ones shown, 30 middling ones shown. Two separate Claude Opus readers, each with its own order, judged what every one adds to the rest of the list, without being told which was which.

## Results

| | Left out, graded exceptional (56) | Shown, graded exceptional (41) | Shown, graded middling or weak (30) |
|---|---|---|---|
| Worth adding, 0 to 3 (reader A / B) | 1.05 / 0.98 | 2.10 / 2.22 | 1.20 / 1.27 |
| Repeats something in the list (A / B) | 17 / 14 | 1 / 0 | 0 / 0 |
| Both readers: clearly worth adding | 9 | 31 | 9 |

- The readers gave the same score 77% of the time and were never more than one point apart.
- **The middling passages it shows add slightly more than the great ones it leaves out,** because they bring in something new.
- 43 of the 56 were by an author already in the list.
- Of the 85 middling or weak passages shown over all 30 questions, 55 were in searches where nothing exceptional was left out.
- **Clear mistakes: 5 swaps in 30 searches,** where both readers preferred a left-out passage to a middling one shown. Example: on merit and grace, Augustine's *On Grace and Free Will* 15 was left out while Trent's chapter on the causes of justification was shown.
- **Good omissions:** a second and third copy of the Nicene creed, Mark's version of the rich young man beside Matthew's, and the Catechism's own summaries of paragraphs already shown.

## Limits

- The shown passages have an advantage: the list was built around them, so taking one out leaves a gap. The count of 9 does not depend on that comparison.
- The readers and the grader are all Claude. The grade "exceptional" looks at a passage alone, so it cannot see repetition.
- Nine collections only, with the search as it was before the 0.50 cut-off was removed. The final step itself has not changed since.

Data and scripts: `~/.local/share/theoeval/experiments/exp016/` on the home server.
