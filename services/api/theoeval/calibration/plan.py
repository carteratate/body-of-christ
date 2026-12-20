"""Turn a calibration manifest into a judging run, and forecast it before anything is sent.

:func:`prepare_calibration_run` writes a ``subscription`` run directory holding the
manifest (``calibration.json`` and the readable ``calibration.md``), the passages and their
text, a frozen calibration pool, and every job, each tagged with its *condition*
(``calibration_plan.json``):

- ``passage:b1`` / ``b5`` / ``b10`` / ``b25``: the question's pairs graded alone and in
  batches of 5, 10 and 25. A batch never mixes questions, and a question holds about ten
  pairs, so the b25 batches are filled with other passages the same question's runs saw
  (fillers are judged too, but agreement is computed on the pairs). Every passage keeps its
  intact text; a batch that does not fit is split, never cut.
- ``set`` and ``set:reversed``: each set in display order, and the probe sets reversed.
- ``preference:ab`` and ``preference:ba``: each comparison with both orientations, so side
  reversals are measured, not sampled.

Each is planned ``repeats`` times (three fresh draws). Nothing is dispatched here: the
judge queue runs the jobs, and :func:`forecast` is what Carter reads first.
"""

from __future__ import annotations

import dataclasses
import json
import random
import re
import statistics
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from theoeval.artifacts import ArtifactError, RunDir, atomic_write_text
from theoeval.calibration.manifest import CalibrationManifest, SetRef, render_markdown
from theoeval.calibration.sources import TEXTS, Source, write_texts
from theoeval.hashing import passage_subject_hash
from theoeval.judge.jobs import JudgeJob, plan_passage_jobs, plan_preference_job, plan_set_job
from theoeval.judge.pools import Candidate, Pool, PoolStore, Provenance, build_pool
from theoeval.judge.queue import JobBook, add_jobs
from theoeval.judge.rubrics import RUBRICS
from theoeval.judge.splitting import Budget
from theoeval.records import Case, Passage, ProviderSpan

BATCH_SIZES = (1, 5, 10, 25)
REPEATS = 3
PLAN_FILE = "calibration_plan.json"
MANIFEST_FILE = "calibration.json"


@dataclass
class CalibrationPlan:
    jobs: list[JudgeJob]
    conditions: dict[str, str]  # job_id -> condition
    set_origin: dict[str, str]  # set job_id -> the displayed set it judges (reversed probes too)
    pool: Pool
    pair_subjects: set[str]  # raw subject hashes of the manifest's pairs (not fillers)
    passages: dict[str, Passage] = field(default_factory=dict)
    texts: dict[str, str] = field(default_factory=dict)


def _source(sources: Sequence[Source], run_id: str) -> Source:
    for s in sources:
        if s.run_id == run_id:
            return s
    raise ArtifactError(f"the manifest names source run {run_id}, which was not given")


def _displayed(sources: Sequence[Source], ref: SetRef) -> list[Passage]:
    return _source(sources, ref.source_run).displayed(ref.attempt_id)


