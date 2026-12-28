"""Setups that answered every question several times, read on all their answers together.

One answer says little: chance moves it by about as much as a better prompt might. So each question
counts once, as the average of its answers. Three readings keep a mere shift in scores from passing
for better judgement: the order of the candidates before any cut-off, the list at today's cut-off,
and the list at a cut-off that lets as many candidates through as the baseline does at today's.
Everything comes from passage grades already held; a whole list is judged elsewhere.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import replace
from pathlib import Path
from statistics import mean
from typing import Any

from theoeval.artifacts import ArtifactError, RunDir
from theoeval.final_selection import analysis
from theoeval.final_selection.freeze import Frozen
from theoeval.final_selection.select import select
from theoeval.final_selection.weights import paired
from theoeval.threshold_study.behaviour import ndcg, ordered
from theoeval.threshold_study.replay import ranking
from theoeval.threshold_study.study import repeats

NOW = 0.30
Scores = Mapping[str, float]
READ = {"ordering": "pairs in the right order, %", "top5": "first five, of 100", "top5_exceptional": "exceptional in the first five",
        "points": "points at 0.30, of 75", "matched": "points at the matched cut-off", "exceptional": "exceptional shown at 0.30",
        "length": "cards shown at 0.30", "over": "candidates at 0.30 or more"}


def averaged(answers: Sequence[Scores]) -> dict[str, float]:
    return {i: mean(a[i] for a in answers) for i in answers[0]}


def matching(baseline: Sequence[Scores], other: Sequence[Scores]) -> float:
    """The cut-off at which ``other``'s answers let through as many candidates as ``baseline``'s
    do at today's, over all of them together. The strictest one when several do equally well."""
    want = sum(s >= NOW for a in baseline for s in a.values())
    pool = [s for a in other for s in a.values()]
    return min((round(i / 100, 2) for i in range(1, 100)), key=lambda t: (abs(sum(s >= t for s in pool) - want), -t))


async def shown(frozen: Frozen, arm: Any, scores: Scores, cutoff: float) -> list[str]:
    ranked = ranking(frozen, [(i, s, s >= cutoff) for i, s in sorted(scores.items(), key=lambda x: -x[1])])
    got = await select(frozen, replace(arm, policy=replace(arm.policy, floor=cutoff)), ranked, budget=None)
    return [c.chunk_id for c in got.shown]


async def read(run_id: str, home: Path | None = None, extra: Mapping[str, Sequence[str]] | None = None) -> dict[str, Any]:
    """Every setup of ``run_id``, and every setup's answers averaged into one before any rule.

    ``extra`` averages the same-numbered answers of several setups: name -> the setups."""
    run = RunDir.open(run_id, home)
    ev = analysis._Evidence(run_id, home)
    base = ev.design.baseline
    cases = [c for c in sorted(ev.side) if ev.cases[c].profile == "open" and len(ev.grades.get(c, {})) == len(ev.side[c]["pool"])]
    held = await repeats(run, home, {a.arm_id: a for a in ev.design.arms}, dict.fromkeys(cases))
    draws = {k: sorted(v) for k, v in held.items()}
    if base not in held:
        raise ArtifactError(f"{run_id}: the baseline {base} has no answers of its own to read")
    # A question some answer is missing from is left out for every setup, so all are read on the same ones.
    asked = cases
    cases = [c for c in asked if all(c in x for v in held.values() for x in v.values())]
    if not cases:
        raise ArtifactError(f"{run_id}: no question has every answer")
    answers: dict[str, dict[str, list[dict[str, float]]]] = {
        k: {c: [{p.chunk_id: p.reranker_score for p in held[k][d][c]} for d in draws[k]] for c in cases} for k in held}
    arm = {k: ev.design.by_id[k] for k in held}
    for k in list(held):
        answers[f"{k}, averaged"] = {c: [averaged(a)] for c, a in answers[k].items()}
        arm[f"{k}, averaged"] = arm[k]
    for name, parts in (extra or {}).items():
        answers[name] = {c: [averaged(x) for x in zip(*(answers[p][c] for p in parts), strict=True)] for c in cases}
        arm[name] = arm[parts[0]]
    level = [a for c in cases for a in answers[base][c]]
    cut = {k: NOW if k == base else matching(level * (len(x[cases[0]]) or 1), [a for c in cases for a in x[c]] * len(draws[base]))
           for k, x in answers.items()}
    out: dict[str, dict[str, dict[str, float]]] = {}
    each: dict[str, dict[str, list[float]]] = {}
    for k, x in answers.items():
        out[k], each[k] = {}, {}
        for c in cases:
            g, rows = ev.grades[c], []
            for a in x[c]:
                now = analysis.measures(await shown(ev.frozen_for(c), arm[k], a, NOW), g, count=None)
                same = now if cut[k] == NOW else analysis.measures(await shown(ev.frozen_for(c), arm[k], a, cut[k]), g, count=None)
                assert now and same
                rows.append({"ordering": ordered(a, g), "top5": ndcg(a, g, 5),
                             "top5_exceptional": sum(g[i] == 4 for i in sorted(a, key=lambda i: -a[i])[:5]),
                             "points": now["base"], "matched": same["base"], "exceptional": now["exceptional"], "length": now["length"],
                             "over": sum(s >= NOW for s in a.values())})
            out[k][c] = {m: mean(float(r[m] or 0) for r in rows) for m in READ}
            each[k][c] = [float(r["points"] or 0) for r in rows]
    families = {c: ev.cases[c].family_id or c for c in cases}
    return {"run_id": run_id, "baseline": base, "questions": len(cases), "left_out": sorted(set(asked) - set(cases)), "cutoff": cut,
            "setups": {k: {m: mean(x[c][m] for c in cases) for m in READ} for k, x in out.items()},
            "change": {k: {m: _change({c: x[c][m] - out[base][c][m] for c in cases}, families) for m in READ} for k, x in out.items() if k != base},
            "by_answer": {k: [mean(v[c][n] for c in cases) for n in range(len(v[cases[0]]))] for k, v in each.items()},
            "swing": {k: mean(max(v) - min(v) for v in x.values()) for k, x in each.items()},
            "each": {k: x for k, x in out.items()}}


