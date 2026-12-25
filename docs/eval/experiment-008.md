# Experiment 008: should each model have its own relevance threshold?

**Status, 25 Dec 2026: done. No API money was spent. Production is unchanged. Recommendation: keep 0.30 for every model.**

Dashboard: [thresholds, all four models](http://lenovo:3100/runs/exp007-stage-2/thresholds) ·
[GPT-6 Luna's judged lists](http://lenovo:3100/runs/exp008-luna-cutoffs/selection). Method: [`threshold-study.md`](threshold-study.md).

## In short

- **GPT-6 Luna's shortfall is in how it orders passages, not in the threshold.** At 0.30 it trails Terra by 3.1 points of 75. Give each
  model its own best threshold and the gap is 3.5. Give Luna the ideal threshold for every single question, which nobody could do in
  practice, and it still scores 59.8 against Terra's 61.8 at 0.30.
- **The passages Luna rejects are mostly not a loss.** It scores 896 candidates under 0.30 on these 28 questions. With no threshold at all, about 735 would
  still be kept out by the site's limits. The 161 that would come back are mostly poor: none exceptional, 5 strong, 34 supporting and 122 weak.
- **Lowering Luna's threshold makes its lists worse.** At 0.10, −1.3 of 100 (−2.1 to −0.6). It lets in mostly weak cards.
- **Raising it is unproven.** At 0.45 the score rises by 0.7 (0.2 to 1.2), but that is on the questions 0.45 was picked on, the estimate for
  other questions does not exclude zero, and the judge comparing lists side by side leaned to the longer 0.30 list, 10 to 6.
- **No model needs a threshold of its own.** Anything from 0.44 to 0.48 is within a quarter point of the best for all four.

## What was done

Experiment 007's saved answers from four models on 28 open questions (2,217 graded candidates) were replayed at every threshold from 0.00 to
0.95. Then the judge read Luna's lists at 0.45 and 0.10 whole, and compared 0.45 with 0.30 side by side: 94 requests, 2.1 million subscription tokens.
Only Luna's lists were judged, to spare the weekly allowance; it is the model in question.

## Results

| | Production | GPT-6 Luna | Haiku | Terra |
|---|---|---|---|---|
| Points at 0.30 (of 75) | 59.2 | 58.6 | 57.7 | 61.8 |
| Best threshold, points there | 0.57, 59.9 | 0.45, 59.3 | 0.43, 58.4 | 0.55, 62.8 |
| Just as good (within 0.25) | 0.44–0.60 | 0.36–0.48 | 0.36–0.50 | 0.44–0.75 |
| Gain on questions it was not chosen on | +0.5 (0.1 to 1.0) | +0.3 (−0.5 to 0.9) | +0.5 (0.1 to 0.8) | +0.9 (0.5 to 1.4) |
| Ideal threshold for each question | 60.6 | 59.8 | 58.9 | 63.2 |
| Strong passages scored above weaker ones | 92.3% | 91.5% | 91.3% | 95.6% |

A perfect ordering of the same candidates under the same rules would score 65.5.

**What a score means.** The same number does not mean the same thing from each model. Luna's scale runs low:

| Middle score for a passage graded | 4 | 3 | 2 | 1 | 0 |
|---|---|---|---|---|---|
| Production | 0.92 | 0.78 | 0.55 | 0.30 | 0.05 |
| GPT-6 Luna | 0.85 | 0.66 | 0.36 | 0.12 | 0.00 |
| Haiku | 0.75 | 0.55 | 0.40 | 0.20 | 0.05 |
| Terra | 0.96 | 0.85 | 0.55 | 0.16 | 0.00 |

Of the passages scored 0.30 to 0.39, the share worth reading is 73% for Luna, 65% for Haiku, 51% for Terra and 39% for production. So Luna is stricter, yet its
list hardly suffers, because each collection's places are filled from the top.

Readers see the score as a percentage. If Luna replaced production's model with nothing else changed, the usual supporting passage would show about 36% instead of
55%, and the usual strong one 66% instead of 78%. The passages would be no worse, but would look it.

**What a lower threshold adds** (Luna): from 0.35 to 0.30, 30 cards, 63% worth reading. From 0.15 to 0.10, 33 cards, 15% worth reading. From 0.05 to 0, 66 cards, 2%.

**Why the good ones are missing** (at 0.30, counted once each):

| | Offered | Shown | Threshold | A weaker passage ranked above | The site's limits | Merged with a near-copy |
|---|---|---|---|---|---|---|
| Luna, exceptional | 210 | 131 | 0 | 41 | 33 | 5 |
| Terra, exceptional | 210 | 147 | 0 | 17 | 42 | 4 |
| Luna, strong | 544 | 211 | 5 | 49 | 256 | 23 |
| Terra, strong | 544 | 222 | 0 | 16 | 285 | 21 |

**Luna's lists read whole by the judge** (28 questions):

| Threshold | Overall (of 100) | Against 0.30 | Cards | Weak | Supporting | Strong | Exceptional | Collections |
|---|---|---|---|---|---|---|---|---|
| 0.10 | 75.6 | −1.3 (−2.1 to −0.6) | 22.1 | 3.1 | 6.6 | 7.7 | 4.7 | 8.1 |
| 0.30 | 76.9 | | 19.3 | 1.5 | 5.5 | 7.5 | 4.7 | 7.3 |
| 0.45 | 77.6 | +0.7 (0.2 to 1.2) | 16.6 | 0.6 | 4.2 | 7.2 | 4.6 | 7.3 |

Side by side, 0.30 was preferred on 10 questions, 0.45 on 6, 6 were ties and 6 lists were the same. That is no clear result, but its reasons are informative:
the lists open with the same cards (from 2 to 22 of them), and the judge usually found something new in the extra ones (a Gospel text on the death penalty, Hilton on
confession). Our score counts such a card as a loss of precision. **The two measures disagree about cards scored 0.30 to 0.45**, so the numbers here do not justify removing them.

## Recommendation

| Model | Threshold | Why |
|---|---|---|
| Production | keep 0.30 | a higher one might gain about 0.5 (0.1 to 1.0); not checked on whole lists |
| GPT-6 Luna | keep 0.30 | lower is worse; the judge does not back higher |
| Haiku | keep 0.30 | the same: about 0.5 (0.1 to 0.8), not checked |
| Terra | keep 0.30 | would gain most (+0.9) from about 0.45; worth judging only if Terra is ever adopted |

For Experiment 009 the threshold stays at 0.30, and every prompt is also compared without any threshold.

## Limits

One quota (three per collection) with every collection on; searches of one to three collections could behave differently. The prompt itself names 0.30 as the
eligibility boundary, so models aim at it: a threshold moved in code alone no longer matches the instructions. The questions are the ones used throughout
Experiments 006 and 007. One AI judge made all the grades.
