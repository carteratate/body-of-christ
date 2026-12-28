# Experiment 011: does a second model call that arranges the list beat the live site?

**Status, 27 Dec 2026: both parts are done. By the rule fixed beforehand, the recommendation is to switch the site to two calls: Luna rates, then Terra arranges.**
On 45 other questions and 75 searches the judge preferred the new lists clearly, 54 searches to 12, and ranking took less than half the time. But the passage grades call the two level, a wide search costs about
2 cents more, and Terra in one call may be as good. Carter skipped his blind reading. He then approved the switch the same day, with the "% relevance" on each card removed because the order no longer follows the scores. [Results of part 2](#results-of-part-2-27-dec).

One model call rates every candidate; a second reads the best together and decides which to show and in what order.
Part 1 is a quick look on `development-30`, questions we already know. Part 2, on other questions, happens only if part 1 says so.

| | First call | What picks and orders the list |
|---|---|---|
| A. Live site | GPT-6 Luna, medium, production's prompt | the site's code (`rag/steps/site_choice.py`, [`site-choice.md`](site-choice.md)) |
| B | GPT-6 Luna, no reasoning, `direct-v1` | GPT-6.1 Terra, low |
| C | the same answer as B | GPT-6 Luna, medium |

All three read the same frozen candidates (`exp006`), laid out in the same order. The first call of B and C uses Experiment 009's
`direct-v1`, which only rates: production's prompt also chooses and arranges, and that is now the second call's job (Carter, 26 Dec). Its saved first answers are used
(`exp009`), and ten of A's (`exp007`). **Shortlist for B and C:** near-duplicates merged as on the
site, the best 30 the first call scored 0.30 or more, plus the best such passage from any collection still missing. The second call
sees no scores, and B and C read the cards in the same seeded order. The code checks only for known positions, no repeats and 1 to 20 passages. An
unusable answer is asked for once more; then the list is what the site's code makes of the first call's scores, and it is counted.

Check on A: `python -m theoeval.two_calls check-live` rebuilds the live rule on the 58 questions of `site-choice.md` and gives its averages exactly (19.1 cards, 14.3 strong, 6.0 exceptional, 0.8 weak).

Check on the shortlist (`check-shortlist`, 28 open questions, after near-duplicates are merged): with `direct-v1` it keeps 195 of 210 exceptional
passages (92.9%), with production's prompt 191 (91.0%). The limit set beforehand was 90%.

## How part 1 is read, fixed before any answer was bought

- The 28 open questions count; `new-007` and `new-019` are read apart.
- First the saved passage grades, free. One prompt revision is allowed, on these questions only.
- The judge then compares the better of B and C with A, whole lists, both ways round. Better means more points of 75; within half a point, C, the cheaper.
- **Go on to part 2:** the judge prefers the new lists on at least 5 more questions than the live ones, and points are not clearly lower (95% range not wholly below zero).
- **Stop:** they win no more questions than they lose, or points are clearly lower. **In between:** Carter decides.

A pass is a reason for part 2, not proof: the questions are familiar, the prompt may be revised on them, and all search nine collections.

## Results of part 1 (27 Dec)

Run `exp011-part-1`. Bought: 81 requests, 79 usable, $0.77 of the $2 allowed. Judging: 60 comparisons, 1.54M subscription tokens. **The one prompt revision was not used**,
so the prompt was never tuned on these results.

28 open questions, averages. The changes are against the live site, with 95% ranges.

| | A. Live site | B. Terra arranges | C. Luna arranges | B − A | C − A |
|---|---|---|---|---|---|
| Points of 75 | 64.2 | 66.1 | 59.1 | +1.9 (+0.3 to +3.6) | −5.1 (−7.3 to −3.0) |
| Exceptional in the first 3 | 1.75 | 2.14 | 1.93 | +0.39 (+0.11 to +0.70) | |
| Order of the first 5, of 100 | 82.4 | 89.1 | 82.9 | +6.7 (+1.7 to +11.7) | |
| Order of the first 10, of 100 | 82.4 | 87.6 | 73.9 | +5.2 (+1.5 to +9.3) | |
| Cards shown | 17.9 | 14.6 | 7.9 | | |
| Strong or exceptional | 13.5 | 12.1 | 7.0 | −1.4 (−2.4 to −0.4) | |
| Exceptional | 5.9 | 5.6 | 3.8 | | |
| Supporting | 4.0 | 2.5 | 0.8 | | |
| Weak | 0.39 | 0.04 | 0 | | |
| Collections | 7.4 | 5.9 | 3.9 | | |
| Most cards by one author | 4.8 | 4.1 | 3.1 | | |
| Ranking cost per search | $0.0058 | $0.0242 | $0.0075 | +$0.0184 | +$0.0017 |
| Ranking time, median (rough) | 18.1 s | 6.9 s | 15.7 s | | |

**The judge, B against A, whole lists both ways round:** B 21, A 4, one tie, two that depended on which list came first. Of the 57 comparisons with a winner, the list shown first
won 30. The live list was preferred on how doctrine develops, Noah's ark, Irenaeus on recapitulation, and whether Nicaea chose the Bible's books.

**Read apart:** on Romans 8:28 the judge prefers B. On C. S. Lewis's *The Problem of Pain*, which the library does not have, it calls a tie. There Terra twice chose no passage at all, so the
site's rule made the list, the only such case. Terra's answer was arguably the right one; the code does not allow it yet.

What this does and does not show:

- **Two calls are not shown to beat simply using Terra once.** See the next section. C, with today's model in the second call, scores clearly lower on points because its lists
  are far too short; the judge did not compare it. Cut to the same length, the live list scores no better (C +0.9, −1.0 to +2.8).
- The +1.9 leans on one question. Without the Eucharist question it is +1.4 (+0.1 to +2.8). The judge's result does not depend on it.
- B gives something up: 1.4 fewer strong cards and 1.5 fewer collections per search.
- The questions are familiar, each setup answered once, and one AI judge (a Claude model) made every grade and comparison.
- All 28 questions search nine collections. Nothing here speaks for narrow searches, where one author crowds the list.
- The times are rough: ten of A's answers and every first call of B and C are from 25 Dec or earlier, the rest from 27 Dec, so B and C add up two calls made on different days.

## Is it the second call, or is it Terra?

Not in the plan; added after the results, from saved answers, free. Experiment 007 already bought Terra's one-call ranking (low reasoning, production's prompt) for these 28 questions.
Here the live site's rule picks from it, on the same candidates and grades.

