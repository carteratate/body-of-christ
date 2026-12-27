"""The judging queue: dispatch planned jobs to the subscription judge, safely and resumably.

- **Refuses without a passing preflight** for the same invocation, in a ``subscription``
  run, with a backend that bills as ``subscription``. A refused queue leaves every job
  pending; :func:`export_pending` writes them out.
- **Concurrency** starts at one; ``Limits.concurrency`` raises it.
- **Ceilings**: ``max_jobs`` and ``max_tokens`` per run, counting earlier sessions. A job's worst-case
  tokens are reserved before dispatch; a job that does not fit is not started, and the
  queue stops with ``token_ceiling``. Actual usage settles the reservation when the CLI
  reports it; when it does not, the whole reservation counts as used and the try is marked
  usage-unknown.
- **Pause**: ``should_pause()`` is polled before every dispatch; in-flight jobs finish.
- **Subscription limit**: the first ``limit`` stops scheduling, in-flight jobs drain, and
  the report lists what is left. A limited try is not a failed try. Nothing ever buys
  capacity or switches backend. The limit wins over anything that fails after the backend
  reported it (writing its span), and the session reports ``subscription_limit`` (or
  ``billing``, ``isolation_breach``) even when a pause or a ceiling stopped dispatch first.
- **One queue per run**: a second ``run_queue`` on the same run is refused (a lock file),
  so it cannot mark the first one's in-flight tries interrupted and judge them again.
- **Billing or isolation breach**: stops at once, like a limit, and the report says why.
  The run refuses to continue under any preflight older than the breach.
- **Retries** are capped (``max_tries`` per job): only invalid output, a backend error and
  an interrupted try count. Every try's judgments are kept, so invalid and uncertain
  attempts stay distinct.
- **Restart**: a job is done once it has a terminal event. On resume, a ``dispatched``
  event with no outcome is recorded ``interrupted`` (its usage is unknown) and the job
  retried within its cap; a try whose judgments were written but whose event was not is
  reconciled from those judgments, never judged again.

Records: jobs and events go to the run directory's ``judge_jobs.jsonl`` and
``judge_events.jsonl``, judgments to ``judgments.jsonl``, one ``ProviderSpan`` (billing
``subscription``, no dollars) per try to ``provider_spans.jsonl``.
"""

from __future__ import annotations

import bisect
import fcntl
import json
import time
from collections import Counter
from collections.abc import Callable, Iterable
from concurrent.futures import FIRST_COMPLETED, Future, ThreadPoolExecutor, wait
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from theoeval.artifacts import RunDir, atomic_write_text
from theoeval.hashing import passage_subject_hash
from theoeval.judge.anonymity import Ineligible, LeakError, TextStore, assert_no_leaks, identities, judge_item
from theoeval.judge.backend import CallResult, JudgeBackend, clean_env
from theoeval.judge.jobs import COUNTS_AS_TRY, TERMINAL, JobEvent, JudgeJob
from theoeval.judge.preflight import PreflightReport
from theoeval.judge.rubrics import SYSTEM_PROMPT, render
from theoeval.judge.validation import Shown, unjudgeable, validate
from theoeval.policy import PolicyRefused, SpendPolicy
from theoeval.records import Case, Judgment, Passage, ProviderSpan


class QueueRefused(RuntimeError):
    pass


QUEUE_SESSION = "judge_queue.json"  # the last session's report and limits (judgeview reads it)
REFUSAL_CHECKED = "judge_refusal_checked.json"  # the last billing or isolation stop the operator checked


def refusal_stamp(event: JobEvent) -> str:
    """How a refusal is named to the operator, and how ``--refusal-checked`` names it back."""
    return event.at.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


@dataclass(frozen=True)
class Limits:
    concurrency: int = 1
    max_jobs: int | None = None
    max_tokens: int | None = None
    max_tries: int = 3
    max_consecutive_errors: int = 3  # a CLI that fails fast (bad flag, logged out) stops the run

    def __post_init__(self) -> None:
        if self.concurrency < 1 or self.max_tries < 1:
            raise ValueError("concurrency and max_tries are at least 1")


