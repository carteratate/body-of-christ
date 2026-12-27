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
from theoeval.judge.jobs import COUNTS_AS_TRY, TERMINAL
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
    fillers: dict[str, int] = field(default_factory=dict)  # case -> b25 fillers judged
    short: dict[str, int] = field(default_factory=dict)  # case -> passages in a largest batch below its size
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
    fillers: dict[str, int] = {}
    short: dict[str, int] = {}

    def take(src: Source, case_id: str, p: Passage) -> str:
        text = src.texts.get(p.content_sha256)
        if text is not None:
            texts[p.content_sha256] = text
        if p.context_sha256:
            ctx = src.texts.get(p.context_sha256)
            if ctx is not None:
                texts[p.context_sha256] = ctx
        # Text and judge-visible facts (date, title, author...): the queue refuses a job whose
        # facts changed, so a repaired date in one run would fail its jobs mid-run.
        raw = passage_subject_hash(p)
        known = passages.get(p.passage_id)
        if known is not None and raw != passage_subject_hash(known):
            raise ValueError(f"passage {p.passage_id} has different text or attribution in two source runs (the "
                             f"second is {src.run_id}): calibrate from one corpus version")
        passages[p.passage_id] = p
        cands.append(Candidate(case_id, p, Provenance(run_id=src.run_id, attempt_id="calibration", stage="calibration",
                                                      passage_id=p.passage_id)))
        return raw

    want = max(batch_sizes)
    for q in manifest.questions:
        pairs = [p for p in manifest.pairs if p.case_id == q.case_id]
        subjects = set()
        for pair in pairs:
            src = _source(sources, pair.source_run)
            subjects.add(take(src, q.case_id, src.passages[pair.passage_id]))
        if pairs:
            src = _source(sources, pairs[0].source_run)
            others = sorted((s for pid, s in src.sightings(q.case_id).items()
                             if pid not in {p.passage_id for p in pairs} and src.has_text(s.passage)),
                            key=lambda s: s.passage.passage_id)
            rng.shuffle(others)
            for s in others[: max(0, want - len(pairs))]:
                subjects.add(take(src, q.case_id, s.passage))
            fillers[q.case_id] = len(subjects) - len(pairs)
            if len(subjects) < want:
                short[q.case_id] = len(subjects)
        per_case[q.case_id] = subjects
    for s in manifest.sets:
        for p in _displayed(sources, s.set):
            take(_source(sources, s.set.source_run), s.case_id, p)
    for c in manifest.comparisons:
        for ref in (c.first, c.second):
            for p in _displayed(sources, ref):
                take(_source(sources, ref.source_run), c.case_id, p)

    pool = build_pool(pool_name, cands, created_at=created_at)
    from theoeval.judge.anonymity import DictTextStore

    store = DictTextStore(texts)
    jobs: list[JudgeJob] = []
    conditions: dict[str, str] = {}

    set_origin: dict[str, str] = {}

    def add(js: Sequence[JudgeJob], cond: str, origin: str | None = None) -> None:
        for j in js:
            if j.job_id in conditions and conditions[j.job_id] != cond:
                raise ValueError(f"one job would serve both {conditions[j.job_id]} and {cond}: the manifest holds a "
                                 "set and its own reverse; choose another set")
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
                                  budget=sized, repetitions=repeats, only=only, plan_tag=f":b{b}",
                                  variants=("raw",)), f"passage:b{b}")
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
                           fillers=fillers, short=short,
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
    filler_note = ["", "## Batch-25 fillers", "",
                   "Batches never mix questions, so each question's 25-passage batches are filled with other "
                   "passages its runs saw. They are judged too; agreement uses the pairs above only.", ""]
    big = max(batch_sizes)
    filler_note += [f"- `{cid}`: {n} fillers" + (f" (short: a batch of {plan.short[cid]}, not {big})" if cid in plan.short else "")
                    for cid, n in sorted(plan.fillers.items())]
    atomic_write_text(run.path / "calibration.md", render_markdown(manifest) + "\n" + "\n".join(filler_note) + "\n")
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
    """What a pilot run measured, per task: actual tokens per try against the reservation.

    A call's usage is mostly a fixed overhead (the CLI's own prompt, cache reads) plus a part
    that grows with the batch, so it is modelled as ``a + b * reserved`` per task, fitted by
    least squares when the pilot judged at least two job sizes. With one size only, the fit
    degenerates to a ratio and the forecast says so: a pilot at one batch size can understate
    other sizes.
    """

    run_id: str
    points: dict[str, list[tuple[int, float]]]  # task -> (reserved, used) per measured try
    tries: int  # tries with an outcome (terminal or counted), measured or not
    jobs: int  # distinct jobs those tries belonged to
    unknown: int

    @property
    def tries_per_job(self) -> float:
        return self.tries / self.jobs if self.jobs else 1.0

    def model(self, task: str) -> UsageModel | None:
        """The task's usage model, or None with no data at all."""
        pts = self.points.get(task)
        basis = "measured"
        if not pts:
            pts = [x for v in self.points.values() for x in v]
            basis = "no pilot measurement for this task; using every task's, at its high end"
        if not pts:
            return None
        xs = [float(r) for r, _ in pts]
        ys = [u for _, u in pts]
        if len(set(xs)) >= 2:
            mx, my = statistics.fmean(xs), statistics.fmean(ys)
            b = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / sum((x - mx) ** 2 for x in xs)
            a = my - b * mx
            if b < 0:  # noise; never let a bigger job forecast fewer tokens
                a, b = 0.0, my / mx
        else:
            a, b = 0.0, statistics.fmean(ys) / xs[0]
            if basis == "measured":
                basis = "measured at one job size only; other sizes may be understated"
        preds = [max(a + b * x, 1.0) for x in xs]
        factors = [y / p for y, p in zip(ys, preds)]
        lo, hi = min(factors), max(factors)
        if basis.startswith("no pilot"):
            lo = hi
        return UsageModel(a, b, lo, hi, basis, min(xs), max(xs), max(y / x for x, y in zip(xs, ys)))


