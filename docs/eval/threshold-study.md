# Studying the relevance threshold

How to see what another relevance threshold would do, for any finished final-selection or model-comparison run. The threshold is the
score a passage needs to be shown (`listwise_include_floor`, 0.30 today). The code is `services/api/theoeval/threshold_study/`.
First use: [`experiment-008.md`](experiment-008.md).

Everything is replayed from saved scores: no model is asked and nothing is bought. Only the threshold moves. The site's limits per
collection and per work, the merging of near-copies and the score that keeps a collection its one card (0.25) stay as they are.

Run from `services/api`, with `M` for `.venv/bin/python -m theoeval.threshold_study`.

| To | Run |
|---|---|
| Replay a run at every threshold from 0.00 to 0.95 and open it in the dashboard | `M study --run RUN`, then the run's **Thresholds** tab |
| Have the judge read whole lists at a few thresholds | `M build --run RUN --as expNNN-NAME SETUP@0.45 SETUP@0.10 --side-by-side SETUP@0.45`, then the usual `final_selection judge-plan`, `judge judge`, `final_selection analyse` |
| See how two models order the same candidates, whatever the threshold | `M behaviour --run RUN --first SETUP --second SETUP` |

`study` stops if replaying the run's own threshold does not give the run's own lists.

**What to trust.**

- *Points from the passages* (out of 75) come from the passages' grades. The other 25 points grade the list as a whole. Such a grade is
  never carried to a different list, so the study leaves those points out.
- The points favour short lists: dropping a middling card raises precision whether or not a reader wanted that card. Before
  changing a threshold, have the judge read the lists.
- The best threshold on a set of questions flatters itself on that set. Read *gain on questions it was not chosen on* and the *just as good* range.
