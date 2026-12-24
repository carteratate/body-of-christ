"""Command line for the judge queue. Run from ``services/api``:

    python -m theoeval.judge command                      print the exact judge command
    CLAUDE_CONFIG_DIR=$HOME/.claude-a python -m theoeval.judge preflight --extra-usage-off-confirmed 2026-12-21
                                                          run the preflight (one canary call)
    CLAUDE_CONFIG_DIR=$HOME/.claude-a python -m theoeval.judge pilot --run RUN_ID --extra-usage-off-confirmed 2026-12-21
                                                                    [--max-jobs N] [--max-tokens N] [--concurrency 1] [--dry-run]
                                                          judge the prayer fixture; resumable
    python -m theoeval.judge prepare --source RUN_ID --run JUDGE_RUN [--scope displayed|all]
                                  [--prefer ARM_A ARM_B ...] [--repetitions N] [--pool NAME]
                                  [--pilot PILOT_RUN] [--tokens-per-window N]
                                                          plan judging a captured run; forecast
    python -m theoeval.judge forecast --run JUDGE_RUN [--pilot PILOT_RUN] [--tokens-per-window N]
                                                          what the open jobs would use
    CLAUDE_CONFIG_DIR=$HOME/.claude-a python -m theoeval.judge judge --run JUDGE_RUN --extra-usage-off-confirmed 2026-12-21
                                  [--max-jobs N] [--max-tokens N] [--concurrency 1]
                                                          preflight, then judge; resumable
    python -m theoeval.judge repeat --run JUDGE_RUN [--sample 0.1] [--seed 0] [--draws 3]
                                  [--no-borderline] [--no-influential]
                                                          more draws: a random sample, borderline, influential
    python -m theoeval.judge repeats --run JUDGE_RUN      agreement of the monitor and targeted repeats
    python -m theoeval.judge status --run RUN_ID          job states
    python -m theoeval.judge export --run RUN_ID --out FILE
                                                          write pending jobs as JSONL

``preflight``, ``judge`` and ``pilot`` (without ``--dry-run``) use the subscription: Carter
runs them. After ``judge``, ``python -m theoeval score --run RUN_ID`` rescores the captured run
against the pool its judging run judged.
Every other command starts no process. Exit status 3 means refused or stopped early.
"""

from __future__ import annotations

import argparse
import os
import sys
import tempfile
from collections import Counter
from datetime import date, datetime
from pathlib import Path

from theoeval.artifacts import RunDir
from theoeval.judge.backend import DEFAULT_EFFORT, DEFAULT_MODEL, ClaudeSubscriptionBackend, Invocation, SubprocessPort
from theoeval.judge.preflight import describe_command, preflight


def _fresh_workdir() -> Path:
    return Path(tempfile.mkdtemp(prefix="theoeval-judge-", dir="/tmp"))


def _invocation(a: argparse.Namespace) -> Invocation:
    return Invocation(model=a.model, effort=a.effort or None)


def _suite_cases() -> dict:
    from theoeval.suites.suite import load_cases

    return {c.case_id: c for name in ("cases", "diagnostics") for c in load_cases(name)}


