"""The judge's-pick reference: the strongest list the passage grades themselves can name.

It is a yardstick for room to improve, not a setup anyone could ship: it reads the
answers. It sorts the frozen candidates by grade, breaks ties by the Cohere score and then
by passage id, merges near-identical neighbours as every setup does, and shows up to the
question's matched count of passages graded 2 (supporting) or better, stopping where one
more would lower the passage points.

Two limits, stated wherever it appears. Its lead in passage points is true by
construction, because they are made from the same grades, so it says how much room there is and never that it is better. And it
knows nothing of how passages work together, so it is no ceiling for the judge's grades of
a whole list, or for the overall score that includes them.
"""

from __future__ import annotations

import dataclasses
from collections.abc import Mapping, Sequence

from app.rag.steps.types import RankedChunk

from theoeval.final_selection.arms import COHERE, D, NONE, Arm
from theoeval.final_selection.freeze import Frozen
from theoeval.final_selection.select import Selection, select

ORACLE = Arm(D, "D", "The judge's own pick (a yardstick)",
             "Not a real setup: the best-graded passages in the pool, chosen after grading, to show how much "
             "better a perfect choice could do.", COHERE, NONE)
USEFUL = 2


def oracle_ranking(frozen: Frozen, grades: Mapping[str, int]) -> list[RankedChunk]:
    if missing := set(frozen.pool) - set(grades):
        raise ValueError(f"{frozen.case_id}: {len(missing)} candidates have no grade; the reference needs them all")
    chunks = sorted(frozen.pool_chunks(), key=lambda c: (-grades[c.chunk_id], -c.reranker_score, c.chunk_id))
    n = len(chunks)
    # The score is only the order: the near-duplicate merge keeps the higher of a pair.
    return [dataclasses.replace(c, reranker_score=grades[c.chunk_id] + (n - i) / (n + 1),
                                include=grades[c.chunk_id] >= USEFUL, score_source="judge")
            for i, c in enumerate(chunks)]


async def oracle(frozen: Frozen, grades: Mapping[str, int], count: int) -> Selection:
    s = await select(frozen, ORACLE, oracle_ranking(frozen, grades), budget=count)
    # With nothing useful in the pool the last-resort minimum would still show something.
    useful = [c for c in s.shown if grades[c.chunk_id] >= USEFUL]
    _, length = best_points([grades[c.chunk_id] for c in useful], list(grades.values()), count)
    return dataclasses.replace(s, natural=[c for c in s.natural if grades[c.chunk_id] >= USEFUL], shown=useful[:length])


def best_points(ordered: Sequence[int], pool: Sequence[int], count: int) -> tuple[float, int]:
    """The most points the three passage measures can give any list of at most ``count`` of
    these grades, and the length that gives it. More cards raise yield and can lower
    precision, so the best length is searched, not assumed."""
    from theoeval.scoring import ORIGINAL, score_open

    best = (0.0, 0)
    for n in range(1, min(count, len(ordered)) + 1):
        c = score_open([(str(i), g) for i, g in enumerate(ordered[:n])], pool, ORIGINAL)
        if c.R is not None and c.base(ORIGINAL) > best[0] + 1e-9:
            best = (c.base(ORIGINAL), n)
    return best