| | Points of 75 | Against the live site | Exceptional in the first 3 | Cards | Ranking cost | Median time (rough) |
|---|---|---|---|---|---|---|
| Live site | 64.2 | | 1.75 | 17.9 | $0.0058 | 18.1 s |
| Two calls, Terra arranges (B) | 66.1 | +1.9 (+0.3 to +3.6) | 2.14 | 14.6 | $0.0242 | 6.9 s |
| Terra, one call | 67.0 | +2.8 (+1.2 to +4.6) | 2.00 | 18.5 | $0.0506 | 10.6 s |
| B's first call alone, no second call | 63.7 | −0.5 (−1.4 to +0.4) | 1.86 | 18.0 | | |

B against Terra in one call: −0.9 points (−2.1 to +0.3), so no clear difference. The second call does lift its own cheap first call by 2.4 (+1.0 to +3.9). So what
two calls offer is roughly Terra's quality at half of Terra's ranking cost, not better lists than Terra. The judge has not compared these two, and the 0.60 cut-off was not
chosen on Terra's scores. **Part 2 should include Terra in one call,** or it cannot tell the method from the model.

## Three lists

The number in brackets is the passage's grade from the AI judge (4 exceptional, 3 strong, 2 supporting); * marks a passage only that list shows.
The random one is Python's `random.Random("exp011:one at random")` choosing among the sorted open questions, the other two left out.

### Biggest gain: "My friend says the Eucharist is just a symbol. What's the actual argument that it's really Jesus?"

+14.8 of 75; the judge prefers Terra both ways round. Terra opens with the argument itself; the live list mostly restates doctrine and has Gibbons 18th.

| | Live site | Two calls, Terra |
|---|---|---|
| 1 | Thomas Aquinas, Summa Theologiae III, q. 75, a. 1, co. (4) | James Gibbons, The Faith of Our Fathers, Chapter XXI. The Holy Eucharist (part 2 of 6) (4) |
| 2 | CCC §1373–1378 (3) | Roman Catechism, Sacraments, The Eucharist, Proof from Scripture (4) * |
| 3 | Pope Paul VI, Mysterium Fidei, §46 (3) | Cyril of Jerusalem, Catechetical Lectures, Lecture XXII. On the Mysteries. IV: On the Body and Blood of … (4) * |
| 4 | Pope Paul VI, Mysterium Fidei, §44 (4) | James Gibbons, The Faith of Our Fathers, Chapter XXI. The Holy Eucharist (part 3 of 6) (3) * |
| 5 | CCC §1406–1415 (2) * | Ambrose, On the Mysteries, Chapter IX. In order that no one through observing the outward part … (4) * |
| 6 | Thomas Aquinas, Summa Theologiae III, q. 75, a. 4, co. (2) | Pope Paul VI, Mysterium Fidei, §44 (4) |
| 7 | Pope John Paul II, Ecclesia de Eucharistia, §15 (3) * | Thomas Aquinas, Summa Theologiae III, q. 75, a. 1, co. (4) |
| 8 | Compendium of the Catechism, Q. 282 (2) * | CCC §1373–1378 (3) |
| 9 | Council of Trent, Session 13, Decree Concerning the Most Holy Sacrament of the … (3) | James Gibbons, The Faith of Our Fathers, Chapter XXI. The Holy Eucharist (part 5 of 6) (4) * |
| 10 | Thomas Aquinas, Summa Theologiae III, q. 75, a. 8, co. (2) * | John of Damascus, An Exact Exposition of the Orthodox Faith, Book IV, Chapter XIII. Concerning the holy … (4) |
| 11 | John of Damascus, An Exact Exposition of the Orthodox Faith, Book IV, Chapter XIII. Concerning the holy … (4) | 1 Corinthians 11:17–34 (4) * |
| 12 | Pope Paul VI, Mysterium Fidei, §39 (3) * | John 6:51–58 (4) |
| 13 | Thomas Aquinas, Summa Theologiae III, q. 75, a. 2, co. (2) * | Mark 14:22–26 (3) * |
| 14 | Roman Catechism, Sacraments, The Eucharist, Proof from Scripture (3) * | Thomas Aquinas, Summa Theologiae III, q. 75, a. 4, co. (2) |
| 15 | Pope Paul VI, Solemni Hac Liturgia (Credo of the People of God), §25 (2) * | Pope Paul VI, Mysterium Fidei, §46 (3) |
| 16 | Roman Catechism, Sacraments, The Eucharist, Transubstantiation a Total Conversion (3) * | Council of Trent, Session 13, Decree Concerning the Most Holy Sacrament of the … (3) |
| 17 | John 6:51–58 (4) |  |
| 18 | James Gibbons, The Faith of Our Fathers, Chapter XXI. The Holy Eucharist (part 2 of 6) (4) |  |
| 19 | Code of Canon Law, Can. 899 (2) * |  |
| 20 | Sacred Congregation for the Doctrine of the Faith, Observations on the Final Report of ARCIC, B. Doctrinal Difficulties noted by the SCDF … (2) * |  |

### Biggest loss: "Is stealing food ever morally permissible if someone's family is starving?"

−5.7 of 75, yet the judge prefers Terra both ways round, by a slight edge: one supporting passage on alms from plunder and a one-line fragment are gone, and so is a useful reply of Aquinas.