@dataclass(frozen=True)
class UsageModel:
    a: float
    b: float
    low: float  # factors on the fit's prediction
    high: float
    basis: str
    x_min: float  # the reservations the pilot measured
    x_max: float
    worst_ratio: float  # the highest used/reserved the pilot saw

    def predict(self, reserved: int) -> tuple[float, float, float, bool]:
        """(low, median, high, extrapolated) tokens for one job. Outside the measured range a
        line fitted on a narrow span can bend the wrong way, so the high end is the larger of
        the fit and the worst measured ratio applied to this job."""
        pred = max(self.a + self.b * reserved, 1.0)
        unmeasured = self.basis.startswith("no pilot")
        out = not (self.x_min <= reserved <= self.x_max)
        high = pred * max(self.high, 1.0)
        if out or unmeasured:
            high = max(high, reserved * self.worst_ratio)
        mid = high if unmeasured else pred
        return pred * self.low, mid, high, out


# Only tries that reached an outcome measure usage: a limit or a refused try barely ran.
_MEASURED = TERMINAL | COUNTS_AS_TRY


def pilot_usage(run: RunDir) -> PilotUsage:
    """Read a judged run's spans and events: tokens used per try against the reservation."""
    book = JobBook.load(run)
    spans = {s.span_id: s for s in run.iter(ProviderSpan) if s.stage == "judge"}
    points: dict[str, list[tuple[int, float]]] = {}
    unknown = tries = 0
    jobs: set[str] = set()
    for job_id, evs in book.events.items():
        job = book.jobs.get(job_id)
        for e in evs:
            if job is None or e.state not in _MEASURED or e.try_no < 1 or not e.span_id:
                continue
            tries += 1
            jobs.add(job_id)
            span = spans.get(e.span_id)
            if span is None or not span.usage_known or not e.reserved_tokens:
                unknown += 1
                continue
            points.setdefault(job.task, []).append((e.reserved_tokens, sum(span.usage.values())))
    return PilotUsage(run_id=run.manifest().run_id, points=points, tries=tries, jobs=len(jobs), unknown=unknown)


@dataclass
class Forecast:
    jobs: dict[str, int]
    items: dict[str, int]
    reserved_tokens: dict[str, int]
    expected_tokens: tuple[int, int, int] | None  # low, median, high, retries included
    pilot: str | None
    windows: tuple[float, float] | None  # 5-hour windows (median, high), if a window size is given
    tokens_per_window: int | None
    unjudgeable: int
    max_tries: int = 3
    tries_per_job: float = 1.0
    bases: dict[str, str] = field(default_factory=dict)  # task -> how its expectation was made
    used_tokens: int = 0  # what earlier sessions of the run used: --max-tokens counts it too

    @property
    def total_jobs(self) -> int:
        return sum(self.jobs.values())

    @property
    def total_reserved(self) -> int:
        return sum(self.reserved_tokens.values())


