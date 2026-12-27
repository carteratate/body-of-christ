# Experiment 011: does a second model call that arranges the list beat the live site?

**Status, 27 Dec 2026: part 1 is done, and by the rule fixed beforehand it says go on to part 2, with Terra arranging.**
The judge preferred the new lists on 21 of 28 questions and the live ones on 4. Part 2 is not built or bought, and waits for Carter. Nothing changed on the site.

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

## Commands

`python -m theoeval.two_calls --help` from `services/api`. The second call's text is in `theoeval/two_calls/arrange.py`.
