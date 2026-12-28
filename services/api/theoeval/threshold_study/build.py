"""An ordinary run of a few chosen cut-offs, so the judge can read those lists.

Each setup is one of a finished run's setups with another cut-off and nothing else changed. The
rankings come from that run; no model is asked. A list the judge has already graded keeps its
grade only when it is the same cards in the same order."""

from __future__ import annotations

import json
from collections.abc import Sequence
from dataclasses import replace
from pathlib import Path
from typing import Any

from app.config import settings

from theoeval.artifacts import ArtifactError, RunDir
from theoeval.final_selection import analysis
from theoeval.final_selection import build as runs
from theoeval.final_selection.arms import COHERE, Arm, declare
from theoeval.final_selection.freeze import Frozen
from theoeval.threshold_study.replay import ranking


def name(arm: str, cutoff: float) -> str:
    return f"{arm}-from-{round(100 * cutoff):02d}"


def parse(text: str) -> tuple[str, float]:
    """``setup@0.45``"""
    arm, _, cut = text.rpartition("@")
    try:
        cutoff = float(cut)
    except ValueError:
        cutoff = -1.0
    if not arm or not 0 <= cutoff <= 1:
        raise ArtifactError(f"write a setup and a cut-off from 0 to 1 as SETUP@0.45, not {text}")
    return arm, cutoff


async def build(source: str, run_id: str, wanted: Sequence[str], side_by_side: Sequence[str] = (), home: Path | None = None) -> RunDir:
    """Write ``run_id``: the setups ``wanted`` come from, as they were, and each at its new cut-off.
    Each new setup is compared with the same model at its old cut-off; those in ``side_by_side``
    are also put next to it for the judge."""
    ev = analysis._Evidence(source, home)
    manifest, design = ev.run.manifest(), ev.design
    asked = [parse(w) for w in wanted]
    if unknown := {a for a, _ in asked} - {a.arm_id for a in design.arms if a.ranking != COHERE}:
        raise ArtifactError(f"{source} has no setup {', '.join(sorted(unknown))} scored by a model")
    if extra := set(side_by_side) - set(wanted):
        raise ArtifactError(f"--side-by-side names setups that are not built: {', '.join(sorted(extra))}")
    keep = [a for a in design.arms if a.arm_id in {x for x, _ in asked} | {design.baseline}]
    own = {a.arm_id: a.policy.floor if a.policy.floor is not None else settings.listwise_include_floor for a in keep}
    new, comparisons = [], [(design.baseline, a.arm_id, f"{a.label} instead of {design.by_id[design.baseline].label}")
                            for a in keep if a.arm_id != design.baseline]
    for arm, cut in asked:
        old = design.by_id[arm]
        new.append(Arm(name(arm, cut), f"{old.letter}{round(100 * cut):02d}", f"{old.label}, shown from {cut:.2f}",
                       f"The same saved scores as \"{old.label}\". Passages need a score of {cut:.2f} to be shown, not {own[arm]:.2f}.",
                       old.ranking, replace(old.policy, floor=cut)))
        comparisons.append((arm, name(arm, cut), f"{old.label}: shown from {cut:.2f} instead of {own[arm]:.2f}"))
    pairs = [(a, name(a, c)) for a, c in map(parse, side_by_side)]
    ids = {name(a, c) for a, c in asked}
    if len(ids) < len(asked):
        raise ArtifactError("a setup is asked for twice")

    async def rankings(f: Frozen) -> tuple[dict[str, Any], dict[str, Any]]:
        side = ev.side[f.case_id]
        return ({COHERE: runs.cohere_ranking(f)} | {k: ranking(f, v) for k, v in side["rankings"].items() if k != COHERE}, side["answers"])

    experiment = run_id.split("-")[0]
    return await runs.build_run(
        run_id, manifest.suite, [ev.frozen_for(c) for c in sorted(ev.side)], home=home, rankings=rankings, uncut=True,
        design=declare(experiment, (*keep, *new), design.baseline, comparisons, pairs), models=manifest.models,
        note=f"The lists of {source} at other cut-offs",
        scope={"candidates": ev.candidates, "cutoffs": {"source": source, "setups": json.loads(json.dumps(asked))}})