@dataclass
class QueueReport:
    stopped: str  # done | paused | subscription_limit | billing | isolation_breach | record_failed | backend_errors | job_ceiling | token_ceiling
    counts: dict[str, int] = field(default_factory=dict)
    remaining: list[str] = field(default_factory=list)
    exhausted: list[str] = field(default_factory=list)
    tokens_used: int = 0  # this session
    tokens_unknown_tries: int = 0
    dispatched: int = 0  # this session
    run_dispatched: int = 0  # the whole run, which max_jobs caps
    run_tokens_used: int = 0  # the whole run, which max_tokens caps
    detail: str | None = None
    resets_at: int | None = None

    @property
    def complete(self) -> bool:
        """Every job ended valid, uncertain or abstained: nothing unjudgeable, nothing left."""
        return self.stopped == "done" and not self.remaining and not self.exhausted and not self.counts.get("unjudgeable")


def _now() -> datetime:
    return datetime.now(timezone.utc)


# Stops the backend (or the record) imposed, most serious first: the session reports the first
# of these that happened, over a pause or a ceiling, since resuming depends on it.
_HARD_STOPS = ("isolation_breach", "billing", "subscription_limit", "record_failed")


@dataclass
class JobBook:
    """Every job and the state of each, rebuilt from the run directory."""

    jobs: dict[str, JudgeJob]
    events: dict[str, list[JobEvent]]
    judged_tries: dict[str, set[int]]

    def tokens_used(self) -> int:
        """Tokens the run's finished tries used (their reservation where usage is unknown):
        what ``--max-tokens`` already counts, since that ceiling is per run."""
        return sum((e.used_tokens if e.used_tokens is not None else e.reserved_tokens)
                   for evs in self.events.values() for e in evs if e.state != "dispatched" and e.try_no >= 1)

    @classmethod
    def load(cls, run: RunDir) -> JobBook:
        jobs: dict[str, JudgeJob] = {}
        for j in run.iter(JudgeJob):
            jobs.setdefault(j.job_id, j)
        events: dict[str, list[JobEvent]] = {}
        for e in run.iter(JobEvent):
            events.setdefault(e.job_id, []).append(e)
        tried: dict[str, set[int]] = {}
        for jd in run.iter(Judgment):
            if jd.batch_id and "#" in jd.batch_id:
                job_id, _, n = jd.batch_id.rpartition("#")
                if n.isdigit() and job_id in jobs:
                    tried.setdefault(job_id, set()).add(int(n))
        return cls(jobs, events, tried)

    def last(self, job_id: str) -> JobEvent | None:
        evs = self.events.get(job_id)
        return evs[-1] if evs else None

    def state(self, job_id: str) -> str:
        e = self.last(job_id)
        return e.state if e else "pending"

    def tries(self, job_id: str) -> int:
        return sum(1 for e in self.events.get(job_id, []) if e.state in COUNTS_AS_TRY or e.state in TERMINAL)

    def sendable(self, job_id: str, max_tries: int = Limits.max_tries) -> bool:
        """Not finished, and with tries left: what a queue would still send."""
        return self.state(job_id) not in TERMINAL and self.tries(job_id) < max_tries

    def exhausted(self, job_id: str, max_tries: int = Limits.max_tries) -> bool:
        """Not finished, and out of tries."""
        return self.state(job_id) not in TERMINAL and self.tries(job_id) >= max_tries

    def complete_batches(self) -> dict[str, int]:
        """Each completed try's batch ID and item count: the tries whose judgments count
        (``pools.PoolGrades``). A try a crash left partly stored is not among them."""
        out = {}
        for job_id, evs in self.events.items():
            job = self.jobs.get(job_id)
            for e in evs:
                if job is not None and e.state in TERMINAL and e.try_no >= 1:
                    out[f"{job_id}#{e.try_no}"] = len(job.items) + len(job.items_b)
        return out

    def next_try(self, job_id: str) -> int:
        return max((e.try_no for e in self.events.get(job_id, [])), default=0) + 1