def forecast(plan_jobs: Sequence[JudgeJob], conditions: dict[str, str], *, pilot: PilotUsage | None = None,
             tokens_per_window: int | None = None, max_tries: int = 3) -> Forecast:
    """Requests and tokens the calibration will use, before anything is sent.

    Without a pilot, only the reservation (the queue's per-job estimate) is known, and every
    job can be tried up to ``max_tries`` times. With one, each job's expected tokens come
    from the pilot's per-task model (``PilotUsage.model``), scaled by the pilot's tries per
    job. The plan gives the subscription no token allowance, so windows are shown only when
    the operator supplies ``tokens_per_window`` from experience.
    """
    jobs: Counter[str] = Counter()
    items: Counter[str] = Counter()
    reserved: Counter[str] = Counter()
    low = mid = high = 0.0
    bases: dict[str, str] = {}
    models: dict[str, UsageModel | None] = {}
    extrapolated: Counter[str] = Counter()
    unjudgeable = 0
    for j in plan_jobs:
        if not j.jobable:
            unjudgeable += 1
            continue
        cond = conditions.get(j.job_id, j.task)
        jobs[cond] += 1
        items[cond] += len(j.items) + len(j.items_b)
        reserved[cond] += j.est_tokens
        if pilot is not None:
            if j.task not in models:
                fitted = pilot.model(j.task)
                models[j.task] = fitted
                if fitted is not None:
                    bases[j.task] = fitted.basis
            m = models[j.task]
            if m is not None:
                lo_j, mid_j, hi_j, out = m.predict(j.est_tokens)
                low += lo_j
                mid += mid_j
                high += hi_j
                extrapolated[j.task] += out
    tpj = pilot.tries_per_job if pilot is not None else 1.0
    measured = pilot is not None and all(models.get(t) is not None for t in {j.task for j in plan_jobs if j.jobable})
    for task, n in extrapolated.items():
        if n:
            bases[task] = f"{bases.get(task, '')}; {n} jobs are outside the sizes the pilot measured (high end widened)"
    expected = (int(low * tpj), int(mid * tpj), int(high * tpj)) if measured and models else None
    basis = expected[1:] if expected else (sum(reserved.values()), sum(reserved.values()) * max_tries)
    windows = (basis[0] / tokens_per_window, basis[1] / tokens_per_window) if tokens_per_window else None
    return Forecast(jobs=dict(jobs), items=dict(items), reserved_tokens=dict(reserved), expected_tokens=expected,
                    pilot=pilot.run_id if pilot else None, windows=windows, tokens_per_window=tokens_per_window,
                    unjudgeable=unjudgeable, max_tries=max_tries, tries_per_job=tpj, bases=bases)


def open_forecast(book: JobBook, conditions: dict[str, str], pilot: str | None,
                  tokens_per_window: int | None) -> tuple[str, list[JudgeJob]]:
    """The forecast of what the queue would still send (before judging, every job; after, what
    is left), and those jobs. Unjudgeable jobs are closed when planned; they stay in so the
    forecast still counts them."""
    open_jobs = [j for jid, j in book.jobs.items() if not j.jobable or book.sendable(jid)]
    f = forecast(open_jobs, conditions, pilot=pilot_usage(RunDir.open(pilot)) if pilot else None,
                 tokens_per_window=tokens_per_window)
    f.used_tokens = book.tokens_used()
    return render_forecast(f), open_jobs


