"""The first real judging run: one representative question, the prayer fixture.

The plan's calibration starts by piloting one question to measure job sizes and subscription
impact. :func:`prepare_fixture_run` turns a fixture into a ``subscription`` run directory
that judges it: a version-1 pool of every passage any arm saw, passage jobs for both context
variants, one set job per displayed set and one preference between the two arms. Tests drive
it with a fake backend; ``python -m theoeval.judge pilot`` drives it with the real one.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from theoeval.artifacts import ArtifactError, RunDir, latest_attempts
from theoeval.fixture import Fixture, load_fixture
from theoeval.judge.anonymity import DictTextStore
from theoeval.judge.jobs import JudgeJob, plan_passage_jobs, plan_preference_job, plan_set_job
from theoeval.judge.pools import Pool, PoolStore, build_pool, candidates_from_run, extend_pool
from theoeval.judge.rubrics import RUBRICS
from theoeval.judge.splitting import Budget
from theoeval.judge.queue import add_jobs


@dataclass
class PreparedRun:
    run: RunDir
    fixture: Fixture
    pool: Pool
    jobs: list[JudgeJob]
    texts: DictTextStore


def prepare_fixture_run(
    name: str, *, run_id: str, home: Path | None, model: str, effort: str | None,
    budget: Budget = Budget(), repetitions: int = 1, created_at: datetime | None = None,
    pool_name: str | None = None,
) -> PreparedRun:
    fx = load_fixture(name)
    at = created_at or datetime.now(timezone.utc)
    manifest = fx.manifest.model_copy(update={
        "run_id": run_id, "parent_run_id": fx.manifest.run_id, "created_at": at, "mode": "subscription",
        "judge_version": "|".join(r.version for r in RUBRICS.values()),
    })
    try:
        run = RunDir.open(run_id, home)
    except ArtifactError:
        run = RunDir.create(manifest, home)
        for p in fx.passages.values():
            run.append(p)

    attempts = latest_attempts(fx.attempts)
    cands = candidates_from_run(
        fx.manifest.run_id, {a.attempt_id: a.case_id for a in attempts}, {a.attempt_id: a.arm_id for a in attempts},
        fx.stage_events, fx.passages,
    )
    store = PoolStore(home)
    # A synthetic sample passes its own name, so it never adds versions to the real pilot's pool.
    pool_name = pool_name or f"{name}-pool"
    # A resumed run keeps judging the pool version it started on: re-planning against a
    # newer version would reshuffle its batches and judge passages it already judged.
    planned = {j.pool_version for j in run.iter(JudgeJob) if j.pool_name == pool_name and j.pool_version}
    if len(planned) > 1:
        raise ArtifactError(f"run {run_id} has jobs for several versions of {pool_name}")
    if planned:
        pool = store.read(pool_name, planned.pop())
    else:
        latest = store.latest(pool_name)
        if latest is None:
            pool = build_pool(pool_name, cands, created_at=at)
            store.write(pool)
        else:
            pool = extend_pool(latest, cands, created_at=at)
            if pool is not latest:
                store.write(pool)

    texts = DictTextStore(fx.texts)
    jobs = plan_passage_jobs(
        run_id=run_id, case=fx.case, pool=pool, texts=texts, model=model, effort=effort, budget=budget,
        repetitions=repetitions,
    )
    sets = []
    for a in attempts:
        shown = fx.displayed(a.attempt_id)
        if shown:
            sets.append((a, shown))
            for rep in range(repetitions):
                jobs.append(plan_set_job(
                    run_id=run_id, case=fx.case, displayed=shown, displayed_set_hash=a.displayed_set_hash,
                    texts=texts, model=model, effort=effort, budget=budget, repetition=rep,
                ))
    if len(sets) >= 2:
        (a1, s1), (a2, s2) = sets[0], sets[1]
        for rep in range(repetitions):
            jobs.append(plan_preference_job(
                run_id=run_id, case=fx.case, first=s1, first_hash=a1.displayed_set_hash, second=s2,
                second_hash=a2.displayed_set_hash, texts=texts, model=model, effort=effort, budget=budget,
                repetition=rep,
            ))
    add_jobs(run, jobs)
    return PreparedRun(run=run, fixture=fx, pool=pool, jobs=jobs, texts=texts)