def judging_runs(runs: Path) -> list[Path]:
    """The run folders under ``runs`` that hold judge jobs, in name order."""
    return sorted(p for p in runs.iterdir() if (p / "judge_jobs.jsonl").exists()) if runs.exists() else []


def add_jobs(run: RunDir, jobs: Iterable[JudgeJob]) -> int:
    """Append planned jobs the run does not hold yet. Unjudgeable jobs are closed at once,
    with their unjudgeable judgments. Returns how many were added."""
    book = JobBook.load(run)
    added = 0
    for job in jobs:
        if job.run_id != run.manifest().run_id:
            raise QueueRefused(f"job {job.job_id} belongs to run {job.run_id}")
        if job.job_id in book.jobs:
            continue
        run.append(job)
        book.jobs[job.job_id] = job
        added += 1
        if not job.jobable:
            for jd in unjudgeable(job, "claude-subscription"):
                run.append(jd)
            run.append(JobEvent(job_id=job.job_id, run_id=job.run_id, try_no=0, state="unjudgeable", at=_now(),
                                detail=job.unjudgeable_reason))
    return added


def export_pending(run: RunDir, out: Path) -> int:
    """Write every job not yet done, one JSON object per line, for a later or manual run."""
    book = JobBook.load(run)
    rows = []
    for job_id, job in book.jobs.items():
        st = book.state(job_id)
        if st not in TERMINAL:
            rows.append(json.dumps({"job": json.loads(job.model_dump_json()), "state": st, "tries": book.tries(job_id)}))
    atomic_write_text(out, "".join(r + "\n" for r in rows))
    return len(rows)


