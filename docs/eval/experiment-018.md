# Experiment 018: what do we never find?

**Status, 28 Dec 2026: approved by Carter and being built. No results yet.** This page holds the whole plan, so no part of it is lost as pieces are added.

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

## Limits

- **$14** for the embeddings and the three-question trial, approved. The sweep's Luna ratings (about $4 to $5) are priced with the trial's results; if the whole no longer fits, ask.
- **12 million** Claude subscription tokens. No paid judging, no extra usage.
- Nothing on the live site changes. No holdout question.

## What it cannot show

- Hunter, graders and readers are all Claude, so they may share blind spots.
- A passage no search, model or browsing turns up stays invisible. "Never found" is a floor.

## The hunter's prompt

In `theoeval/never_find/prompts.py`, word for word as approved on 28 Dec 2026.