def plan_calibration(
    manifest: CalibrationManifest, sources: Sequence[Source], cases: dict[str, Case], *, run_id: str,
    model: str, effort: str | None, pool_name: str, created_at: datetime,
    batch_sizes: Sequence[int] = BATCH_SIZES, repeats: int = REPEATS, budget: Budget = Budget(),
) -> CalibrationPlan:
    rng = random.Random(manifest.seed)
    texts: dict[str, str] = {}
    passages: dict[str, Passage] = {}
    cands: list[Candidate] = []
    pair_subjects = {p.subject_hash for p in manifest.pairs}
    per_case: dict[str, set[str]] = {}  # case -> raw subjects to plan (pairs + fillers)

    def take(src: Source, case_id: str, p: Passage, stage: str) -> str:
        text = src.texts.get(p.content_sha256)
        if text is not None:
            texts[p.content_sha256] = text
        if p.context_sha256:
            ctx = src.texts.get(p.context_sha256)
            if ctx is not None:
                texts[p.context_sha256] = ctx
        passages[p.passage_id] = p
        cands.append(Candidate(case_id, p, Provenance(run_id=src.run_id, attempt_id="calibration", stage=stage,
                                                      passage_id=p.passage_id)))
        return passage_subject_hash(p.model_copy(update={"context_sha256": None}))

    want = max(batch_sizes)
    for q in manifest.questions:
        pairs = [p for p in manifest.pairs if p.case_id == q.case_id]
        subjects = set()
        for pair in pairs:
            src = _source(sources, pair.source_run)
            subjects.add(take(src, q.case_id, src.passages[pair.passage_id], "display"))
        if pairs:
            src = _source(sources, pairs[0].source_run)
            others = sorted((s for pid, s in src.sightings(q.case_id).items()
                             if pid not in {p.passage_id for p in pairs}), key=lambda s: s.passage.passage_id)
            rng.shuffle(others)
            for s in others[: max(0, want - len(pairs))]:
                subjects.add(take(src, q.case_id, s.passage, "fuse"))
        per_case[q.case_id] = subjects
    for s in manifest.sets:
        for p in _displayed(sources, s.set):
            take(_source(sources, s.set.source_run), s.case_id, p, "display")
    for c in manifest.comparisons:
        for ref in (c.first, c.second):
            for p in _displayed(sources, ref):
                take(_source(sources, ref.source_run), c.case_id, p, "display")

    pool = build_pool(pool_name, cands, created_at=created_at)
    from theoeval.judge.anonymity import DictTextStore

    store = DictTextStore(texts)
    jobs: list[JudgeJob] = []
    conditions: dict[str, str] = {}

    set_origin: dict[str, str] = {}

    def add(js: Sequence[JudgeJob], cond: str, origin: str | None = None) -> None:
        for j in js:
            if j.job_id not in conditions:
                jobs.append(j)
                conditions[j.job_id] = cond
                if origin is not None:
                    set_origin[j.job_id] = origin

    for q in manifest.questions:
        case = cases[q.case_id]
        pairs_only = {h for h in per_case.get(q.case_id, set()) if h in pair_subjects}
        for b in batch_sizes:
            only = per_case.get(q.case_id, set()) if b > len(pairs_only) else pairs_only
            sized = dataclasses.replace(budget, max_batch=b)
            add(plan_passage_jobs(run_id=run_id, case=case, pool=pool, texts=store, model=model, effort=effort,
                                  budget=sized, repetitions=repeats, only=only, plan_tag=f":b{b}"), f"passage:b{b}")
    for s in manifest.sets:
        shown = _displayed(sources, s.set)
        for rep in range(repeats):
            add([plan_set_job(run_id=run_id, case=cases[s.case_id], displayed=shown, displayed_set_hash=s.set.set_hash,
                              texts=store, model=model, effort=effort, budget=budget, repetition=rep)], "set",
                s.set.set_hash)
            if s.reversed_probe:
                add([plan_set_job(run_id=run_id, case=cases[s.case_id], displayed=list(reversed(shown)),
                                  displayed_set_hash=None, texts=store, model=model, effort=effort, budget=budget,
                                  repetition=rep)], "set:reversed", s.set.set_hash)
    for c in manifest.comparisons:
        first, second = _displayed(sources, c.first), _displayed(sources, c.second)
        for rep in range(repeats):
            for swap, cond in ((False, "preference:ab"), (True, "preference:ba")):
                add([plan_preference_job(run_id=run_id, case=cases[c.case_id], first=first, first_hash=c.first.set_hash,
                                         second=second, second_hash=c.second.set_hash, texts=store, model=model,
                                         effort=effort, budget=budget, repetition=rep, swap=swap)], cond)
    return CalibrationPlan(jobs=jobs, conditions=conditions, set_origin=set_origin, pool=pool, pair_subjects=pair_subjects,
                           passages=passages, texts=texts)


