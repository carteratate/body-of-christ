# The site picks how many passages to show

**Decided by Carter, 26 Dec 2026.** The 3 / 4 / 5 / 10 buttons are gone. Readers pick
collections, and the search shows one list, best first. The rule is `rag/steps/site_choice.py`.
This replaces the ruling of 24 Dec ("the reader's number per collection is a promise") under
which Experiment 006 closed.

## The rule

1. Up to 20 passages the ranking model scored 0.60 or more, whichever collection or work they
   come from. Near-duplicates are still merged.
2. Fewer than 5 of those: the best that pass the usual 0.30 floor, up to 5.
3. A chosen collection still missing gets its best passage above that floor. In a full list it
   replaces the lowest passage of a collection shown more than once.

## Evidence

A free replay on 26 Dec of saved rankings and grades: 58 open questions, 28 from
`exp006-dev-30` (GPT-5.6 Luna's ranking) and 30 from `exp010-fresh-30` (GPT-6 Luna, medium, the
ranking model live today). Production's own lists replayed exactly on all 58. The rule's lists
came from the shipped code. Averages per search; "strong" is grade 3 or 4, "weak" 0 or 1.

| Collections | | Cards | Strong | Exceptional | Weak |
|---|---|---|---|---|---|
| 9 | 3 per collection | 22.1 | 12.9 | 5.1 | 2.5 |
| | 5 per collection | 32.9 | 17.6 | 6.2 | 3.6 |
| | **site chooses** | 19.1 | 14.3 | 6.0 | 0.8 |
| 3 | 3 per collection | 7.4 | 4.3 | 1.7 | 0.8 |
| | 5 per collection | 11.0 | 5.9 | 2.1 | 1.2 |
| | **site chooses** | 10.7 | 7.3 | 2.5 | 0.5 |
| 2 | 3 per collection | 5.0 | 2.9 | 1.2 | 0.6 |
| | 5 per collection | 7.4 | 3.9 | 1.4 | 0.8 |
| | **site chooses** | 7.8 | 5.0 | 1.7 | 0.5 |
| 1 | 3 / 5 | 2.7 / 4.0 | 1.5 / 2.1 | 0.6 / 0.7 | 0.4 / 0.6 |
| | 10 (focused) | 6.2 | 2.9 | 0.9 | 1.0 |
| | **site chooses** | 5.0 | 2.7 | 0.9 | 0.6 |

In Experiment 006 the judge, reading whole lists side by side at equal length, preferred
today's ranking without the three rules to production on 26 of 28 questions (+6.7 of 100).

**Why a missing collection keeps a place.** Without rule 3 the Bible showed nothing in about 60%
of nine-collection searches and Church law in about 80%. With it the Bible is missing in 24% (17%
at 3 per collection) and Church law in 52% (47%). It costs about 0.4 strong cards and adds 0.6
weak ones a search.

## What this does not show

- The numbers 20, 5 and 0.60 were picked on the same questions that measure them.
- Searches of one to three collections were cut out of nine-collection ones, which send about 10
  candidates per collection to the final ranking. A real narrow search sends up to 25.
- Nobody has judged these lists as wholes; 006's comparison had no cut-off and matched lengths.
- One AI judge made every grade.
