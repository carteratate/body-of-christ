# Why the Bible search misses passages a reader would expect

**27 Dec 2026. The main cause is a fixed cut-off.** The site's search by meaning drops every passage whose similarity is under 0.50. For the Bible that throws away almost everything found with the reader's own question. No change has been made to the site.

This follows [Experiment 014](experiment-014.md), whose 30 questions and 85 expected passages it uses.

**This describes the Bible searched together with other collections.** A Bible-only search already writes all eight kinds of imagined passage, not four, so it misses less: about 60 of the 85 are found with the cut-off and 63 without it (same replay). The first version of this report missed that difference.

## How the search works

For the Bible, the site searches in three ways and merges the results into at most about 100 passages for Cohere to rank:

1. **The reader's question,** by meaning.
2. **Imagined passages.** When other collections are searched too, a model picks four of eight kinds of Bible writing, writes a made-up passage of each kind, and the site looks for real ones like it.
3. **Keywords.**

Each search takes its best 50. The first two then drop anything under 0.50.

## Where the 85 expected passages go

Average of three rounds of imagined passages, against exact similarity to all 3,535 Bible passages:

| | Passages of 85 |
|---|---|
| Found | 47 |
| **In a best 50, but dropped by the 0.50 cut-off** | **20** |
| Only found by a kind of imagined passage that was not picked | 6 |
| In no list at all | 12 |

Examples the cut-off drops: John 3:1–21 for "Why does the Church baptize babies?" (2nd of all Bible passages for one of its searches, similarity 0.43 to 0.47), Luke 1:46–56 for "Why do Catholics ask Mary to pray for them?" (2nd or 3rd, 0.44 to 0.48), and John 20:24–29 for doubts about the faith (6th, 0.47 to 0.49).

**The reader's own question contributes nothing.** In 29 of the 30 questions, not one Bible passage reaches 0.50 against it. Short questions and Bible prose score low even when they match well: the median best is 0.39.

The cut-off was in the first version of this search, in June 2026. No reason or measurement for 0.50 is recorded.

## Other collections

The question's own search, over the same 30 questions:

| Collection | Passages at 0.50 or more, of the best 50 | Questions with none |
|---|---|---|
| Bible | 0.0 | 29 of 30 |
| Councils | 0.3 | 26 |
| Church law | 0.5 | 26 |
| Roman Curia | 1.2 | 25 |
| Papal documents | 4.9 | 17 |
| Church Fathers | 6.7 | 14 |
| Catechism | 7.5 | 18 |
| Theology & Spirituality | 10.8 | 8 |
| Summa | 11.7 | 14 |

These are questions written for the Bible, and imagined passages still search these collections, so this does not show how much each one loses.

## What each change would find

The site's own merging, replayed on the saved searches:

| Change | Expected passages found, of 85 | Passages sent to Cohere |
|---|---|---|
| None | 47 | 79 |
| Cut-off at 0.40 | 58 | 99 |
| Cut-off at 0.30 | 60 | 100 |
| **No cut-off** | **61** | 100 |
| Write all eight kinds of imagined passage, keep the cut-off (a Bible-only search today) | 60 | 92 |
| No cut-off and all eight kinds | 63 | 100 |
| No cut-off, up to 150 passages to Cohere | 65 | 147 |
| No keyword search, keep the cut-off | 43 | 58 |

## Not the cause

- The vector store: it returned all but 1 of 2,365 results an exact search gives.
- The library: every expected passage is there and searchable.
- A failed step: none failed.

## A correction to Experiment 014

It reported 46 of 85 never found, from one search per question. The search varies: the imagined passages are new each time. The real search run twice more found 47 and 42, against 39 then, so about 40 of 85 are missed on average rather than 46.

## Limits

- Experiment 014's searches and these used the four-kind way, though 014 called them Bible searches.
- Found is not shown. The reranker and two model calls still choose, and dropping the cut-off also lets in weaker passages.
- The 30 questions and expected passages are one draft, approved by Carter.

**Spent:** $0.23 of the $1 limit. Data and scripts: `~/.local/share/theoeval/experiments/exp014-misses/` on the home server.