def render_forecast(f: Forecast) -> str:
    lines = ["# Calibration forecast", "",
             "Read this before starting. Judging uses the shared Claude subscription; it costs no dollars, and "
             "the queue pauses at the subscription limit.", "",
             "| Condition | Requests | Passages shown | Reserved tokens |", "|---|---|---|---|"]
    for cond in sorted(f.jobs):
        lines.append(f"| {cond} | {f.jobs[cond]} | {f.items[cond]} | {f.reserved_tokens[cond]:,} |")
    lines += [f"| **Total** | **{f.total_jobs}** | **{sum(f.items.values())}** | **{f.total_reserved:,}** |", "",
              f"Each request can be retried: up to {f.max_tries} tries per job, so at most "
              f"{f.total_jobs * f.max_tries:,} requests.", ""]
    if f.unjudgeable:
        lines += [f"{f.unjudgeable} planned jobs are unjudgeable (too large or ineligible) and will not be sent.", ""]
    if f.expected_tokens:
        lo, mid, hi = f.expected_tokens
        lines.append(f"Expected tokens, from pilot `{f.pilot}` at {f.tries_per_job:.2f} tries per job: {mid:,} "
                     f"(range {lo:,} to {hi:,}).")
        for task, basis in sorted(f.bases.items()):
            lines.append(f"- {task}: {basis}")
    else:
        lines.append("No usable pilot measurement: expected tokens are unknown. The reservation is a per-job "
                     "estimate, not a hard bound (thinking is not budgeted), and retries can multiply it. "
                     "Run the pilot first.")
    if f.windows:
        lines.append(f"At {f.tokens_per_window:,} tokens per 5-hour window (operator's figure): about "
                     f"{f.windows[0]:.1f} windows, up to {f.windows[1]:.1f}.")
    else:
        lines.append("The plan gives the subscription no token allowance, so the number of usage windows "
                     "is not forecast. Pass --tokens-per-window from experience to see one.")
    ceiling = f.used_tokens + (f.expected_tokens[2] if f.expected_tokens else f.total_reserved * f.max_tries)
    spent = (f" It includes the {f.used_tokens:,} tokens this run has already used: the ceiling is for the "
             "whole run." if f.used_tokens else "")
    lines += ["", f"Suggested ceiling: `--max-tokens {ceiling}` (the queue stops cleanly before passing it; "
              f"rerun with a higher one to continue).{spent}"]
    return "\n".join(lines)


# --- Extending a fixed sample to more repeats ------------------------------------------------

EXTENDED = "passage:b1:x"  # + the draw count: the fixed sample's condition


def extend_repeats(run: RunDir, *, cases: dict[str, Case], texts, sample: int = 20, seed: int = 0, to: int = 5,
                   budget: Budget = Budget()) -> list[JudgeJob]:
    """Bring a fixed, seeded sample of the manifest's pairs to ``to`` single-passage draws
    ("extend a fixed sample to five if capacity allows"). The sample is chosen without looking
    at grades. Its extra draws carry the condition ``passage:b1:x<to>`` so the agreement
    report shows the sample's draws apart and every other figure keeps its three repeats."""
    plan = load_plan(run)
    repeats = int(plan["repeats"])
    if to <= repeats:
        raise ValueError(f"the run already plans {repeats} repeats")
    if to % 2 == 0:
        raise ValueError("to is odd, so the median is one of the draws")
    recorded = plan.get("extended_with")
    if recorded is not None and recorded != {"sample": sample, "seed": seed, "to": to}:
        raise ValueError(f"the run was extended with {recorded}; one fixed sample per run")
    if 1 not in plan["batch_sizes"]:
        raise ValueError("the run judged no single passages to extend")
    pool = PoolStore(run.path.parent.parent).read(plan["pool"]["name"], plan["pool"]["version"])
    subjects = sorted(plan["pair_subjects"])
    chosen = set(random.Random(f"extend:{seed}").sample(subjects, min(sample, len(subjects))))
    model, effort = next((j.model, j.effort) for j in run.iter(JudgeJob))
    cond = f"{EXTENDED}{to}"
    single = dataclasses.replace(budget, max_batch=1)
    jobs: list[JudgeJob] = []
    for case_id in sorted({e.case_id for e in pool.entries if e.subject_hash in chosen}):
        only = {e.subject_hash for e in pool.entries if e.case_id == case_id and e.subject_hash in chosen}
        jobs += plan_passage_jobs(run_id=run.manifest().run_id, case=cases[case_id], pool=pool, texts=texts, model=model,
                                  effort=effort, budget=single, repetitions=to - repeats, only=only, plan_tag=":b1",
                                  variants=("raw",), first_repetition=repeats)
    plan["conditions"].update({j.job_id: cond for j in jobs})
    plan.setdefault("extended", {})[cond] = sorted(chosen)
    plan["extended_with"] = {"sample": sample, "seed": seed, "to": to}
    atomic_write_text(run.path / PLAN_FILE, json.dumps(plan, indent=1) + "\n")
    add_jobs(run, jobs)
    return jobs