| | Live site | Two calls, Terra |
|---|---|---|
| 1 | CCC §2408–2412 (4) | Thomas Aquinas, Summa Theologiae II-II, q. 66, a. 7, co. (4) |
| 2 | Gaudium et Spes, §69 (4) | CCC §2408–2412 (4) |
| 3 | Thomas Aquinas, Summa Theologiae II-II, q. 66, a. 7, co. (4) | Thomas Aquinas, Summa Theologiae II-II, q. 32, a. 7, ad 3 (4) |
| 4 | Thomas Aquinas, Summa Theologiae II-II, q. 32, a. 7, ad 3 (4) | Gaudium et Spes, §69 (4) |
| 5 | Thomas Aquinas, Summa Theologiae II-II, q. 66, a. 7, ad 2 (4) * | Joseph Rickaby, Moral Philosophy: Ethics, Deontology and Natural Law, Part III. Natural Law · Chapter … (4) |
| 6 | Joseph Rickaby, Moral Philosophy: Ethics, Deontology and Natural Law, Part III. Natural Law · Chapter … (4) | Thomas Aquinas, Summa Theologiae II-II, q. 66, a. 6, ad 1 (3) |
| 7 | Thomas Aquinas, Summa Theologiae II-II, q. 66, a. 7, sed contra (3) * | Pope Paul VI, Populorum Progressio, §23 (2) |
| 8 | Thomas Aquinas, Summa Theologiae II-II, q. 66, a. 6, ad 1 (3) | Gregory the Great, The Book of Pastoral Rule, Part III, Chapter XXI. How those are to be admonished who … (2) * |
| 9 | Pope Paul VI, Populorum Progressio, §23 (2) | Matthew 12:1–14 (2) |
| 10 | John Chrysostom, Homilies on the Gospel of Saint John, Homily XIII · John i. 15 (part 6 of 6) (2) * |  |
| 11 | Matthew 12:1–14 (2) |  |

### One at random: "I get distracted every single time I try to pray. How do you actually pray?"

−2.1 of 75; the judge prefers Terra both ways round. The live list repeats itself (one article of Aquinas on five cards).

| | Live site | Two calls, Terra |
|---|---|---|
| 1 | CCC §2729–2733 (4) | Alphonsus Liguori, The Great Means of Salvation and of Perfection, Mental Prayer, VII (part 1 of 2) (4) |
| 2 | Compendium of the Catechism, Q. 574 (3) * | CCC §2729–2733 (4) |
| 3 | Alphonsus Liguori, The Great Means of Salvation and of Perfection, Mental Prayer, VII (part 1 of 2) (4) | Teresa of Avila, The Way of Perfection, Chapter XXVI (part 1 of 3) (4) |
| 4 | Teresa of Avila, The Way of Perfection, Chapter XXIV (part 2 of 2) (4) | Thomas Aquinas, Summa Theologiae II-II, q. 83, a. 13, co. (3) |
| 5 | Walter Hilton, The Scale (or Ladder) of Perfection, Book I, Part II · Chapter I, Section II. How they … (4) | Matthew 6:5–15 (3) |
| 6 | Brother Lawrence, The Practice of the Presence of God, Letters · Eighth Letter. Concerning Wandering … (4) | Brother Lawrence, The Practice of the Presence of God, Letters · Eighth Letter. Concerning Wandering … (4) |
| 7 | Teresa of Avila, The Way of Perfection, Chapter XXVI (part 1 of 3) (4) | Teresa of Avila, The Way of Perfection, Chapter XXIV (part 2 of 2) (4) |
| 8 | Thomas Aquinas, Summa Theologiae II-II, q. 83, a. 13, co. (3) | Thomas Aquinas, Summa Theologiae II-II, q. 83, a. 14, co. (3) * |
| 9 | Thomas Aquinas, Summa Theologiae II-II, q. 83, a. 13, ad 3 (3) | Augustine, Letters of Augustine, Letter CXXX · To Proba (part 11 of 17) (3) * |
| 10 | Teresa of Avila, The Way of Perfection, Chapter XXIX (part 2 of 3) (4) | Francis de Sales, Introduction to the Devout Life, Part II · Chapter II. A short Method of Meditation. … (3) |
| 11 | Cyprian, The Treatises of Cyprian, On the Lord's Prayer · Treatise IV (part 13 of 16) (3) * | Richard Rolle, The Fire of Love and The Mending of Life, The Mending of Life · Chapter VII. Of Prayer (4) * |
| 12 | Thomas Aquinas, Summa Theologiae II-II, q. 83, a. 13, ad 1 (3) * | Walter Hilton, The Scale (or Ladder) of Perfection, Book I, Part II · Chapter I, Section II. How they … (4) |
| 13 | Teresa of Avila, The Way of Perfection, Chapter XXII (part 3 of 3) (3) * | Thomas Aquinas, Summa Theologiae II-II, q. 83, a. 13, ad 3 (3) |
| 14 | Francis de Sales, Introduction to the Devout Life, Part II · Chapter II. A short Method of Meditation. … (3) | Teresa of Avila, The Way of Perfection, Chapter XXIX (part 2 of 3) (4) |
| 15 | CCC §2752–2758 (3) * | John Cassian, The Conferences, Conference IX, Chapter III. How pure and sincere prayer can be gained (4) * |
| 16 | Thomas Aquinas, Summa Theologiae II-II, q. 83, a. 13, ad 2 (3) * | Congregation for the Doctrine of the Faith, Orationis Formas, §30 (2) |
| 17 | Thomas Aquinas, Summa Theologiae II-II, q. 83, a. 13, sed contra (2) * | CCC §2558–2563 (2) * |
| 18 | Matthew 6:5–15 (3) |  |
| 19 | Congregation for the Doctrine of the Faith, Orationis Formas, §30 (2) |  |
| 20 | Pope Benedict XVI, Spe Salvi, §34 (3) * |  |

## Part 2: plan and rule, committed on 27 Dec before anything was bought

