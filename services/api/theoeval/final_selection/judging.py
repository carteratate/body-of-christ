"""What still needs a judge, and what earlier runs already answered.

Passage grades are the ground everything else stands on, so every frozen candidate of
every question gets one, by the same judge, rubric and settings, each alone in its own
request. A grade from an earlier experiment is reused only when it answers the identical
request: same question, text, attribution, rubric, model and effort (``hashing.request_hash``
covers them all), asked alone. The earliest such answer is taken, whatever it says.

Reused grades go into a judging run of their own (``<run>-earlier``) whose jobs say which
run each came from, so the pool can count them and nobody mistakes them for new work.
"""

from __future__ import annotations

import json
from collections.abc import Collection, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from theoeval.artifacts import ArtifactError, RunDir, atomic_write_text, default_home
from theoeval.calibration.sources import TEXTS, Source, write_texts
from theoeval.final_selection import EXPERIMENT, is_experiment_run
from theoeval.final_selection.arms import FINAL_HEAD_TO_HEAD, design_of, side_by_side
from theoeval.final_selection.build import SIDECAR, sidecars
from theoeval.hashing import passage_subject_hash, request_hash
from theoeval.judge.captured import (PreparedJudging, _held, _judged_elsewhere, create_judging_run, pool_version_for,
                                     prepare_captured_run)
from theoeval.judge.jobs import JobEvent, JobItem, JudgeJob, _job_id
from theoeval.judge.pools import PoolStore, candidates_from_run
from theoeval.judge.queue import JobBook
from theoeval.judge.rubrics import RUBRICS
from theoeval.judge.splitting import Budget
from theoeval.records import Case, Judgment, Passage

POOL = f"{EXPERIMENT}-pool"
MODEL, EFFORT = "claude-opus-5-6", "high"  # what every earlier grade was made with
ALONE = Budget(max_batch=1)

# Measured on the final-pick-30 judging run (22 Dec 2026): tokens per finished request.
TOKENS = {"passage": 2_500, "set": 20_000, "preference": 34_000}


@dataclass(frozen=True)
class Earlier:
    run_id: str
    at: datetime
    judgment: Judgment


def _judging_runs(home: Path | None) -> list[Path]:
    root = (home or default_home()) / "runs"
    return sorted(p for p in root.iterdir() if (p / "judge_jobs.jsonl").exists()) if root.exists() else []


def earlier_grades(home: Path | None = None) -> dict[str, Earlier]:
    """request hash -> the earliest valid grade given alone, by the subscription judge."""
    out: dict[str, Earlier] = {}
    for path in _judging_runs(home):
        rd = RunDir(path)
        book = JobBook.load(rd)
        if (path / "loss_sample.json").exists():
            continue
        ended = {f"{e.job_id}#{e.try_no}": e.at for evs in book.events.values() for e in evs if e.state == "valid"}
        alone = {k for k, n in book.complete_batches().items() if n == 1}
        for j in rd.iter(Judgment):
            if (j.task != "passage" or j.status != "valid" or j.backend != "claude-subscription"
                    or j.batch_id not in alone or j.batch_id not in ended
                    or any(f.startswith("reused:") for f in j.flags)):
                continue
            at = ended[j.batch_id]
            if j.request_hash not in out or at < out[j.request_hash].at:
                out[j.request_hash] = Earlier(path.name, at, j)
    return out


def graded_ids(home: Path | None = None) -> dict[str, set[str]]:
    """Question -> the passages some earlier grade covers (which, never how well)."""
    out: dict[str, set[str]] = {}
    for e in earlier_grades(home).values():
        out.setdefault(e.judgment.case_id, set()).add(e.judgment.passage_id or "")
    return out


def held_requests(home: Path | None = None) -> set[str]:
    """Whole-list and head-to-head requests this experiment already has a valid answer to."""
    out: set[str] = set()
    for path in _judging_runs(home):
        if is_experiment_run(path.name):
            out |= {j.request_hash for j in RunDir(path).iter(Judgment)
                    if j.task != "passage" and j.status == "valid"}
    return out


