"""The run of a comparison: every model's list for every question, from the saved answers.

A question enters only when every model answered it, so all are read on the same questions. The
others are named in the manifest with who failed, and the report counts them against that model.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from app.rag.steps.types import RankedChunk

from theoeval.artifacts import ArtifactError, RunDir
from theoeval.final_selection import build as runs
from theoeval.final_selection.arms import COHERE
from theoeval.final_selection.freeze import Frozen
from theoeval.model_comparison.answers import Item, Saved, Store, archived, items, ranking
from theoeval.model_comparison.spec import Entry, Plan, suite_of
from theoeval.records import ModelSnapshot


def _said(a: Saved, tries: Sequence[Saved]) -> dict[str, Any]:
    return {"seconds": a.seconds, "input_tokens": a.prompt_tokens or 0, "output_tokens": a.output_tokens or 0, "cost_usd": a.cost_usd,
            "model": a.model, "effort": a.reasoning, "try_no": a.try_no, "draw": a.draw,
            "refused_tries": [t.problem for t in tries if not t.valid]}


async def ranked_by(plan: Plan, e: Entry, case_id: str, tries: Sequence[Saved], draw: int = 0) -> tuple[list[RankedChunk], dict[str, Any]] | None:
    """One model's ranking of one question and what its answer took, or None without an answer."""
    f, prompt = plan.cards(case_id, draw), plan.spec.prompt_of(e)
    if e.saved_answers:
        a = await archived(e, case_id, prompt, f, plan.home)
        return await ranking(f, prompt, a.text), {
            "seconds": a.seconds, "input_tokens": a.input_tokens, "output_tokens": a.output_tokens, "cost_usd": a.cost_usd,
            "model": a.model, "effort": a.effort, "try_no": a.try_no, "draw": 0, "refused_tries": []}
    good = next((t for t in tries if t.valid), None)
    return None if good is None else (await ranking(f, prompt, good.text), _said(good, tries))


async def build(plan: Plan, run_id: str) -> RunDir:
    """Write run ``run_id``. Asks nothing."""
    if not run_id.startswith(f"{plan.spec.experiment}-"):
        raise ArtifactError(f"name the run {plan.spec.experiment}-...: its judging is found by that name")
    by: dict[tuple[str, str], Item] = {(i.case_id, i.entry.key): i for i in await items(plan, Store(plan.spec.experiment, plan.home))
                                       if i.draw == 0}
    ready: dict[str, Any] = {}
    left_out: dict[str, list[str]] = {}
    for c in plan.case_ids:
        got = {e.key: await ranked_by(plan, e, c, by[c, e.key].tries if (c, e.key) in by else ()) for e in plan.spec.models}
        if without := [k for k, v in got.items() if v is None]:
            left_out[c] = without
        else:
            ready[c] = ({COHERE: runs.cohere_ranking(plan.frozen[c])} | {k: v[0] for k, v in got.items() if v},
                        {k: v[1] for k, v in got.items() if v})
    if not ready:
        who = sorted({k for ks in left_out.values() for k in ks})
        raise ArtifactError(f"no question has an answer from every model; missing: {', '.join(who)}. Ask first, or leave a "
                            "model out with --models")

    async def rankings(f: Frozen) -> Any:
        return ready[f.case_id]

    return await runs.build_run(
        run_id, suite_of(plan.spec, plan.case_ids), [plan.frozen[c] for c in ready], home=plan.home, rankings=rankings, uncut=True,
        design=plan.design(), note=plan.spec.title,
        models={e.key: ModelSnapshot(provider=e.provider, model=e.model, settings={"reasoning": e.reasoning, **e.params})
                for e in plan.spec.models},
        scope={"candidates": plan.spec.candidates, "comparison": plan.resolved(), "fingerprint": plan.fingerprint,
               "left_out": left_out})
