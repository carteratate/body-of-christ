"""Judging a captured run (gap G23): the step between a traced run and its scores.

:func:`prepare_captured_run` turns a run a traced search wrote (with ``texts.jsonl`` beside
its records, as ``theoeval.live`` writes it) into a ``subscription`` judging run, so that
``theoeval score --run SOURCE`` can then rescore the source against the pool it judged:

- the pool is every passage any arm, stage or repetition of the source saw, per question
  (``pools.candidates_from_run``): version 1 of a new pool, or a new version of an existing
  one that adds this run's discoveries. A resumed judging run keeps the version it started on;
- jobs are planned in the order the plan asks for when judging everything is unaffordable:
  every displayed card first, then one set job per displayed set, then the preferences asked
  for, then the rest of the pool. The queue runs jobs in that order, so a ceiling or a
  subscription limit leaves the intermediate passages, not the displayed ones, unjudged;
- ``scope="displayed"`` plans only the first three groups. A later call with ``"all"`` adds
  the rest to the same run without replanning what is there.

Nothing here calls a judge: ``python -m theoeval.judge judge`` runs the queue.
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal

from theoeval.artifacts import ArtifactError, RunDir, atomic_write_text
from theoeval.calibration.sources import TEXTS, JsonlTextStore, Source, write_texts
from theoeval.judge.jobs import JudgeJob, plan_passage_jobs, plan_preference_job, plan_set_job
from theoeval.judge.pools import Pool, PoolStore, build_pool, candidates_from_run, extend_pool
from theoeval.judge.queue import add_jobs
from theoeval.judge.rubrics import RUBRICS
from theoeval.judge.splitting import Budget
from theoeval.records import Case, Passage

Scope = Literal["displayed", "all"]
PLAN = "judging_plan.json"  # job_id -> group, for the forecast


def plan_groups(run: RunDir) -> dict[str, str]:
    """Each job's group (displayed, set, preference, rest), as prepared."""
    path = run.path / PLAN
    return json.loads(path.read_text()) if path.exists() else {}


@dataclass
class PreparedJudging:
    run: RunDir
    pool: Pool
    jobs: list[JudgeJob]
    groups: dict[str, str] = field(default_factory=dict)  # job_id -> displayed | set | preference | rest
    added: int = 0
    skipped: list[str] = field(default_factory=list)  # what could not be planned, and why


def pool_version_for(run: RunDir, store: PoolStore, name: str, cands, at: datetime) -> Pool:
    """The pool a judging run judges: the version its jobs already name, else the latest
    version extended by these candidates (version 1 when the pool is new)."""
    planned = {j.pool_version for j in run.iter(JudgeJob) if j.pool_name == name and j.pool_version}
    if len(planned) > 1:
        raise ArtifactError(f"run {run.path.name} has jobs for several versions of {name}")
    if planned:
        return store.read(name, planned.pop())
    latest = store.latest(name)
    if latest is None:
        pool = build_pool(name, cands, created_at=at)
        store.write(pool)
        return pool
    pool = extend_pool(latest, cands, created_at=at)
    if pool is not latest:
        store.write(pool)
    return pool


