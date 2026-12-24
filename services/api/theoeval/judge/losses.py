"""What each narrowing stage lost, measured by judging a sample of its cuts.

Judging every discard of a search is out of reach (thousands per question), so
:func:`prepare_loss_sample` draws the same small number from each stage's cuts, question by
question, at random with a recorded seed. The strata, in the search's order:

- ``beyond_depth_far`` and ``beyond_depth_near``: never returned by any path at the depth the
  search used; near is within twice that depth (``theoeval.discards``, runs made with
  ``--exhaustive``);
- ``below_threshold``: within the search's depth, but under vector search's similarity floor;
- ``fuse``: returned by a path, left out by the merge (also only with ``--exhaustive``);
- each later stage by its own name, for the passages the run recorded (the rule of
  ``scoring_run.lost_at``: the stage that finally lost it);
- ``displayed``: what the search showed, judged in the same requests, as the yardstick.

All of a question's sample is judged together, shuffled, and nothing tells the judge where a
passage came from. The sample has its own pool, so it never changes a score.

:func:`write_loss_report` scales each stratum's strong share by how many it cut. The interval
resamples whole questions, so it holds both the sampling and the spread between questions.
"""

from __future__ import annotations

import json
import random
from collections import defaultdict
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from statistics import mean
from typing import Any

from theoeval.artifacts import APPEND_ONLY, RunDir, atomic_write_text
from theoeval.bootstrap import mean_interval
from theoeval.calibration.sources import EARLY_STAGES, TEXTS, Source, write_texts
from theoeval.discards import DepthProbe, DiscardedPassage
from theoeval.judge.captured import PLAN, create_judging_run
from theoeval.judge.jobs import plan_passage_jobs
from theoeval.judge.pools import Candidate, PoolStore, Provenance, build_pool
from theoeval.judge.queue import add_jobs
from theoeval.judge.splitting import Budget
from theoeval.records import Case, Judgment, Passage
from theoeval.scoring_run import lost_at, passage_grades, scorable

SAMPLE = "loss_sample.json"  # its presence keeps the run out of every scoring (cli_ops.frozen_pool_for)
DISPLAYED = "displayed"
FAR, NEAR, FLOOR, FUSE = EARLY = ("beyond_depth_far", "beyond_depth_near", "below_threshold", "fuse")
STRONG = 3

WHAT = {
    FAR: "ranked far below the search's depth", NEAR: "ranked just below the search's depth",
    FLOOR: "under the vector search's similarity floor", FUSE: "left out by the merge", "collection_trim": "over the reranker's size limit", "cohere": "cut by Cohere",
    "seat_trim": "not given a seat in the final rerank", "listwise": "not picked by the final rerank",
    "dedup": "a duplicate of another result", "source_cap": "too many from one source",
    "quota_cap": "over the results per collection", DISPLAYED: "shown to the reader",
}


class LossError(ValueError):
    pass


@dataclass
class LossSample:
    questions: int
    sampled: int
    jobs: int
    skipped: list[str] = field(default_factory=list)


def strata_of(src: Source, attempt_id: str, early: list[DiscardedPassage],
              probe: DepthProbe | None) -> dict[str, dict[str, Passage]]:
    """stratum -> the passages in it, in the search's order. The early strata are there only
    when the attempt's probe collected them; an absent stratum is unknown, not zero."""
    events = src.events.get(attempt_id, [])
    out: dict[str, dict[str, Passage]] = {}
    later: dict[str, dict[str, Passage]] = {}
    order: dict[str, int] = {}
    shown = {p.passage_id: p for p in src.displayed(attempt_id)}
    for pid, e in lost_at(events, attempt_id).items():
        order[e.stage] = max(order.get(e.stage, 0), e.stage_seq)
        # Eligibility cuts are hidden or retired passages: no reader may see them.
        if e.stage in EARLY_STAGES or e.stage == "eligibility" or pid not in src.passages:
            continue
        later.setdefault(e.stage, {})[pid] = src.passages[pid]
    if probe is not None and probe.collected and probe.k is not None:
        # At twice the search's depth the far part was never looked at: unknown, so left out.
        out = {name: {} for name in EARLY if name != FAR or (probe.depth or 0) > 2 * probe.k}
        reached = set(shown) | {pid for found in later.values() for pid in found}
        for d in early:
            pid = d.passage.passage_id
            if pid in reached:  # another way in (a citation, a guarantee) carried it further
                continue
            name = d.stage if d.stage != "beyond_depth" else NEAR if min(d.ranks.values()) <= 2 * probe.k else FAR
            out[name][pid] = d.passage
    out.update({s: later[s] for s in sorted(later, key=lambda s: order[s])})
    out[DISPLAYED] = shown
    return out


