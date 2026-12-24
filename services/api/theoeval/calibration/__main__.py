"""Command line for judge calibration (#694). Run it from ``services/api``. Every command
except ``judge`` is offline and starts no process.

    python -m theoeval.calibration select --name cal-1 --sources RUN [RUN ...] [--require CASE] [--seed 0]
        choose the questions, pairs, sets and comparisons; writes calibration.json and .md
        under $THEOEVAL_HOME/calibration/<name>/ for Carter to read
    python -m theoeval.calibration prepare --name cal-1 --run CAL_RUN [--pilot PILOT_RUN]
                                           [--tokens-per-window N] [--batch-sizes 1 5 10 25] [--repeats 3]
        create the calibration run with every job pending, and write forecast.md
    python -m theoeval.calibration forecast --run CAL_RUN [--pilot PILOT_RUN] [--tokens-per-window N]
    CLAUDE_CONFIG_DIR=$HOME/.claude-a python -m theoeval.calibration judge --run CAL_RUN --extra-usage-off-confirmed YYYY-MM-DD
                                         [--max-jobs N] [--max-tokens N] [--concurrency 1]
        preflight, then judge on the subscription (Carter runs this); resumable
    python -m theoeval.calibration extend --run CAL_RUN [--sample 20] [--to 5] [--seed 0]
        bring a fixed sample of pairs to five single-passage draws; forecasts the added jobs
    python -m theoeval.calibration report --run CAL_RUN
        agreement from the judgment records; writes derived/calibration_agreement.{md,json}
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import UTC, date, datetime
from pathlib import Path

from theoeval.artifacts import RunDir, atomic_write_text, default_home
from theoeval.calibration.manifest import CalibrationManifest, build_manifest, render_markdown, select_questions
from theoeval.calibration.plan import (
    BATCH_SIZES,
    MANIFEST_FILE,
    REPEATS,
    forecast,
    load_plan,
    pilot_usage,
    prepare_calibration_run,
    render_forecast,
)
from theoeval.calibration.sources import TEXTS, JsonlTextStore, Source
from theoeval.judge.backend import DEFAULT_EFFORT, DEFAULT_MODEL
from theoeval.records import Case


def _cases(*runs: RunDir) -> dict[str, Case]:
    """The suite's cases, plus any case a given run records that the suite lacks (a fixture
    run carries its own question, such as the prayer example's). The suite's wins."""
    from theoeval.suites.suite import load_cases

    out = {c.case_id: c for c in load_cases("cases")}
    out.update({c.case_id: c for c in load_cases("diagnostics")})
    for run in runs:
        for c in run.iter(Case):
            out.setdefault(c.case_id, c)
    return out


def _dir(name: str) -> Path:
    return default_home() / "calibration" / name


def _manifest(name: str) -> CalibrationManifest:
    raw = json.loads((_dir(name) / MANIFEST_FILE).read_text("utf-8"))
    return CalibrationManifest.model_validate(raw, context={"stored": True})


def _forecast_md(run: RunDir, pilot: str | None, tpw: int | None) -> str:
    from theoeval.judge.jobs import TERMINAL
    from theoeval.judge.queue import JobBook, Limits

    plan = load_plan(run)
    book = JobBook.load(run)
    usage = pilot_usage(RunDir.open(pilot)) if pilot else None
    # What the queue would still send: before judging, every job; after, what is left.
    # Unjudgeable jobs are closed when planned; they stay in so the forecast still counts them.
    open_jobs = [j for jid, j in book.jobs.items() if not j.jobable or (
        book.state(jid) not in TERMINAL and book.tries(jid) < Limits().max_tries)]
    f = forecast(open_jobs, plan["conditions"], pilot=usage, tokens_per_window=tpw)
    f.used_tokens = book.tokens_used()
    md = render_forecast(f)
    if pilot:
        theirs = {(j.model, j.effort) for j in JobBook.load(RunDir.open(pilot)).jobs.values()}
        ours = {(j.model, j.effort) for j in book.jobs.values()}
        if theirs != ours:
            md = (f"**Warning:** the pilot judged with {sorted(theirs, key=str)}, this run with {sorted(ours, key=str)}. "
                  "Its token figures may not fit this run.\n\n" + md)
    atomic_write_text(run.path / "forecast.md", md + "\n")
    return md


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m theoeval.calibration")
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("select")
    s.add_argument("--name", required=True)
    s.add_argument("--sources", nargs="+", required=True)
    s.add_argument("--require", nargs="*", default=[])
    s.add_argument("--seed", type=int, default=0)
    s.add_argument("--questions", type=int, default=10)
    p = sub.add_parser("prepare")
    p.add_argument("--name", required=True)
    p.add_argument("--run", required=True)
    p.add_argument("--model", default=DEFAULT_MODEL)
    p.add_argument("--effort", default=DEFAULT_EFFORT)
    p.add_argument("--batch-sizes", type=int, nargs="+", default=list(BATCH_SIZES))
    p.add_argument("--repeats", type=int, default=REPEATS)
    for q in (p, f := sub.add_parser("forecast")):
        q.add_argument("--pilot", default=None)
        q.add_argument("--tokens-per-window", type=int, default=None)
    f.add_argument("--run", required=True)
    x = sub.add_parser("extend", help="bring a fixed sample of pairs to more single-passage draws")
    x.add_argument("--run", required=True)
    x.add_argument("--sample", type=int, default=20, help="how many pairs")
    x.add_argument("--seed", type=int, default=0)
    x.add_argument("--to", type=int, default=5, help="draws each sampled pair is brought to")
    x.add_argument("--pilot")
    x.add_argument("--tokens-per-window", type=int)
    j = sub.add_parser("judge")  # the model and effort are the ones the run was planned with
    j.add_argument("--run", required=True)
    j.add_argument("--extra-usage-off-confirmed", type=date.fromisoformat, default=None)
    j.add_argument("--refusal-checked", metavar="STOP", default=None,
                   help="the billing or isolation stop you checked (the time the refusal names): extra usage off, session isolated")
    j.add_argument("--max-jobs", type=int, default=None)
    j.add_argument("--max-tokens", type=int, default=None)
    j.add_argument("--concurrency", type=int, default=1)
    r = sub.add_parser("report")
    r.add_argument("--run", required=True)
    a = ap.parse_args(argv)

    if a.cmd == "select":
        sources = [Source.load(rid) for rid in a.sources]
        cases = _cases(*(RunDir.open(rid) for rid in a.sources))
        held = {c for src in sources for att in src.attempts for c in [att.case_id]}
        candidates = [c for cid, c in cases.items() if cid in held]
        qs = select_questions(candidates, n=a.questions, seed=a.seed, require=a.require)
        m = build_manifest(a.name, qs, sources, created_at=datetime.now(UTC), seed=a.seed)
        d = _dir(a.name)
        if (d / MANIFEST_FILE).exists():
            print(f"{d / MANIFEST_FILE} exists; a manifest is chosen once", file=sys.stderr)
            return 3
        atomic_write_text(d / MANIFEST_FILE, m.model_dump_json(indent=1) + "\n")
        atomic_write_text(d / "calibration.md", render_markdown(m) + "\n")
        print(f"{len(m.questions)} questions, {len(m.pairs)} pairs, {len(m.sets)} sets, "
              f"{len(m.comparisons)} comparisons; read {d / 'calibration.md'}")
        for sf in m.shortfalls:
            print(f"shortfall: {sf}")
        return 0
    if a.cmd == "prepare":
        m = _manifest(a.name)
        sources = [Source.load(rid) for rid in m.source_runs]
        cases = _cases(*(RunDir.open(rid) for rid in m.source_runs))
        run, plan = prepare_calibration_run(
            m, sources, cases, run_id=a.run, home=None, model=a.model, effort=a.effort or None,
            created_at=datetime.now(UTC), batch_sizes=a.batch_sizes, repeats=a.repeats,
        )
        recorded = {c.case_id for c in run.iter(Case)}
        for q in m.questions:  # so `judge` finds a question the suite lacks
            if q.case_id not in recorded:
                run.append(cases[q.case_id])
        print(_forecast_md(run, a.pilot, a.tokens_per_window))
        for cid, n in sorted(plan.short.items()):
            print(f"short batch: {cid} has {n} passages, not {max(a.batch_sizes)}; see calibration.md")
        print(f"\nrun {a.run} prepared with {len(plan.jobs)} jobs, nothing sent; forecast in {run.path / 'forecast.md'}")
        return 0
    if a.cmd == "forecast":
        print(_forecast_md(RunDir.open(a.run), a.pilot, a.tokens_per_window))
        return 0
    if a.cmd == "extend":
        from theoeval.calibration.plan import extend_repeats

        run = RunDir.open(a.run)
        added = extend_repeats(run, cases=_cases(), texts=JsonlTextStore(run.path / TEXTS), sample=a.sample,
                               seed=a.seed, to=a.to)
        print(f"{len(added)} jobs planned (any already planned are kept, not added twice) for up to "
              f"{a.sample} pairs, up to {a.to} draws; nothing sent")
        print(_forecast_md(run, a.pilot, a.tokens_per_window))
        return 0
    if a.cmd == "report":
        from theoeval.calibration.agreement import render_report, write_report

        print(render_report(write_report(RunDir.open(a.run))))
        return 0

    # judge: the only command that uses the subscription.
    from theoeval.judge.queue import Limits
    from theoeval.judge.session import judge_session

    run = RunDir.open(a.run)
    load_plan(run)
    return judge_session(run, cases=_cases(run), texts=JsonlTextStore(run.path / TEXTS),
                         extra_usage_off_confirmed=a.extra_usage_off_confirmed, refusal_checked=a.refusal_checked,
                         limits=Limits(concurrency=a.concurrency, max_jobs=a.max_jobs, max_tokens=a.max_tokens))


if __name__ == "__main__":
    sys.exit(main())
