# Experiment 018: what do we never find?

**Status, 28 Dec 2026: approved by Carter. The library is embedded and the three-question trial is done. Carter approved the rest on 28 Dec: at most $5 more at OpenAI and 70 million Claude tokens in all, text read again included. It is running.** This page holds the whole plan, so no part of it is lost as pieces are added.

The study asks which great passages readers never see, in every collection, and **where each one dies**. The same work says whether a newer embedding model would find more.

## The parts

Questions: `fresh-30`, over all nine collections. "What readers see" is Experiment 017's saved run of the live setup on them (named passages included; the live code gives the same lists on all 75 searches). `holdout-25` stays closed.

1. **Embed the library** with Cohere `embed-v5.0-pro` (1,536 numbers, like ours) and Voyage `voyage-4-large` (1,024, its standard; it has no 1,536). Exactly the text our own vectors were made from, checked against the stored fingerprint of each. Kept in files on the Lenovo; Qdrant and the live site are not touched.
   **Bible first:** both are tried on Experiment 014's 85 expected passages. If one is clearly worse than ours, stop and ask Carter.
2. **The hunt.** For each question Claude Opus sees what the site showed and looks for better or missing passages, taking its time: search by meaning (all three models blended, so none is favoured), exact words, passages it remembers, browsing works, reading around a passage. Prompt below, as Carter approved it. **Three questions first**, then Carter sees the finds and the projected cost before the other 27.
3. **The sweep.** All three models run the same searches: the question, the site's own made-up answers (written again, because their text was not saved) and Experiment 017's three saved angles. The best 100 per collection are kept from each, plus everything the site itself found, including by keyword and by naming.
4. **Independent grades.** Claude grades passages one at a time with their question, never told what found them: every hunt find, each model's best 10 per collection, the deeper ones GPT-6 Luna rates highly, and 300 random ones Luna rates low, to estimate what Luna's rating hides.
5. **Do they add anything?** Two blind readers say whether each missed exceptional passage adds something to what readers saw or repeats it, as in Experiment 016.
6. **Where they die.** Every exceptional passage is followed through the site's own search: never found; found but not read by Cohere; read but not passed on; rated too low by Luna; dropped as a near-duplicate or outside the shortlist; left out by Terra; shown. Counts overall and by collection, with examples from each step. For "never found", which embedding model would have found it.
7. **The embedding models compared** on the same grades, by the rule below.

## Rules, set before anything is bought

- **Bible check.** A new model is clearly worse if it puts fewer of the 85 expected passages in its best 50 for the question alone, with less than a 1 in 10 chance of luck (exact sign flip, each question once).
- **Embedding models.** A new model earns a test on finished lists only if its best 10 per collection hold more exceptional passages than ours, with less than a 1 in 10 chance of luck, each question counted once.

## Fixed before the trial

- **Trial questions**, drawn at random (seed 18) from the 30: providence and whether God governs everything; mortal and venial sin; confessing the same sins again.
- The hunter is Claude Opus 5.6 at high effort, like the judge, with seven tools and nothing else. A hunt stops for safety at 3 million tokens, counting text it reads again, or three hours. What it submits is saved as it goes.
- Its tools read the saved copy of the library, as live on 28 Dec 2026. A document the site only shows in excerpts can be searched, but not paged through.

## Fixed before the sweep

- Every search goes 100 deep in each collection, exactly (no approximate index). A model's searches are merged the way the site merges its own (question, made-up answers and extra angles each count once, at their best place; no keywords), and the best 100 of each collection are kept.
- Luna rates everything the models, the site or the hunts found, with the site's own rating prompt, 80 passages or fewer a call, mixed at random.
- Graded: every model's best 10 of each collection; everything else Luna rates 0.90 or higher ("directly answers"); and 300 drawn at random from all that Luna rates lower and nobody has graded, to estimate what its rating hides. If that would pass the token limit, the 0.90 is raised before any grade is seen.
- What each model finds that ours does not is counted twice: in the best 10 (the rule) and in the best 100.
- OpenAI has its own ledger, with its own $5 stop, checked before each request.

## Results so far

**The library copy:** 117,985 passages. Every one's text matches the fingerprint stored with our own vectors.

**The Bible check** ($0.29): of 85 expected passages, how many come near the top of the whole Bible for the question alone.

| | In the best 10 | In the best 50 (the rule) | In the best 100 |
|---|---|---|---|
| Ours (OpenAI) | 25 | 43 | 53 |
| Cohere Embed 5 Pro | 23 | 45 | 54 |
| Voyage 4 Large | 19 | 37 | 50 |

Against ours, Cohere is better on 7 questions and worse on 4 (luck gives a gap this big 79% of the time); Voyage is better on 4 and worse on 9 (21%). Neither is clearly worse, so both go on.

**The library embedded** ($11.38 at list price, Bible check included).

**The trial** (3 questions, 75 finds, graded blind; 44 new grades, 31 already on file). Every hunt used all 25 places and took about 2 minutes and 75 to 98 tool calls.

| Grade | What the site showed (50) | What the hunt added (75) |
|---|---|---|
| Exceptional | 19 | 12 |
| Strong | 24 | 41 |
| Some help | 7 | 21 |
| Weak | 0 | 1 |

| Where the site lost it | Exceptional (12) | Exceptional or strong (53) |
|---|---|---|
| Never found | 4 | 26 |
| Found by one search, cut before Cohere read it | 1 | 3 |
| Cohere read it, did not pass it on | 3 | 13 |
| Luna rated it too low | 0 | 0 |
| Near-duplicate, or outside the shortlist | 1 | 5 |
| Terra left it out | 3 | 6 |

Of the 4 exceptional ones never found, the question alone puts 1 in Cohere's and in Voyage's best 50 of its collection, and none in ours. Three questions are too few to compare models. Whether the 12 add to the list or repeat it is not yet judged (part 5).

**Tokens:** 5.17 million for the three hunts, of which 4.41 million is text read again from the cache; 0.12 million for grades. The five-hour subscription window went from 8% to 11% during the hunts, the weekly one stayed at 2%.

## Limits

- **$14** for the embeddings and searches at Cohere and Voyage; **$5** more at OpenAI for the sweep.
- **70 million** Claude subscription tokens, text read again included. No paid judging, no extra usage.
- Nothing on the live site changes. No holdout question.

## What it cannot show

- Hunter, graders and readers are all Claude, so they may share blind spots.
- A passage no search, model or browsing turns up stays invisible. "Never found" is a floor.

## The hunter's prompt

In `theoeval/never_find/prompts.py`, word for word as approved on 28 Dec 2026.
