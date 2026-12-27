# Experiment 012: would a newer reranker give readers better lists?

**Status, 27 Dec 2026: closed. Carter switched the site from Cohere Rerank 4 Pro to Rerank 5 Pro, for cost.** It ranks each collection about as well and saves about $10 per 1,000 nine-collection searches.
Finished lists made with Rerank 5 Pro were not tested. The plan and both rules below were committed before anything was bought.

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

## Results

**The short answer: no newer reranker is better than Rerank 4 Pro at its job, and Rerank 5 Pro is about as good for 45% less.**
The reranker's job on the site is to rank the candidates of one collection at a time, so the comparison inside each collection, next, is the one that answers the question.

Spent: $4.92 of $5 (Voyage counted at list price) and about 11.1 of 12 million subscription tokens, 7.65 million of them in part 1.

### How well each model ranks one collection

30 questions times nine collections: 270 rankings, each model passing on as many passages as today did there. Averages for one ranking.

| | Today (4 Pro) | 5 Pro | 5 Fast | Voyage |
|---|---|---|---|---|
| Exceptional passages passed on | 0.91 | 0.89 | 0.84 | 0.88 |
| Strong or exceptional | 3.13 | 3.10 | 2.87 | 3.19 |
| Barely relevant or worse | 2.71 | 2.79 | 3.06 | 2.73 |
| Its first pick is strong or exceptional | 57% | 56% | 52% | 55% |
| Its first five that are strong or exceptional | 40% | 40% | 36% | 41% |
| How close its order is to the best possible (100 = perfect) | 86.5 | 84.7 | 80.6 | 85.2 |
| Rankings better / worse / same as today | | 65 / 83 / 122 | 44 / 123 / 103 | 75 / 72 / 123 |
| Cost of 1,000 nine-collection searches | $22.50 | $12.47 | $5.26 | $12.91 |
| Typical reranking time, nine collections | 0.85 s | 0.71 s | 0.54 s | 0.72 s |

- **Rerank 5 Pro is about level.** Its order is 1.8 points lower, with a 95% range of −3.6 to +0.1, so it may be slightly worse. The one collection where it is clearly worse is the Councils.
- **Rerank 5 Fast is worse** on every line, and cheapest.
- **Voyage is level** too, at about Rerank 5 Pro's price, but would send readers' questions to another company.

Strong or exceptional passages for each collection are under part 1. Cohere's own tests put Rerank 5 well ahead of Rerank 4 (82.2 against 69.8 on one reasoning test, 90.4 against 87.4 on a general one). We did not see that on this library.

### The decision

**Reversed later the same day: the site is back on Rerank 4 Pro** (see [`experiment-013.md`](experiment-013.md)). Carter chose Rerank 5 Pro on 27 Dec 2026, for cost. The rule for sharing places stays as it was: 10 to 25 for each collection.

**The switch had to move a cut-off.** The site drops passages the reranker scores under 0.30. Rerank 5's scores run lower, so the same number would have dropped good passages. From the saved scores, for a nine-collection search:

| | Passages passed on | Exceptional | Strong or exceptional |
|---|---|---|---|
| Rerank 4 Pro, cut-off 0.30 | 81.5 | 8.2 | 20.0 |
| Rerank 5 Pro, cut-off 0.30 | 50.6 | 7.9 | 18.2 |
| Rerank 5 Pro, cut-off 0.05 | 74.0 | 8.0 | 19.7 |
| **Rerank 5 Pro, cut-off 0.02 (chosen)** | 79.0 | 8.0 | 19.8 |
| Rerank 5 Pro, no cut-off | 86.7 | 8.0 | 19.9 |

The 0.02 was picked on these same 30 questions. Only the first ranking call's input was checked this way, not the lists readers see.

### What part 2 can and cannot say

Part 2 changed **two things at once**: Voyage instead of Rerank 4 Pro, and "best overall" sharing instead of the site's fixed places. Its result, level lists, is about the pair. It is not a test of Rerank 5 Pro, and it cannot say what either change does alone.
"Best overall" is a change to how the site shares places, not a property of a reranker. It should have been a separate question.

### Part 1 in full, with both ways of sharing places

30 questions. Today passes on 8.2 exceptional passages a question, and 28.2 strong or exceptional.

| Setup | Exceptional | Against today (95% range) | Strong or exceptional | Against today | Exceptional, choosing only from what Cohere is sent today |
|---|---|---|---|---|---|
| Pro, by collection | 8.0 | -0.2 (-0.7 to +0.3) | 27.9 | -0.3 (-1.2 to +0.7) | 7.9 |
| Pro, best overall | 9.4 | +1.2 (+0.2 to +2.4) | 37.7 | +9.5 (+6.2 to +13.1) | 9.2 |
| Fast, by collection | 7.6 | -0.6 (-1.3 to -0.0) | 25.8 | -2.4 (-3.9 to -1.0) | 7.5 |
| Fast, best overall | 9.0 | +0.8 (-0.3 to +2.0) | 35.1 | +7.0 (+3.7 to +10.3) | 8.9 |
| Voyage, by collection | 7.9 | -0.3 (-0.9 to +0.2) | 28.7 | +0.5 (-0.4 to +1.5) | 8.1 |
| Voyage, best overall | 10.2 | +2.0 (+0.9 to +3.4) | 39.8 | +11.6 (+8.6 to +14.9) | 9.7 |

