# Evaluation work: where it stands

Start here. This page says which experiments exist, what each one found, and what is waiting on
Carter. Update it whenever a stage finishes. Setup and commands: [`runbook.md`](runbook.md).
Judging: [`judging.md`](judging.md). Data contracts: [`eval-platform-contracts.md`](eval-platform-contracts.md).

**Now (24 Dec 2026): Experiment 006 has its last study and waits for Carter's decision. Nothing in production has
changed.** Carter settled that readers' own limit per collection (3, 4, 5, or 10 from one) stays, so setups without it are for
understanding only. With that limit kept, on 28 questions, everything still open is worth less than a point of 100:

- **The new prompt:** no better overall (+0.2 with the rules, −0.1 without them). It did show far fewer weak cards on the one
  question the library cannot answer.
- **A place for every collection:** brought in 7 cards for production and 7 for the new prompt, none strong. Dropping it did no harm.
- **At most 2 passages per work:** dropping it gains 0.6, mostly from one question that names a single book.

Recommended: keep production as it is and close the experiment without the other 45 questions. Not tested: searches of two or
three collections (where a guaranteed place matters most to a reader),
4 or 5 passages per collection, and 10 from one collection.
$1.12 of the $8 is spent and the 25 held-back questions are untouched. Results and limits:
[`experiment-006.md`](experiment-006.md). Planned next, not started: other models for the final AI step.

## Questions

100 questions in `services/api/theoeval/suites/cases.jsonl`, split once and for all:

| Set | Questions | Use |
|---|---|---|
| `development-75` | 75 | everything we learn from and tune on |
| `holdout-25` | 25 | one final, unbiased check. No experiment so far may use it |
| `smoke-5` ⊂ `development-30` ⊂ `development-75` | 5, 30 | the stages of an experiment |
| `stability-10` ⊂ `development-30` | 10 | Experiment 006's repeated answers: how much the ranking model varies |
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
- Citation-directed retrieval (#728), HyDE changes, other models. None starts before Experiment 006
  is read.