async def build(source: str, run_id: str, setup: str, answers: int = 2, home: Path | None = None) -> RunDir:
    """Write ``run_id`` for the judge: ``source``'s setups as they were, and ``setup`` with its first
    ``answers`` answers averaged into one before any rule. No model is asked."""
    from theoeval.final_selection import build as runs
    from theoeval.final_selection.arms import COHERE, Arm, declare

    run = RunDir.open(source, home)
    ev, manifest = analysis._Evidence(source, home), run.manifest()
    if setup not in ev.design.by_id:
        raise ArtifactError(f"{source} has no setup {setup}")
    old, name = ev.design.by_id[setup], f"{setup}-average-of-{answers}"
    held = (await repeats(run, home, {setup: old}, dict.fromkeys(ev.side))).get(setup, {})
    if len(draws := sorted(held)[:answers]) < answers or any(set(held[d]) != set(ev.side) for d in draws):
        raise ArtifactError(f"{source}: {setup} does not have {answers} answers to every question")

    async def rankings(f: Frozen) -> tuple[dict[str, Any], dict[str, Any]]:
        side = ev.side[f.case_id]
        mixed = averaged([{p.chunk_id: p.reranker_score for p in held[d][f.case_id]} for d in draws])
        rows = [(i, s, s >= NOW) for i, s in sorted(mixed.items(), key=lambda x: -x[1])]
        return ({COHERE: runs.cohere_ranking(f), name: ranking(f, rows)}
                | {k: ranking(f, v) for k, v in side["rankings"].items() if k != COHERE}, side["answers"])

    arm = Arm(name, f"{old.letter}{answers}", f"{old.label}, {answers} answers averaged",
              f"\"{old.label}\" asked {answers} times with the cards laid out differently, each passage's scores averaged.", name, old.policy)
    base = ev.design.baseline
    pairs = [(base, a.arm_id, f"{a.label} instead of {ev.design.by_id[base].label}") for a in (*ev.design.arms, arm) if a.arm_id != base]
    return await runs.build_run(
        run_id, manifest.suite, [ev.frozen_for(c) for c in sorted(ev.side)], home=home, rankings=rankings, uncut=True,
        design=declare(run_id.split("-")[0], (*ev.design.arms, arm), base, pairs, []),
        models=manifest.models, note=f"{source}, and {setup} averaged over {answers} answers",
        scope={"candidates": ev.candidates, "averaged": {"source": source, "setup": setup, "answers": answers}})


def _change(by_case: Mapping[str, float], families: Mapping[str, str]) -> dict[str, Any]:
    got = paired(dict(by_case), families)
    return {"mean": got["mean"], "interval": got["ranges"][0], "better": sum(v > 1e-9 for v in by_case.values()),
            "worse": sum(v < -1e-9 for v in by_case.values())}


def text(d: Mapping[str, Any]) -> str:
    out = [f"{d['run_id']}: {d['questions']} questions, each the average of its answers; changes are against {d['baseline']}"
           + (f"; left out, an answer is missing: {', '.join(d['left_out'])}" if d["left_out"] else "")]
    for k, x in d["setups"].items():
        out.append(f"\n{k}  (matched cut-off {d['cutoff'][k]:.2f}; points by answer {', '.join(f'{p:.1f}' for p in d['by_answer'][k])}; "
                   f"swing between answers {d['swing'][k]:.1f})")
        for m, words in READ.items():
            c = d["change"].get(k, {}).get(m)
            span = f"{c['interval'][0]:+.2f} to {c['interval'][1]:+.2f}" if c and c["interval"] else "no range"
            out.append(f"  {words:34}{x[m]:7.2f}" + (f"  {c['mean']:+6.2f} ({span}), {c['better']} better {c['worse']} worse" if c else ""))
    return "\n".join(out)


__all__ = ["averaged", "build", "matching", "read", "text"]