def _discards_of(run: RunDir, attempt_ids: set[str]) -> dict[str, list[DiscardedPassage]]:
    """The discards of these attempts, read line by line: a long run holds hundreds of thousands."""
    out: dict[str, list[DiscardedPassage]] = defaultdict(list)
    path = run.path / APPEND_ONLY[DiscardedPassage]
    if path.exists():
        with path.open(encoding="utf-8") as f:
            for line in f:
                if line.endswith("\n") and (raw := json.loads(line))["attempt_id"] in attempt_ids:
                    out[raw["attempt_id"]].append(DiscardedPassage.model_validate(raw, context={"stored": True}))
    return out


def prepare_loss_sample(source_run: str, *, run_id: str, home: Path | None, model: str, effort: str | None,
                        arm: str | None = None, per_stage: int = 8, seed: int = 0,
                        suite_cases: Mapping[str, Case] | None = None, budget: Budget = Budget(),
                        created_at: datetime | None = None) -> LossSample:
    """Plan the judging of a sample of ``source_run``'s cuts into the new run ``run_id``. Sends
    nothing. Uses each question's first scorable attempt of ``arm``."""
    if per_stage < 1:
        raise LossError("sample at least one passage per stage")
    src = Source.load(source_run, home)
    source_dir = RunDir.open(source_run, home)
    arms = sorted({a.arm_id for a in src.attempts})
    if arm is None and len(arms) == 1:
        arm = arms[0]
    if arm not in arms:
        raise LossError(f"name one of the run's setups with --arm: {', '.join(arms)}")
    cases = {**(suite_cases or {}), **{c.case_id: c for c in source_dir.iter(Case)}}
    attempts: dict[str, Any] = {}
    for a in sorted(src.attempts, key=lambda a: a.repetition):
        if a.arm_id == arm and scorable(a) and a.case_id in cases:
            attempts.setdefault(a.case_id, a)
    if not attempts:
        raise LossError(f"{arm} has no finished search to sample")
    probes = {p.attempt_id: p for p in source_dir.iter(DepthProbe)}
    for a in attempts.values():  # discards shared with an earlier attempt are recorded under it
        p = probes.get(a.attempt_id)
        if p is not None and p.same_as is not None and p.same_as in probes:
            probes[a.attempt_id] = probes[p.same_as]
    early = _discards_of(source_dir, {p.attempt_id for a in attempts.values() if (p := probes.get(a.attempt_id))})

    skipped: list[str] = []
    plan: dict[str, dict[str, Any]] = {}
    chosen: list[Candidate] = []
    for case_id, a in sorted(attempts.items()):
        probe = probes.get(a.attempt_id)
        if probe is None or not probe.collected:
            skipped.append(f"{case_id}: no early discards ({probe.reason if probe else 'the run was not --exhaustive'})")
        elif probe.reason:
            skipped.append(f"{case_id}: {probe.reason}")
        plan[case_id] = {}
        for name, found in strata_of(src, a.attempt_id, early.get(probe.attempt_id, []) if probe else [], probe).items():
            ids = sorted(found)
            picked = random.Random(f"{seed}:{case_id}:{name}").sample(ids, min(per_stage, len(ids)))
            plan[case_id][name] = {"cut": len(ids), "sampled": sorted(picked)}
            chosen += [Candidate(case_id, found[pid], Provenance(
                run_id=source_run, attempt_id=a.attempt_id, arm_id=arm, stage=name, passage_id=pid,
                displayed=name == DISPLAYED)) for pid in picked]

    at = created_at or datetime.now(timezone.utc)
    pool = build_pool(f"{run_id.lower().replace(':', '-')}-losses", chosen, created_at=at)
    run = create_judging_run(src, run_id, at, home)  # its SAMPLE file comes next, before any job
    # Equivalent passages are judged once, under the pool's representative.
    judged_as = {(e.case_id, p.passage_id): e.passage.passage_id for e in pool.entries for p in e.provenance}
    for case_id, strata in plan.items():
        for s in strata.values():
            s["judged_as"] = {pid: judged_as[(case_id, pid)] for pid in s["sampled"]}
    atomic_write_text(run.path / SAMPLE, json.dumps({
        "source": source_run, "arm": arm, "seed": seed, "per_stage": per_stage, "questions": plan,
        "families": {c: cases[c].family_id for c in plan},
        "depths": sorted({(p.k, p.depth) for a in attempts.values()
                          if (p := probes.get(a.attempt_id)) is not None and p.collected}),
        "skipped": skipped,
    }, indent=1) + "\n")
    PoolStore(home).write(pool)
    for case_id in plan:
        run.append(cases[case_id])
    run.append_all(list({c.passage.passage_id: c.passage for c in chosen}.values()))
    hashes = {c.passage.content_sha256 for c in chosen}
    write_texts(run.path / TEXTS, {h: t for h in hashes if (t := src.texts.get(h)) is not None})
    jobs = [j for case_id in plan for j in plan_passage_jobs(
        run_id=run_id, case=cases[case_id], pool=pool, texts=src.texts, model=model, effort=effort, budget=budget)]
    add_jobs(run, jobs)
    atomic_write_text(run.path / PLAN, json.dumps({j.job_id: "losses" for j in jobs}, sort_keys=True) + "\n")
    return LossSample(len(plan), sum(len(s["sampled"]) for q in plan.values() for s in q.values()), len(jobs), skipped)