def prepare_calibration_run(
    manifest: CalibrationManifest, sources: Sequence[Source], cases: dict[str, Case], *, run_id: str,
    home: Path | None, model: str, effort: str | None, created_at: datetime,
    batch_sizes: Sequence[int] = BATCH_SIZES, repeats: int = REPEATS, budget: Budget = Budget(),
) -> tuple[RunDir, CalibrationPlan]:
    """Create the calibration run directory with every job pending. Refuses to reuse a run."""
    parent = sources[0].manifest
    # One pool per calibration run: a pilot of the same manifest plans other passages.
    pool_name = re.sub(r"[^a-z0-9._-]", "-", f"calibration-{manifest.name}-{run_id}".lower())
    plan = plan_calibration(manifest, sources, cases, run_id=run_id, model=model, effort=effort, pool_name=pool_name,
                            created_at=created_at, batch_sizes=batch_sizes, repeats=repeats, budget=budget)
    run = RunDir.create(parent.model_copy(update={
        "run_id": run_id, "parent_run_id": parent.run_id, "created_at": created_at, "mode": "subscription",
        "cap_usd": None, "authorized_by": None, "suite": f"calibration:{manifest.name}",
        "judge_version": "|".join(r.version for r in RUBRICS.values()),
    }), home)
    PoolStore(home).write(plan.pool)
    for p in plan.passages.values():
        run.append(p)
    write_texts(run.path / TEXTS, plan.texts)
    atomic_write_text(run.path / MANIFEST_FILE, manifest.model_dump_json(indent=1) + "\n")
    atomic_write_text(run.path / "calibration.md", render_markdown(manifest) + "\n")
    atomic_write_text(run.path / PLAN_FILE, json.dumps({
        "conditions": plan.conditions, "set_origin": plan.set_origin, "pair_subjects": sorted(plan.pair_subjects),
        "pool": {"name": plan.pool.name, "version": plan.pool.version},
        "batch_sizes": list(batch_sizes), "repeats": repeats,
    }, indent=1) + "\n")
    add_jobs(run, plan.jobs)
    return run, plan


def load_plan(run: RunDir) -> dict:
    path = run.path / PLAN_FILE
    if not path.exists():
        raise ArtifactError(f"{run.path} is not a calibration run (no {PLAN_FILE})")
    return json.loads(path.read_text("utf-8"))


# --- Forecast -------------------------------------------------------------------------


@dataclass
class PilotUsage:
    """What a pilot run measured: actual tokens as a share of the queue's reservation."""

    run_id: str
    tries: int
    ratios: dict[str, list[float]]  # task -> actual/reserved per try with known usage
    unknown: int

    def ratio(self, task: str) -> tuple[float, float, float] | None:
        r = self.ratios.get(task) or [x for v in self.ratios.values() for x in v]
        if not r:
            return None
        return min(r), statistics.median(r), max(r)


def pilot_usage(run: RunDir) -> PilotUsage:
    """Read a judged run's spans and events: tokens used per try against the reservation."""
    book = JobBook.load(run)
    spans = {s.span_id: s for s in run.iter(ProviderSpan) if s.stage == "judge"}
    ratios: dict[str, list[float]] = {}
    unknown = tries = 0
    for job_id, evs in book.events.items():
        job = book.jobs.get(job_id)
        for e in evs:
            if job is None or e.state == "dispatched" or e.try_no < 1 or not e.span_id:
                continue
            tries += 1
            span = spans.get(e.span_id)
            if span is None or not span.usage_known or not e.reserved_tokens:
                unknown += 1
                continue
            ratios.setdefault(job.task, []).append(sum(span.usage.values()) / e.reserved_tokens)
    return PilotUsage(run_id=run.manifest().run_id, tries=tries, ratios=ratios, unknown=unknown)


@dataclass
class Forecast:
    jobs: dict[str, int]
    items: dict[str, int]
    reserved_tokens: dict[str, int]
    expected_tokens: tuple[int, int, int] | None  # low, median, high
    pilot: str | None
    windows: tuple[float, float] | None  # 5-hour windows (median, high), if a window size is given
    tokens_per_window: int | None
    unjudgeable: int

    @property
    def total_jobs(self) -> int:
        return sum(self.jobs.values())

    @property
    def total_reserved(self) -> int:
        return sum(self.reserved_tokens.values())