def _pool(source: Source, run: RunDir, home: Path | None, at: datetime):
    case_of = {a.attempt_id: a.case_id for a in source.attempts}
    cands = candidates_from_run(source.run_id, case_of, {a.attempt_id: a.arm_id for a in source.attempts},
                                (e for a in source.attempts for e in source.events.get(a.attempt_id, ())), source.passages)
    return pool_version_for(run, PoolStore(home), POOL, cands, at)


def reuse(source_run: str, home: Path | None = None, at: datetime | None = None) -> tuple[RunDir | None, int]:
    """Bring in every earlier grade this run's pool can use and no run of the pool holds."""
    run_id = f"{source_run}-earlier"
    source, at = Source.load(source_run, home), at or datetime.now(UTC)
    before = RunDir.open(source_run, home).path.parent / run_id
    if before.exists():
        if not (before / "pool.json").exists():
            raise ArtifactError(f"{run_id} was interrupted. It holds only copies of earlier grades: delete {before} "
                                "and run this again")
        run = RunDir.open(run_id, home)
        return run, sum(1 for _ in run.iter(JudgeJob))
    known = earlier_grades(home)
    run = create_judging_run(source, run_id, at, home)
    pool = _pool(source, run, home, at)
    held = _judged_elsewhere(run, POOL) | {(c, h) for c, h, _ in _held(JobBook.load(run), POOL)}
    mine = {a.case_id for a in source.attempts}
    run.append_all([c for c in RunDir.open(source_run, home).iter(Case)])
    rubric = RUBRICS["passage"].version
    jobs, events, judgments, passages, texts = [], [], [], [], {}
    for entry in pool.entries:
        if entry.case_id not in mine or (entry.case_id, entry.subject_hash) in held:
            continue
        rh = request_hash(entry.case_id, "passage", entry.subject_hash, rubric, model=MODEL, effort=EFFORT,
                          context_variant="raw")
        if (e := known.get(rh)) is None:
            continue
        p, old = entry.passage, e.judgment
        if old.subject_hash != passage_subject_hash(p):
            raise ArtifactError(f"{entry.case_id}: an earlier grade's request matches but its passage does not")
        job = JudgeJob(
            job_id=_job_id(run_id, "reused", rh), run_id=run_id, case_id=entry.case_id, task="passage",
            rubric_version=rubric, model=MODEL, effort=EFFORT, context_variant="raw", pool_name=POOL,
            pool_version=pool.version, est_tokens=0,
            items=(JobItem(anon_id="P1", passage_id=p.passage_id, content_sha256=p.content_sha256,
                           subject_hash=entry.subject_hash, request_hash=rh),))
        jobs.append(job)
        events.append(JobEvent(job_id=job.job_id, run_id=run_id, try_no=1, state="valid", at=at, used_tokens=0,
                               detail=f"reused from {e.run_id}, graded {e.at.date().isoformat()}"))
        judgments.append(old.model_copy(update={"batch_id": f"{job.job_id}#1", "passage_id": p.passage_id,
                                                "span_id": None, "repetition": 0,
                                                "flags": (*old.flags, f"reused:{e.run_id}")}))
        passages.append(p)
        if (t := source.texts.get(p.content_sha256)) is not None:
            texts[p.content_sha256] = t
    for rows in (list({p.passage_id: p for p in passages}.values()), judgments, jobs, events):
        run.append_all(rows)
    write_texts(run.path / TEXTS, texts)
    # Grades of whole lists this experiment already holds. Scoring reads only this run's own
    # judging runs, so a copy comes along; it keeps its ID and still counts once.
    lists = {(a.case_id, a.displayed_set_hash) for a in source.attempts}
    run.append_all([j.model_copy(update={"flags": (*j.flags, f"reused:{name}")})
                    for name, j in _list_grades(home).values() if (j.case_id, j.subject_hash) in lists])
    (run.path / "judge_jobs.jsonl").touch()  # scoring skips a run without one, and nothing may have been reused
    _remember(run, pool.version)  # last: it marks the copy as whole
    return run, len(jobs)


def _list_grades(home: Path | None) -> dict[str, tuple[str, Judgment]]:
    """request hash -> (run, valid grade of a whole list) this experiment's judging gave."""
    out: dict[str, tuple[str, Judgment]] = {}
    for path in _judging_runs(home):
        if is_experiment_run(path.name):
            for j in RunDir(path).iter(Judgment):
                if j.task == "set" and j.status == "valid" and not any(f.startswith("reused:") for f in j.flags):
                    out.setdefault(j.request_hash, (path.name, j))
    return out


