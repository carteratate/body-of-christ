# Experiment 020: more room for the Church Fathers

**Status, 29 Dec 2026: step 1 passed** (38 more exceptional passages reach Luna than are lost; the rule asked for 15). Carter approved both steps. He added OpenAI credit on 31 Dec, and step 2 is running. The live site does not change.

Every collection gets the same treatment today, whatever its size: searches 50 deep, one Cohere call's worth of reading, 10 places before the first ranking call (Luna). The Church Fathers hold 31,462 passages, and in Experiment 018 readers saw 21% of their known exceptional passages, against 53% elsewhere.

**The idea, tested whole against today's site:**

- **Summa:** objections (the views Aquinas goes on to answer) are left out of the search, so Cohere reads other Summa passages instead.
- **Church Fathers:** searches 150 deep, two Cohere calls' worth of reading, best 22 go on.
- **Church law:** best 4 go on.
- The other six collections, including the Roman Curia, and everything after Cohere are unchanged.

Skipping objections is not tested alone on finished lists: they hold 1 of the Summa's 10 places in an average search and none reached the second ranking call (Terra) in 45, so chance would swamp the difference.

## Step 1: which passages gain or lose a place

The 30 questions of Experiment 018. Cohere scores the passages it has not scored; Claude grades every passage that gains or loses a place, by the official rubric. No OpenAI calls.

**Rule, fixed before buying:** go on to step 2 if exceptional passages gained, less those lost, are at least 15 over the 30 searches.

Limits: $0.25 at Cohere for this step ($0.35 for both).

**Result:** passed. $0.16 at Cohere, 164 new grades, 0.41 million Claude subscription tokens.

| 30 searches | Gain a place | Of them exceptional | Strong | Lose a place | Of them exceptional | Strong |
|---|---|---|---|---|---|---|
| Church Fathers | 358 | 35 | 109 | 0 | 0 | 0 |
| Summa | 40 | 3 | 9 | 37 | 0 | 4 |
| Church law | 0 | 0 | 0 | 152 | 0 | 0 |

- The gain is on 9 of the 30 questions; the other 21 neither gain nor lose exceptional passages.
- Three passages readers see today lose their place (two Church law, one Summa).
- Free check: today's 60 Summa and Fathers lists were rebuilt first. 55 matched exactly, 4 had the same passages with some in another order (equal keyword scores), and 1 differed by one passage.
- Of the 35 exceptional Fathers gained, Cohere already read 15 today but they had no place; 14 were found but not read; 6 were not found.
- Luna would rate about 100 passages a search instead of 93.
- Batch 17 went live on 29 Dec during this step, adding 5,227 Fathers passages. They are left out, so the idea is not credited with them.
- This counts what reaches Luna. Terra still reads 30, so it does not show that readers get more.

## Step 2: finished lists

Luna and Terra build lists with the whole idea for 45 questions, 15 of which played no part in designing it. The judge compares them blind with today's saved lists, both ways round. Every passage either list shows is graded.

**Rule, fixed before buying** (the one used since Experiment 017): recommend the idea if, over the 45 questions, the judge prefers its lists with less than a 1 in 10 chance of luck, and the 95% range of the difference in passage points is not wholly below zero. The 30 and the 15 are also reported apart.

Limits: $1.40 at OpenAI; $0.35 at Cohere and 4 million Claude subscription tokens for both steps.

## Known limits

- The made-up answers behind the saved searches were not kept. Their 50 results are real; deeper ones come from an answer written again for Experiment 018.
- The idea was designed on the same 30 questions.
- Meaning searches are ranked exactly here; the live index approximates.
- Passages added to the library after 28 Dec are left out.
