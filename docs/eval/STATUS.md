# Evaluation work: where it stands

Start here. This page says which experiments exist, what each one found, and what is waiting on
Carter. Update it whenever a stage finishes. Setup and commands: [`runbook.md`](runbook.md).
Judging: [`judging.md`](judging.md). Data contracts: [`eval-platform-contracts.md`](eval-platform-contracts.md).

**Now (27 Dec 2026): Experiment 015 tested the search without its 0.50 similarity cut-off: it leans better but narrowly fails its rule. Carter chose to remove the cut-off anyway (28 Dec). The site is back on Cohere Rerank 4 Pro, by Carter's choice: Rerank 5 Pro leaned slightly worse and saved only about 1 cent a search. Before that, Experiment 013 compared the live site's finished lists before and after the Rerank 5 Pro switch: no clear loss, so its rule says keep it. Experiment 012 (a newer reranker) is closed: Carter chose Cohere Rerank 5 Pro for the site, for cost. Experiment 011 is done and Carter chose to switch the site to its two calls: GPT-6 Luna rates, then GPT-6.1 Terra picks and orders (`rag/steps/arrange.py`).** Since 26 Dec the site also picks how many
passages to show, up to 20, with no quota buttons ([`site-choice.md`](site-choice.md)). From 25 Dec until this switch production ranked in one call, GPT-6 Luna at medium reasoning;
Experiments 006 to 010 call "production" the model before it, GPT-5.6 Luna with medium reasoning.

- **023, two checks of the fuller lists** ($0.44): no sign that the judge rewards length alone: today's lists with two fair passages added won 4, lost 8, 16 undecided. On 30 narrow searches the new sentence is level (10 to 8, 12 undecided) and adds mostly fair or weak passages.
  Recommended for nine-collection searches only; Carter put the new sentence on the live site for every search, narrow ones too (31 Dec 2026). [`experiment-023.md`](experiment-023.md).
- **022, fuller lists** ($0.93, 45 questions): recommended by its rule. Terra is told to include every passage that directly helps, instead of preferring a short list. Judge 27 for, 9 against, 9 undecided; points 67.9 to 68.6 of 75 (change +0.3 to +1.3).
  18 passages shown instead of 16, about as good on average. The judge may favour length itself. Live since 31 Dec. [`experiment-022.md`](experiment-022.md).
- **021, Terra thinks before it picks** ($1.00, 45 questions): no, keep Terra at low. At medium it left out more strong and exceptional passages: judge 10 for, 27 against, 8 undecided; points 68.1 to 67.3 of 75 (change -1.2 to -0.4); 8.5 seconds instead of 2. [`experiment-021.md`](experiment-021.md).
- **020, more room for the Church Fathers** ($1.51, 45 questions): keep today's site. Fathers searched 150 deep with 22 places, Summa objections left out, Church law 4 places: judge 19 for, 20 against, 6 undecided; points 67.5 to 68.1 of 75 (change -0.1 to +1.2).
  On the 30 older questions 38 more exceptional passages reached Luna, 12 of them were shown, and the total shown rose by 4. Not proof that it makes no difference. [`experiment-020.md`](experiment-020.md).
- **019, more room for passages already found** ($2.37, 30 questions): keep today's site. Terra reading 60 passages instead of 30: judge 13 for, 12 against, points clearly lower (67.8 to 66.0 of 75). The same with 90 places shared by score: 16 for, 8 against (luck 1 in 7), points slightly lower (66.9).
  It brought in 30 exceptional passages and lost 36. Sharing did beat not sharing, 22 to 7. Not tested: sharing with Terra still reading 30. [`experiment-019.md`](experiment-019.md).
- **018, what do we never find?** ($15.06, 30 questions): 250 exceptional passages were not shown, and in two blind readings 85 clearly improve the list. 43 of the 85 were found and rated well, then dropped for lack of places (10 a collection, about 30 on the shortlist); 10 were found but not read; 23 were never found. Three broad questions weigh heavily.
  Cohere Embed 5 Pro narrowly earns a finished-list test; Voyage 4 Large does not. Terra reading 60 was then tested in 019 and did not help. [`experiment-018.md`](experiment-018.md).
