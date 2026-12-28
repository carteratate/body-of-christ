# Experiment 017: two new ways to get better passages in front of the ranking

**Answer, 27 Dec 2026: neither helps while Cohere's cut stays as it is.** Naming passages brought one more exceptional passage to the ranking across 30 questions; searching from three more angles brought two more. Either could easily be luck, so by the rule neither went on to the comparison of finished lists. The live site is unchanged.

**What we learned:** naming does find good passages; the way we added them wastes most. Named passages got no special treatment after Cohere read them, by design, so this says nothing about letting them skip that cut. Terra named 24 strong or exceptional passages that today's search never read, but Cohere turned 17 of them away.

## What was tested

Each idea alone, added to today's saved searches of our 30 usual nine-collection questions (`fresh-30`). Everything else was held the same, and Cohere's reading limit did not change. The prompts are in `theoeval/more_ways/prompts.py`, as Carter approved them.

1. **Name the passages.** A model names up to two real passages per collection. Code looks them up, and the ones we hold go to the front of what Cohere reads.
2. **Search from three angles.** GPT-5.6 Luna writes three more searches. Each runs in every collection, and together they count as one more vote in the merge.

The comparison is exact: all 330 saved Cohere requests rebuilt word for word, and today's merge rebuilt in all 270 collection searches apart from the order of ties. Cohere's saved answer was reused wherever its reading list did not change.

## Who should name passages

Same prompt and questions, graded without saying which model named what.

| 30 questions | GPT-6 Luna, from memory | GPT-6 Luna, with our list of works | GPT-6.1 Terra, from memory |
|---|---|---|---|
| Passages named | 101 | 110 | 216 |
| Places we hold | 95 | 97 | 193 |
| Matching passages today's Cohere never read | 27 | 37 | 61 |
| Of those: exceptional / strong / fair / weak or useless | 4 / 5 / 3 / 15 | 4 / 4 / 10 / 19 | 4 / 20 / 21 / 16 |
| Cost per search | 0.01¢ | 0.13¢ | 0.25¢ |
| Typical time / longest | 1.3 s / 1.7 s | 1.4 s / 2.6 s | 5.8 s / 66.6 s |

- **Terra won by the rule:** 24 strong or exceptional finds against 9. Luck gives a gap that large about 1 time in 76. Exceptional finds were level at 4 each.
- **The list of works did not help Luna.** About seven of its Bible references also failed because it filled in an author such as "Catholic Church", which our lookup refuses. That could not have closed the gap.
- **Terra ran away once,** listing hundreds of Catechism numbers. A live version would need a time limit.
- "Never read" means Cohere was not sent it. Most were not found by the search at all (24, 33 and 52).

## Did better passages reach the ranking?

The rule, committed before buying (`rules.moves_on`): more exceptional passages, with less than a 1 in 10 chance of luck, and no drop in strong and exceptional together.

| 30 questions | Named passages | Three angles |
|---|---|---|
| New passages reaching the ranking | 25 | 271 |
| Exceptional: in / out | 1 / 0 | 7 / 5 |
| Strong: in / out | 8 / 6 | 52 / 42 |
| Fair: in / out | 13 / 9 | 85 / 90 |
| Weak or useless: in / out | 3 / 10 | 127 / 125 |
| Net exceptional (chance of luck) | +1 (one question, so no evidence) | +2 (73%) |
| Net strong and exceptional | +3 | +12 |
| Questions with more / fewer exceptional | 1 / 0 | 5 / 3 |
| Added cost per search | 0.25¢ | 0.02¢ |
| Goes on? | **No** | **No** |

**Exceptional passages gained.** Named: Aquinas on self-defence (II-II, q. 64, a. 7), for the question about an action with a good and a bad effect. Angles: the Second Council of Nicaea's definition, for worship and veneration; John of Damascus on Christ's two natures; Cassian and Augustine on turning the other cheek; Augustine on predestination; Veritatis Splendor 68 on losing salvation; Ignatius on scruples.

**Exceptional passages lost** (angles only): Mark 10:17-31 on wealth; Augustine on civil disobedience; Augustine's *Reply to Faustus* on turning the other cheek; Augustine's *On the Soul and Its Origin* on predestination; Leo the Great on Nicaea and Chalcedon.

**By collection, net strong and exceptional:**

| | Bible | Catechism | Church Fathers | Church law | Councils | Papal | Roman Curia | Summa | Theologians |
|---|---|---|---|---|---|---|---|---|---|
| Named | +2 | 0 | 0 | 0 | 0 | 0 | 0 | +1 | 0 |
| Angles | +5 | 0 | +4 | 0 | 0 | +2 | −1 | +2 | 0 |

**Waiting time.** The angles took 2.4 s to write and embed, inside the 4 s the site already spends on made-up answers. Terra's naming took 5.8 s, so it would sometimes add a wait. Neither was timed on the live site.

## Where the good named passages went

Cohere read all 24. Cohere scores everything it reads, and our own rule then passes on the best 10 per collection in a nine-collection search (25 with three collections or one). Those 10 are what filled the ranking in 389 of 397 collection lists of today's nine-collection searches. Seven made it; 17 did not, including three of the four exceptional ones.

- **For 10 of the 17, at least six of the ten passages Cohere kept had lower grades.** All three exceptional ones are here: Aquinas on when almsgiving is a duty (two passages) and Teresa of Avila in *The Way of Perfection*.
- For 4 of the 17, nothing Cohere kept was graded lower, so it was right to turn them away. For the other 3, two were.
- **A larger share would not rescue them all.** With 20 places per collection instead of 10, 7 of the 17 would get through, none of them exceptional.

This looks only at good passages Cohere refused, so it says nothing about how often Cohere is right.

## Limits

- The namer was chosen on the same 30 questions as the main test, which flatters idea 1. It failed anyway.
- These rules are about exceptional passages. The angles' +12 strong and exceptional was not a pass condition and was not tested for luck in advance.
- One run of each prompt; another run would give somewhat different names and angles.

Counted spending: $1.15 of $7, about 10 cents of it the worst case for one interrupted call. Judging took 0.85 million of 7 million Claude subscription tokens. `holdout-25` stays closed. Commands: `python -m theoeval.more_ways --help`.

## Second test: named passages skip Cohere (approved 27 Dec 2026)

Carter's point: 24 good finds are worth using, so named passages should not have to win a place from Cohere. Terra names passages with a second prompt (`theoeval/more_ways/better.py`) that says what the library holds and allows up to 4 per collection and 20 in all. The passages we hold, at most 30 a search, join what GPT-6 Luna rates; nothing of today's is removed, and they get no special treatment after that.

**Rule, committed before buying** (`rules.recommend`): recommend it if the judge prefers its lists with less than a 1 in 10 chance of luck, counting each question once, and the 95% range for the change in points is not wholly below zero. 75 searches: our 30 questions over nine collections, the same 30 over three or one, and 15 other questions over nine. The prompt was improved from mistakes on the 30, so the 15 are the fairer check and are also reported alone.
