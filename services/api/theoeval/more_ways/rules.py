"""What decides each step. Committed before anything was bought.

"Luck" is how often chance alone would lean this far or further, either way, tossing each question's sign.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from statistics import mean
from typing import Any

from theoeval.final_selection.weights import paired
from theoeval.two_calls.confirm import by_question, sign_flip

LUCK = 0.10
MEMORY, LISTED, TERRA = "luna-from-memory", "luna-with-the-list", "terra-from-memory"
BETTER = "terra-second-prompt"  # Terra again, told what the library holds; not part of the comparison
OPTIONS = (MEMORY, LISTED, TERRA)  # cheapest first


def namer(found: Mapping[str, Mapping[str, int]]) -> dict[str, Any]:
    """Who names passages. ``found``: option -> question -> strong or exceptional passages it named that today's
    reranker never read. The cheapest stands unless a dearer one finds more than whoever stands, beyond luck."""
    stands, steps = OPTIONS[0], []
    for option in OPTIONS[1:]:
        if set(found[option]) != set(found[stands]):
            raise ValueError("the options were not asked the same questions")
        diff = [found[option][q] - found[stands][q] for q in sorted(found[option])]
        step = {"dearer": option, "against": stands, "more": sum(diff), "luck": sign_flip(diff)}
        step["takes over"] = step["more"] > 0 and step["luck"] < LUCK
        steps.append(step)
        stands = option if step["takes over"] else stands
    return {"namer": stands, "steps": steps}


def moves_on(exceptional: Sequence[int], good: Sequence[int]) -> dict[str, Any]:
    """Whether an idea goes to the list comparison. Per question, the idea less today, of the passages that reach the
    first ranking call: exceptional ones, and strong and exceptional ones together."""
    luck = sign_flip(exceptional)
    checks = {"more exceptional passages reach the ranking, with less than a 1 in 10 chance of luck": sum(exceptional) > 0 and luck < LUCK,
              "strong and exceptional passages together do not drop": sum(good) >= 0}
    return {"moves on": all(checks.values()), "checks": checks, "exceptional": sum(exceptional), "luck": luck, "good": sum(good)}


def recommend(results: Mapping[str, str], points: Mapping[str, float], family: Mapping[str, str], idea: str, today: str) -> dict[str, Any]:
    """Whether to recommend an idea. ``results``: search -> the judge's choice; a question's searches count once together.
    ``points``: the idea's list less today's, on the nine-collection searches."""
    scores = by_question(results, idea, today)
    lean, luck = mean(scores.values()), sign_flip(list(scores.values()))
    span = paired(points, family)["ranges"][0]
    checks = {"the judge prefers its lists, with less than a 1 in 10 chance of luck": lean > 0 and luck < LUCK,
              "the points' 95% range is not wholly below zero": span is None or span[1] >= 0}
    return {"recommend": all(checks.values()), "checks": checks, "lean": lean, "luck": luck, "questions": len(scores), "points_range": span}