- **017, passages named by a model** ($3.01, 45 questions, 75 searches): recommended by its rule. GPT-6.1 Terra names passages and the ones we hold skip Cohere. Judge 53 for, 16 for now, 6 undecided; 13 to 2 on questions the prompt was not written from.
  Passage grades level (67.1 to 67.4 of 75). About 0.3 cents more a search. Named passages that had to win a place from Cohere, and three extra search angles, did not help. Carter chose it for every search, with a wait of at most 5 s (28 Dec, PR #905). [`experiment-017.md`](experiment-017.md).
- **016, does the final step leave out great passages?** (no API money, 30 questions): mostly no. Of 56 exceptional passages left out, two blind readers agreed 9 were clearly worth adding; most repeated the list.
  Leave the final step alone. [`experiment-016.md`](experiment-016.md). What to study next: [`retrieval-next.md`](retrieval-next.md).
- **015, no similarity cut-off in the search** ($9.51 counted, 75 judged searches and 30 Bible questions): readers see 37 of 85 expected Bible passages instead of 28, a gap luck gives 1 time in 16, so the rule says keep it; Carter chose to remove it anyway.
  Judge 39 for no cut-off, 28 for now, 8 undecided; points 66.8 to 67.1 of 75 (change −0.6 to +1.3). [`experiment-015.md`](experiment-015.md).
- **014, the Bible's landmark passages** ($0.21, 30 new questions): with 10 places Rerank 4 Pro sends on 32 of 85 expected passages and Rerank 5 Pro 27, which could be luck (12.5%), so 5 Pro stays.
  The search itself never found 46 of the 85 (about 40 on average over later runs), mainly because it drops everything under 0.50 similarity: [`bible-search-misses.md`](bible-search-misses.md). [`experiment-014.md`](experiment-014.md).
- **013, the switch to Rerank 5 Pro, checked** ($2.37, 45 questions, 75 searches): judge 28 for the new lists, 32 for the old, 15 undecided; points 66.4 to 65.7 of 75 (change −1.7 to +0.3).
  Not proof they are equal. The 0.02 cut-off sometimes leaves the Bible or Church law with one passage. [`experiment-013.md`](experiment-013.md).
- **012, a newer reranker** ($4.92, 45 questions; closed): inside each collection no newer model ranks better than Rerank 4 Pro. Rerank 5 Pro is about level and costs $12.47 instead of $22.50 per 1,000 nine-collection searches,
  so Carter chose it. Its scores run lower, so the site's reranker cut-off moves from 0.30 to 0.02. Finished lists with it were not tested. Voyage `rerank-3` with places shared across collections, two changes at once,
  gave level lists (judge 35 to 30, 10 undecided). [`experiment-012.md`](experiment-012.md).
- **011 part 2, the same on 75 other searches** ($5.63, 45 questions): the judge preferred two calls (Luna rates, Terra arranges) 35 to 6 on wide searches and 19 to 6 on narrow ones.
  Passage grades are level (−0.4 of 75, −1.4 to +0.6). Ranking a wide search takes 7 s instead of 18 and costs 2.6 cents instead of 0.6. Terra in one call is not clearly better or worse to the judge,
  scores higher on grades, and costs twice as much. Carter skipped the blind reading, so no person has compared the lists. [`experiment-011.md`](experiment-011.md).
- **011 part 1, a second call that arranges the list** ($0.77, 30 familiar questions): Luna rates, then GPT-6.1 Terra picks and orders. The judge preferred it to the live
  site 21 to 4, and it scores +1.9 of 75 (+0.3 to +3.6), for about 1.8 cents more a search. With Luna in the second call the lists are far too short
  (−5.1). Terra ranking in one call, from saved answers, scores about the same or better (+2.8) at twice the price, so the gain may be the model rather than the
  second call. A reason for part 2, not proof. [`experiment-011.md`](experiment-011.md).
- **010, GPT-6 Luna's reasoning settings** ($1.62, 30 new questions): medium is clearly better than GPT-5.6 Luna (+2.1 of 100) at about half the
  ranking cost, but takes about 4 seconds longer. By the rule fixed beforehand it could not replace production, being slower; Carter chose it
  knowing that. Low and none are faster and about level. [`experiment-010.md`](experiment-010.md).

- **008, the relevance threshold** (no API money): GPT-6 Luna trails GPT-6.1 Terra because it orders passages less well, not because of the
  threshold. Lowering Luna's threshold makes its lists worse; raising it is unproven. Keep 0.30 for every ranking model (not the reranker, see 012).
  [`experiment-008.md`](experiment-008.md), how to repeat it: [`threshold-study.md`](threshold-study.md).
- **009, instructions for GPT-6 Luna** ($0.90): a rewritten prompt ordered candidates slightly better but the lists readers see did not improve, so it
  fails its rule. Averaging two Luna answers gains about 0.9 of 75 for production's price, not clear in whole-list grades. Luna's first 30
  re-scored by Terra looks best, from saved scores only. [`experiment-009.md`](experiment-009.md).
- **007, which AI model does the final ranking** ($3.06): Terra scores clearly better (+2.9 of 100) and doubles the cost of a search. Luna
  without reasoning saves 8 seconds and 15% of the cost. Claude Haiku 5.5 is not worth taking further.
  [`experiment-007.md`](experiment-007.md); adding a model takes one line: [`model-comparison.md`](model-comparison.md).

Experiment 006 in short, on 28 questions, with the readers' own limit per collection kept: the new prompt gained nothing, a guaranteed
place for every collection brought in no strong card, and dropping the limit per work gained 0.6 of 100 points. It spent $1.12.
Not tested: searches of two or three collections, 4 or 5 passages per collection, and 10 from one. The 25 held-back questions are
untouched. Results: [`experiment-006.md`](experiment-006.md).

## Questions

100 questions in `services/api/theoeval/suites/cases.jsonl`, split once and for all:

| Set | Questions | Use |
|---|---|---|
| `development-75` | 75 | everything we learn from and tune on |
| `holdout-25` | 25 | one final, unbiased check. No experiment so far may use it |
| `smoke-5` ⊂ `development-30` ⊂ `development-75` | 5, 30 | the stages of an experiment |
| `stability-10` ⊂ `development-30` | 10 | Experiment 006's repeated answers: how much the ranking model varies |
| `screening-10` ⊂ `development-30` | 10 | Experiment 007's first look at each model |
| `fresh-30` ⊂ `development-75` | 30 | Experiment 010. Shares no question with `development-30` |
| `smoke-10` | 10 | earlier runs; not part of the split |
| `full-100` | 100 | both sets together |

The code refuses a holdout question unless the command says `--holdout`
(`theoeval/suites/partitions.py`). The holdout is prospective: earlier runs, listed below, already
searched some of its questions, but nothing was tuned on what they showed. Questions about the same
thing (a "family") always sit on the same side.

## Experiments so far

Runs live under `~/.local/share/theoeval/runs/` on the Lenovo and open in the dashboard at
<http://lenovo:3100/>.

| When | Runs | Asked | Found |
|---|---|---|---|
| 22 Dec | `trial1-*`, `trial2-*`, `trial3-live` | Do the judge and the paid runner work? ([`trials.md`](trials.md)) | Yes. Of 284 passages graded twice, 262 got the same grade and 22 moved by one |
| 22 Dec | `stabilization`, `stability-prod*` | How much do results move when nothing changed? ([`stabilization-study.md`](stabilization-study.md)) | Not reported here yet; the runs are saved |
| 22 Dec | `final-pick-free`, `final-pick-30*`, `final-pick-100` | Is the final AI step worth having? | Better by 3 to 4 points of 100 on 21 open questions (+4.4, range +0.7 to +7.9, on 13; +2.4, range −1.1 to +5.8, on 8). The setup without it showed more cards (about 27 against 23), so part of the gap may be length. Experiment 006 removes that difference |
| 23 Dec | `exp006-preview*` | Does Experiment 006's machinery work on real data? | A preview made from earlier searches. About half its passages have no grade, so it proves nothing about quality |
| 24 Dec | `exp006-dev-30` | Which rules and which prompt show the best passages? | No rules: +6.7 (95% range 4.1 to 9.9). The new prompt instead of today's: −0.7 without rules, +0.3 with them, both unclear |
| 24 Dec | `exp006-dev-30-draw1`, `-draw2` | Does a second and third AI answer change that? | No for the rules (+9.4, +9.0, +9.1 on ten questions). The better prompt switched on 6 of the 10 |
| 24 Dec | `exp006-dev-30-c5` | Is a place for every collection worth keeping once the limits go? (exploratory) | Not as it stands: −0.8 (95% range −1.6 to −0.1, unclear on the stricter range) against no rules when lists are cut to production's length, and the judge preferred no rules on 21 questions to 2. Uncut, −0.04, counting the passages alone |
| 24 Dec | `exp006-dev-30-quota` (uncut), `-quota-matched` | With the reader's limit kept, are the other two rules and the new prompt worth having? (exploratory) | All six setups score 76.9 to 77.7. Dropping both rules: +0.8 (0.0 to 2.1), +0.3 without one question; the judge preferred it 14 to 5. The new prompt: no gain |
| 24 Dec | `exp007-screening` | Can another AI model do the final ranking? A first look, ten questions | No clear difference: +0.6 GPT-6 Luna (none), +0.8 Claude Haiku 5.5, at 5.1 s and 4.2 s against 11.7 s. GPT-6.1 Terra +1.7 (0.0 to 3.5) for 4.6 times the price |
| 24 Dec | `exp007-stage-2` | The same on 30 questions, with the judge comparing lists side by side | Terra +2.9 (1.5 to 4.3). GPT-6 Luna (none) −0.5 (−2.4 to 1.2); the judge preferred production 17 to 9. Haiku −1.8 (−3.6 to −0.1); 17 to 8 |
| 24 Dec | `exp007-repeats-two`, `-three` | Do more answers to ten of the questions change that? | Terra's lead holds on all ten (+2.8 of 75). The fast two show no clear difference on these ten |
| 25 Dec | `exp007-stage-2` (replayed), `exp008-luna-cutoffs` | Is Luna held back by the 0.30 threshold? | No. At 0.10 its lists score −1.3 (−2.1 to −0.6); at 0.45, +0.7 (0.2 to 1.2) on the questions it was picked on, while the judge preferred 0.30 by 10 to 6 |
| 27 Dec | `exp011-part-1` | Does a second call that arranges the list beat the live site? | With Terra arranging, yes on familiar questions: +1.9 of 75 (0.3 to 3.6), judge 21 to 4. With Luna arranging, points fall: −5.1 (−7.3 to −3.0). Terra in one call, from saved answers: +2.8 (1.2 to 4.6) |
| 27 Dec | `exp011-part-2-fresh`, `-new`, `-narrow` | Does that hold on other questions, and on narrow searches? | To the judge, yes: 35 to 6 wide, 19 to 6 narrow. On passage grades, level: −0.4 of 75 (−1.4 to +0.6). Against Terra in one call: judge 25 to 18, not clear; grades −1.7 (−2.8 to −0.6) |
| 27 Dec | `exp012-part-1`, `exp012-part-2-lists-fresh`, `-new`, `-narrow` | Would a newer reranker give readers better lists? | Not better, cheaper: Rerank 5 Pro is about level inside each collection and was chosen for cost. Voyage with places shared across collections passes on 2.0 more exceptional passages a question (0.9 to 3.4), but the lists are level: judge 35 to 30, 10 undecided; points +1.0 of 75 (0.1 to 2.0) |
| 27 Dec | `exp013-lists-fresh`, `-new`, `-narrow` | Are the live site's lists as good as before the Rerank 5 Pro switch? | No clear loss: judge 28 to 32, 15 undecided; points −0.7 of 75 (−1.7 to +0.3). A drop of up to about 1.7 points is not ruled out |
| 27 Dec | `exp014` (no judging run) | Does Rerank 5 Pro lose the Bible's landmark passages? | Perhaps a few: 27 sent on against 32, not proven. The search never finds 46 of 85, which matters more |
| 27 Dec | `exp015-lists-fresh`, `-new`, `-narrow` | Are lists better if the search stops dropping passages under 0.50 similarity? | Leans yes, not proven: judge 39 to 28, 8 undecided; expected Bible passages shown 28 to 37 of 85 (luck 1 in 16) |

## Known limits of the measures

- One AI judge makes every grade. It is steady with itself; nobody has yet checked it against
  a person's grades on these questions.
- "Useful passages" is nearly full at about 23 cards, so it hardly separates good long lists.
- The two grades of a whole list (variety, usefulness as a whole) are mostly 3 of 4, so they
  separate little.
- **A missing central source barely costs anything.** A question that names a book can score well without it
  ([`experiment-006.md`](experiment-006.md), "What the scores miss").
- **An exceptional passage earns little more than a strong one outside the first ten places:** on average 1 point in a list of 5 and
  0.2 in a list of 20, before ranking. Ranking adds to that in the first ten places, and nothing after them.

## Deferred

- **Question fulfilment as a dimension of its own:** did the list contain what the question named or could not do without?
  Recorded from Experiment 006's follow-up; no score changes until Carter decides.
- **Relevance and priority as separate scores.** Compare one score (as now), two scores from one answer
  (how relevant a passage is; how much it adds to this selection), and possibly an ordered selection made by
  the model. Needed before any prompt that scores priority could feed the relevance percentage readers see. Why:
  [`experiment-006.md`](experiment-006.md), "Relevance and priority are different things".
- Citation-directed retrieval (#728) and HyDE changes. None starts before Experiment 007 is read.
