# Experiment 018: what do we never find?

**Answer, 28 Dec 2026: the site misses about three clearly worthwhile passages a question, and it loses many of them after finding them.** On 30 questions, 250 passages graded exceptional were not shown (170 were). In two blind readings, 85 of them clearly improve the list. Of those 85, 43 were found, read and rated well, then dropped because a step has a fixed number of places; 10 were found but not read by Cohere; 23 were never found; 8 were left out by Terra; 1 was merged as a near-duplicate. Which step loses most is not settled for searches in general: three broad questions hold 23 of the 43. Nothing on the live site has changed.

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

## Results

**The library copy:** 117,985 passages. Every one's text matches the fingerprint stored with our own vectors.

**The Bible check** ($0.29): of 85 expected passages, how many come near the top of the whole Bible for the question alone.

| | In the best 10 | In the best 50 (the rule) | In the best 100 |
|---|---|---|---|
| Ours (OpenAI) | 25 | 43 | 53 |
| Cohere Embed 5 Pro | 23 | 45 | 54 |
| Voyage 4 Large | 19 | 37 | 50 |

Against ours, Cohere is better on 7 questions and worse on 4 (luck gives a gap this big 79% of the time); Voyage is better on 4 and worse on 9 (21%). Neither is clearly worse, so both go on.

**The library embedded** ($11.38 at list price, Bible check included).

**The trial** (3 questions) came first and was shown to Carter, who approved the rest. Its hunts are among the 30 below.

**The 30 hunts:** 725 finds, 724 with a grade: 96 exceptional, 381 strong, 239 some help, 8 weak or worse. A hunt took 1.4 to 2.5 minutes and would cost about $2.06 at Claude's list price.

**Everything graded:** 420 exceptional passages turned up by any route, 170 of them shown. Half of the misses (102 of 250) belong to three broad questions: the resurrection of the body, Christ's two natures, and wealth.

### Do the misses add anything?

Two readings scored each missed passage 0 to 3 for how much it improves the list. Up to four shown exceptional passages a question were taken out of the list and hidden among them, so the list they compared with was a little shorter than the real one. Both readings are the same model with the same instructions and a different order: giving the same score 84% of the time shows it is consistent, not that a second judge agrees.

| | Missed (250) | Shown (61 hidden controls) |
|---|---|---|
| Average score (reader A / B) | 1.32 / 1.34 | 2.23 / 2.30 |
| Both readers: clearly improves the list | 85 (34%) | 48 (79%) |

The 85 are called **real misses** below. They fall in 20 of the 30 questions.

### Where they died

| Step | Exceptional, not shown (250) | Real misses (85) |
|---|---|---|
| Never found | 68 | 23 |
| Found, but cut before Cohere read it | 30 | 10 |
| Cohere read it, did not pass it on | 68 | 27 |
| Luna rated it too low (deeper passages were mostly graded only if Luna rated them high; see the random sample) | 0 | 0 |
| Outside the shortlist of about 30, or a near-duplicate | 34 | 17 |
| Terra left it out | 50 | 8 |

- **Cohere's step is a limit of places, not of judgement.** All 68 scored above the 0.30 cut-off and lost only because a collection gets 10 places. 49 of the 68, and 18 of the 27 real misses, came 11th to 20th.
- **The shortlist too.** 32 of the 34 were rated below the best 30; 2 were merged as near-duplicates. Luna gave 0.90 or more to 1,279 passages, 327 of them exceptional, so its top is crowded.
- **Most of what Cohere never read was cut for room too:** 28 of the 30 were on the site's merged lists, past what one Cohere call holds.
- **Three broad questions weigh heavily:** they hold 33 of the 85, and 23 of the 44 lost at the two steps with fixed places. In the other 27 questions those two steps lose 21, and 24 were never found or never read. Counting each question once, luck alone would give a gap like 44 to 33 about half the time (48%).

Real misses by collection: Church Fathers 40, theologians 24, Summa 14, Bible 4, and one each in the Catechism, councils and papal texts. Church law and the Roman Curia: none.

### The embedding models

Same searches for all three; exceptional passages held in the best 10 of each collection.

| | Ours | Cohere Embed 5 Pro | Voyage 4 Large |
|---|---|---|---|
| Exceptional in the best 10 (the rule) | 205 | 221 | 211 |
| Questions with more / fewer than ours | | 11 / 4 | 10 / 7 |
| Chance of luck | | 9.8% | 52% |
| Exceptional or strong in the best 10 | 702 | 809 | 781 |
| Real misses in the best 10 | 31 | 28 | 21 |
| Real misses the site never found, in the best 100 (of 23) | 7 | 14 | 13 |

**By the rule, Cohere earns a test on finished lists and Voyage does not.** It passes narrowly: without its best question the chance of luck is 19%, two models were tried, and it holds no more of the real misses than ours. The gain in strong passages is clear for both (less than 1 in 1,000).

Of the 23 real misses never found, our own model finds 7 with these deeper searches, only a newer model finds 11, and only the hunt finds 5.

### What a patient agent adds

60 of the 85 real misses were among Opus's finds, in 19 questions. Of its exceptional finds 62% were real misses, against 16% of the exceptional passages it did not find: it saw the list and was told to add to it. Of its 96 exceptional finds, 78 first appeared in a search by meaning, usually in new words; 7 by looking up a remembered reference, 7 by exact words, 4 by reading on or browsing.

### What Luna's rating hides

Of 300 random passages from the 45,420 that nobody would otherwise have looked at, none was exceptional and 11 were strong. So fewer than about 1 in 100 are exceptional, which could still be up to about 450 passages over the 30 questions.

### Spent

$11.42 for the embeddings and searches at Cohere and Voyage (list price), $3.64 at OpenAI. 47.7 million Claude tokens: hunts 38.5, grades 7.9, readers 1.3. One passage of 3,389 got no valid grade.

### Next, not approved

1. **Let Terra read about 60 passages instead of 30.** One change, and nothing Terra reads today loses its place. In the saved searches it would put about 16 of the 85 in front of Terra, which must still pick them. About 67 passages a search pass Luna's cut-off. Cost and waiting time must be measured.
   **Passing 20 from each collection instead of 10** adds only about 5 more at that length, nearly doubles what Luna reads (about 93 to 175), and with today's 30 would push out about a third of what is shown now. Try it after, if at all.
2. **Cohere's embeddings on finished lists,** as the rule allows; switching means a full publish.
3. **A deeper search for readers who ask for it,** built on the hunt.

## Limits

- **$14** for the embeddings and searches at Cohere and Voyage; **$5** more at OpenAI for the sweep.
- **70 million** Claude subscription tokens, text read again included. No paid judging, no extra usage.
- Nothing on the live site changes. No holdout question.

## What it cannot show

- Hunter, graders and readers are all Claude, so they may share blind spots.
- The hunter saw the site's list and was told to add to it, so its finds lean towards what the readers reward.
- **One rule did not hold in the hunts:** passages of works the site shows only in excerpts could be opened one by one by their number, and hunters read some neighbouring ones that way. The text stayed in the private logs on the Lenovo. Fixed since: such a passage opens only once a search or a reference leads to it.
- The real misses are, by definition, what the site's search with our embeddings did not show; that comparison favours neither side cleanly.
- A passage no search, model or browsing turns up stays invisible. "Never found" is a floor.

## The hunter's prompt

In `theoeval/never_find/prompts.py`, word for word as approved on 28 Dec 2026.