**The rule chose Voyage, best overall, for part 2.** Pro, best overall, was the only other setup clearly above today, and 0.8 behind.

- **The gain comes from how the places are shared, more than from the model.** With each collection keeping its own places, no newer model beats today. An extra check that was not planned: Rerank 4 Pro's own saved scores,
  shared out "best overall", pass on **at least 9.6** exceptional passages (+1.4, +0.6 to +2.4; 141 of its picks have no grade and count as not exceptional). So at most 0.6 of Voyage's 2.0 needs Voyage.
- **Reading everything adds a little:** Voyage passes on 10.2 exceptional passages, or 9.7 when held to what Cohere is sent today.
- **The gain is uneven:** 18 of the 75 exceptional passages gained are for one question, the resurrection of the body.
- **The 60 second grades** matched 55 times, and were never more than one step apart. **Rerank 4 Pro repeats itself:** on ten searches its scores moved by at most 0.008 and 796 of 802 picks were the same.

Exceptional and strong passages found and lost against today, over the 30 questions. The last two columns split the found ones: Cohere was never sent them, or ranked them too low.

| Setup | Found: exceptional / strong | Lost: exceptional / strong | Never sent | Ranked too low |
|---|---|---|---|---|
| Pro, by collection | 27 / 156 | 33 / 159 | 65 | 118 |
| Pro, best overall | 62 / 379 | 25 / 131 | 128 | 313 |
| Fast, by collection | 26 / 141 | 45 / 193 | 56 | 111 |
| Fast, best overall | 60 / 365 | 36 / 180 | 145 | 280 |
| Voyage, by collection | 21 / 144 | 29 / 120 | 63 | 102 |
| Voyage, best overall | 75 / 411 | 14 / 123 | 162 | 324 |

Reranking one search of nine collections (Today: the ten searches bought again):

| | Typical time | Slow (1 in 20) | Cost |
|---|---|---|---|
| Today | 0.85 s | 1.38 s | 2.25 cents |
| Pro | 0.71 s | 0.83 s | 1.25 cents |
| Fast | 0.54 s | 0.78 s | 0.53 cents |
| Voyage | 0.72 s | 1.05 s | 1.29 cents |

**Places / strong or exceptional passages per question, "best overall":**

| Collection | Today | Pro | Fast | Voyage | Questions where Voyage leaves it one or two places |
|---|---|---|---|---|---|
| Bible | 8.2 / 1.9 | 1.0 / 0.5 | 1.2 / 0.5 | 2.0 / 1.1 | 27 |
| Catechism | 9.8 / 3.4 | 7.7 / 3.8 | 7.0 / 3.5 | 6.2 / 3.6 | 7 |
| Summa | 9.3 / 3.7 | 13.0 / 5.1 | 12.6 / 3.8 | 14.6 / 5.0 | 8 |
| Papal documents | 10.0 / 3.3 | 10.2 / 3.7 | 9.7 / 3.5 | 9.6 / 3.8 | 7 |
| Councils | 9.3 / 2.6 | 3.8 / 1.9 | 3.6 / 1.6 | 4.3 / 2.2 | 13 |
| Church Fathers | 9.8 / 5.2 | 15.5 / 9.8 | 16.6 / 10.0 | 19.0 / 11.5 | 5 |
| Theology & Spirituality | 10.0 / 6.7 | 25.1 / 11.6 | 25.8 / 11.2 | 21.4 / 11.4 | 0 |
| Church law | 5.7 / 0.2 | 1.5 / 0.2 | 1.6 / 0.1 | 1.6 / 0.2 | 27 |
| Roman Curia | 9.4 / 1.2 | 3.8 / 1.1 | 3.4 / 0.9 | 2.9 / 1.0 | 23 |

Church law falls from 5.7 places to 1.6, but had almost no strong passages to lose (0.2 a question) and no exceptional one. The Bible is squeezed hardest for its worth: 8.2 places to 2.0, and 1.9 strong passages to 1.1.

**"By collection" gives every collection today's places; strong or exceptional passages in them:**

| Collection | Places | Today | Pro | Fast | Voyage |
|---|---|---|---|---|---|
| Bible | 8.2 | 1.9 | 1.9 | 1.9 | 2.0 |
| Catechism | 9.8 | 3.4 | 3.3 | 3.2 | 3.6 |
| Summa | 9.3 | 3.7 | 3.7 | 3.0 | 3.2 |
| Papal documents | 10.0 | 3.3 | 3.3 | 3.0 | 3.4 |
| Councils | 9.3 | 2.6 | 2.5 | 2.3 | 2.6 |
| Church Fathers | 9.8 | 5.2 | 5.4 | 5.2 | 5.6 |
| Theology & Spirituality | 10.0 | 6.7 | 6.4 | 6.0 | 7.0 |
| Church law | 5.7 | 0.2 | 0.2 | 0.2 | 0.2 |
| Roman Curia | 9.4 | 1.2 | 1.1 | 1.0 | 1.2 |