Carter approved all of part 2 on 27 Dec: up to $8 of provider spending, searches included, and up to 7M Claude subscription tokens.

**Setups.** A and B exactly as in part 1. **D** is GPT-6.1 Terra (low) scoring every candidate in one call with production's prompt, then the site's own choice. C is dropped.

**Searches: 75, on 45 questions** (`confirm-45`: the questions of `development-75` that are not in `development-30`).

- 45 over all nine collections: A, B and D. `fresh-30`'s use the candidates saved on 25 Dec (`exp010-searches`, library version `batch-16-2026-12`). The other 15 are searched now.
- 30 over some of them, one for each `fresh-30` question: A and B. All are searched now; none is cut out of a wide search. 15 have one collection, 15 have three (scenario `narrow-30`, paired by seed).
- The live library has moved on since 25 Dec (`bible-fix-2026-12`), so new and saved searches never share a run. A and B always read the same candidates.

**Asking.** One request at a time, searches and setups in seeded orders, every answer new. A setup's time and cost include any failed try. Ten wide searches, by seed, get two more answers from A and B with the cards reshuffled.

**Main measure:** the judge's side-by-side choices, B against A. Each question counts once: the average of its searches (win +1, undecided 0, loss −1), then an exact two-sided sign-flip test.

**Recommend switching to B only if all hold:** (1) B wins the main measure, with under a 1 in 20 chance of luck; (2) on the narrow searches it wins at least as often as it loses;
(3) on `fresh-30`'s wide searches its points of 75 are not clearly lower (95% range not wholly below zero) and it shows no more weak passages on average; (4) it falls back in under 2% of its searches;
(5) Carter's own blind choices, twelve searches, do not lean against it. If only (2) fails, it is his decision. B against D decides nothing by itself.

Two readings of (4) settled beforehand: a search where Terra chose nothing, and one where the first call passed fewer than two passages so there was nothing to arrange, are listed and not counted as failures.

Code: `theoeval/two_calls/confirm.py`, `blind.py`; commands: `python -m theoeval.two_calls.part2 --help`.

## Results of part 2 (27 Dec)

**By the rule: switch to B.** Four of its five conditions hold. The fifth, Carter's blind reading, he chose to skip, before he was shown any result; so it is untested, and no person
has compared these lists. `read --skip-blind` records that. Nothing on the site has changed: switching is Carter's decision.

Runs `exp011-part-2-fresh`, `-new`, `-narrow`. Bought: 330 requests, all usable, $5.63 of the $8 (answers $5.06, searches $0.57). Judging: 240 comparisons, 6.17M of the 7M tokens.
An independent reviewer recomputed the numbers, and the live site's own code rebuilt A's list exactly on all 75 searches.

| Condition | Result | |
|---|---|---|
| 1. The judge prefers B, each question once | average +0.59 on a scale of −1 to +1; luck alone: about 1 in 5 million | holds |
| 2. Narrow searches: at least as many wins as losses | 19 to 6 | holds |
| 3. Points of 75 not clearly lower; no more weak passages | −0.4 (−1.4 to +0.6); weak 0.13 against 0.40 | holds |
| 4. Falls back in under 2% | 0 of 75, which cannot itself prove a rate under 2% | holds |
| 5. Carter's blind choices | skipped | untested |

### The judge's choices, B against A

| Searches | B | A | Undecided |
|---|---|---|---|
| All nine collections (45) | 35 | 6 | 4 |
| One collection (15) | 10 | 3 | 2 |
| Three collections (15) | 9 | 3 | 3 |

Undecided means a tie or a choice that changed with which list came first. Fifteen narrow searches of each kind are too few to prove much: apart, luck would do as well about 1 time in 11 (one collection)
and 1 in 7 (three); together, 1 in 65. The list shown first won 115 of 238 decided comparisons, so order did not matter overall.

### Passage grades: `fresh-30`, all nine collections

| | A. Live site | B. Two calls | D. Terra, one call | B − A | B − D |
|---|---|---|---|---|---|
| Points of 75 | 67.5 | 67.1 | 68.8 | −0.4 (−1.4 to +0.6) | −1.7 (−2.8 to −0.6) |
| Exceptional in the first 3 | 1.90 | 2.13 | 2.20 | +0.23 (−0.03 to +0.47) | −0.07 (−0.30 to +0.17) |
| Exceptional in the first 5 | 2.93 | 2.90 | 3.27 | −0.03 (−0.47 to +0.40) | −0.37 (−0.70 to −0.03) |
| Order of the first 5, of 100 | 87.8 | 87.9 | 92.0 | +0.1 (−4.1 to +4.2) | −4.2 (−7.9 to −0.4) |
| Order of the first 10, of 100 | 87.9 | 88.0 | 90.7 | +0.0 (−2.8 to +3.0) | −2.8 (−5.9 to +0.5) |
| Strong or exceptional | 15.0 | 12.7 | 15.7 | −2.3 (−3.1 to −1.5) | −3.0 (−3.7 to −2.3) |
| Exceptional | 6.1 | 5.4 | 6.6 | −0.7 (−1.2 to −0.2) | −1.1 (−1.8 to −0.6) |
| Weak | 0.40 | 0.13 | 0.23 | −0.27 (−0.50 to −0.07) | −0.10 (−0.23 to 0.00) |

D scores clearly above the live site too: +1.3 (+0.2 to +2.6). The new wide questions and the narrow searches have no passage grades.

### Length, collections, time and ranking cost