def prepare_captured_run(
    source_run: str, *, run_id: str, home: Path | None, model: str, effort: str | None,
    suite_cases: dict[str, Case] | None = None,
    pool_name: str | None = None, scope: Scope = "all", preferences: Sequence[tuple[str, str]] = (),
    budget: Budget = Budget(), repetitions: int = 1, created_at: datetime | None = None,
) -> PreparedJudging:
    """Plan the judging of ``source_run`` into run ``run_id`` (created, or resumed when it
    exists). ``preferences`` names arm pairs (runner's first, second) to compare on every
    question and repetition both displayed something. A question's definition comes from the
    source run's own case records, else from ``suite_cases``; the judging run keeps a copy
    of each, so judging it later needs nothing but the run."""
    if scope not in ("displayed", "all"):
        raise ValueError(f"scope is displayed or all, not {scope!r}")
    src = Source.load(source_run, home)
    at = created_at or datetime.now(timezone.utc)
    name = pool_name or f"{source_run}-pool"
    if (RunDir._root(home, run_id) / "runs" / run_id / "manifest.json").exists():  # noqa: SLF001 - its own path rule
        run = RunDir.open(run_id, home)
        if run.manifest().parent_run_id != source_run:
            raise ArtifactError(f"run {run_id} judges {run.manifest().parent_run_id}, not {source_run}")
    else:
        manifest = src.manifest.model_copy(update={
            "run_id": run_id, "parent_run_id": source_run, "created_at": at, "mode": "subscription",
            "judge_version": "|".join(r.version for r in RUBRICS.values()),
        })
        run = RunDir.create(manifest, home)

    cases = {**(suite_cases or {}), **{c.case_id: c for c in RunDir.open(source_run, home).iter(Case)}}
    have_cases = {c.case_id for c in run.iter(Case)}
    for cid in sorted({a.case_id for a in src.attempts} & set(cases) - have_cases):
        run.append(cases[cid])
    attempts = [a for a in src.attempts if a.case_id in cases]
    skipped = sorted({f"{a.case_id}: no case definition" for a in src.attempts if a.case_id not in cases})
    cands = candidates_from_run(source_run, {a.attempt_id: a.case_id for a in attempts},
                                {a.attempt_id: a.arm_id for a in attempts},
                                (e for a in attempts for e in src.events.get(a.attempt_id, ())), src.passages)
    store = PoolStore(home)
    pool = pool_version_for(run, store, name, cands, at)

    # The judging run holds the passages and texts it shows, so it judges without the source.
    have = {p.passage_id for p in run.iter(Passage)}
    used: dict[str, str] = {}
    for c in cands:
        p = c.passage
        if p.passage_id not in have:
            run.append(p)
            have.add(p.passage_id)
        for h in (p.content_sha256, p.context_sha256):
            if h and (t := src.texts.get(h)) is not None:
                used[h] = t
    for e in src.events.values():  # attached context shown with a card
        for ev in e:
            p = src.passages.get(ev.passage_id)
            if ev.decision == "attached" and p is not None and p.passage_id not in have:
                run.append(p)
                have.add(p.passage_id)
                if (t := src.texts.get(p.content_sha256)) is not None:
                    used[p.content_sha256] = t
    old = JsonlTextStore(run.path / TEXTS).texts  # empty when the run is new
    write_texts(run.path / TEXTS, {**old, **used})

    jobs: list[JudgeJob] = []
    groups: dict[str, str] = {}

    def add(js: Sequence[JudgeJob], group: str) -> None:
        for j in js:
            if j.job_id not in groups:
                groups[j.job_id] = group
                jobs.append(j)

    by_case = sorted({a.case_id for a in attempts})
    shown_subjects: dict[str, set[str]] = {}
    for case_id in by_case:
        shown_subjects[case_id] = {e.subject_hash for e in pool.entries
                                   if e.case_id == case_id and any(pv.displayed for pv in e.provenance)}
    for case_id in by_case:
        add(plan_passage_jobs(run_id=run_id, case=cases[case_id], pool=pool, texts=src.texts, model=model,
                              effort=effort, budget=budget, repetitions=repetitions,
                              only=shown_subjects[case_id]), "displayed")
    shown_sets: dict[tuple[str, str, int], tuple] = {}
    for a in attempts:
        if a.completion not in ("completed", "degraded"):
            continue
        shown = src.displayed(a.attempt_id)
        if not shown:
            continue
        shown_sets[(a.case_id, a.arm_id, a.repetition)] = (a, shown)
        for rep in range(repetitions):
            add([plan_set_job(run_id=run_id, case=cases[a.case_id], displayed=shown,
                              displayed_set_hash=a.displayed_set_hash, texts=src.texts, model=model, effort=effort,
                              budget=budget, repetition=rep)], "set")
    for first, second in preferences:
        for (case_id, arm, r), (a1, s1) in sorted(shown_sets.items()):
            if arm != first:
                continue
            other = shown_sets.get((case_id, second, r))
            if other is None:
                skipped.append(f"{case_id} repetition {r}: no displayed set from {second} to compare with {first}")
                continue
            a2, s2 = other
            for rep in range(repetitions):
                add([plan_preference_job(run_id=run_id, case=cases[case_id], first=s1, first_hash=a1.displayed_set_hash,
                                         second=s2, second_hash=a2.displayed_set_hash, texts=src.texts, model=model,
                                         effort=effort, budget=budget, repetition=rep)], "preference")
    if scope == "all":
        for case_id in by_case:
            rest = {e.subject_hash for e in pool.entries if e.case_id == case_id} - shown_subjects[case_id]
            if rest:
                add(plan_passage_jobs(run_id=run_id, case=cases[case_id], pool=pool, texts=src.texts, model=model,
                                      effort=effort, budget=budget, repetitions=repetitions, only=rest), "rest")
    added = add_jobs(run, jobs)
    known = json.loads((run.path / PLAN).read_text()) if (run.path / PLAN).exists() else {}
    known.update(groups)
    atomic_write_text(run.path / PLAN, json.dumps(known, indent=0, sort_keys=True) + "\n")
    return PreparedJudging(run=run, pool=pool, jobs=jobs, groups=groups, added=added, skipped=skipped)