### Part 2: the lists readers see

75 searches on 45 questions, Voyage (best overall) against today's live search. All 300 answers were usable on the first try and no search fell back.

| The judge's choice | Voyage | Today | Undecided |
|---|---|---|---|
| All 75 searches | 35 | 30 | 10 |
| Wide (nine collections) | 21 | 19 | 5 |
| Three collections | 9 | 5 | 1 |
| One collection | 5 | 6 | 4 |
| Only the 15 questions part 1 did not use (wide) | 7 | 6 | 2 |

On `fresh-30`'s wide searches:

| | Today | Voyage | Difference (95% range) |
|---|---|---|---|
| Points of 75 | 66.4 | 67.4 | +1.0 (+0.1 to +2.0) |
| Exceptional in the first 3 | 2.1 | 2.2 | +0.1 (-0.1 to +0.4) |
| Exceptional in the first 5 | 3.0 | 3.0 | +0.0 (-0.2 to +0.3) |
| Exceptional shown | 5.6 | 5.8 | +0.2 (-0.2 to +0.7) |
| Strong or exceptional shown | 12.7 | 13.4 | +0.7 (+0.1 to +1.3) |

The points are slightly up, and three questions (up 5.9 to 7.6) carry about two thirds of it. The first five passages are no better.

**The rule, point by point:** wins clearly: no (62% chance of luck). Wins at least as often: yes. Narrow wins at least equal losses: yes, 14 to 11. Points not clearly lower: yes. Cheaper: yes. So: Carter's decision, for cost.

| Shown per search | Passages | Collections | Biggest author's share |
|---|---|---|---|
| Nine collections: today / Voyage | 15.7 / 15.6 | 6.4 / 5.7 | 26% / 30% |
| Three: today / Voyage | 12.6 / 13.1 | 2.6 / 2.5 | 44% / 49% |
| One, several authors in it: today / Voyage | 8.4 / 8.1 (all 15) | 1 / 1 | 65% / 54% |

A Bible passage appears in 22 of the 45 wide lists with Voyage, 29 today; Church law in 5 against 6. About a third of each new list is different from today's.
Of the 704 passages Voyage's wide lists show, 66 were never sent to Cohere today and 111 were ranked too low by it. On the narrow searches: 45 and 15 of 319.

Whole search until the list is ready, typical time and average cost at list prices, before the explanations:

| Collections | Today | Voyage | Today | Voyage |
|---|---|---|---|---|
| Nine | 13.9 s | 14.3 s | 5.25 cents | 4.50 cents |
| Three | 10.9 s | 10.8 s | 3.07 cents | 2.98 cents |
| One | 7.9 s | 7.9 s | 1.43 cents | 1.33 cents |

Times are estimates: the steps before reranking come from the stored searches and are the same on both sides, so the differences are only the reranker (0.1 to 0.3 s faster) and chance in the two calls.
The site's own animation lasts 15 to 22 seconds, so no reader would notice either.

### What the rule said

By the rule this was Carter's decision, for cost. The recommendation at the time was to keep Rerank 4 Pro over **Voyage with "best overall"**: level lists, 0.7 cents saved on a wide search, one more company given readers' questions, and fewer collections shown.
Rerank 5 Pro has none of the last two costs, and saves more: 1.0 cent on a wide search.

**Where exceptional passages go today** (30 wide searches): 246 reach GPT-6 Luna, 224 make its shortlist, 168 are shown. GPT-6.1 Terra left out 56; in 43 of those cases the list already showed the same author. Of 465 passages shown, 82 are background and 3 barely relevant.

