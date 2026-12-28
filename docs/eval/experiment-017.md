# Experiment 017: two new ways to get better passages in front of the ranking

**Answer, 28 Dec 2026: add named passages, and let them skip Cohere.** GPT-6.1 Terra names passages, and the ones we hold go straight to GPT-6 Luna's rating. The judge preferred those lists 53 to 16 over 75 searches, and 13 to 2 on questions the prompt was not written from. Passage grades are level. See the second test at the end. Nothing is live yet.

**First test, 27 Dec 2026: neither idea helps while Cohere's cut stays as it is.** Naming passages brought one more exceptional passage to the ranking across 30 questions; searching from three more angles brought two more. Either could easily be luck, so by the rule neither went on to the comparison of finished lists. The live site is unchanged.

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

First test's counted spending: $1.15, about 10 cents of it the worst case for one interrupted call. Judging took 0.85 million Claude subscription tokens. `holdout-25` stays closed. Commands: `python -m theoeval.more_ways --help`.

## Second test: named passages skip Cohere (approved 27 Dec 2026)

Carter's point: 24 good finds are worth using, so named passages should not have to win a place from Cohere. Terra names passages with a second prompt (`theoeval/more_ways/better.py`) that says what the library holds and allows up to 4 per collection and 20 in all. The passages we hold, at most 30 a search, join what GPT-6 Luna rates; nothing of today's is removed, and they get no special treatment after that.

**Rule, committed before buying** (`rules.recommend`): recommend it if the judge prefers its lists with less than a 1 in 10 chance of luck, counting each question once, and the 95% range for the change in points is not wholly below zero. 75 searches: our 30 questions over nine collections, the same 30 over three or one, and 15 other questions over nine. The prompt was improved from mistakes on the 30, so the 15 are the fairer check and are also reported alone.

### Result: recommended by the rule

| Searches | With named passages | Now | Undecided |
|---|---|---|---|
| Nine collections, our 30 questions | 23 | 5 | 2 |
| Nine collections, 15 other questions | 13 | 2 | 0 |
| Three collections | 8 | 7 | 0 |
| One collection | 9 | 2 | 4 |
| **All** | **53** | **16** | **6** |

- Counting each question once, luck gives a lean this large about 1 time in 270,000. On the 15 other questions alone, 1 in 135. On the three- and one-collection searches alone, 1 in 6: not proven there.
- **The gain comes from the named passages.** Where the new list showed at least one, it won 38 to 4. Where it showed none, 15 to 12 with 6 undecided, which is what chance looks like.
- The judge usually called its preference modest. About 11 of 16 passages are the same in both lists.

Passage grades, average per nine-collection list (45 searches):

| | Now | With named passages | Change, 95% range |
|---|---|---|---|
| Points of 75 | 67.1 | 67.4 | −0.4 to +1.0 |
| Exceptional | 5.5 | 5.6 | −0.2 to +0.3 |
| Strong | 7.5 | 7.7 | −0.2 to +0.7 |
| Fair | 2.7 | 2.8 | −0.3 to +0.5 |
| Weak or useless | 0.1 | 0.1 | −0.1 to +0.2 |
| Shown | 15.7 | 16.1 | −0.2 to +1.0 |

So single passages are about as good as before; the lists as wholes are preferred. The judge's reasons are mostly about a missing side of the question being covered.

**What Terra added** (45 nine-collection searches): 410 places named, 376 held; 250 passages were new to Luna, about 5.6 a search; 62 were shown: 11 exceptional, 35 strong, 15 fair, 1 weak.

- **Helped:** City of God XIX, 19, on why someone would withdraw from the world; Clement of Rome 44 on apostolic succession; Spe Salvi 47 on purgatory; Athanasius, *On the Incarnation* 9; Aquinas on Christ's two natures (III, q. 2, a. 2).
- **Did not help:** on wealth and the poor, four good additions, two of them exceptional, but the judge preferred today's list because it answered "is wanting wealth wrong?" better. On the soul after death, two more Catechism passages repeated what was there. On private property, *Rerum Novarum* 6 and two others came in and two papal texts it liked better were gone.

**Shown per collection, 45 nine-collection searches (now, new):** Bible 54, 58; Catechism 115, 121; Church Fathers 100, 102; Church law 15, 12; Councils 82, 93; Papal 99, 100; Roman Curia 36, 32; Summa 76, 80; Theologians 130, 127.

**Did saying what the library holds help?** Somewhat. Fathers rose from 0.3 to 0.6 places a search, but theologians only from 0.13 to 0.18, and all eight theologians' places were works the prompt names. Bible and Catechism still lead.

**Cost and time, nine collections:** 0.3 cents more on about 5.2 (6%). Naming takes 5.5 s, longest 8.5 s, alongside the existing search, which reaches the rating after about 6.4 s. By that estimate 11 of 45 searches would wait longer, 2.7 s at worst. With three collections or one, 26 of 30 would wait: typically about a second, at worst 4.4 s and 9.2 s. Not timed live.

**Limits.** The prompt and skipping Cohere changed together, so this does not say how much each did. Today's lists were made the day before the new ones; the even score where nothing was added suggests that does not matter.

**Before it could go live:** the site needs the lookup table in memory (about 160 MB on this machine, 9 s to load), a time limit so a slow answer is skipped, and a check of the saved wait on real searches.

Whole experiment: $3.01 of $7 and 5.3 million of 7 million Claude subscription tokens. One judging run was briefly started with a wrong date on the extra-usage confirmation; it was stopped and resumed with the right one.

## Going live: how long the wait is (28 Dec 2026)

Carter chose to turn it on for every search, waiting at most 5 s for Terra once everything else is ready (PR #905).

Twenty searches of the live code, run from the home server with a 3 s limit, three at a time:

| Collections | Searches | Got their names | Cut off at 3 s | Results appear no earlier than | Readers kept longer |
|---|---|---|---|---|---|
| Nine | 8 | 8 | 0 | 21.6 s | 0 |
| Three | 6 | 4 | 2 | 17.1 s | 1, by 0.7 s |
| One | 6 | 3 | 3 | 15.6 s | 0 |

The loading animation has a minimum length (14.85 s and 0.75 s per collection), so a wait inside it is not seen. A reader who leaves the page and comes back skips it.

The five that were cut off, run again with a 5 s limit: four got their names. Two would have kept the reader longer, by about 0.7 and 1.3 s. Terra took 6.1 to 11.8 s.

- Small samples, not timed on the live server, and without saving and network time.
- The gain on three- and one-collection searches is still not proven (17 to 9).
- If the animation is shortened, look at this limit again.

Timing cost $1.02.
