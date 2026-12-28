# The exhaustive mode: what is lost before the final results

A search narrows about 109,000 passages to a few dozen. A normal evaluation run records every
passage from the merge on. The exhaustive mode also keeps what was lost **earlier**, and lets a
sample of every stage's cuts be judged, so we can say how many strong passages each stage loses.

It is optional, changes nothing about the search, and buys nothing. After each search has
finished and been recorded, it asks the vector index and the database the same questions three
times deeper, with the vectors already bought (about 3 seconds a search, read-only). Results,
scores and timings are the same with it on or off.

## The stages

| Stage | A passage lost here |
|---|---|
| `beyond_depth_far` | ranked more than twice as deep as the search looks (50 per path today) |
| `beyond_depth_near` | ranked just below that depth |
| `below_threshold` | only in runs from before 28 Dec 2026: ranked within that depth, but under the 0.50 similarity floor the vector search then had |
| `fuse` | was found, but left out when the lists were merged |
| `collection_trim`, `cohere`, `seat_trim`, `listwise`, ... | was cut by that later stage |
| `displayed` | was shown: the yardstick |

## Using it

The first step costs money and the third uses the subscription: both need Carter's approval.

1. `... -m theoeval run --suite smoke-10 ... --paid --cap 10 --exhaustive --run-id RUN` (the usual paid
   run, plus `--exhaustive`; add it to `plan` too). An exhaustive run never reuses a normal run's
   saved searches, which hold no early discards.
2. `... -m theoeval.judge prepare-losses --source RUN --run RUN-losses` draws 8 passages per stage and
   question at random, and prints the judging forecast. Sends nothing. `--per-stage` changes the 8.
3. `... -m theoeval.judge judge --run RUN-losses --extra-usage-off-confirmed YYYY-MM-DD`, with the
   account named as in `trials.md`.
4. `... -m theoeval.judge loss-report --run RUN-losses` prints, for each stage, how many it cut and the
   strong passages (graded 3 or 4) it is estimated to lose per question, with a 95% interval.

The judge sees a question's whole sample shuffled together, with no sign of where each passage
came from. These grades stay in their own pool and never change a score.

## Reading the report

- The figures are estimates from a sample. When no strong passage is found, the report gives the
  largest share that result still allows, not zero.
- A strong passage lost is not always harm: it may repeat one that was shown.
- It looks three times as deep, not at the whole corpus. Word search finds only passages that
  share words with the question. `depth_probes.jsonl` in the run's folder says which lists ran out
  before the end.