| | Wide: A | Wide: B | Wide: D | One: A | One: B | Three: A | Three: B |
|---|---|---|---|---|---|---|---|
| Passages shown | 19.1 | 16.0 | 19.7 | 7.6 | 8.6 | 13.1 | 13.2 |
| Collections shown | 7.7 | 6.4 | 8.0 | 1.0 | 1.0 | 2.7 | 2.6 |
| Chosen collections showing nothing, per search | 1.3 | 2.6 | 1.0 | 0 | 0 | 0.3 | 0.4 |
| Typical ranking time | 18.1 s | 7.2 s | 10.7 s | 7.8 s | 3.9 s | 14.9 s | 6.1 s |
| Slow case (95 of 100 are faster) | 23.2 s | 9.1 s | 11.5 s | 11.8 s | 4.3 s | 23.5 s | 7.1 s |
| Ranking cost | $0.0060 | $0.0260 | $0.0526 | $0.0018 | $0.0119 | $0.0045 | $0.0221 |

**A whole wide search, estimated** by adding the other steps as Experiment 007 measured them (7.6 s and about 3.0 cents): A about 26 s and 3.6 cents, B 15 s and 5.6 cents, D 18 s and 8.2 cents.
No whole search was timed. The times come from one evening, one request at a time.

### One author taking over

24 of the 30 narrow searches have more than one author to choose from.

| | A | A cut to B's length | B |
|---|---|---|---|
| Biggest author's share of the list | 49.5% | 51.8% | 47.4% |
| Authors shown | 4.0 | 3.8 | 4.4 |

B − A is −2.2 points of share (−5.5 to +1.3), not clear; against A cut to B's length, −4.4 (−7.9 to −1.0). A small improvement at best: one author still fills nearly half the list.

### B against Terra in one call

The judge chose B on 25 of the 45 wide questions and D on 18, two undecided: not clear (luck: about 1 in 3). The passage grades favour D (−1.7 for B). By the rule, B is preferred: it costs half as much
to rank and is 3.5 seconds quicker. **Two calls are still not shown to make better lists than Terra alone.**

### Steadiness

Ten wide searches, three answers each, cards reshuffled. Two answers share 62% of the list for A and 59% for B, and 68% and 73% of the first five.

## What to make of part 2

- **The judge and the passage grades disagree.** Part 1's gain in points did not repeat, and B scores lower on points in 12 of the 23 graded questions the judge gave it. The judge's reasons
  mostly praise order and little repetition, which grading passages one at a time hardly sees. Which to trust is a judgement, and no person's reading was there to settle it.
- **B gives something up on wide searches:** 2.3 strong or exceptional passages, and 1.3 more chosen collections with nothing shown.
- **Length is mixed in.** B is shorter in 41 of 45 wide searches. Length is not the whole story: in the 15 narrow searches where B's list is the longer, it wins 9 to 3.
- One AI judge, a Claude model, made every grade and choice. `fresh-30` helped choose A's model and cut-offs, which favours A if anything. D's 0.60 cut-off was never chosen for Terra.
- The 45 questions are 44 separate subjects (two concern civil disobedience), and one shares its subject with a question of part 1.
- Rebuilding A on the narrow searches gives the site's own lists, but `legacy-015`'s is only two off-topic passages in either order.

**Small choices.** Three runs, because the library moved on between searches. A one-collection search is recorded as quota 10, the same retrieval the site uses. No search had a failed try, a fallback, or a
case where Terra chose nothing. The narrow run's manifest is labelled `fresh-visitor`; its searches are `narrow-30`'s.

**Narrow searches.** The one or three collections given to each question:


| Question | Collections |
|---|---|
| `legacy-015` Is it wrong to want to be wealthy? What do I actually owe the poor? | Church law |
| `legacy-025` What does 'the resurrection of the body' mean? Do Christians become embodied again after death? | Roman Curia |
| `legacy-028` What does it mean to say the Church is one, holy, catholic, and apostolic? | Catechism |
| `legacy-029` What is providence? Does God actively govern everything that happens? | Councils |
| `legacy-032` How is the Trinity different from saying that God appears in three different modes? | Papal documents, Theology & Spirituality, Roman Curia |
| `legacy-033` What is the difference between mortal and venial sin? | Church Fathers |
| `legacy-035` How are contrition, confession, penance, and absolution different? | Church Fathers |
| `legacy-036` What is the difference between worship, veneration, and honor? | Catechism, Papal documents, Roman Curia |
| `legacy-037` How is papal infallibility different from saying the pope cannot make mistakes? | Catechism |
| `legacy-039` How can Jesus be fully God and fully human without being two persons? | Bible, Church Fathers, Church law |
| `legacy-041` Can an action with a good effect and a bad effect ever be morally permitted? | Catechism, Summa Theologiae, Councils |
| `legacy-044` When does anger become sinful? Is anger at injustice ever good? | Bible |
| `legacy-046` Is civil disobedience ever justified? | Catechism, Councils, Roman Curia |
| `legacy-051` What does Jesus mean when he says to turn the other cheek? | Theology & Spirituality |
| `legacy-054` How should Catholics understand James saying that a person is justified by works and not by faith alone? | Summa Theologiae, Papal documents, Church Fathers |
| `legacy-055` Why does Jesus call Peter the rock, and what does that passage establish? | Papal documents |
| `legacy-064` If salvation is a gift of grace, in what sense can Christians merit anything before God? | Catechism, Church Fathers, Church law |
| `legacy-065` Does God predestine some people to salvation? Does he also predestine anyone to damnation? | Summa Theologiae |
| `legacy-066` Can someone lose salvation after truly believing and being baptized? | Bible, Papal documents, Church Fathers |
| `legacy-069` Why can someone be excommunicated? Does excommunication mean the Church believes that person is damned? | Summa Theologiae, Papal documents, Councils |
| `legacy-070` Why does the Church have binding rules about fasting and abstinence? Can an external practice actually help someone spiritually? | Summa Theologiae |
| `legacy-071` I keep confessing the same sins. Does that mean my repentance is not real or that confession is not working? | Bible, Church law, Roman Curia |
| `legacy-072` How can I tell the difference between a guilty conscience and scrupulosity? | Councils, Theology & Spirituality, Church law |
| `legacy-074` Is contemplative prayer only for monks and mystics, or is every Christian called to it? | Catechism, Theology & Spirituality, Church law |
| `legacy-076` The Bible and Christian societies tolerated slavery. How can the Church claim moral authority after that? | Summa Theologiae, Councils, Theology & Spirituality |
| `new-004` What does Francis de Sales teach about holiness for people with ordinary jobs and families? | Bible, Summa Theologiae, Church Fathers |
| `new-006` In On the Incarnation, why does Athanasius say only the Word of God could restore humanity? | Bible, Theology & Spirituality, Roman Curia |
| `new-010` What were the Council of Nicaea and the Council of Chalcedon each settling about Christ, and how do their answers differ? | Papal documents |
| `new-016` is it a sin to skip mass on sunday if im realy busy | Theology & Spirituality |
| `new-018` Why did the Catholic Church invent purgatory in the Middle Ages? | Bible |