def forecast(plan_jobs: Sequence[JudgeJob], conditions: dict[str, str], *, pilot: PilotUsage | None = None,
             tokens_per_window: int | None = None) -> Forecast:
    """Requests and tokens the calibration will use, before anything is sent.

    Without a pilot, only the reservation (the queue's per-job upper estimate) is known.
    With one, expected tokens scale each job's reservation by the pilot's measured
    actual-to-reserved ratios for its task (low, median, high). The plan gives no token
    allowance for the subscription, so windows are shown only when the operator supplies
    ``tokens_per_window`` from experience; otherwise the impact is stated in requests and
    tokens alone.
    """
    jobs: Counter[str] = Counter()
    items: Counter[str] = Counter()
    reserved: Counter[str] = Counter()
    low = mid = high = 0.0
    have_pilot = pilot is not None and pilot.ratio("passage") is not None
    unjudgeable = 0
    for j in plan_jobs:
        if not j.jobable:
            unjudgeable += 1
            continue
        cond = conditions.get(j.job_id, j.task)
        jobs[cond] += 1
        items[cond] += len(j.items) + len(j.items_b)
        reserved[cond] += j.est_tokens
        if have_pilot:
            assert pilot is not None
            r = pilot.ratio(j.task)
            assert r is not None
            low += j.est_tokens * r[0]
            mid += j.est_tokens * r[1]
            high += j.est_tokens * r[2]
    expected = (int(low), int(mid), int(high)) if have_pilot else None
    basis = expected[1:] if expected else (sum(reserved.values()), sum(reserved.values()))
    windows = (basis[0] / tokens_per_window, basis[1] / tokens_per_window) if tokens_per_window else None
    return Forecast(jobs=dict(jobs), items=dict(items), reserved_tokens=dict(reserved), expected_tokens=expected,
                    pilot=pilot.run_id if pilot else None, windows=windows, tokens_per_window=tokens_per_window,
                    unjudgeable=unjudgeable)


def render_forecast(f: Forecast) -> str:
    lines = ["# Calibration forecast", "",
             "Read this before starting. Judging uses the shared Claude subscription; it costs no dollars, and "
             "the queue pauses at the subscription limit.", "",
             "| Condition | Requests | Passages shown | Reserved tokens |", "|---|---|---|---|"]
    for cond in sorted(f.jobs):
        lines.append(f"| {cond} | {f.jobs[cond]} | {f.items[cond]} | {f.reserved_tokens[cond]:,} |")
    lines += [f"| **Total** | **{f.total_jobs}** | **{sum(f.items.values())}** | **{f.total_reserved:,}** |", ""]
    if f.unjudgeable:
        lines += [f"{f.unjudgeable} planned jobs are unjudgeable (too large or ineligible) and will not be sent.", ""]
    if f.expected_tokens:
        lo, mid, hi = f.expected_tokens
        lines.append(f"Expected tokens, scaled by pilot `{f.pilot}`: {mid:,} (range {lo:,} to {hi:,}).")
    else:
        lines.append("No pilot measured yet: expected tokens are unknown. The reservation above is an upper "
                     "estimate per job, not a hard bound (thinking is not budgeted). Run the pilot first.")
    if f.windows:
        lines.append(f"At {f.tokens_per_window:,} tokens per 5-hour window (operator's figure): about "
                     f"{f.windows[0]:.1f} windows, up to {f.windows[1]:.1f}.")
    else:
        lines.append("The plan gives the subscription no token allowance, so the number of usage windows "
                     "is not forecast. Pass --tokens-per-window from experience to see one.")
    lines += ["", "Suggested ceiling: `--max-tokens "
              f"{(f.expected_tokens[2] if f.expected_tokens else f.total_reserved):,}`".replace(",", "")
              + " (the queue stops cleanly before passing it)."]
    return "\n".join(lines)