def loss_report(run: RunDir) -> dict[str, Any]:
    """Per stage: what it cut, how much was judged, and the strong passages it is estimated to
    have lost per question."""
    path = run.path / SAMPLE
    if not path.exists():
        raise LossError(f"{run.path.name} is not a loss sample (python -m theoeval.judge prepare-losses)")
    sample = json.loads(path.read_text("utf-8"))
    grades = {key: g for key, (g, _) in passage_grades(run.iter(Judgment)).items()}
    order: list[str] = []
    for q in sample["questions"].values():
        for name in q:
            if name not in order and name != DISPLAYED:
                order.append(name)
    rows = []
    for name in [*order, DISPLAYED]:
        cut: dict[str, int] = {}
        strong: dict[str, float] = {}
        best: dict[str, float] = {}
        judged = found = 0
        for case_id, q in sample["questions"].items():
            s = q.get(name)
            if s is None:
                if name in EARLY:
                    continue  # not collected for this question: unknown
                s = {"cut": 0, "sampled": [], "judged_as": {}}  # the stage cut nothing here
            cut[case_id] = s["cut"]
            got = [g for pid in s["sampled"] if (g := grades.get((case_id, s["judged_as"][pid]))) is not None]
            if s["cut"] and not got:
                continue  # nothing of it judged yet
            judged += len(got)
            found += sum(g >= STRONG for g in got)
            strong[case_id] = s["cut"] * mean(g >= STRONG for g in got) if got else 0.0
            best[case_id] = s["cut"] * mean(g == 4 for g in got) if got else 0.0
        n = len(cut)
        interval = mean_interval(strong, families=sample.get("families")) if found else None
        rows.append({
            "stage": name, "what": WHAT.get(name, ""), "questions": n, "questions_judged": len(strong),
            "cut_per_question": round(mean(cut.values()), 1) if n else None, "judged": judged, "strong_judged": found,
            "strong_per_question": round(mean(strong.values()), 2) if n and judged else None,
            "best_per_question": round(mean(best.values()), 2) if n and judged else None,
            "interval": [round(x, 2) for x in interval] if interval else None,
            # None found is not none there: the largest share that finding none still fits (95%).
            "at_most_share": round(1 - 0.05 ** (1 / judged), 3) if judged and not found else None,
        })
    return {**{k: sample[k] for k in ("source", "arm", "seed", "per_stage", "depths", "skipped")},
            "questions": len(sample["questions"]), "stages": rows}


def write_loss_report(run: RunDir) -> dict[str, Any]:
    report = loss_report(run)
    (run.path / "derived").mkdir(exist_ok=True)
    atomic_write_text(run.path / "derived" / "loss_report.json", json.dumps(report, indent=1) + "\n")
    return report


def render(report: Mapping[str, Any]) -> str:
    lines = [f"What each stage lost: {report['arm']} in {report['source']}, {report['questions']} question(s)",
             "Strong = graded 3 or 4. Figures per question, scaled up from the judged sample.", "",
             f"{'stage':<18} {'cut':>7} {'judged':>7} {'strong lost':>12} {'95% interval':>16} {'grade 4':>8}  what it means"]
    for r in report["stages"]:
        if not r["judged"]:
            said = "nothing cut" if r["questions"] and not r["cut_per_question"] else "nothing judged"
            lines.append(f"{r['stage']:<18} {r['cut_per_question'] if r['questions'] else '-':>7} {0:>7} {said:>12}"
                         f" {'':>16} {'':>8}  {r['what']}")
            continue
        span = (f"{r['interval'][0]} to {r['interval'][1]}" if r["interval"]
                else f"share < {r['at_most_share']:.0%}" if r["at_most_share"] is not None else "too few")
        lines.append(f"{r['stage']:<18} {r['cut_per_question']:>7} {r['judged']:>7} {r['strong_per_question']:>12} "
                     f"{span:>16} {r['best_per_question']:>8}  {r['what']}")
    depths = "; ".join(f"{k} per path in the search, {d} in the deeper look" for k, d in report["depths"])
    lines += ["", f"(In the {DISPLAYED} row, the figures are what was shown, not lost.)",
              f"Depth: {depths}." if depths else "No early stages: the run was not made with --exhaustive.",
              "A strong passage lost is not always harm: it may repeat one that was shown. Passages deeper still, "
              "or found by no path at that depth, are not counted."]
    if any(r["at_most_share"] is not None for r in report["stages"]):
        lines.append("\"share < x%\": none of the judged passages was strong. At most that share of the stage's cuts "
                     "is, for these questions (95%); it is not a count, and other questions may differ.")
    if any(r["questions_judged"] < r["questions"] for r in report["stages"]):
        lines.append("Judging is not finished: some rows rest on fewer questions than others.")
    lines += [f"note: {s}" for s in report["skipped"]]
    return "\n".join(lines)
