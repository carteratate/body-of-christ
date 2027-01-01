# What to study next in the search

Written 27 Dec 2026 at Carter's request. **Nothing here is approved to run.** The final step was checked first and is fine: [`experiment-016.md`](experiment-016.md).

**Ideas 1 and 2 below were tested in Experiment 017** ([report](experiment-017.md)): idea 1 works when named passages skip Cohere; idea 2 did not help. The last section waits until what is found can reach readers (Carter, 27 Dec 2026).

## Getting better passages into the pool (steps 1 to 3)

1. **Search:** each collection is searched by the question, by made-up answers and by keywords, 50 results each.
2. **Merge:** the lists become about 100 per collection.
3. **Cohere reads** the first ones until one billing unit per collection is full: about 580 of 796 on a nine-collection search. **Carter: leave this as it is, on cost.** A new passage therefore has to push out a weaker one.

### What we know, from saved searches

- **Going deeper looks weak.** Of 245 exceptional passages found by meaning, 199 were in the top 10 of at least one list and none had a best rank below 40. This count favours passages we had already found.
- **Asking differently looks strong.** Of the 66 expected Bible passages found by meaning, 24 came only from a made-up answer and 3 only from the question.
- **Neighbours of the best passages look weak.** The 20 nearest neighbours of Cohere's best 5 Bible passages held 1 of the 27 expected passages still missing, for about 62 extra passages a question. The best 10 held 4, for about 116.

### Ideas, in order

1. **Have a model name the passages.** It lists up to 8 references it would cite, and code looks them up. Built and tested offline in December (#728, [`citation-screening.md`](citation-screening.md)), never run on real questions. Still needs its live connection.
2. **Ask from several angles.** Split the question into a few different needs and search for each, instead of one made-up answer per collection. ReDI ([arXiv 2509.06544](https://arxiv.org/html/2509.06544v4)) reports 22.8 against 18.9 to 19.2 for single rewrites with a meaning-based search on hard questions, but with an older, weaker embedding model than ours and no comparison with made-up answers.
3. **A newer embedding model.** In one independent test ([AIMultiple](https://aimultiple.com/embedding-models), 200 finance, contract, support and medical questions) ours, `text-embedding-3-large`, scored 0.70 and Voyage 4 Large and Cohere Embed 5 Pro 0.85. Those questions were picked because keyword search failed them. Switching means embedding the whole library again and a full publish, so try it on one collection offline first.

Not now: searching 150 deep; neighbours ([SlideGAR](https://arxiv.org/html/2501.09186v1), [GAR on BRIGHT](https://arxiv.org/abs/2604.27577): real gains, but over keyword search first and only with a strong reranker); written questions for every passage ([Doc2Query++](https://arxiv.org/html/2510.09557v2): modest gains, millions of generated questions).

### How to measure it

Same Cohere budget on both sides. Count exceptional passages reaching Luna, gained less pushed out, with newcomers graded blind. **The 85 expected Bible passages cannot judge idea 1:** a Claude model wrote that list by naming references, which is what idea 1 does. Any winner then needs a finished-list test.

## After that: what do we never find?

**Done in Experiment 018** ([report](experiment-018.md)): many are lost for lack of places after they are found; letting Terra read more did not help ([Experiment 019](experiment-019.md)).

Carter, 27 Dec 2026: he definitely wants this once the current steps are tuned. For about 30 questions, look much harder than the site does (more searches, different wording, deeper results), grade what turns up, and count the exceptional passages the site never saw, for every collection. Outside the Bible there is no list of expected passages, so this would build one.
