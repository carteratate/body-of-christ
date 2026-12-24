# Evaluation work: where it stands

Start here. This page says which experiments exist, what each one found, and what is waiting on
Carter. Update it whenever a stage finishes. Setup and commands: [`runbook.md`](runbook.md).
Judging: [`judging.md`](judging.md). Data contracts: [`eval-platform-contracts.md`](eval-platform-contracts.md).

**Now (24 Dec 2026): Experiment 006 is built, rehearsed and revised after Carter's review (a second
version of the new prompt, and ten questions asked three times). It has bought nothing and judged nothing.
It waits for his approval of the final prompt and the spend.** Everything about it is in
[`experiment-006.md`](experiment-006.md).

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

## Known limits of the measures

- One AI judge makes every grade. It is steady with itself; nobody has yet checked it against
  a person's grades on these questions.
- "Useful passages" is nearly full at about 23 cards, so it hardly separates good long lists.
- The two grades of a whole list (variety, usefulness as a whole) are mostly 3 of 4, so they
  separate little.

## Deferred

- **Relevance and priority as separate scores.** Compare one score (as now), two scores from one answer
  (how relevant a passage is; how much it adds to this selection), and possibly an ordered selection made by
  the model. Needed before any prompt that scores priority could feed the relevance percentage readers see. Why:
  [`experiment-006.md`](experiment-006.md), "Relevance and priority are different things".
- Citation-directed retrieval (#728), HyDE changes, other models. None starts before Experiment 006
  is read.