## Part 2: five lists

The number in brackets is the passage's grade from the AI judge (4 exceptional, 3 strong, 2 supporting, 1 weak), where it has one; * marks a passage only that list shows. The biggest gain and loss are by points
among the graded questions. The narrow win and loss and the random one are picked by seed (`exp011:narrow win`, `exp011:narrow loss`, `exp011:part 2:one at random`).

### Biggest wide gain: "The Bible and Christian societies tolerated slavery. How can the Church claim moral authority after that?"

+4.4 of 75; the judge prefers B both ways round: Philemon and Leo XIII come early, while the live list spends places on repeats and an unexplained Genesis 47.

| | Live site | Two calls, Terra |
|---|---|---|
| 1 | Pope Leo XIV, Magnifica Humanitas, §176 (4) | Isaiah 58:1–14 (2) * |
| 2 | Pope John Paul II, Veritatis Splendor, §80 (2) | Pope Leo XIV, Magnifica Humanitas, §176 (4) |
| 3 | Catholic Church, CCC §2419–2425 (1) * | Congregation for the Doctrine of the Faith, Libertatis Nuntius, IV, 13 (3) |
| 4 | Catholic Church, CCC §1929–1933 (2) | Pope John Paul II, Veritatis Splendor, §80 (2) |
| 5 | Second Vatican Council, Gaudium et Spes, §27 (2) * | Pope Leo XIII, In Plurimis, §9 (3) * |
| 6 | Thomas Aquinas, Summa Theologiae II-II, q. 10, a. 10, co.: Whether unbelievers may have authority or domini … (2) | Pope Leo XIII, In Plurimis, §7 (3) * |
| 7 | Augustine, City of God, Book XIX · Chapter 15 (part 2 of 2) (3) | Thomas Aquinas, Summa Theologiae II-II, q. 10, a. 10, co.: Whether unbelievers may have authority or domini … (2) |
| 8 | Second Vatican Council, Gaudium et Spes, §29 (2) | Jaime Balmes, Protestantism and Catholicity Compared in Their Effects on the Civilization of Europe, Chapte … (3) * |
| 9 | John Chrysostom, Homilies on the Epistle to Philemon, Argument (part 2 of 2) (3) | Jaime Balmes, Protestantism and Catholicity Compared in Their Effects on the Civilization of Europe, Notes … (3) |
| 10 | John Chrysostom, Homilies on the Epistle to the Ephesians, Homily XXII · Ephesians vi. 5–8 (part 3 of 10) (3) | Augustine, City of God, Book XIX · Chapter 15 (part 2 of 2) (3) |
| 11 | John Chrysostom, Homilies on the Epistle to the Ephesians, Homily XXII · Ephesians vi. 5–8 (part 1 of 10) (2) * | Jaime Balmes, Protestantism and Catholicity Compared in Their Effects on the Civilization of Europe, Chapte … (3) * |
| 12 | Gregory the Great, Register of Letters, Books I to VIII, Book IV, Letter IX · To Januarius, Bishop (part 1 … (2) * | Catholic Church, CCC §1929–1933 (2) |
| 13 | Jaime Balmes, Protestantism and Catholicity Compared in Their Effects on the Civilization of Europe, Chapte … (3) * | John Chrysostom, Homilies on the Epistle to the Ephesians, Homily XXII · Ephesians vi. 5–8 (part 3 of 10) (3) |
| 14 | Jaime Balmes, Protestantism and Catholicity Compared in Their Effects on the Civilization of Europe, Notes … (3) | John Chrysostom, Homilies on the Epistle to Philemon, Argument (part 2 of 2) (3) |
| 15 | Jaime Balmes, Protestantism and Catholicity Compared in Their Effects on the Civilization of Europe, Chapte … (3) * | Dicastery for the Doctrine of the Faith, Dignitas Infinita, §32 (2) * |
| 16 | Jaime Balmes, Protestantism and Catholicity Compared in Their Effects on the Civilization of Europe, Notes … (3) * | Jaime Balmes, Protestantism and Catholicity Compared in Their Effects on the Civilization of Europe, Chapte … (3) * |
| 17 | Pope Gregory XVI, In Supremo Apostolatus, §2 (3) * | Pope Leo XIII, In Plurimis, §14 (3) * |
| 18 | Congregation for the Doctrine of the Faith, Libertatis Nuntius, IV, 13 (3) | Second Vatican Council, Gaudium et Spes, §29 (2) |
| 19 | John Chrysostom, Homilies on the First Epistle to the Corinthians, Homily XIX · 1 Cor. vii. 1, 2 (part 7 of 9) (2) * |  |
| 20 | Genesis 47:1–22 (1) * |  |

### Biggest wide loss: "What does Francis de Sales teach about holiness for people with ordinary jobs and families?"

−5.1 of 75, yet the judge prefers B both ways round: nine cards of Francis de Sales himself come before any pope. The live list has more relevant cards.

| | Live site | Two calls, Terra |
|---|---|---|
| 1 | Francis de Sales, Introduction to the Devout Life, Part I · Chapter III. Devotion is suitable to every Voca … (4) | Francis de Sales, Introduction to the Devout Life, Part I · Chapter III. Devotion is suitable to every Voca … (4) |
| 2 | Francis de Sales, Introduction to the Devout Life, Preface (part 1 of 3) (4) | Francis de Sales, Introduction to the Devout Life, Part III · Chapter XXXV. We must be Faithful in Things G … (4) |
| 3 | Francis de Sales, Introduction to the Devout Life, Part III · Chapter XXXV. We must be Faithful in Things G … (4) | Francis de Sales, Treatise on the Love of God, Book XII · Chapter IV. That Our Lawful Occupations Do Not Hi … (3) |
| 4 | Pope Francis, Totum Amoris Est, True devotion (part 4 of 5) (4) | Francis de Sales, Introduction to the Devout Life, Part III · Chapter X. We must attend to the Business of … (3) |
| 5 | Pope John Paul II, Christifideles Laici, §56 (4) * | Francis de Sales, Introduction to the Devout Life, Part III · Chapter X. We must attend to the Business of … (3) |
| 6 | Pope Pius XI, Rerum Omnium Perturbationem, §13 (3) * | Francis de Sales, Introduction to the Devout Life, Part III · Chapter II. The same Subject continued (part … (3) * |
| 7 | Pope Pius XI, Rerum Omnium Perturbationem, §14 (3) | Francis de Sales, Introduction to the Devout Life, Part III · Chapter XXXVIII. Counsels to Married People ( … (3) |
| 8 | Francis de Sales, Treatise on the Love of God, Book XII · Chapter IV. That Our Lawful Occupations Do Not Hi … (3) | Francis de Sales, Introduction to the Devout Life, Preface (part 1 of 3) (4) |
| 9 | Pope Francis, Dilexit Nos, §178 (3) | Maxims and Counsels of St. Francis de Sales, Maxims and Counsels (part 20 of 24) (3) |
| 10 | Francis de Sales, Introduction to the Devout Life, Part III · Chapter XXXVIII. Counsels to Married People ( … (3) | Pope Francis, Dilexit Nos, §178 (3) |
| 11 | Pope Pius XI, Rerum Omnium Perturbationem, §4 (3) * | Pope Francis, Totum Amoris Est, The criterion of love (part 2 of 2) (3) |
| 12 | Francis de Sales, Introduction to the Devout Life, Part III · Chapter X. We must attend to the Business of … (3) | Pope Pius XI, Rerum Omnium Perturbationem, §14 (3) |
| 13 | Pope Francis, Totum Amoris Est, The criterion of love (part 2 of 2) (3) | Pope Francis, Totum Amoris Est, True devotion (part 4 of 5) (4) |
| 14 | Maxims and Counsels of St. Francis de Sales, Maxims and Counsels (part 20 of 24) (3) |  |
| 15 | Francis de Sales, Introduction to the Devout Life, Part III · Chapter X. We must attend to the Business of … (3) |  |

### A narrow win: "In On the Incarnation, why does Athanasius say only the Word of God could restore humanity?"

The judge prefers B both ways round. The chosen collections do not hold the book asked about; B adds Anselm and Pohle on why only God could redeem. Collections: Bible, Theology & Spirituality, Roman Curia.

| | Live site | Two calls, Terra |
|---|---|---|
| 1 | Joseph Pohle, adapted by Arthur Preuss, Soteriology, Part I, Chapter I, Section 2 (part 2 of 5) | Joseph Pohle, adapted by Arthur Preuss, Soteriology, Part I, Chapter I, Section 2 (part 2 of 5) |
| 2 | Joseph Pohle, adapted by Arthur Preuss, Christology, Part I, Chapter II, Section 1, Article 2 (part 4 of 6) * | Columba Marmion, Christ in His Mysteries, Part I, III (part 10 of 14) * |
| 3 | Congregation for the Doctrine of the Faith, Placuit Deo, §9 * | Columba Marmion, Christ in His Mysteries, Part II, VII (part 5 of 12) * |
| 4 | Anselm, Cur Deus Homo, Book Second · Chapter VI | Columba Marmion, Christ the Life of the Soul, Part I, IV (part 3 of 13) * |
| 5 | Congregation for the Doctrine of the Faith, Dominus Iesus, §10 (part 1 of 2) * | Anselm, Cur Deus Homo, Book First · Chapter V * |
| 6 | John 1:1–5 | Columba Marmion, Christ the Life of the Soul, Part I, III (part 3 of 13) * |
| 7 |  | Joseph Pohle, adapted by Arthur Preuss, Soteriology, Part I, Chapter I, Section 2 (part 4 of 5) * |
| 8 |  | John 1:1–5 |
| 9 |  | John 1:14–18 * |
| 10 |  | Congregation for the Doctrine of the Faith, Placuit Deo, §10 * |
| 11 |  | Anselm, Cur Deus Homo, Book Second · Chapter VI |
| 12 |  | Anselm, Cur Deus Homo, Book Second · Chapter IX * |

### A narrow loss: "If salvation is a gift of grace, in what sense can Christians merit anything before God?"

The judge prefers the live site both ways round: B spends places on Cassian and on baptism, which do not explain merit. Collections: Catechism, Church Fathers, Church law.

| | Live site | Two calls, Terra |
|---|---|---|
| 1 | Catholic Church, CCC §2006–2011 | Catholic Church, CCC §2006–2011 |
| 2 | Catholic Church, CCC §2017–2029 * | Augustine, On Grace and Free Will, Chapter 20. The Question Answered. Justification is Grace Simply and Ent … |
| 3 | Roman Catechism, Sacraments, Penance, Source of the Efficacy of Satisfactory Works | Roman Catechism, Sacraments, Penance, Source of the Efficacy of Satisfactory Works |
| 4 | Compendium of the Catechism, Q. 426 * | Augustine, On Grace and Free Will, Chapter 12. He Proves Out of St. Paul that Grace is Not Given According … |
| 5 | Augustine, On Grace and Free Will, Chapter 20. The Question Answered. Justification is Grace Simply and Ent … | Augustine, On Grace and Free Will, Chapter 15. The Pelagians Profess that the Only Grace Which is Not Given … |
| 6 | Compendium of the Catechism, Q. 427 * | Augustine, On the Predestination of the Saints, Chapter 22. God’s Promise is Sure * |
| 7 | Augustine, The Enchiridion, Chapter 107: Eternal Life, Though the Reward of Good Works, is Itself the Gift … * | John Cassian, The Conferences, Conference III, Chapter XV. That the understanding, by means of which we can … * |
| 8 | Augustine, On Grace and Free Will, Chapter 15. The Pelagians Profess that the Only Grace Which is Not Given … | Catholic Church, CCC §1987–1993 * |
| 9 | Augustine, On Grace and Free Will, Chapter 13. The Grace of God is Not Given According to Merit, But Itself … | Augustine, On Rebuke and Grace, Chapter 41. Even in Judgment God’s Mercy Will Be Necessary to Us |
| 10 | Augustine, On the Proceedings of Pelagius, Chapter 35. The Same Continued * | John Cassian, The Institutes, Book XII, Chapter XI. The case of the thief and of David, and of our call in … * |
| 11 | Augustine, On Grace and Free Will, Chapter 14. Paul First Received Grace that He Might Win the Crown * | Roman Catechism, Sacraments, Baptism, Baptism Does Not Free Us from the Miseries of Life * |
| 12 | Augustine, On the Grace of Christ, and on Original Sin, Book I, On the Grace of Christ · Chapter 34. Pelagi … * | Catholic Church, CCC §1996–2003 * |
| 13 | Augustine, On Patience, Section 17 * | Augustine, On Grace and Free Will, Chapter 13. The Grace of God is Not Given According to Merit, But Itself … |
| 14 | Catholic Church, CCC §2012–2016 * |  |
| 15 | Augustine, On Rebuke and Grace, Chapter 41. Even in Judgment God’s Mercy Will Be Necessary to Us |  |
| 16 | Augustine, On Grace and Free Will, Chapter 12. He Proves Out of St. Paul that Grace is Not Given According … |  |

### One at random: "What were the Council of Nicaea and the Council of Chalcedon each settling about Christ, and how do their answers differ?"

+3.7 of 75; the judge prefers B both ways round: it opens with the two councils' own texts, which the live list has 7th and 11th, with the Nicene Creed three times in a row.

| | Live site | Two calls, Terra |
|---|---|---|
| 1 | Catholic Church, CCC §464–467 (4) | Council of Nicaea, The Creed (4) |
| 2 | Congregation for the Doctrine of the Faith, Dominus Iesus, §10 (part 1 of 2) (3) | Council of Chalcedon, The Definition of Faith (part 3 of 3) (4) |
| 3 | Letters of Leo the Great, Letter CLVI · To Leo Augustus (part 1 of 3) (4) | Letters of Leo the Great, Letter CLVI · To Leo Augustus (part 1 of 3) (4) |
| 4 | Sacred Congregation for the Doctrine of the Faith, Mysterium Filii Dei, §2 (3) | Council of Chalcedon, The Definition of Faith (part 2 of 3) (4) |
| 5 | Letters of Leo the Great, Letter CLXII · To Leo Augustus (part 1 of 3) (3) * | Catholic Church, CCC §464–467 (4) |
| 6 | Pope Leo XIV, In Unitate Fidei, §5 (3) | Pope Leo XIV, In Unitate Fidei, §5 (3) |
| 7 | Council of Chalcedon, The Definition of Faith (part 3 of 3) (4) | Congregation for the Doctrine of the Faith, Dominus Iesus, §10 (part 1 of 2) (3) |
| 8 | Pope Francis, Spes Non Confundit, §17 (2) * | Sacred Congregation for the Doctrine of the Faith, Mysterium Filii Dei, §2 (3) |
| 9 | Pope Pius XII, Sempiternus Rex Christus, §23 (3) * | Council of Chalcedon, The Tome of Leo (part 4 of 7) (3) |
| 10 | Pope Pius XII, Sempiternus Rex Christus, §44 (3) * | Athanasius, Circular to the Bishops of Egypt and Libya, Section 13 (3) * |
| 11 | Council of Nicaea (325), De Synodis, Section 84 · The Creed of Nicaea (4) * | John of Damascus, An Exact Exposition of the Orthodox Faith, Book III, Chapter III. Concerning Christ’s two … (3) * |
| 12 | The Ecclesiastical History of Socrates Scholasticus, Book I, Chapter VIII · Creed of the Council of Nicaea … (4) * | Pope Pius XII, Sempiternus Rex Christus, §24 (2) * |
| 13 | Council of Nicaea, The Creed (4) | Pope Leo XIV, In Unitate Fidei, §7 (part 2 of 2) (3) |
| 14 | Pope Leo XIV, In Unitate Fidei, §7 (part 2 of 2) (3) | Thomas Aquinas, Summa Theologiae III, q. 2, a. 6, co.: Whether the human nature was united to the Word of G … (2) * |
| 15 | Council of Chalcedon, The Tome of Leo (part 4 of 7) (3) |  |
| 16 | Catholic Church, CCC §479–483 (2) * |  |
| 17 | Council of Chalcedon, The Definition of Faith (part 2 of 3) (4) |  |
| 18 | Council of Chalcedon, The Tome of Leo (part 3 of 7) (3) * |  |
| 19 | Thomas Aquinas, Summa Theologiae III, q. 2, a. 1, sed contra: Whether the Union of the Incarnate Word took … (3) * |  |
| 20 | Joseph Pohle, adapted by Arthur Preuss, Christology, Part II, Chapter I, Section 1, Article 1 (part 3 of 13) (2) * |  |

## Commands

`python -m theoeval.two_calls --help` from `services/api`. The second call's text is in `theoeval/two_calls/arrange.py`.
