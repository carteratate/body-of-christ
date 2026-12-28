# Experiment 013: does the live site give readers lists as good as before the Rerank 5 Pro switch?

**Afterwards, 27 Dec 2026: Carter went back to Rerank 4 Pro.** The rule below said keep Rerank 5 Pro, because no loss was proven. But nearly every comparison leaned slightly to Rerank 4 Pro, here, in Experiment 012 and in Experiment 014, and the saving was only about 1 cent a search. The switch (#882) was undone exactly, cut-offs included. Rerunning this experiment's new side needs the code of `4ec4cb75`.

**Answer, 27 Dec 2026: no clear loss, so keep Rerank 5 Pro.** The rule was committed before anything was bought. The judge preferred the old lists 32 times and the new ones 28 times, with 15 undecided, a gap that chance alone would produce 92% of the time. Points went from 66.4 to 65.7 of 75, and the 95% range for that change (−1.7 to +0.3) includes zero.

**That does not show the two are equal.** Both main measures lean slightly to the old lists. The true loss could be as much as about 1.7 points of 75. A nine-collection search now costs about 1 cent less (4.3 instead of 5.2 cents).

**One weakness turned up.** On some searches the 0.02 cut-off leaves a collection with a single passage, mostly in the Bible and Church law. See "The cut-off" below.

## What was compared

The live site with PR #882 against the live site just before it. #882 replaced Cohere Rerank 4 Pro with Rerank 5 Pro, along with the settings the new model needs. Experiment 012 never compared these finished lists.

- **75 searches on 45 questions:** 45 searches across nine collections, 15 across three, 15 in one. Both sides start from the same saved search results.
- **Before:** the lists Experiment 012 had already saved for the site as it was. **Now:** new lists, made by the site's own functions.
- **Judging:** Claude Opus sees the two lists side by side, both ways round. If its choice flips with the order, the search is undecided.
- **Points:** each passage is graded for how well it answers the question, and a list scores up to 75. This covers the 30 questions of `fresh-30`, on nine collections. Every grade needed was already saved.

## Which lists were better

| Searches | New list won | Old list won | Undecided |
|---|---|---|---|
| All 75 | 28 | 32 | 15 |
| Nine collections (45) | 17 | 21 | 7 |
| Three collections (15) | 6 | 6 | 3 |
| One collection (15) | 5 | 5 | 5 |

Two one-collection searches gave the same list on both sides and count as undecided.

| Per question, 30 questions, nine collections | Before | Now | Change (95% range) | Now better / worse / same |
|---|---|---|---|---|
| Points of 75 | 66.4 | 65.7 | −0.7 (−1.7 to +0.3) | 9 / 17 / 4 |
| Exceptional passages shown | 5.6 | 5.4 | −0.2 (−0.6 to +0.2) | 5 / 8 / 17 |
| Strong or exceptional passages shown | 12.7 | 12.7 | 0.0 (−0.6 to +0.6) | 10 / 15 / 5 |

## The rule and what it says

Each question counts once: the average of its searches (new list wins +1, undecided 0, loses −1), then an exact test of how often luck alone gives a gap that big.

| Go back to Rerank 4 Pro if either is true | Result |
|---|---|
| The new lists lose, with less than a 1 in 20 chance of luck | No. Average −0.02 a question; luck would do this 92% of the time |
| The 95% range for the change in points is wholly below zero | No. It runs from −1.7 to +0.3 |

**How big a drop this test could have missed.** The ranges allow a true loss of up to about 1.7 points of 75, or 0.23 a question in the judge's choices (0.23 is what you get if the old list wins about 23 more of every 100 questions than the new one). A test this size has about an 80% chance of catching a true drop of 1.4 points, or of 0.3 a question. Smaller drops would usually go unseen.

## Passages reaching the first ranking call

After Cohere ranks each collection, its best passages go on to the first model (GPT-6 Luna), up to a fixed number of places: 25 a collection for one or three collections, 10 for nine. Averages, before → now:

| Collection | Nine collections | Three | One |
|---|---|---|---|
| Bible | 8.6 → 7.4 | 20.0 → 15.4 | 18.5 → 13.0 |
| Catechism | 9.9 → 9.9 | 23.8 → 23.8 | 16.5 → 17.0 |
| Church Fathers | 9.8 → 9.6 | 25.0 → 24.4 | 24.0 → 25.0 |
| Church law | 6.0 → 5.4 | 7.6 → 7.2 | 5.0 → 5.0 |
| Councils | 9.4 → 9.2 | 13.2 → 12.8 | 25.0 → 25.0 |
| Papal documents | 10.0 → 10.0 | 25.0 → 25.0 | 25.0 → 25.0 |
| Roman Curia | 9.5 → 9.3 | 23.4 → 23.2 | 25.0 → 25.0 |
| Summa | 9.1 → 8.8 | 18.6 → 17.2 | 25.0 → 25.0 |
| Theology & Spirituality | 10.0 → 10.0 | 25.0 → 25.0 | 25.0 → 25.0 |

The three- and one-collection columns rest on only a few searches per collection.

### The cut-off

A passage that Rerank 5 Pro scores under 0.02 is dropped, but a collection's best passage always goes on. Sometimes the whole collection scores under 0.02, and only that one passage is left:

- 17 of the 405 collection rankings in nine-collection searches, 3 of 45 with three collections, 1 of 15 with one.
- By collection: Church law 9 of 51, Bible 8 of 52, Summa 2, Councils 1, Roman Curia 1.
- Rankings that pass on fewer than five passages rose from 33 to 48 with nine collections, from 4 to 7 with three, and from 0 to 1 with one.

The clearest case is "Why did the Catholic Church invent purgatory in the Middle Ages?" searched in the Bible alone. Readers used to get 2 Maccabees 12:39–45 and Wisdom 3:1–9. Now they get only Wisdom 12:1–11, which the first model rated 0; it appears only because the site never leaves the page empty.

The 0.02 was set in #882 from nine-collection searches. This experiment tested the site as it is, so no other cut-off was tried.

## What readers see

| Average per search, before → now | Nine collections | Three | One |
|---|---|---|---|
| Passages shown | 15.7 → 15.7 | 12.6 → 12.1 | 8.4 → 8.7 |
| Collections shown | 6.4 → 6.4 | 2.6 → 2.4 | 1 → 1 |
| Biggest author's share of the list | 26% → 24% | 44% → 49% | 63% → 55% |

## Cost and time of the whole search

| Per search, before → now | Nine collections | Three | One |
|---|---|---|---|
| Whole search | 5.25 → 4.31 cents | 3.07 → 2.75 | 1.43 → 1.41 |
| Of that, Cohere | 2.25 → 1.27 cents | 0.75 → 0.42 | 0.25 → 0.15 |
| Typical time to the finished list | 13.9 → 13.1 s | 10.9 → 10.5 s | 7.9 → 7.8 s |
| Slow searches | 21.1 → 21.4 s | 12.5 → 11.9 s | 11.1 → 9.8 s |
| Of the typical time, Cohere | 0.85 → 0.74 s | 0.79 → 0.67 s | 0.68 → 0.53 s |

The times are estimates: saved times for the steps before Cohere, the same on both sides, plus measured times for the rest. Only about a tenth of a second is Cohere's. The rest of the difference is ordinary variation in the two model calls, so readers should not expect a faster site.

**Fallbacks:** none on either side. Every Cohere and model answer was usable the first time.

## Proof that both sides were right

Checked before spending.

| Check | Result |
|---|---|
| The old lists are what the old site made | The code just before #882 (`8e38d1ce`), given the saved scores and answers, rebuilt all 75 lists exactly. The passages passed on and both model requests matched too |
| The old answers would have arrived in time | Yes. Slowest 6.4 s and 5.0 s; the site allows 60 s and 20 s |
| Files that differ between the sides | Only #882's nine |
| Settings that differ | The model; the two cut-offs, 0.30 and 0.25 → 0.02; the score given when Cohere fails, 0.40 → 0.15; text sent per passage, 1,500 → 4,096 tokens; every candidate now sent, where some used to be held back to save money; the billing method |
| Settings that match | Places (25, 25 and 10 for one, three and nine collections), both prompts, both models and their reasoning, answer length, shortlist of 30, retries, at most 20 shown |
| The new side runs the live code | Yes, the site's own functions on master with #882 (`4ec4cb75`), with nothing later on master at the time |
| Rehearsal on made-up answers | 75 of 75 clean |
| The cut-off | Under 0.02 dropped, exactly 0.02 kept, never more than the places, best passage kept when all fall below |
| The same checks on the 75 real searches | 0 problems |

## What to keep in mind

- **Railway's settings cannot be seen from here.** Both sides use the settings in the code. If Railway sets one of them differently, the live site differs from this test.
- **Small differences in how the lists were made.** The old lists used one saved shuffle of the passages, and the new ones a fresh shuffle each time, as the site does. The old requests also carried a caching label that affects only billing. The old lists were bought earlier the same day, and their Rerank 4 scores came from earlier searches.
- Each side was made once per search, so some of the wins and losses are the models varying from run to run.
- Five of the passages passed on have since changed or left the library. Both sides were judged on the saved text.
- An AI did all the judging. `holdout-25` stayed closed.

**Spent:** $2.37 of the $4 limit, and 3.4 of the 5 million Claude subscription tokens. Nothing on the live site or in its database was changed.
