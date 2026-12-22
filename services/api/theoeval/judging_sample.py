"""A synthetic judging run for the dashboard and its tests: no judge is called.

``run_judging_sample`` builds the prayer sample run (``sample.run_sample``), then plans its
real judge jobs and pool with step 2C's own planner (``judge.pilot.prepare_fixture_run``)
and writes, by hand, what a queue session could have left behind:

- one passage batch judged on its second try after an invalid first try;
- one set judged at once;
- one set that hit a backend error and then a subscription limit, so it stays pending;
- the remaining jobs never dispatched;
- a second pool version holding one later discovery that nothing has judged yet;
- a preflight report, a last-session queue report and a calibration agreement report in
  the shapes agreed with the calibration lane.

Every judgment it writes has backend ``synthetic`` and repeats the fixture's own grade, so the run's
scores do not move. Nothing here is a measurement; the run's indicators say so.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

from theoeval.artifacts import RunDir, atomic_write_text
from theoeval.export import export_run
from theoeval.hashing import sha256
from theoeval.judge.jobs import JobEvent, JudgeJob
from theoeval.judge.pilot import prepare_fixture_run
from theoeval.judge.pools import Candidate, PoolStore, Provenance, extend_pool
from theoeval.records import Judgment, ProviderSpan
from theoeval.sample import run_sample

MODEL = "claude-opus-5-6"
# Pools whose name starts with this are synthetic; the dashboard labels them. The real
# pilot's pool is "prayer-pool": the sample never writes a version of it.
SYNTHETIC_POOL_PREFIX = "synthetic-"
POOL_NAME = f"{SYNTHETIC_POOL_PREFIX}prayer-pool"
T0 = datetime(2026, 12, 20, 9, 0, tzinfo=UTC)


def _judgments(job: JudgeJob, try_no: int, *, status: str, grades: dict[str, int],
               sets: dict[str, Judgment]) -> list[Judgment]:
    batch = f"{job.job_id}#{try_no}"
    common = dict(case_id=job.case_id, task=job.task, rubric_version=job.rubric_version, backend="synthetic",
                  model=job.model, effort=job.effort, batch_id=batch, span_id=batch, repetition=job.repetition,
                  status=status)
    if job.task == "passage":
        out = []
        for i, it in enumerate(job.items):
            g = grades.get(it.passage_id) if status == "valid" else None
            # A passage with no fixture grade is written uncertain: the sample never invents one.
            st = status if status != "valid" or g is not None else "uncertain"
            out.append(Judgment(judgment_id=f"{batch}:{it.anon_id}", request_hash=it.request_hash or "",
                                subject_hash=it.subject_hash, passage_id=it.passage_id,
                                context_variant=job.context_variant, batch_position=i, grade=g,
                                **{**common, "status": st}))
        return out
    if job.task == "set":
        old = sets.get(job.subject_hash or "")
        if status == "valid" and old is None:
            common["status"] = "uncertain"  # no fixture grade to repeat: never invent one
        graded = common["status"] == "valid" and old is not None
        return [Judgment(judgment_id=f"{batch}:set", request_hash=job.request_hash or "", subject_hash=job.subject_hash or "",
                         complementarity=old.complementarity if graded and old else None,
                         holistic=old.holistic if graded and old else None, **common)]
    return []


def run_judging_sample(home: Path | None = None, run_id: str = "sample-judging") -> RunDir:
    rd = run_sample("prayer", home=home, run_id=run_id)
    home = rd.path.parent.parent
    prep = prepare_fixture_run("prayer", run_id=run_id, home=home, model=MODEL, effort="high", created_at=T0,
                               pool_name=POOL_NAME)
    run = prep.run

    existing = list(run.iter(Judgment))
    grades = {j.passage_id: j.grade for j in existing
              if j.task == "passage" and j.status == "valid" and j.context_variant == "raw" and j.passage_id
              and j.grade is not None}
    sets = {j.subject_hash: j for j in existing if j.task == "set" and j.status == "valid"}

    open_jobs = [j for j in prep.jobs if j.jobable]
    passages = [j for j in open_jobs if j.task == "passage"]
    set_jobs = [j for j in open_jobs if j.task == "set"]
    t = T0
    dispatches = 0

    def event(job: JudgeJob, try_no: int, state: str, *, used: int | None = None, detail: str | None = None) -> None:
        nonlocal t, dispatches
        started = t
        t += timedelta(seconds=40)
        span = f"{job.job_id}#{try_no}"
        if state == "dispatched":
            dispatches += 1
        else:  # one span per try, as the queue writes it; billed "fake", since no judge ran
            run.append(ProviderSpan(span_id=span, stage="judge", provider="synthetic", model=job.model,
                                    billing="fake", start_ns=int(started.timestamp() * 1e9),
                                    end_ns=int(t.timestamp() * 1e9), batch_id=span,
                                    usage={"output_tokens": float(used)} if used is not None else {},
                                    usage_known=used is not None))
        run.append(JobEvent(job_id=job.job_id, run_id=run_id, try_no=try_no, state=state, at=t,  # type: ignore[arg-type]
                            reserved_tokens=job.est_tokens, used_tokens=used,
                            span_id=span if state != "dispatched" else None, detail=detail))

    if passages:
        job = passages[0]
        event(job, 1, "dispatched")
        for jd in _judgments(job, 1, status="invalid", grades=grades, sets=sets):
            run.append(jd)
        event(job, 1, "invalid", used=job.est_tokens // 3, detail="output was not exactly one JSON object (synthetic)")
        event(job, 2, "dispatched")
        for jd in _judgments(job, 2, status="valid", grades=grades, sets=sets):
            run.append(jd)
        event(job, 2, "valid", used=job.est_tokens // 2)
    if set_jobs:
        job = set_jobs[0]
        event(job, 1, "dispatched")
        for jd in _judgments(job, 1, status="valid", grades=grades, sets=sets):
            run.append(jd)
        event(job, 1, "valid", used=job.est_tokens // 2)
    if len(set_jobs) > 1:
        job = set_jobs[1]
        event(job, 1, "dispatched")
        event(job, 1, "error", detail="the CLI exited 1 (synthetic)")
        event(job, 2, "dispatched")
        event(job, 2, "limit", detail="subscription usage limit reached; resets 14:00 UTC (synthetic)")

    # A later run found one more passage for the question: pool v2, not judged yet.
    store = PoolStore(home)
    v1 = prep.pool
    rep = v1.entries[0].passage
    later = rep.model_copy(update={"passage_id": f"{rep.passage_id}-later", "content_sha256": sha256("synthetic later find")})
    v2 = extend_pool(v1, [Candidate(case_id=v1.entries[0].case_id, passage=later, provenance=Provenance(
        run_id="synthetic-later-run", attempt_id="synthetic-later-run:a111:0", arm_id="a111", stage="display",
        passage_id=later.passage_id, displayed=True))], created_at=T0 + timedelta(hours=2))
    if v2 is not v1 and v2.version not in store.versions(v2.name):
        store.write(v2)

    resets = int((T0.replace(hour=14)).timestamp())
    atomic_write_text(run.path / "judge_preflight.json", json.dumps({
        "ok": True, "at": T0.isoformat(), "fingerprint": "synthetic", "model": MODEL, "effort": "high",
        "checks": [{"name": n, "ok": True, "detail": "synthetic: no check was run"} for n in
                   ("environment", "workdir", "account", "settings", "version", "auth", "extra_usage", "canary")],
        "identity_digest": None, "subscription_type": "max", "cli_version": "synthetic",
        "extra_usage_off_confirmed": "2026-12-20",
    }, indent=2) + "\n")
    atomic_write_text(run.path / "judge_queue.json", json.dumps({
        "stopped": "subscription_limit", "complete": False, "at": t.isoformat(), "resets_at": resets,
        "detail": "subscription usage limit reached (synthetic)", "dispatched": dispatches, "run_dispatched": dispatches,
        "limits": {"concurrency": 1, "max_tries": 3, "max_jobs": None, "max_tokens": 200_000},
    }, indent=2) + "\n")
    (run.path / "derived").mkdir(exist_ok=True)
    atomic_write_text(run.path / "derived" / "calibration_agreement.json", json.dumps(synthetic_agreement(run_id), indent=1) + "\n")
    atomic_write_text(run.path / "forecast.md", "# Calibration forecast (synthetic)\n\n"
                      "No calibration was planned; this text stands in for `forecast.md`.\n")
    export_run(run)
    return run


def synthetic_agreement(run_id: str) -> dict:
    """An agreement report in the calibration lane's shape, with invented numbers."""
    def ps(n, exact, within, severe, kappa):
        return {"n": n, "exact": exact, "within_one": within, "severe": severe, "kappa": kappa}
    return {
        "version": "agreement-v1", "run_id": run_id,
        "validity": {"b1": {"valid": 96, "invalid": 3, "uncertain": 1}, "b10": {"valid": 98, "invalid": 2}},
        "passage_repeat": {"b1": ps(300, 0.71, 0.96, 4, 0.82), "b5": ps(300, 0.68, 0.95, 6, 0.79),
                           "b10": ps(300, 0.66, 0.94, 7, 0.77), "b25": ps(300, 0.6, 0.9, 12, 0.7)},
        "passage_vs_single": {"b5": ps(100, 0.74, 0.97, 1, 0.84), "b10": ps(100, 0.7, 0.96, 2, 0.81),
                              "b25": ps(100, 0.62, 0.91, 5, 0.72)},
        "histograms": {"b1": {"0": 21, "1": 18, "2": 24, "3": 22, "4": 15}},
        "spread": {"b1": 1.31, "b10": 1.27},
        "set_repeat": {"complementarity": ps(40, 0.65, 0.95, 1, 0.71), "holistic": ps(40, 0.7, 0.98, 0, 0.76)},
        "set_order": {"complementarity": ps(20, 0.55, 0.9, 2, 0.6), "holistic": ps(20, 0.6, 0.95, 1, 0.66)},
        "preference_repeat": {"agreement": 0.8},
        "side_reversals": 2, "side_pairs": 20, "tie_mismatches": 1, "reversal_rate": 0.1,
        "preference_counts": {"first": 11, "second": 7, "tie": 2},
    }
