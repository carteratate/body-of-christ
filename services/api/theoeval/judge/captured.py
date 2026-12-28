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
from collections.abc import Collection, Sequence
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal

from theoeval.artifacts import ArtifactError, RunDir, atomic_write_text
from theoeval.hashing import passage_subject_hash
from theoeval.calibration.sources import TEXTS, JsonlTextStore, Source, write_texts
from theoeval.judge.jobs import JudgeJob, plan_passage_jobs, plan_preference_job, plan_set_job
from theoeval.judge.pools import Pool, PoolStore, build_pool, candidates_from_run, extend_pool
from theoeval.judge.queue import JobBook, add_jobs, judging_runs
from theoeval.judge.rubrics import RUBRICS
from theoeval.judge.splitting import Budget
from theoeval.records import Case, Manifest, Passage

Scope = Literal["displayed", "all"]
PLAN = "judging_plan.json"  # job_id -> group, for the forecast
REUSE = "judging_reuse.json"  # passages needed and left to earlier judging, at planning time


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
    version extended by these candidates (version 1 when the pool is new). A resumed run keeps
    its version: re-planning against a newer one would reshuffle its batches and judge passages
    it already judged."""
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


def _held(book: JobBook, pool_name: str) -> set[tuple[str, str, int]]:
    """(case, raw subject, repetition) of every raw passage job of this pool in one run that
    is judged or can still be judged: not unjudgeable, not out of tries."""
    out: set[tuple[str, str, int]] = set()
    for jid, j in book.jobs.items():
        if j.task != "passage" or j.context_variant != "raw" or j.pool_name != pool_name:
            continue
        if book.state(jid) == "unjudgeable" or book.exhausted(jid):
            continue
        out |= {(j.case_id, it.subject_hash, j.repetition) for it in j.items}
    return out


def _judged_elsewhere(run: RunDir, pool_name: str) -> set[tuple[str, str]]:
    """What other judging runs of this pool under the home hold (:func:`_held`)."""
    out: set[tuple[str, str]] = set()
    for path in judging_runs(run.path.parent):
        if path == run.path:
            continue
        try:
            out |= {(c, h) for c, h, _ in _held(JobBook.load(RunDir(path)), pool_name)}
        except (ArtifactError, OSError, ValueError):
            continue
    return out


def create_judging_run(src: Source, run_id: str, at: datetime, home: Path | None) -> RunDir:
    """A new judging run of ``src``. A live source is ``paid``, with its cap; the judging run
    spends no dollars. Validated before it is written, so a bad manifest never reaches disk."""
    return RunDir.create(Manifest.model_validate(src.manifest.model_copy(update={
        "run_id": run_id, "parent_run_id": src.run_id, "created_at": at, "mode": "subscription",
        "cap_usd": None, "authorized_by": None,
        "judge_version": "|".join(r.version for r in RUBRICS.values()),
    }).model_dump()), home)


def prepare_captured_run(
    source_run: str, *, run_id: str, home: Path | None, model: str, effort: str | None,
    suite_cases: dict[str, Case] | None = None,
    pool_name: str | None = None, scope: Scope = "all", preferences: Sequence[tuple[str, str]] = (),
    budget: Budget = Budget(), repetitions: int = 1, created_at: datetime | None = None,
    sets: bool = True, both_orders: bool = False, skip_requests: Collection[str] = frozenset(), passages: bool = True,
) -> PreparedJudging:
    """Plan the judging of ``source_run`` into run ``run_id`` (created, or resumed when it
    exists). ``preferences`` names arm pairs (runner's first, second) to compare on every
    question and repetition both displayed something. A question's definition comes from the
    source run's own case records, else from ``suite_cases``; the judging run keeps a copy
    of each, so judging it later needs nothing but the run. ``sets=False`` leaves the displayed
    lists' own judgments out: scores need them, the variability study does not.
    ``both_orders`` plans each preference twice, once each way round, so a leaning toward the
    first list shown cancels out. ``skip_requests`` are request hashes of set and preference
    judgments already held elsewhere: those are not planned again. ``passages=False`` asks for no
    grade of a passage: only the lists are read."""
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
        run = create_judging_run(src, run_id, at, home)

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

    # Only this run's own sightings are planned: a shared pool's other entries belong to the
    # runs that saw them (and their judging runs), never closed or re-judged from here.
    mine: dict[str, set[str]] = {}
    shown_subjects: dict[str, set[str]] = {}
    for c in cands:
        h = passage_subject_hash(c.passage)
        mine.setdefault(c.case_id, set()).add(h)
        if c.provenance.displayed:
            shown_subjects.setdefault(c.case_id, set()).add(h)
    # Each unique input is judged once per draw: a subject another judging run of this pool has
    # graded or still has planned is left to it (its draws count here too, through the pool).
    # This run's own jobs are left alone too: each repetition plans only subjects this run does
    # not hold at that repetition, so a later `prepare` never re-batches (and re-judges) what is
    # planned here, while more --repetitions still add draws.
    elsewhere = _judged_elsewhere(run, name)
    own_at = _held(JobBook.load(run), name)
    own = {(c, h) for c, h, _ in own_at}
    taken = 0
    sighted = sum(len(subjects) for subjects in mine.values())
    for case_id, subjects in mine.items():
        drop = {h for h in subjects if (case_id, h) in elsewhere and (case_id, h) not in own}
        taken += len(drop)
        subjects -= drop
        shown_subjects.get(case_id, set()).intersection_update(subjects)
    if taken:
        skipped.append(f"{taken} passages already judged or planned by another judging run of {name} "
                       "(its draws count here; --repetitions adds none for them)")
    # The judging run holds what it shows: each planned entry's representative passage (its id
    # may be another run's chunk with the same subject) and its text, so it judges alone.
    have = {p.passage_id for p in run.iter(Passage)}
    used: dict[str, str] = {}
    for c in cands:  # the source's own chunks: set and preference jobs name these ids
        if c.passage.passage_id not in have:
            run.append(c.passage)
            have.add(c.passage.passage_id)
        if (t := src.texts.get(c.passage.content_sha256)) is not None:
            used[c.passage.content_sha256] = t
    for e in pool.entries:
        if e.subject_hash not in mine.get(e.case_id, ()):
            continue
        if e.passage.passage_id not in have:
            run.append(e.passage)
            have.add(e.passage.passage_id)
        if (t := src.texts.get(e.passage.content_sha256)) is not None:
            used[e.passage.content_sha256] = t
    # Attached context is not judged for captured runs yet: a live run sets no
    # ``context_sha256``, so only the raw variant is planned (docs/eval/judging.md).
    old = JsonlTextStore(run.path / TEXTS).texts  # empty when the run is new
    write_texts(run.path / TEXTS, {**old, **used})

    jobs: list[JudgeJob] = []
    groups: dict[str, str] = {}

    def add(js: Sequence[JudgeJob], group: str) -> None:
        for j in js:
            if j.task != "passage" and j.request_hash in skip_requests:
                continue
            if j.job_id not in groups:
                groups[j.job_id] = group
                jobs.append(j)

    def passages_for(case_id: str, subjects: set[str], group: str) -> None:
        if not passages:
            return
        for r in range(repetitions):
            only = {h for h in subjects if (case_id, h, r) not in own_at}
            if only:
                add(plan_passage_jobs(run_id=run_id, case=cases[case_id], pool=pool, texts=src.texts, model=model,
                                      effort=effort, budget=budget, repetitions=1, first_repetition=r, only=only),
                    group)

    by_case = sorted(mine)
    for case_id in by_case:
        passages_for(case_id, shown_subjects.get(case_id, set()), "displayed")
    # Sets and preferences only where scoring reads them: completed, quality-eligible attempts.
    shown_sets: dict[tuple[str, str, int], tuple] = {}
    for a in attempts:
        if a.completion != "completed" or not a.quality_eligible:
            continue
        shown = src.displayed(a.attempt_id)
        if not shown:
            continue
        shown_sets[(a.case_id, a.arm_id, a.repetition)] = (a, shown)
        if not sets:
            continue
        for rep in range(repetitions):
            add([plan_set_job(run_id=run_id, case=cases[a.case_id], displayed=shown,
                              displayed_set_hash=a.displayed_set_hash, texts=src.texts, model=model, effort=effort,
                              budget=budget, repetition=rep)], "set")
    arms = {arm for _, arm, _ in shown_sets}
    for first, second in preferences:
        for arm in (first, second):
            if arm not in arms:
                skipped.append(f"preference {first} vs {second}: arm {arm} has no completed displayed set")
        for (case_id, arm, r), (a1, s1) in sorted(shown_sets.items()):
            if arm != first:
                continue
            other = shown_sets.get((case_id, second, r))
            if other is None:
                if second in arms:
                    skipped.append(f"{case_id} repetition {r}: no displayed set from {second} to compare with {first}")
                continue
            a2, s2 = other
            if a1.displayed_set_hash is not None and a1.displayed_set_hash == a2.displayed_set_hash:
                skipped.append(f"{case_id} repetition {r}: {first} and {second} displayed the same set")
                continue
            for rep in range(repetitions):
                for swap in ((False, True) if both_orders else (None,)):
                    add([plan_preference_job(
                        run_id=run_id, case=cases[case_id], first=s1, first_hash=a1.displayed_set_hash,
                        second=s2, second_hash=a2.displayed_set_hash, texts=src.texts, model=model,
                        effort=effort, budget=budget, repetition=rep, swap=swap)], "preference")
    if scope == "all":
        for case_id in by_case:
            passages_for(case_id, mine[case_id] - shown_subjects.get(case_id, set()), "rest")
    added = add_jobs(run, jobs)
    # For the measurement report (judge/measure.py): how many passages this run's questions
    # needed, and how many it left to another judging run of the pool that had them.
    atomic_write_text(run.path / REUSE, json.dumps({"pool": pool.name, "version": pool.version,
                                                     "needed": sighted, "reused": taken}, indent=1) + "\n")
    known = json.loads((run.path / PLAN).read_text()) if (run.path / PLAN).exists() else {}
    known.update(groups)
    atomic_write_text(run.path / PLAN, json.dumps(known, indent=0, sort_keys=True) + "\n")
    # Every job's group, this call's and earlier ones'.
    return PreparedJudging(run=run, pool=pool, jobs=jobs, groups=known, added=added, skipped=sorted(set(skipped)))