@dataclass
class JudgeQueue:
    run: RunDir
    backend: JudgeBackend
    cases: dict[str, Case]
    passages: dict[str, Passage]
    texts: TextStore
    preflight: PreflightReport | None
    limits: Limits = field(default_factory=Limits)
    should_pause: Callable[[], bool] = lambda: False
    recheck: Callable[[Passage], bool] | None = None
    extra_forbidden: tuple[str, ...] = ()
    # The billing or isolation stop the operator checked (its time, as the refusal names it:
    # ``refusal_stamp``), after looking that extra usage is off and the session isolated. A new
    # preflight cannot see that: its attestation is a date, and the stop may be the same day.
    # It names one stop, so a flag left in a shell's history never acknowledges the next.
    refusal_checked: str | None = None

    def _refuse_unless_safe(self) -> None:
        manifest = self.run.manifest()
        policy = SpendPolicy.from_manifest(manifest)
        try:
            policy.check(self.backend)
        except PolicyRefused as e:
            raise QueueRefused(str(e)) from e
        if manifest.mode != "subscription":
            raise QueueRefused(f"a {manifest.mode} run does not judge on the subscription; judging needs mode subscription")
        if self.backend.billing != "subscription":
            raise QueueRefused("the judge backend must bill as subscription")
        if self.preflight is None or not self.preflight.ok:
            raise QueueRefused("no passing preflight; jobs stay pending (export_pending writes them)")
        if self.preflight.fingerprint != self.backend.fingerprint:
            raise QueueRefused("the preflight was made for a different judge command")
        # The account the preflight checked is the one every request runs on: the backend's
        # child gets exactly CLAUDE_CONFIG_DIR from its parent environment.
        checked = self.preflight.config_dir
        if checked is not None:
            parent = getattr(self.backend, "parent_env", None)
            named = clean_env(parent).get("CLAUDE_CONFIG_DIR") if parent is not None else None
            if named is None or Path(named).resolve() != Path(checked).resolve():
                raise QueueRefused(f"the preflight checked the account in {checked}, but this judge would run "
                                   f"on {named or 'no named account'}; run the preflight in the same shell")
        if self.preflight.model != self.backend.model or self.preflight.effort != self.backend.effort:
            raise QueueRefused("the preflight was made for a different model or effort; no substitution")
        self._forbidden = identities(self.passages.values(), [
            manifest.run_id, *(a.arm_id for a in manifest.arms), *(a.pipeline for a in manifest.arms),
            *self.extra_forbidden,
        ])

    # -- prompt --

    def _shown(self, job: JudgeJob) -> tuple[str, dict[str, Shown]]:
        case = self.cases.get(job.case_id)
        if case is None:
            raise Ineligible("the job's case is not in this run")
        variant = job.context_variant or "displayed"

        def build(items):
            out = []
            for it in items:
                p = self.passages.get(it.passage_id)
                if p is None:
                    raise Ineligible("the passage is not in this run")
                if p.content_sha256 != it.content_sha256:
                    raise Ineligible("passage text changed since the job was planned")
                p = p.model_copy(update={"context_sha256": it.context_sha256})
                # The judgment is filed under the item's subject: the judge must see exactly it.
                if passage_subject_hash(p, it.context_sha256) != it.subject_hash:
                    raise Ineligible("the passage's judge-visible facts changed since the job was planned")
                out.append(judge_item(p, it.anon_id, self.texts, variant, self.recheck))
            return out

        a = build(job.items)
        b = build(job.items_b) if job.items_b else None
        prompt = render(job.task, case.question, a, b)
        assert_no_leaks(prompt, self._forbidden)
        assert_no_leaks(SYSTEM_PROMPT, self._forbidden)
        shown = {it.anon_id: Shown(it.text, it.context) for it in (*a, *(b or []))}
        return prompt, shown

    # -- one try --

    def _try(self, job: JudgeJob, try_no: int) -> tuple[str, CallResult | None, str | None]:
        """One try. Returns (outcome, backend result, detail). Outcomes: a validation state
        (valid, uncertain, abstained, invalid), or limit, error, breach, billing, leak,
        unjudgeable."""
        try:
            prompt, shown = self._shown(job)
        except Ineligible as e:
            return "unjudgeable", None, str(e)
        except LeakError as e:
            # The same prompt would fail every time: close the job (it blocks complete
            # scoring and says why) rather than stop the run on every resume.
            return "unjudgeable", None, f"leak check: {e}"
        t0 = time.monotonic_ns()
        result = self.backend.call(prompt)
        t1 = time.monotonic_ns()
        span_id = f"{job.job_id}#{try_no}"
        try:
            self.run.append(ProviderSpan(
                span_id=span_id, stage="judge", provider=self.backend.name, model=result.resolved_model or job.model,
                billing="subscription", start_ns=t0, end_ns=max(t1, t0), batch_id=span_id,
                usage=result.usage, usage_known=result.usage_known,
            ))
        except Exception as e:  # noqa: BLE001 - what the backend said must still reach the scheduler
            # A limit, billing or breach outcome wins over anything that fails after it:
            # recorded as an error, it would not stop the queue.
            lost = f"span not written: {type(e).__name__}"
            if result.outcome != "ok":
                return result.outcome, result, "; ".join(x for x in (result.detail, lost) if x)
            return "error", result, lost
        if result.outcome != "ok":
            return result.outcome, result, result.detail
        try:
            verdict = validate(job, result.text or "", shown, try_no=try_no, backend=self.backend.name, span_id=span_id)
            for jd in verdict.judgments:
                self.run.append(jd)
        except Exception as e:  # noqa: BLE001 - keep the result, so its usage still counts
            return "error", result, f"after the call: {type(e).__name__}"
        return verdict.state, result, "; ".join(verdict.errors[:5]) or None

    # -- the loop --

    _STOPS = {"limit": "subscription_limit", "billing": "billing", "breach": "isolation_breach"}
    _EVENT = {"billing": "refused", "breach": "refused"}

    def run_queue(self) -> QueueReport:
        self._refuse_unless_safe()
        with open(self.run.path / "judge_queue.lock", "a") as lockfile:
            try:
                fcntl.flock(lockfile.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError as e:
                raise QueueRefused("another queue is judging this run; one queue per run") from e
            try:
                report = self._run_locked()
                self._write_session(report)
                return report
            finally:
                fcntl.flock(lockfile.fileno(), fcntl.LOCK_UN)

    def _run_locked(self) -> QueueReport:
        book = JobBook.load(self.run)
        assert self.preflight is not None
        since = datetime.fromisoformat(self.preflight.at)
        if any(e.state == "refused" and e.at >= since for evs in book.events.values() for e in evs):
            raise QueueRefused("a billing or isolation breach stopped this run after the preflight; run a new preflight")
        self._refuse_past_an_unchecked_refusal(book)
        self._reconcile(book)
        missing = sorted({
            job_id for job_id, job in book.jobs.items()
            if book.sendable(job_id, self.limits.max_tries) and (
                job.case_id not in self.cases
                or any(it.passage_id not in self.passages for it in (*job.items, *job.items_b))
            )
        })
        if missing:
            # The caller's inputs are incomplete: refuse, rather than close those jobs for good.
            raise QueueRefused(f"{len(missing)} open jobs name a case or passage this queue was not given")
        report = QueueReport(stopped="done")
        # The ceilings are per run: earlier sessions' dispatches and tokens count.
        prior_jobs = sum(1 for evs in book.events.values() for e in evs if e.state == "dispatched")
        prior_tokens = book.tokens_used()
        report.run_dispatched, report.run_tokens_used = prior_jobs, prior_tokens
        queue: list[JudgeJob] = []
        for jid, j in book.jobs.items():
            if book.sendable(jid, self.limits.max_tries):
                queue.append(j)
            elif book.exhausted(jid, self.limits.max_tries):
                report.exhausted.append(jid)

        rank = {j.job_id: i for i, j in enumerate(queue)}  # planning order, the order of judge_jobs.jsonl
        reserved = 0
        stop: list[str] = []
        inflight: dict[Future, tuple[JudgeJob, int, int]] = {}

        def append_event(ev: JobEvent) -> None:
            self.run.append(ev)
            book.events.setdefault(ev.job_id, []).append(ev)

        errors_in_row = 0
        hard_detail: dict[str, str | None] = {}

        def finish(job: JudgeJob, try_no: int, held: int, state: str, res: CallResult | None, detail: str | None) -> None:
            nonlocal reserved, errors_in_row
            if state in self._STOPS:
                # Stop first: if anything below fails, nothing is dispatched after it.
                stop.append(self._STOPS[state])
                hard_detail.setdefault(self._STOPS[state], detail)
                if state == "limit" and res is not None:
                    report.resets_at = res.resets_at or report.resets_at
            errors_in_row = errors_in_row + 1 if state == "error" else 0
            if errors_in_row >= self.limits.max_consecutive_errors and "backend_errors" not in stop:
                stop.append("backend_errors")
                report.detail = report.detail or f"{errors_in_row} backend errors in a row: {detail}"
            used = int(sum(res.usage.values())) if res is not None and res.usage_known else None
            # A try that never reached the backend spent nothing; unknown usage counts as the
            # whole reservation, so a ceiling never under-counts.
            spent = 0 if res is None else used if used is not None else held
            reserved -= held
            report.tokens_used += spent
            report.run_tokens_used += spent
            report.tokens_unknown_tries += res is not None and used is None
            if state == "unjudgeable":
                closed = job.model_copy(update={"unjudgeable_reason": f"at dispatch: {detail}"})
                for jd in unjudgeable(closed, self.backend.name):
                    self.run.append(jd.model_copy(update={"judgment_id": f"{jd.judgment_id}@{try_no}"}))
            append_event(JobEvent(
                job_id=job.job_id, run_id=job.run_id, try_no=try_no,
                state=self._EVENT.get(state, state),  # type: ignore[arg-type]
                at=_now(), reserved_tokens=held if res is not None else 0, used_tokens=used,
                span_id=f"{job.job_id}#{try_no}" if res is not None else None, detail=detail,
            ))
            if state in self._STOPS:
                queue.insert(0, job)  # not the job's fault: it stays pending
            elif state in COUNTS_AS_TRY:
                if book.tries(job.job_id) < self.limits.max_tries:
                    # Back near its planned place: callers plan what matters most first
                    # (displayed cards before intermediate passages), and a retry keeps that.
                    # Never ahead of the next waiting job, so a CLI that fails fast spreads its
                    # errors over jobs instead of spending one job's every try in a row.
                    at = bisect.bisect_left(queue, rank[job.job_id], key=lambda j: rank[j.job_id])
                    queue.insert(max(at, 1) if queue else 0, job)
                else:
                    report.exhausted.append(job.job_id)

        with ThreadPoolExecutor(max_workers=self.limits.concurrency) as pool:
            while True:
                while queue and not stop and len(inflight) < self.limits.concurrency:
                    try:
                        pause = self.should_pause()
                    except Exception as e:  # noqa: BLE001 - stop dispatching, but drain what is in flight
                        stop.append("record_failed")
                        hard_detail.setdefault("record_failed", f"could not check for a pause: {type(e).__name__}")
                        break
                    if pause:
                        stop.append("paused")
                        break
                    if self.limits.max_jobs is not None and report.run_dispatched >= self.limits.max_jobs:
                        stop.append("job_ceiling")
                        break
                    job = queue[0]
                    if self.limits.max_tokens is not None and (
                        report.run_tokens_used + reserved + job.est_tokens > self.limits.max_tokens
                    ):
                        stop.append("token_ceiling")
                        break
                    reserved += job.est_tokens
                    try_no = book.next_try(job.job_id)
                    try:
                        append_event(JobEvent(job_id=job.job_id, run_id=job.run_id, try_no=try_no,
                                              state="dispatched", at=_now(), reserved_tokens=job.est_tokens))
                    except Exception as e:  # noqa: BLE001 - the job stays pending; the tries in flight drain
                        reserved -= job.est_tokens
                        stop.append("record_failed")
                        hard_detail.setdefault("record_failed", f"could not record the dispatch of {job.job_id}: "
                                                                f"{type(e).__name__}")
                        break
                    queue.pop(0)
                    report.dispatched += 1
                    report.run_dispatched += 1
                    inflight[pool.submit(self._try, job, try_no)] = (job, try_no, job.est_tokens)
                if not inflight:
                    break
                done, _ = wait(inflight, return_when=FIRST_COMPLETED)
                for fut in done:
                    job, try_no, held = inflight.pop(fut)
                    try:
                        state, res, detail = fut.result()
                    except Exception as e:  # noqa: BLE001 - one job's crash must not lose the queue's state
                        state, res, detail = "error", None, type(e).__name__
                    try:
                        finish(job, try_no, held, state, res, detail)
                    except Exception as e:  # noqa: BLE001 - keep draining and recording the other tries
                        # Nothing more is dispatched; the try's outcome may be unrecorded, and a
                        # resume reconciles it from what was stored.
                        stop.append("record_failed")
                        hard_detail.setdefault("record_failed", f"could not record try {try_no} of {job.job_id} "
                                                                f"({state}): {type(e).__name__}")

        if stop:
            # A stop the backend imposed (a limit, billing, a breach) is what the session reports,
            # even when a pause or a ceiling came first: resuming needs to know it.
            hard = sorted({x for x in stop if x in _HARD_STOPS}, key=_HARD_STOPS.index)
            report.stopped = hard[0] if hard else stop[0]
            if hard:
                notes = [hard_detail.get(hard[0])]
                if "record_failed" in hard and hard[0] != "record_failed":
                    notes.append(hard_detail.get("record_failed"))
                report.detail = "; ".join(n for n in notes if n) or report.detail
        final = JobBook.load(self.run)
        report.counts = dict(Counter(final.state(j) for j in final.jobs))
        exhausted = set(report.exhausted)
        report.exhausted = sorted(exhausted)
        report.remaining = sorted(j for j in final.jobs if final.state(j) not in TERMINAL and j not in exhausted)
        return report

    def _refuse_past_an_unchecked_refusal(self, book: JobBook) -> None:
        """A session never resumes past a billing or isolation stop on the same attestation that
        let it happen: the operator reruns with ``refusal_checked`` naming that stop once they
        have looked, and that is recorded, so each stop needs it once."""
        refusals = [e for evs in book.events.values() for e in evs if e.state == "refused"]
        if not refusals:
            return
        last = max(refusals, key=lambda e: e.at)
        ack = self.run.path / REFUSAL_CHECKED
        through = None
        if ack.exists():
            try:
                through = datetime.fromisoformat(json.loads(ack.read_text("utf-8"))["through"])
            except (OSError, ValueError, KeyError, TypeError) as e:
                raise QueueRefused(f"{REFUSAL_CHECKED} is unreadable ({type(e).__name__}); rerun with --refusal-checked") from e
        if through is not None and last.at <= through:
            return
        stamp = refusal_stamp(last)
        if self.refusal_checked != stamp:
            named = f" (--refusal-checked names {self.refusal_checked}, not this stop)" if self.refusal_checked else ""
            raise QueueRefused(
                f"a billing or isolation stop ended an earlier session at {stamp}: {last.detail or 'refused'}{named}. "
                "Check at claude.ai that extra usage is off, and that the judge session has no tools or API "
                f"key, then rerun with --refusal-checked {stamp}")
        atomic_write_text(ack, json.dumps({"through": last.at.isoformat(), "at": _now().isoformat()}) + "\n")

    def _write_session(self, report: QueueReport) -> None:
        """The last session's report and limits, for the dashboard (``judgeview``): overwritten
        each session, atomically. The job and event files stay the record; this only says how the
        last session ended and which retry cap it applied."""
        doc = {**asdict(report), "complete": report.complete, "at": _now().isoformat(),
               "limits": asdict(self.limits)}
        try:
            atomic_write_text(self.run.path / QUEUE_SESSION, json.dumps(doc, indent=1, sort_keys=True) + "\n")
        except OSError:  # advisory: the judging is recorded; never lose the report over this file
            pass

    def _reconcile(self, book: JobBook) -> None:
        """Close tries a crash left open: judged but unrecorded, or dispatched and lost."""
        by_batch: dict[str, list[Judgment]] = {}
        for jd in self.run.iter(Judgment):
            if jd.batch_id:
                by_batch.setdefault(jd.batch_id, []).append(jd)
        for job_id, evs in book.events.items():
            last = evs[-1]
            if last.state != "dispatched":
                continue
            job = book.jobs[job_id]
            stored = by_batch.get(f"{job_id}#{last.try_no}", [])
            expected = len(job.items) if job.task == "passage" else 1
            if len(stored) == expected:
                states = {jd.status for jd in stored}
                state = "invalid" if "invalid" in states else "uncertain" if "uncertain" in states else (
                    "abstained" if states == {"abstained"} else "valid")
                detail = "reconciled from stored judgments after a restart"
            else:
                # Nothing stored, or a crash part-way through storing: judge it again.
                state, detail = "interrupted", "dispatched before a restart with no complete outcome; usage unknown"
            ev = JobEvent(job_id=job_id, run_id=job.run_id, try_no=last.try_no, state=state, at=_now(),  # type: ignore[arg-type]
                          reserved_tokens=last.reserved_tokens, detail=detail)
            self.run.append(ev)
            evs.append(ev)