def _forecast(run: RunDir, pilot: str | None, tokens_per_window: int | None) -> str:
    """The open jobs' forecast, by group, written beside the run as ``forecast.md``."""
    from theoeval.artifacts import atomic_write_text
    from theoeval.calibration.plan import forecast, pilot_usage, render_forecast
    from theoeval.judge.captured import plan_groups
    from theoeval.judge.jobs import TERMINAL
    from theoeval.judge.queue import JobBook, Limits

    book = JobBook.load(run)
    groups = plan_groups(run)
    cap = Limits().max_tries  # the cap `judge` applies
    # What the queue would still send: not finished, not out of tries.
    # Unjudgeable jobs are closed when planned; they stay in so the forecast still counts them.
    open_jobs = [j for jid, j in book.jobs.items()
                 if not j.jobable or (book.state(jid) not in TERMINAL and book.tries(jid) < cap)]
    conditions = {j.job_id: f"{j.task}:{groups.get(j.job_id, '?')}" for j in open_jobs}
    f = forecast(open_jobs, conditions, pilot=pilot_usage(RunDir.open(pilot)) if pilot else None,
                 tokens_per_window=tokens_per_window)
    f.used_tokens = book.tokens_used()
    text = render_forecast(f).replace("# Calibration forecast", f"# Judging forecast: {run.path.name} (open jobs)", 1)
    tried = sum(1 for j in open_jobs if book.tries(j.job_id))
    if tried:
        text += (f"\n\n{tried} of these jobs were tried before and have fewer tries left, so the retry "
                 "ceiling above is an upper bound.")
    atomic_write_text(run.path / "forecast.md", text + "\n")
    return text


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m theoeval.judge")
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("command", "preflight", "pilot"):
        p = sub.add_parser(name)
        p.add_argument("--model", default=DEFAULT_MODEL)
        p.add_argument("--effort", default=DEFAULT_EFFORT)
        if name != "command":
            p.add_argument("--extra-usage-off-confirmed", type=date.fromisoformat, default=None)
    pilot = sub.choices["pilot"]
    pilot.add_argument("--run", required=True)
    pilot.add_argument("--fixture", default="prayer")
    pilot.add_argument("--refusal-checked", metavar="STOP", default=None,
                       help="the billing or isolation stop you checked (the time the refusal names): extra usage off, session isolated")
    pilot.add_argument("--max-jobs", type=int, default=None)
    pilot.add_argument("--max-tokens", type=int, default=None)
    pilot.add_argument("--concurrency", type=int, default=1)
    pilot.add_argument("--repetitions", type=int, default=1)
    pilot.add_argument("--dry-run", action="store_true", help="plan and report jobs; start no process")
    prep = sub.add_parser("prepare")
    prep.add_argument("--source", required=True, help="the captured run to judge (with texts.jsonl)")
    prep.add_argument("--run", required=True, help="the judging run: created, or extended when it exists")
    prep.add_argument("--scope", choices=("displayed", "all"), default="all",
                      help="displayed: displayed cards, sets and preferences only; all adds the rest of the pool")
    prep.add_argument("--prefer", nargs=2, action="append", default=[], metavar=("ARM_A", "ARM_B"),
                      help="compare these two arms' displayed sets on every question (repeatable)")
    prep.add_argument("--repetitions", type=int, default=1)
    prep.add_argument("--no-sets", action="store_true",
                      help="grade passages only, not whole result lists (enough for theoeval variability, not for scores)")
    prep.add_argument("--pool", help="pool name (default: SOURCE-pool)")
    prep.add_argument("--model", default=DEFAULT_MODEL)
    prep.add_argument("--effort", default=DEFAULT_EFFORT)
    lost = sub.add_parser("prepare-losses", help="sample what each stage cut, the earliest ones included, to judge")
    lost.add_argument("--source", required=True, help="a live run made with --exhaustive")
    lost.add_argument("--run", required=True, help="the judging run to create")
    lost.add_argument("--arm", help="the setup to look at (default: the run's only one)")
    lost.add_argument("--per-stage", type=int, default=8, help="passages sampled per question and stage")
    lost.add_argument("--seed", type=int, default=0)
    lost.add_argument("--model", default=DEFAULT_MODEL)
    lost.add_argument("--effort", default=DEFAULT_EFFORT)
    sub.add_parser("loss-report", help="how many strong passages each stage lost").add_argument("--run", required=True)
    for p in (prep, lost, sub.add_parser("forecast")):
        if p is not prep and p is not lost:
            p.add_argument("--run", required=True)
        p.add_argument("--pilot", help="a judged run whose measured usage scales the forecast")
        p.add_argument("--tokens-per-window", type=int, help="your own figure for one 5-hour window")
    rp = sub.add_parser("repeat")
    rp.add_argument("--run", required=True)
    rp.add_argument("--sample", type=float, default=0.1, help="the share of judged entries to monitor")
    rp.add_argument("--seed", type=int, default=0)
    rp.add_argument("--draws", type=int, default=3, help="valid draws each chosen entry is brought up to (odd)")
    rp.add_argument("--no-borderline", action="store_true")
    rp.add_argument("--no-influential", action="store_true")
    rp.add_argument("--pilot")
    rp.add_argument("--tokens-per-window", type=int)
    sub.add_parser("repeats").add_argument("--run", required=True)
    jr = sub.add_parser("judge")  # the model and effort are the ones the run was planned with
    jr.add_argument("--run", required=True)
    jr.add_argument("--extra-usage-off-confirmed", type=date.fromisoformat, default=None)
    jr.add_argument("--refusal-checked", metavar="STOP", default=None,
                    help="the billing or isolation stop you checked (the time the refusal names): extra usage off, session isolated")
    jr.add_argument("--max-jobs", type=int, default=None)
    jr.add_argument("--max-tokens", type=int, default=None)
    jr.add_argument("--concurrency", type=int, default=1)
    for name in ("status", "export"):
        p = sub.add_parser(name)
        p.add_argument("--run", required=True)
        if name == "export":
            p.add_argument("--out", required=True, type=Path)
    me = sub.add_parser("measure", help="what a judging run used: time, tokens, requests, batching, reuse, "
                                        "and the account's /usage before and after")
    me.add_argument("--run", required=True)
    me.add_argument("--account", default=None, choices=("a", "b"), help="a or b (default: the preflight's config directory)")
    me.add_argument("--usage-log", type=Path, default=None,
                    help="the hourly /usage log (time,acct,session_pct,week_pct), e.g. ~/overnight/usage/log.csv")
    me.add_argument("--before", default=None, help="/usage before the run as SESSION/WEEK percent, e.g. 12/30")
    me.add_argument("--after", default=None, help="/usage after the run as SESSION/WEEK percent")
    a = ap.parse_args(argv)

    if a.cmd == "measure":
        from theoeval.judge.measure import UsageReading, account_of, measure, readings_from_log, render, write

        run = RunDir.open(a.run)
        account = a.account or account_of(run)  # for the hourly log
        before = UsageReading.parse(a.before) if a.before else None
        after = UsageReading.parse(a.after) if a.after else None
        if a.usage_log is not None and (before is None or after is None):
            if account is None:
                print("refused: --usage-log needs --account a or b (the preflight report names none)", file=sys.stderr)
                return 2
            t = measure(run)["time"]  # the run's start and end (computes only)
            if t["started"] and t["ended"]:
                logged = readings_from_log(a.usage_log.expanduser(), account,
                                           datetime.fromisoformat(t["started"]), datetime.fromisoformat(t["ended"]))
                before, after = before or logged[0], after or logged[1]
            if before is None or after is None:
                print("note: the hourly log has no reading " + ("before" if before is None else "after")
                      + " the run yet; give it with --before/--after", file=sys.stderr)
        # Only what the operator typed: measure names the preflight's account itself, and says so
        # when the two differ.
        report = measure(run, before=before, after=after, account=a.account)
        write(run, report)
        print(render(report))
        return 0
    if a.cmd == "command":
        print(describe_command(_invocation(a)))
        return 0
    if a.cmd == "status":
        from theoeval.judge.queue import JobBook

        book = JobBook.load(RunDir.open(a.run))
        for state, n in sorted(Counter(book.state(j) for j in book.jobs).items()):
            print(f"{state:12} {n}")
        return 0
    if a.cmd == "export":
        from theoeval.judge.queue import export_pending

        print(f"{export_pending(RunDir.open(a.run), a.out)} pending jobs written to {a.out}")
        return 0

    if a.cmd == "prepare":
        from theoeval.judge.captured import prepare_captured_run

        done = prepare_captured_run(a.source, run_id=a.run, home=None, model=a.model, effort=a.effort or None,
                                    suite_cases=_suite_cases(), pool_name=a.pool, scope=a.scope,
                                    preferences=[tuple(x) for x in a.prefer], repetitions=a.repetitions,
                                    sets=not a.no_sets)
        print(f"run {a.run}: pool {done.pool.name} v{done.pool.version} ({len(done.pool.entries)} entries); "
              f"{done.added} jobs added, {len(done.jobs)} planned; nothing sent")
        for line in done.skipped:
            print(f"skipped: {line}")
        print(_forecast(done.run, a.pilot, a.tokens_per_window))
        print(f"\nAfter judging: python -m theoeval score --run {a.source} --pool {done.pool.name} "
              f"--pool-version {done.pool.version}")
        return 0
    if a.cmd == "prepare-losses":
        from theoeval.judge.losses import prepare_loss_sample

        lost = prepare_loss_sample(a.source, run_id=a.run, home=None, model=a.model, effort=a.effort or None,
                                   arm=a.arm, per_stage=a.per_stage, seed=a.seed, suite_cases=_suite_cases())
        print(f"run {a.run}: {lost.sampled} passages sampled over {lost.questions} question(s); {lost.jobs} judging "
              "requests planned; nothing sent")
        for line in lost.skipped:
            print(f"skipped: {line}")
        print(_forecast(RunDir.open(a.run), a.pilot, a.tokens_per_window))
        print(f"\nAfter judging: python -m theoeval.judge loss-report --run {a.run}")
        return 0
    if a.cmd == "loss-report":
        from theoeval.judge.losses import render, write_loss_report

        print(render(write_loss_report(RunDir.open(a.run))))
        return 0
    if a.cmd == "repeat":
        from theoeval.calibration.sources import TEXTS, JsonlTextStore
        from theoeval.judge.repeats import plan_repeats
        from theoeval.records import Case

        run = RunDir.open(a.run)
        rp = plan_repeats(run, cases={c.case_id: c for c in run.iter(Case)}, texts=JsonlTextStore(run.path / TEXTS),
                          sample_rate=a.sample, seed=a.seed, draws=a.draws, borderline=not a.no_borderline,
                          influential=not a.no_influential)
        for group, rows in rp.chosen.items():
            print(f"{group}: {len(rows)} entries")
        print(f"{rp.added} jobs added; nothing sent")
        print(_forecast(run, a.pilot, a.tokens_per_window))
        return 0
    if a.cmd == "repeats":
        from theoeval.judge.repeats import render_repeats, write_repeat_report

        print(render_repeats(write_repeat_report(RunDir.open(a.run))))
        return 0
    if a.cmd == "forecast":
        print(_forecast(RunDir.open(a.run), a.pilot, a.tokens_per_window))
        return 0
    if a.cmd == "judge":
        from theoeval.calibration.sources import TEXTS, JsonlTextStore
        from theoeval.judge.queue import Limits
        from theoeval.judge.session import judge_session
        from theoeval.records import Case

        run = RunDir.open(a.run)
        return judge_session(run, cases={c.case_id: c for c in run.iter(Case)}, texts=JsonlTextStore(run.path / TEXTS),
                             extra_usage_off_confirmed=a.extra_usage_off_confirmed, refusal_checked=a.refusal_checked,
                             limits=Limits(concurrency=a.concurrency, max_jobs=a.max_jobs, max_tokens=a.max_tokens))

    inv = _invocation(a)
    prep = None
    if a.cmd == "pilot":
        from theoeval.judge.pilot import prepare_fixture_run

        prep = prepare_fixture_run(a.fixture, run_id=a.run, home=None, model=inv.model, effort=inv.effort,
                                   repetitions=a.repetitions)
        planned = Counter((j.task, j.jobable) for j in prep.jobs)
        print(f"run {a.run}: pool {prep.pool.name} v{prep.pool.version} ({len(prep.pool.entries)} entries); "
              f"jobs {dict(planned)}; worst-case tokens {sum(j.est_tokens for j in prep.jobs)}")
        if a.dry_run:
            return 0

    workdir = _fresh_workdir()
    port = SubprocessPort()
    env = dict(os.environ)  # one copy: the account the preflight checks is the one the backend uses
    report = preflight(port, workdir, invocation=inv, parent_env=env,
                       extra_usage_off_confirmed=a.extra_usage_off_confirmed)
    for c in report.checks:
        print(f"{'ok ' if c.ok else 'NO '} {c.name:12} {c.detail}")
    for line in report.canary_unrecognised:
        print(f"    unrecognised: {line}")
    if a.cmd == "preflight":
        return 0 if report.ok else 3
    assert prep is not None
    from theoeval.judge.session import record_preflight

    refused = record_preflight(prep.run.path, report)
    if refused:
        print(f"refused: {refused}")
        return 3

    from theoeval.judge.queue import JudgeQueue, Limits, QueueRefused

    q = JudgeQueue(
        run=prep.run, backend=ClaudeSubscriptionBackend(port, workdir, inv, parent_env=env), cases={prep.fixture.case.case_id: prep.fixture.case},
        passages=prep.fixture.passages, texts=prep.texts, preflight=report,
        limits=Limits(concurrency=a.concurrency, max_jobs=a.max_jobs, max_tokens=a.max_tokens),
        should_pause=lambda: (prep.run.path / "PAUSE").exists(), refusal_checked=a.refusal_checked,
    )
    try:
        r = q.run_queue()
    except QueueRefused as e:
        print(f"refused: {e}")
        return 3
    print(f"stopped: {r.stopped}; dispatched {r.dispatched}; tokens {r.tokens_used} "
          f"({r.tokens_unknown_tries} tries with unknown usage); states {r.counts}; "
          f"remaining {len(r.remaining)}; exhausted {len(r.exhausted)}")
    if r.detail:
        print(f"detail: {r.detail}")
    return 0 if r.stopped == "done" else 3


if __name__ == "__main__":
    sys.exit(main())
