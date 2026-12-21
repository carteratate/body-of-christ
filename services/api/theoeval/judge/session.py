"""One judging session on the subscription: preflight, then the queue (the only part of the
judge that starts the real CLI). Carter runs it; tests inject a fake port.

The model and effort are the ones the run's jobs were planned with, never a flag: a session
that judged with another model would file its grades under the planned one. The preflight
report is written into the run, and a failed preflight leaves every job pending.
"""

from __future__ import annotations

import os
import tempfile
from collections.abc import Callable
from datetime import date
from pathlib import Path

from theoeval.artifacts import RunDir
from theoeval.judge.anonymity import TextStore
from theoeval.judge.backend import ClaudeSubscriptionBackend, CliPort, Invocation, SubprocessPort
from theoeval.judge.preflight import preflight, write_report
from theoeval.judge.queue import JobBook, JudgeQueue, Limits
from theoeval.records import Case, Passage


def judge_session(
    run: RunDir, *, cases: dict[str, Case], texts: TextStore, extra_usage_off_confirmed: date | None,
    limits: Limits = Limits(), port: CliPort | None = None, workdir: Path | None = None,
    out: Callable[[str], None] = print,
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
    for c in report.checks:
        out(f"{'ok ' if c.ok else 'NO '} {c.name:12} {c.detail}")
    write_report(report, run.path / "judge_preflight.json")
    if not report.ok:
        out("refused: jobs stay pending; `python -m theoeval.judge export` writes them out")
        return 3
    q = JudgeQueue(
        run=run, backend=ClaudeSubscriptionBackend(port, workdir, inv, parent_env=env), cases=cases,
        passages={p.passage_id: p for p in run.iter(Passage)}, texts=texts, preflight=report, limits=limits,
        should_pause=lambda: (run.path / "PAUSE").exists(),
    )
    r = q.run_queue()
    out(f"stopped: {r.stopped}; dispatched {r.dispatched}; tokens {r.tokens_used} "
        f"({r.tokens_unknown_tries} tries with unknown usage); run total {r.run_tokens_used}; states {r.counts}; "
        f"remaining {len(r.remaining)}; exhausted {len(r.exhausted)}")
    if r.detail:
        out(f"detail: {r.detail}")
    return 0 if r.stopped == "done" else 3