**What Voyage does with text it is sent** ([its FAQ](https://docs.voyageai.com/docs/faq)): by default it may keep it and use it to train its models. An organization with a payment method can opt out in its dashboard, after which nothing is kept;
text sent before that is deleted on request. This experiment sent our evaluation questions and library passages under the default. No reader's question was sent.

### What went wrong on the way

- The judge's start-up check refused once, because the model paraphrased a line it is allowed to report. The same check, unchanged, passed on the next try.
- 130 of part 2's 150 comparisons were first refused unread: the setups were named "today" and "new", and the leak check refuses a prompt holding a setup's name. They were renamed, the lists stayed identical, and the 20 answers already given were kept.
- Before part 2 was bought, a review found that the library credits a few passages to different authors in different searches. Each passage now has one credit within a run, so both lists name it alike.

### Biggest gain: Why did the Catholic Church invent purgatory in the Middle Ages?

All nine collections. The judge chose the new list. Points of 75: 59.9 today, 67.5 with Voyage. Bold: only in that list.

| | Today | Voyage |
|---|---|---|
| 1 | Summa Theologiae Suppl., App. 2, q. 1, a. 1, co.: Whether there is a Purgatory after this life? | Spe Salvi, §45 |
| 2 | **Summa Theologiae Suppl., App. 2, q. 1, a. 1, sed contra: Whether there is a Purgatory after this life?** | An Essay on the Development of Christian Doctrine, Part II · Chapter IX. Application of the Fourth Note of ... |
| 3 | Eschatology, Part I, Chapter V, Section 1 (part 2 of 3) | The Enchiridion, Chapter 69: It is Not Impossible that Some Believers May Pass Through a Purgatorial Fire i... |
| 4 | Spe Salvi, §45 | Eschatology, Part I, Chapter V, Section 1 (part 2 of 3) |
| 5 | The Enchiridion, Chapter 69: It is Not Impossible that Some Believers May Pass Through a Purgatorial Fire i... | **An Essay on the Development of Christian Doctrine, Part II · Chapter IX. Application of the Fourth Note of ...** |
| 6 | An Essay on the Development of Christian Doctrine, Part II · Chapter IX. Application of the Fourth Note of ... | CCC §1030–1032 |
| 7 | CCC §1030–1032 | Eschatology, Part I, Chapter V, Section 1 (part 3 of 3) |
| 8 | Eschatology, Part I, Chapter V, Section 1 (part 3 of 3) | **An Essay on the Development of Christian Doctrine, Part I · Introduction (part 10 of 17)** |
| 9 | **Council of Trent, Session 25, Decree Concerning Purgatory** | Summa Theologiae Suppl., App. 2, q. 1, a. 1, co.: Whether there is a Purgatory after this life? |
| 10 | An Essay on the Development of Christian Doctrine, Part II · Chapter IX. Application of the Fourth Note of ... | **Eschatology, Part I, Chapter V, Section 1 (part 1 of 3)** |
| 11 | Spe Salvi, §48 | Spe Salvi, §48 |
| 12 | CCC §1472–1473 | An Essay on the Development of Christian Doctrine, Part II · Chapter IX. Application of the Fourth Note of ... |
| 13 | **1 Corinthians 3:10–15** | **The Catholic Controversy, Part III, Article II, Chapter V (part 1 of 4)** |
| 14 | **An Essay on the Development of Christian Doctrine, Part II · Chapter IX. Application of the Fourth Note of ...** | **The Catholic Controversy, Part III, Article II, Chapter VIII** |
| 15 | **CCC §1478–1479** | CCC §1472–1473 |

### Biggest loss: Why does Jesus call Peter the rock, and what does that passage establish?

All nine collections. The judge chose today's list. Points of 75: 72.4 today, 69.2 with Voyage. Bold: only in that list.

| | Today | Voyage |
|---|---|---|
| 1 | CCC §551–553 | CCC §551–553 |
| 2 | Satis Cognitum, §12 (part 1 of 3) | Matthew 16:13–20 |
| 3 | The Catholic Controversy, Part II, Article VI, Chapter I (part 3 of 4) | The Catholic Controversy, Part II, Article VI, Chapter I (part 3 of 4) |
| 4 | Matthew 16:13–20 | Satis Cognitum, §12 (part 1 of 3) |
| 5 | First Vatican Council, Pastor Aeternus, Chapter I | First Vatican Council, Pastor Aeternus, Chapter I |
| 6 | First Vatican Council, Pastor Aeternus, Chapter II | **The Catholic Controversy, Part II, Article VI, Chapter II (part 2 of 4)** |
| 7 | **Satis Cognitum, §12 (part 3 of 3)** | First Vatican Council, Pastor Aeternus, Chapter II |
| 8 | Catena Aurea: Gospel of Matthew, Chapter 16, Ver. 13–19, Augustine (2) | Homilies on the Gospel of Saint Matthew, Homily LIV · Matt. XVI. 13 (part 2 of 8) |
| 9 | Homilies on the Gospel of Saint Matthew, Homily LIV · Matt. XVI. 13 (part 2 of 8) | **The Catholic Controversy, Part II, Article VI, Chapter II (part 3 of 4)** |
| 10 | Roman Catechism, Creed, Article IX, Unity in Government | Roman Catechism, Creed, Article IX, Unity in Government |
| 11 | **Ut Unum Sint, §91** | Catena Aurea: Gospel of Matthew, Chapter 16, Ver. 13–19, Augustine (2) |
| 12 | **Lumen Gentium, §22** | **The Catholic Controversy, Part II, Article VI, Chapter III (part 4 of 6)** |
| 13 | **Sermons, Sermon III · On His Birthday, III: Delivered on the Anniversary of his Elevation to the Pontificat...** | **The Primacy of the Successor of Peter in the Mystery of the Church, §15** |
| 14 |  | **Register of Letters, Books I to VIII, Book V, Letter XX · To Mauricius Augustus (part 1 of 3)** |
| 15 |  | **Unitatis Redintegratio, §2** |
| 16 |  | **The Catholic Controversy, Part II, Article VI, Chapter I (part 1 of 4)** |

### A narrow win: Why can someone be excommunicated? Does excommunication mean the Church believes that person is damned?

Searched: Summa, Papal documents, Councils. The judge chose the new list. Bold: only in that list.

| | Today | Voyage |
|---|---|---|
| 1 | Summa Theologiae Suppl., q. 21, a. 3, co.: Whether anyone should be excommunicated for inflicting temporal ... | Summa Theologiae Suppl., q. 21, a. 3, co.: Whether anyone should be excommunicated for inflicting temporal ... |
| 2 | Summa Theologiae Suppl., q. 21, a. 2, ad 3: Whether the Church should excommunicate anyone? | Summa Theologiae Suppl., q. 21, a. 2, ad 3: Whether the Church should excommunicate anyone? |
| 3 | First Council of Lyons, Second series, Canon 7 | **Evangelium Vitae, §62** |
| 4 | Fourth Lateran Council, Canon 47 | First Council of Lyons, Second series, Canon 7 |
| 5 | **Summa Theologiae Suppl., q. 21, a. 2, co.: Whether the Church should excommunicate anyone?** | **Summa Theologiae Suppl., q. 21, a. 1, ad 2: Whether excommunication is suitably defined as separation from ...** |
| 6 | **Mystici Corporis Christi, §23** | Fourth Lateran Council, Canon 47 |
| 7 | **Council of Trent, Session 25, Decree on Reformation, Chapter III (part 1 of 2)** | Summa Theologiae II-II, q. 39, a. 4, co.: Whether it is right that schismatics should be punished with exco... |
| 8 | Summa Theologiae II-II, q. 39, a. 4, co.: Whether it is right that schismatics should be punished with exco... | **Fourth Lateran Council, Canon 3 (part 1 of 2)** |
| 9 | Summa Theologiae Suppl., q. 21, a. 1, ad 1: Whether excommunication is suitably defined as separation from ... | Summa Theologiae Suppl., q. 21, a. 4, co.: Whether an excommunication unjustly pronounced has any effect? |
| 10 | Summa Theologiae Suppl., q. 21, a. 4, co.: Whether an excommunication unjustly pronounced has any effect? | Summa Theologiae Suppl., q. 21, a. 1, ad 1: Whether excommunication is suitably defined as separation from ... |
| 11 | **Third Lateran Council, Canon 1** | **Summa Theologiae Suppl., q. 21, a. 1, co.: Whether excommunication is suitably defined as separation from t...** |
| 12 | **Fifth Lateran Council, Session 10, Inter sollicitudines** |  |

### A narrow loss: Does God predestine some people to salvation? Does he also predestine anyone to damnation?

Searched: Summa. The judge chose today's list. Bold: only in that list.

| | Today | Voyage |
|---|---|---|
| 1 | Summa Theologiae I, q. 23, a. 1, co.: Whether men are predestined by God? | Summa Theologiae I, q. 23, a. 3, co.: Whether God reprobates any man? |
| 2 | Summa Theologiae I, q. 23, a. 3, co.: Whether God reprobates any man? | Summa Theologiae I, q. 23, a. 1, co.: Whether men are predestined by God? |
| 3 | Summa Theologiae I, q. 23, a. 3, ad 2: Whether God reprobates any man? | Summa Theologiae I, q. 23, a. 3, ad 2: Whether God reprobates any man? |
| 4 | Summa Theologiae I, q. 19, a. 6, ad 1: Whether the will of God is always fulfilled? | Summa Theologiae I, q. 19, a. 6, ad 1: Whether the will of God is always fulfilled? |
| 5 | Summa Theologiae I, q. 23, a. 3, ad 3: Whether God reprobates any man? | Summa Theologiae I, q. 23, a. 3, ad 3: Whether God reprobates any man? |
| 6 | Summa Theologiae I, q. 23, a. 5, ad 3: Whether the foreknowledge of merits is the cause of predestination? | Summa Theologiae I, q. 23, a. 5, ad 3: Whether the foreknowledge of merits is the cause of predestination? |
| 7 | Summa Theologiae I, q. 23, a. 4, co.: Whether the predestined are chosen by God? | Summa Theologiae I, q. 23, a. 7, co.: Whether the number of the predestined is certain? |
| 8 | Summa Theologiae I, q. 23, a. 2, co.: Whether predestination places anything in the predestined? | Summa Theologiae I, q. 23, a. 4, co.: Whether the predestined are chosen by God? |
| 9 | Summa Theologiae I, q. 23, a. 7, co.: Whether the number of the predestined is certain? | Summa Theologiae I, q. 23, a. 2, co.: Whether predestination places anything in the predestined? |
| 10 | **Summa Theologiae I, q. 23, a. 3, ad 1: Whether God reprobates any man?** |  |
| 11 | **Summa Theologiae I, q. 23, a. 1, ad 1: Whether men are predestined by God?** |  |

### One at random: What is the difference between mortal and venial sin?

All nine collections. The judge called it a tie. Points of 75: 68.2 today, 66.9 with Voyage. Bold: only in that list.

| | Today | Voyage |
|---|---|---|
| 1 | CCC §1854–1862 | CCC §1854–1862 |
| 2 | Reconciliatio et Paenitentia, §17 (part 2 of 4) | Reconciliatio et Paenitentia, §17 (part 2 of 4) |
| 3 | Summa Theologiae I-II, q. 72, a. 5, co.: Whether the division of sins according to their debt of punishment... | Summa Theologiae I-II, q. 88, a. 2, co.: Whether mortal and venial sin differ generically? |
| 4 | CCC §1863–1864 | CCC §1863–1864 |
| 5 | Veritatis Splendor, §70 | Council of Trent, Session 14, Doctrine on the Sacrament of Penance, Chapter V (part 1 of 2) |
| 6 | Summa Theologiae I-II, q. 88, a. 2, co.: Whether mortal and venial sin differ generically? | Veritatis Splendor, §70 |
| 7 | Council of Trent, Session 14, Doctrine on the Sacrament of Penance, Chapter V (part 1 of 2) | Treatise on the Love of God, Book IV · Chapter II. How the Soul Grows Cold in Holy Love (part 1 of 2) |
| 8 | Treatise on the Love of God, Book IV · Chapter II. How the Soul Grows Cold in Holy Love (part 1 of 2) | **Summa Theologiae I-II, q. 88, a. 4, co.: Whether a venial sin can become mortal?** |
| 9 | **Moral Theology: Sin and the Means of Grace, Part I, Chapter I, Section 2 (part 1 of 4)** | 1 John 5:13–17 |
| 10 | 1 John 5:13–17 | **Moral Theology: Sin and the Means of Grace, Part I, Chapter I, Section 2 (part 3 of 4)** |
| 11 | Reconciliatio et Paenitentia, §17 (part 1 of 4) | Moral Theology: Sin and the Means of Grace, Part I, Chapter I, Section 3 (part 1 of 2) |
| 12 | **The Conferences, Conference XI, Chapter IX. That love not only makes sons out of servants, but also bestows...** | Summa Theologiae I-II, q. 72, a. 5, co.: Whether the division of sins according to their debt of punishment... |
| 13 | Moral Theology: Sin and the Means of Grace, Part I, Chapter I, Section 3 (part 1 of 2) | Reconciliatio et Paenitentia, §17 (part 1 of 4) |

The first two are the largest changes in points among searches where the judge agreed; the others are drawn by seed (`exp012:examples`).

### Every exceptional passage Voyage gained or lost in part 1

**Lost (14):**

- **Is it wrong to want to be wealthy? What do I actually owe the poor?**
  - Summa Theologiae II-II, q. 118, a. 1, ad 2: Whether covetousness is a sin?
  - Summa Theologiae II-II, q. 118, a. 1, co.: Whether covetousness is a sin?
- **What does 'the resurrection of the body' mean? Do Christians become embodied again after death?**
  - 1 Corinthians 15:50–58
  - Summa Theologiae Suppl., q. 79, a. 2, co.: Whether it will be identically the same man that shall rise again?
- **What is providence? Does God actively govern everything that happens?**
  - CCC §309–313
- **How can Jesus be fully God and fully human without being two persons?**
  - Second Council of Constantinople, Anathema 4
  - Summa Theologiae III, q. 2, a. 3, ad 1: Whether the union of the Word Incarnate took place in the suppositum or hypostasis?
  - Summa Theologiae III, q. 2, a. 2, ad 3: Whether the union of the Incarnate Word took place in the Person?
- **Is civil disobedience ever justified?**
  - Acts 5:24–32
- **If salvation is a gift of grace, in what sense can Christians merit anything before God?**
  - Roman Catechism, Sacraments, Penance, Source of the Efficacy of Satisfactory Works
  - Council of Trent, Session 6, Decree on Justification, Chapter XVI (part 2 of 2)
- **Does God predestine some people to salvation? Does he also predestine anyone to damnation?**
  - The Enchiridion, Chapter 99: As God’s Mercy is Free, So His Judgments are Just, and Cannot Be Gainsaid
  - Summa Theologiae I, q. 23, a. 3, ad 2: Whether God reprobates any man?
- **Is contemplative prayer only for monks and mystics, or is every Christian called to it?**
  - Morals on the Book of Job, Book VI (part 41 of 47)

**Gained (75):**

- **Is it wrong to want to be wealthy? What do I actually owe the poor?**
  - Homilies on the First Epistle to Timothy, Homily XII · 1 Timothy iv. 1–3 (part 6 of 7)
  - Catena Aurea: Gospel of Luke, Chapter 12, Ver. 16–21, Basil the Great (2)
  - Introduction to the Devout Life, Part III · Chapter XV. How to exercise real Poverty, although actually Rich (part 1 of 2)
  - Catena Aurea: Gospel of Luke, Chapter 12, Ver. 16–21, Basil the Great (3) (Cohere is never sent it)
- **What does 'the resurrection of the body' mean? Do Christians become embodied again after death?**
  - City of God, Book XXII · Chapter 21
  - Homilies on the First Epistle to the Corinthians, Homily XLII · 1 Cor. xv. 47 (part 3 of 5)
  - On the Resurrection, Fragments, Chapter X
  - An Exact Exposition of the Orthodox Faith, Book IV, Chapter XXVII. Concerning the Resurrection (part 3 of 3)
  - On the Soul and the Resurrection, On the Soul and the Resurrection (part 52 of 55) (Cohere is never sent it)
  - Against Heresies: Book V, Chapter VII (part 2 of 2)
  - A Treatise on Faith and the Creed, Chapter 10: Of the Catholic Church, the Remission of Sins, and the Resurrection of the Flesh (part 3 of 4) (Cohere is never sent it)
  - A Treatise on Faith and the Creed, Chapter 10: Of the Catholic Church, the Remission of Sins, and the Resurrection of the Flesh (part 2 of 4) (Cohere is never sent it)
  - A Commentary on the Apostles' Creed, Section 43 (part 1 of 2) (Cohere is never sent it)
  - To Pammachius Against John of Jerusalem, Chapter 28 (Cohere is never sent it)
  - The Great Catechism, Chapter XVI (part 2 of 2)
  - To Pammachius Against John of Jerusalem, Chapter 36 (Cohere is never sent it)
  - From the Discourse on the Resurrection, Part I (part 8 of 10)
  - Against Heresies: Book V, Chapter VII (part 1 of 2)
  - Catena Aurea: Gospel of John, Chapter 20, Ver. 26–31, Gregory the Great (Cohere is never sent it)
  - From the Discourse on the Resurrection, Part I (part 7 of 10)
  - From the Discourse on the Resurrection, Chapter II (part 7 of 12)
  - To Pammachius Against John of Jerusalem, Chapter 29
- **What is providence? Does God actively govern everything that happens?**
  - Summa Theologiae I, q. 103, a. 7, co.: Whether anything can happen outside the order of the Divine government?
  - Summa Theologiae I, q. 116, a. 1, co.: Whether there be such a thing as fate? (part 2 of 2)
  - On the Holy Trinity, Book III · Chapter 4: God Uses All Creatures as He Will, and Makes Visible Things for the Manifestation of Himself (part 1 of 2) (Cohere is never sent it)
  - Summa Theologiae I, q. 22, a. 2, ad 2: Whether everything is subject to the providence of God?
  - An Exact Exposition of the Orthodox Faith, Book II, Chapter XXIX. Concerning Providence (part 2 of 2)
  - Summa Theologiae I, q. 103, a. 8, co.: Whether anything can resist the order of the Divine government?
  - City of God, Book V · Chapter 9 (part 3 of 4) (Cohere is never sent it)
  - Consolation of Philosophy, Book IV (part 11 of 16) (Cohere is never sent it)
  - Summa Theologiae I, q. 22, a. 2, ad 1: Whether everything is subject to the providence of God?
- **How is the Trinity different from saying that God appears in three different modes?**
  - Commentary on the Gospel according to S. John, Book I: John 1:1–2 (part 9 of 31)
  - De Trinitate, Book VII, Section 39 (Cohere is never sent it)
  - The Divine Trinity, Part I, Chapter IV, Section 3 (part 4 of 7) (Cohere is never sent it)
- **How are contrition, confession, penance, and absolution different?**
  - Christ the Life of the Soul, Part II, IV (part 3 of 16)
- **What is the difference between worship, veneration, and honor?**
  - Reply to Faustus the Manichaean, Book XX, section 5 (part 15 of 19) (Cohere is never sent it)
- **How can Jesus be fully God and fully human without being two persons?**
  - An Exact Exposition of the Orthodox Faith, Book III, Chapter IV. Concerning the manner of the Mutual Communication (Cohere is never sent it)
  - Council of Ephesus, Cyril's Second Letter (part 3 of 3)
  - De Trinitate, Book X, Section 22
  - An Exact Exposition of the Orthodox Faith, Book III, Chapter II. Concerning the manner in which the Word was conceived, and concerning His divine incarnation
  - Scholia on the Incarnation of the Only-Begotten, 13. That the Word of God made Man is called Christ Jesus. (part 1 of 2)
  - That Christ is One, pp. 237–270 (part 18 of 21)
  - An Exact Exposition of the Orthodox Faith, Book III, Chapter III. Concerning Christ’s two natures, in opposition to those who hold that He has only one (part 2 of 3)
  - An Exact Exposition of the Orthodox Faith, Book III, Chapter III. Concerning Christ’s two natures, in opposition to those who hold that He has only one (part 3 of 3) (Cohere is never sent it)
- **When does anger become sinful? Is anger at injustice ever good?**
  - Morals on the Book of Job, Book V (part 62 of 65)
  - On the Duties of the Clergy, Book I, Chapter XXI. We must guard against anger, before it arises; if it has already arisen we must check and calm it, and if we cannot do this either, at (part 2 of 2) (Cohere is never sent it)
  - Summa Theologiae II-II, q. 158, a. 1, ad 3: Whether it is lawful to be angry?
  - Treatise on the Love of God, Book X · Chapter XV. Advice for the Direction of Holy Zeal (part 3 of 4)
- **What does Jesus mean when he says to turn the other cheek?**
  - Reply to Faustus the Manichaean, Book XXII, section 6 (part 46 of 64)
  - Lectures or Tractates on the Gospel According to St. John, Tractate CXIII · Chapter XVIII. 13–27 (part 4 of 5) (Cohere is never sent it)
  - Our Lord’s Sermon on the Mount, Book I · Chapter XIX (part 4 of 5)
  - Homilies on the Epistle to the Romans, Homily XII · Rom. VI. 19 (part 15 of 16) (Cohere is never sent it)
  - Letters of Augustine, Letter CXXXVIII · To Marcellinus (part 5 of 11) (Cohere is never sent it)
  - Our Lord’s Sermon on the Mount, Book I · Chapter XX (part 1 of 4)
  - On Lying, Section 27
  - Paradoxes of Catholicism, IX. Meekness and Violence (part 3 of 5)
  - The Conferences, Conference XVI, Chapter XX. Of the feigned patience of some who offer the other cheek to be smitten
- **Why does Jesus call Peter the rock, and what does that passage establish?**
  - The Catholic Controversy, Part II, Article VI, Chapter III (part 4 of 6)
- **If salvation is a gift of grace, in what sense can Christians merit anything before God?**
  - Grace, Actual and Habitual, Part II, Chapter III, Section 2 (part 6 of 6)
  - Summa Theologiae I-II, q. 114, a. 1, ad 3: Whether a man may merit anything from God?
  - Lectures or Tractates on the Gospel According to St. John, Tractate III · Chapter I. 15–18 (part 5 of 11) (Cohere is never sent it)
- **Does God predestine some people to salvation? Does he also predestine anyone to damnation?**
  - Against Two Letters of the Pelagians, Book IV · Chapter 16. Why God Makes of Some Sheep, Others Not (Cohere is never sent it)
  - On the Predestination of the Saints, Chapter 16. Why the Gift of Faith is Not Given to All (Cohere is never sent it)
  - On the Predestination of the Saints, Chapter 34. The Special Calling of the Elect is Not Because They Have Believed, But in Order that They May Believe
  - The Great Means of Salvation and of Perfection, Part II, Chapter I, Section I (part 5 of 9)
  - Grace, Actual and Habitual, Part I, Chapter II, Section 3, Article 4 (part 4 of 4)
  - On the Predestination of the Saints, Chapter 19. In What Respects Predestination and Grace Differ
- **Can someone lose salvation after truly believing and being baptized?**
  - Hebrews 10:19–39
- **Why does the Church have binding rules about fasting and abstinence? Can an external practice actually help someone spiritually?**
  - Sermons, Sermon LXXXVIII · On the Fast of the Seventh Month, III (part 1 of 2)
- **I keep confessing the same sins. Does that mean my repentance is not real or that confession is not working?**
  - Moral Theology: Sin and the Means of Grace, Part II, Chapter II, Section 5, Article 2 (part 1 of 2) (Cohere is never sent it)
- **How can I tell the difference between a guilty conscience and scrupulosity?**
  - The Cell of Self-Knowledge, Of Discerning of Spirits (part 4 of 5) (Cohere is never sent it)
- **Is contemplative prayer only for monks and mystics, or is every Christian called to it?**
  - The Way of Perfection, Chapter XVII (part 1 of 3) (Cohere is never sent it)
  - Christ the Life of the Soul, Part II, X (part 13 of 18)
- **Why did the Catholic Church invent purgatory in the Middle Ages?**
  - An Essay on the Development of Christian Doctrine, Part II · Chapter IX. Application of the Fourth Note of a True Development (part 3 of 8)
  - An Essay on the Development of Christian Doctrine, Part I · Introduction (part 10 of 17)

## Limits known beforehand

- One AI judge, a Claude model.
- Six choices are compared in part 1, so its winner is partly luck; that is why part 2 decides.
- `fresh-30` appears in both parts, so part 2's other 15 questions are reported apart as well.
- Passages our search never retrieved are not tested. `holdout-25` stays closed.

Code: `services/api/theoeval/rerankers/`; commands: `python -m theoeval.rerankers --help`.

The site moved to Rerank 5 Pro after this, so replaying today's side of older runs (`freeze_live`, `lists.matches`) needs the code from before the switch, with its 0.30 cut-off and Rerank 4 Pro.
