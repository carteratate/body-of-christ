"""One judging session on the subscription: preflight, then the queue (the only part of the
judge that starts the real CLI). Carter runs it; tests inject a fake port.

The model and effort are the ones the run's jobs were planned with, never a flag: a session
that judged with another model would file its grades under the planned one. The preflight
report is written into the run only when it passes (a failed one is kept apart), and a failed
preflight leaves every job pending. A run is judged on one account: a passing preflight on
another account than the one that already judged it is refused, because the run's
measurement names one account.
"""

from __future__ import annotations

import argparse
import json
import os
import tempfile
from collections.abc import Callable
from datetime import date
from pathlib import Path

from theoeval.artifacts import RunDir
from theoeval.judge.anonymity import TextStore
from theoeval.judge.backend import ClaudeSubscriptionBackend, CliPort, Invocation, SubprocessPort
from theoeval.judge.preflight import PreflightReport, preflight, write_report
from theoeval.judge.queue import JobBook, JudgeQueue, Limits, QueueRefused
from theoeval.records import Case, Passage

PREFLIGHT = "judge_preflight.json"  # the passing preflight of the account that judges the run
PREFLIGHT_FAILED = "judge_preflight_failed.json"


def add_judging_options(p: argparse.ArgumentParser) -> None:
    """The options of every command that judges on the subscription."""
    p.add_argument("--extra-usage-off-confirmed", type=date.fromisoformat, default=None)
    p.add_argument("--refusal-checked", metavar="STOP", default=None,
                   help="the billing or isolation stop you checked (the time the refusal names): extra usage off, session isolated")
    p.add_argument("--max-jobs", type=int, default=None)
    p.add_argument("--max-tokens", type=int, default=None)
    p.add_argument("--concurrency", type=int, default=1)


def show_checks(report: PreflightReport, out: Callable[[str], None] = print) -> None:
    for c in report.checks:
        out(f"{'ok ' if c.ok else 'NO '} {c.name:12} {c.detail}")
    for line in report.canary_unrecognised:
        out(f"    unrecognised: {line}")


def record_preflight(run_path: Path, report: PreflightReport) -> str | None:
    """Write ``report`` into the run, or say why this session must not judge it. A failed
    preflight goes to its own file, so it never replaces the account that judged."""
    if not report.ok:
        write_report(report, run_path / PREFLIGHT_FAILED)
        return "jobs stay pending; `python -m theoeval.judge export` writes them out"
    path = run_path / PREFLIGHT
    if path.exists():
        try:
            before = json.loads(path.read_text("utf-8"))
        except (OSError, ValueError) as e:
            return f"{PREFLIGHT} is unreadable ({type(e).__name__}): cannot tell which account judged this run"
        if before.get("ok"):
            was, now = before.get("config_dir"), report.config_dir
            other_dir = bool(was and now and Path(was).resolve() != Path(now).resolve())
            other_id = bool(before.get("identity_digest") and report.identity_digest
                            and before["identity_digest"] != report.identity_digest)
            if other_dir or other_id:
                return (f"this run was judged on the account in {was or 'another login'}; finish it there "
                        "(after its limit resets): a run's measurement names one account")
    write_report(report, path)
    return None


def judge_session(
    run: RunDir, *, cases: dict[str, Case], texts: TextStore, extra_usage_off_confirmed: date | None,
    limits: Limits = Limits(), port: CliPort | None = None, workdir: Path | None = None,
    out: Callable[[str], None] = print, refusal_checked: str | None = None,
) -> int:
    """Judge a prepared run's open jobs. Returns 0 when the queue finished, 3 when it was
    refused or stopped early (rerun the same command to resume)."""
    planned = {(job.model, job.effort) for job in JobBook.load(run).jobs.values()}
    if len(planned) != 1:
        out(f"refused: the run's jobs name {len(planned)} model and effort pairs; judge one at a time")
        return 3
    model, effort = planned.pop()
    inv = Invocation(model=model, effort=effort)
    workdir = workdir or Path(tempfile.mkdtemp(prefix="theoeval-judge-", dir="/tmp"))
    port = port or SubprocessPort()
    env = dict(os.environ)  # one copy: the account the preflight checks is the one the backend uses
    report = preflight(port, workdir, invocation=inv, parent_env=env,
                       extra_usage_off_confirmed=extra_usage_off_confirmed)
    show_checks(report, out)
    refused = record_preflight(run.path, report)
    if refused:
        out(f"refused: {refused}")
        return 3
    q = JudgeQueue(
        run=run, backend=ClaudeSubscriptionBackend(port, workdir, inv, parent_env=env), cases=cases,
        passages={p.passage_id: p for p in run.iter(Passage)}, texts=texts, preflight=report, limits=limits,
        should_pause=lambda: (run.path / "PAUSE").exists(), refusal_checked=refusal_checked,
    )
    try:
        r = q.run_queue()
    except QueueRefused as e:
        out(f"refused: {e}")
        return 3
    out(f"stopped: {r.stopped}; dispatched {r.dispatched}; tokens {r.tokens_used} "
        f"({r.tokens_unknown_tries} tries with unknown usage); run total {r.run_tokens_used}; states {r.counts}; "
        f"remaining {len(r.remaining)}; exhausted {len(r.exhausted)}")
    if r.detail:
        out(f"detail: {r.detail}")
    return 0 if r.stopped == "done" else 3
