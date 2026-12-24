"""The study of 24 Dec 2026, run after the development-30 results were read: setup C5, other
weights, what the lists are made of, and how the score behaves. All of it is exploratory.

Reads a built and judged run that holds C5 and writes ``derived/final_selection/follow_up.json``
beside that run's own analysis. It sends nothing and changes no grade, score or earlier run."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from theoeval.artifacts import ArtifactError, RunDir, atomic_write_text
from theoeval.final_selection import analysis, guarantee, lists, score_study, weights
from theoeval.final_selection.arms import B, C4, C5, COMPARISONS, FOLLOW_UP_COMPARISONS

NAME = "follow_up"


async def write(run_id: str, home: Path | None = None) -> dict[str, Any]:
    ev = analysis._Evidence(run_id, home)
    if missing := {B, C4, C5} - set(ev.arms):
        raise ArtifactError(f"{run_id} has no {', '.join(sorted(missing))}: build it with --follow-up")
    questions = [await analysis.question(ev, c) for c in sorted(ev.side)]
    rows = [q for q in questions if q["profile"] == "open" and q["complete"]]
    if not rows:
        raise ArtifactError(f"{run_id}: no question is fully graded yet")
    data = weights.rows(questions)
    frozen = {q["case_id"]: ev.frozen_for(q["case_id"]) for q in questions}
    pairs = [(a, b) for a, b, _ in (*COMPARISONS, *FOLLOW_UP_COMPARISONS) if {a, b} <= set(ev.arms)]
    out = {
        "run_id": run_id, "questions": len(rows), "arms": lists.labels(ev.arms),
        "guarantee": guarantee.study(questions), "weights": weights.robustness(data, ev.arms),
        "composition": lists.composition(questions, ev.arms, frozen),
        "fulfilment": lists.fulfilment(questions, ev.arms, frozen),
        "score": score_study.report(rows, data, ev.arms, B, pairs),
    }
    atomic_write_text(RunDir.open(run_id, home).path / "derived" / analysis.FOLDER / f"{NAME}.json",
                      json.dumps(out, ensure_ascii=False, sort_keys=True) + "\n")
    return out
