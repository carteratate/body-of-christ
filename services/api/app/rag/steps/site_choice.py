"""How many passages a search shows, when the reader did not ask for a number.

The reader picks collections; the site picks the amount (Carter, 26 Dec 2026: the
3/4/5/10 selector is gone). One list, best first, across every selected collection,
instead of the same number from each:

1. Up to `MAX_PASSAGES` passages the ranking model scored `STRONG_SCORE` or higher.
2. Fewer than `MIN_PASSAGES` of those: the best that passed the reranker's own floor
   (`include`), up to `MIN_PASSAGES`.
3. A selected collection still missing gets its best passage that passed that floor. In
   a full list it takes the place of the lowest passage of a collection shown more than
   once, so no selected collection vanishes while it has something fit to show.

There is no limit per work or per collection. The numbers come from replaying the saved
rankings and grades of Experiments 006 and 010 (docs/eval/site-choice.md); they were
chosen on those same questions, so a later experiment should confirm them.
"""
from __future__ import annotations

from collections import Counter

from app.rag.steps.types import RankedChunk

MAX_PASSAGES = 20
MIN_PASSAGES = 5
STRONG_SCORE = 0.60
# Scores that are not the ranking model's: what a passage keeps when that model fails.
_OTHER_SCALES = frozenset({"cohere", "rrf", "rrf_fallback"})


def _strong(chunk: RankedChunk) -> bool:
    # The cut-off is on the ranking model's scale. When that model failed, passages carry
    # Cohere or RRF scores, which mean something else: `include` alone decides then.
    return chunk.score_source in _OTHER_SCALES or chunk.reranker_score >= STRONG_SCORE


def run(deduped: list[RankedChunk], collections: list[str]) -> list[RankedChunk]:
    """`deduped` is the ranked list after near-duplicates were merged: only passages that
    passed the reranker's floor, best first. The result is best first too."""
    chosen = [c for c in deduped if _strong(c)][:MAX_PASSAGES]
    if len(chosen) < MIN_PASSAGES:
        chosen = deduped[:MIN_PASSAGES]

    counts = Counter(c.collection for c in chosen)
    missing = [
        best for col in dict.fromkeys(collections) if not counts[col]
        if (best := next((c for c in deduped if c.collection == col), None)) is not None
    ]
    kept = list(chosen)
    for i in range(len(kept) - 1, -1, -1):
        if len(kept) + len(missing) <= MAX_PASSAGES:
            break
        if counts[kept[i].collection] > 1:
            counts[kept[i].collection] -= 1
            del kept[i]
    if not missing:
        return kept
    return sorted(kept + missing, key=lambda c: c.reranker_score, reverse=True)
