"""Paired bootstrap intervals over questions or question families (#692).

Plan: "For finalists use paired differences over identical cases, 95% bootstrap intervals
resampling whole questions or related families, keeping repetitions together. Report sample
sizes, win/tie/loss ... Mark inconclusive differences as such."

Inputs are per-case values for two arms, each already averaged over its repetitions (so
repetitions stay together). Only cases both arms scored are paired; the rest are reported,
never imputed. Resampling draws whole families with replacement (a family keeps related
paraphrases together); with no family map each case is its own family. The generator is
seeded, so an interval reproduces exactly.
"""

from __future__ import annotations

import math
import random
from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from statistics import mean
from typing import Any

BOOTSTRAP_VERSION = "paired-bootstrap-v1"
# Draws per interval wherever a stored or shown interval is computed, so the two agree.
BOOTSTRAP_ITERATIONS = 5000

# A figure's uncertainty when none is worked out (G15): every figure carries one or this.
NOT_ESTIMATED = {"kind": "none", "interval": None, "level": None,
                 "note": "No range is worked out for this figure: it is a count, a share of counts or a summary "
                         "of what was recorded, not an average over questions."}

MAX_CONTRIBUTING = 200


# Every figure says how uncertain it is (G15). Means over questions carry a seeded bootstrap
# interval resampling whole question families; anything else says that none was estimated.
def fig(value: Any, key: str, *, scope: str, version: str, numerator: Any = None, denominator: Any = None,
        exclusions: Sequence[str] = (), contributing: Iterable[str] = (), unit: str | None = None,
        uncertainty: dict[str, Any] | None = None) -> dict[str, Any]:
    ids = list(dict.fromkeys(contributing))
    return {"value": value, "key": key, "numerator": numerator, "denominator": denominator, "scope": scope,
            "version": version, "exclusions": list(exclusions), "contributing": ids[:MAX_CONTRIBUTING],
            "n_contributing": len(ids), "unit": unit, "uncertainty": uncertainty or NOT_ESTIMATED}


@dataclass(frozen=True)
class PairedResult:
    baseline: str
    candidate: str
    n_cases: int
    n_families: int
    unpaired: tuple[str, ...]
    mean_diff: float | None          # candidate - baseline
    interval: tuple[float, float] | None
    level: float
    iterations: int
    seed: int
    wins: int
    ties: int
    losses: int
    tie_margin: float
    verdict: str                      # "candidate better", "baseline better", "inconclusive", "no data"
    version: str = BOOTSTRAP_VERSION


def _percentile(sorted_vals: list[float], q: float) -> float:
    """Linear interpolation between closest ranks (numpy's default)."""
    if len(sorted_vals) == 1:
        return sorted_vals[0]
    pos = q * (len(sorted_vals) - 1)
    lo = int(pos)
    hi = min(lo + 1, len(sorted_vals) - 1)
    return sorted_vals[lo] + (sorted_vals[hi] - sorted_vals[lo]) * (pos - lo)


def paired_bootstrap(
    baseline: Mapping[str, float | None], candidate: Mapping[str, float | None], *,
    families: Mapping[str, str] | None = None, baseline_name: str = "baseline", candidate_name: str = "candidate",
    iterations: int = 10_000, level: float = 0.95, seed: int = 0, tie_margin: float = 0.5,
) -> PairedResult:
    cases = sorted(c for c in set(baseline) | set(candidate)
                   if baseline.get(c) is not None and candidate.get(c) is not None)
    unpaired = tuple(sorted((set(baseline) | set(candidate)) - set(cases)))
    diffs = {c: float(candidate[c]) - float(baseline[c]) for c in cases}  # type: ignore[arg-type]
    fam_of = {c: (families or {}).get(c, c) for c in cases}
    groups: dict[str, list[float]] = defaultdict(list)
    for c in cases:
        groups[fam_of[c]].append(diffs[c])
    wins = sum(d > tie_margin for d in diffs.values())
    losses = sum(d < -tie_margin for d in diffs.values())
    base = dict(baseline=baseline_name, candidate=candidate_name, n_cases=len(cases), n_families=len(groups),
                unpaired=unpaired, level=level, iterations=iterations, seed=seed, wins=wins,
                ties=len(cases) - wins - losses, losses=losses, tie_margin=tie_margin)
    if not cases:
        return PairedResult(mean_diff=None, interval=None, verdict="no data", **base)
    observed = mean(diffs.values())
    if len(groups) < 2:
        return PairedResult(mean_diff=observed, interval=None, verdict="inconclusive", **base)
    rng = random.Random(seed)
    keys = sorted(groups)
    # Each family's sum as a whole number of 1/scale (a float's denominator is a power of two,
    # so the largest one holds them all). Dividing two ints rounds once, so every draw's mean
    # is exactly what statistics.mean gives, without its fraction arithmetic on every value.
    ratios = {k: [d.as_integer_ratio() for d in groups[k]] for k in keys}
    scale = max(den for rs in ratios.values() for _num, den in rs)
    sums = [(sum(num * (scale // den) for num, den in ratios[k]), len(ratios[k])) for k in keys]
    stats = []
    for _ in range(iterations):
        drawn = [sums[rng.randrange(len(sums))] for _k in keys]
        stats.append(sum(t for t, _n in drawn) / (scale * sum(n for _t, n in drawn)))
    stats.sort()
    lo, hi = _percentile(stats, (1 - level) / 2), _percentile(stats, 1 - (1 - level) / 2)
    # "Better" only when the whole interval clears the tie margin; "tie" when it lies inside it.
    if lo > tie_margin:
        verdict = "candidate better"
    elif hi < -tie_margin:
        verdict = "baseline better"
    elif -tie_margin <= lo and hi <= tie_margin:
        verdict = "tie"
    else:
        verdict = "inconclusive"
    return PairedResult(mean_diff=observed, interval=(lo, hi), verdict=verdict, **base)


def mean_interval(
    values: Mapping[str, float | None], *, families: Mapping[str, str] | None = None, iterations: int = 2000,
    level: float = 0.95, seed: int = 0,
) -> tuple[float, float] | None:
    """A seeded bootstrap interval for one arm's mean over questions, resampling whole question
    families, as ``paired_bootstrap`` does for a difference. None with fewer than two families
    (one family cannot give an interval). Questions with no value are left out."""
    cases = sorted(c for c, v in values.items() if v is not None)
    groups: dict[str, list[float]] = defaultdict(list)
    for c in cases:
        groups[(families or {}).get(c, c)].append(float(values[c]))  # type: ignore[arg-type]
    if len(groups) < 2:
        return None
    rng = random.Random(seed)
    keys = sorted(groups)
    sums = {k: (math.fsum(groups[k]), len(groups[k])) for k in keys}
    stats = []
    for _ in range(iterations):
        drawn = [sums[keys[rng.randrange(len(keys))]] for _k in keys]
        stats.append(math.fsum(s for s, _n in drawn) / sum(n for _s, n in drawn))
    stats.sort()
    return _percentile(stats, (1 - level) / 2), _percentile(stats, 1 - (1 - level) / 2)
