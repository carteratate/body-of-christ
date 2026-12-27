# Experiment 012: would a newer reranker give readers better lists?

**Status, 27 Dec 2026: plan and both rules committed; nothing bought yet.**

The reranker decides which candidates the first ranking call (GPT-6 Luna) gets to read. The site uses Cohere `rerank-v4.0-pro`. Rerank 5 came out in October 2026, and Voyage has `rerank-3`.
On a wide search about a quarter of the candidates are never read by Cohere, because `budget.cohere_pool` cuts them to stay inside one billing unit; the new models charge by the token.
Carter approved both parts on 27 Dec 2026: up to $5 of provider spending and 12 million Claude subscription tokens, at most 8 million of them in part 1. He reads and grades no passages.

## The setups

| | Model | Reads | Price |
|---|---|---|---|
| **Today** | Cohere `rerank-v4.0-pro` | what production sends: cut to one billing unit, 1,500 tokens a passage | $2.50 per 1,000 search units |
| **Pro** | Cohere `rerank-v5.0-pro` | every candidate, up to 4,096 tokens a passage | $0.05 per million tokens |
| **Fast** | Cohere `rerank-v5.0-fast` | the same | $0.02 per million tokens |
| **Voyage** | Voyage `rerank-3` | the same | $0.05 per million tokens, the first 200 million free |

Checked on 27 Dec on [Cohere's](https://cohere.com/pricing) and [Voyage's](https://docs.voyageai.com/docs/pricing) own pages. Today's price is the brief's; Cohere's page defines the unit (100 passages, a passage over 500 tokens counting as several).
Voyage counts the question once per passage. Costs use list prices, and the spending limit counts Voyage at its list price too, though its free tokens cover it.
All get production's document text (`rerank_docs.cohere_document`), one call per collection, a search's calls at the same time. Context Focus is off. Voyage has no limit per passage to set, but our longest candidate is about 1,250 tokens.

## Part 1: which reranker passes on the best passages?

**Searches:** `fresh-30`'s wide searches, from the stored retrieval behind `exp010-searches`, before the cut. No new searches.

**Two ways of choosing**, from the same scores, each passing on as many passages as today did on that question:

- **By collection:** each collection gets exactly the places it had today.
- **Best overall:** the same total, by score across all collections, but each collection's best always goes through.

**Buying.** The new models score all 30. Today uses its saved scores, and 10 searches are bought again, by seed (`exp012:today again`). One search at a time in a seeded order (`exp012:order`), the setups taking turns at going first.
A search's time is its slowest collection. Voyage's searches start at least 10 seconds apart to respect its two million tokens a minute; its calls are never held back and the wait is not counted.
A search with a failed call is asked again whole; nothing falls back to another order.

**Grading.** The judge grades every passage a setup passes on that has no grade, with the earlier grades' model, instructions and scale (`passage-v1`), each alone, with nothing that says who picked it. All 2,446 of today's picks are graded already.
60 of those, by seed (`exp012:check`), are graded once more. If all fits in 8 million tokens, the picks each new model would make among only what Cohere is sent today are graded too. If the setups' own picks do not fit, fewer questions (by seed, at least 20).

**Main measure:** exceptional passages passed on, per question, each setup against Today, with a 95% range (paired by question).

**The rule for going on** (`study.choose_setup`):

1. If any setup's range is wholly above zero, take the one with the most exceptional passages. If others also qualify and are within 0.3 of it, take the cheapest of them.
2. If none is, take the cheapest setup that is level with Today: its range goes no lower than −0.5 for exceptional passages and −1.5 for strong and exceptional together. It must also be cheaper than Today, or at least half a second faster.
3. Otherwise stop, and recommend keeping Rerank 4 Pro. Skip part 2.

Settled beforehand: the two ways of choosing cost the same for one model, so at equal price the one with more exceptional passages wins. Speed is compared on the ten searches bought again.

## Part 2: do readers get better lists?

The setup part 1 chose, against today's live search, on Experiment 011's 75 searches (45 wide, 30 narrow).

- **After the reranker everything is production's:** the two calls, their instructions, shortlist, checks and fallback.
- **Places follow a rule we could ship.** Best overall: 83 for nine collections, 61 for three, 22 for one, each collection's best always in. By collection: production's seat rule without the 0.30 floor.
- **Today's lists are bought again.** The shipped search was checked against Experiment 011's saved answers on all 75 searches: instructions, models, settings, seat rule and candidates are the same. One setting is not:
  the site allows an answer 8,192 tokens, Experiment 011 allowed 16,384. No saved answer passed 1,000, so it cannot have mattered, but the brief asks for an exact match. Both sides are therefore asked in one sitting, in seeded order.
- **The new reranker's scores** for `fresh-30`'s wide searches are part 1's; the other 45 searches are scored now.
- **Vectors** for merging near-duplicates come from the live library, read-only.
- **Judge:** whole lists side by side, both ways round; a choice that flips with the order is undecided. On `fresh-30`'s wide searches any ungraded passage shown is graded, and the points of 75 read there.

**Main measure:** the judge's choices, new against today. Each of the 45 questions counts once: the average of its searches (win +1, undecided 0, loss −1), then an exact sign-flip test.

**The rule for switching** (`lists.decide`):

- **Switch for quality** if the new lists win with less than a 1 in 20 chance of luck, win at least as often as they lose on the narrow searches, and are not clearly lower in points (95% range not wholly below zero).
- **Carter's decision, for cost or speed,** if they do not clearly win, but win at least as often as they lose both overall and on narrow searches, are not clearly lower in points, and the search is cheaper or at least half a second faster.
- **Keep Rerank 4 Pro** otherwise.

Settled beforehand: "overall" is the main measure (the average over questions is not below zero), and cost and speed are read on the wide searches.

## Limits known beforehand

- One AI judge, a Claude model.
- Six choices are compared in part 1, so its winner is partly luck; that is why part 2 decides.
- `fresh-30` appears in both parts, so part 2's other 15 questions are reported apart as well.
- Passages our search never retrieved are not tested. `holdout-25` stays closed.

Code: `services/api/theoeval/rerankers/`; commands: `python -m theoeval.rerankers --help`.