def pairs_for(arms: Collection[str], *, uncut: bool) -> list[tuple[str, str]]:
    """The pairs a run puts side by side. The final study's are asked once, on the uncut lists."""
    return [p for p in side_by_side(arms) if (p in FINAL_HEAD_TO_HEAD) == uncut]


def plan(source_run: str, home: Path | None = None, *, at: datetime | None = None,
         pairs: Sequence[tuple[str, str]] | None = None) -> PreparedJudging:
    """Plan everything still ungraded for ``source_run`` into ``<run>-judge``. Sends nothing.
    ``pairs`` defaults to ``pairs_for`` its setups."""
    if not (RunDir.open(source_run, home).path / SIDECAR).is_dir():
        raise ArtifactError(f"{source_run} is not a final-selection run")
    arms = {a.arm_id for a in RunDir.open(source_run, home).manifest().arms}
    if pairs is None and "design" in (m := RunDir.open(source_run, home).manifest()).scope:
        pairs = design_of(m).head_to_head
    elif pairs is None:
        pairs = pairs_for(arms, uncut=RunDir.open(source_run, home).manifest().scope.get("length") == "natural")
    if any(a.get("draw") for s in sidecars(RunDir.open(source_run, home)).values() for a in s["answers"].values()):
        pairs = ()  # a repeat measures the answers' variation: its lists are graded, never put head to head
    return prepare_captured_run(
        source_run, run_id=f"{source_run}-judge", home=home, model=MODEL, effort=EFFORT, pool_name=POOL,
        scope="all", preferences=[p for p in pairs if set(p) <= arms], budget=ALONE, created_at=at,
        both_orders=True, skip_requests=held_requests(home))


def summary(prepared: PreparedJudging) -> dict[str, dict[str, int]]:
    """Requests left to send by kind, and about how many tokens they take."""
    book = JobBook.load(prepared.run)
    out: dict[str, dict[str, int]] = {}
    for jid, j in book.jobs.items():
        if book.state(jid) in ("valid", "uncertain", "abstained", "unjudgeable"):
            continue
        row = out.setdefault(j.task, {"requests": 0, "tokens": 0})
        row["requests"] += 1
        row["tokens"] += TOKENS[j.task]
    return out


def _remember(run: RunDir, version: int) -> None:
    """Which pool version the run belongs to. Its jobs say so too, but a run with nothing
    left to grade has no jobs."""
    atomic_write_text(run.path / "pool.json", json.dumps({"pool": POOL, "version": version}) + "\n")


def pool_version(source_run: str, home: Path | None = None) -> int | None:
    """The pool version this run's judging named."""
    for name in (f"{source_run}-judge", f"{source_run}-earlier"):
        try:
            run = RunDir.open(name, home)
        except ArtifactError:
            continue
        for j in run.iter(JudgeJob):
            if j.pool_name == POOL and j.pool_version:
                return j.pool_version
        if (path := run.path / "pool.json").exists():
            return json.loads(path.read_text("utf-8"))["version"]
    return None


def passage_notes(home: Path | None = None) -> dict[tuple[str, str], dict]:
    """(question, passage subject) -> what the judge wrote about it, from this experiment's
    judging runs."""
    out: dict[tuple[str, str], dict] = {}
    for path in _judging_runs(home):
        if not is_experiment_run(path.name):
            continue
        for j in RunDir(path).iter(Judgment):
            if j.task == "passage" and j.status == "valid" and (j.case_id, j.subject_hash) not in out:
                out[(j.case_id, j.subject_hash)] = {
                    "why": j.justification, "voice_risk": bool(j.voice_risk),
                    "misleading_attribution": bool(j.misleading_attribution),
                    "context_sufficient": j.context_sufficient, "fit": j.historical_authority_fit,
                    "reused_from": next((f.split(":", 1)[1] for f in j.flags if f.startswith("reused:")), None)}
    return out


def _passage_key(p: Passage) -> str:
    return passage_subject_hash(p.model_copy(update={"context_sha256": None}))


def dump(value: object) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True)
