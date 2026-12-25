"""Experiment 006's commands. Offline unless a command says otherwise.

    python -m theoeval.final_selection status                    what exists and what is missing
    python -m theoeval.final_selection rehearse                  every step on invented data, in a throwaway folder
    python -m theoeval.final_selection prompts                   both ranking prompts and their difference
    python -m theoeval.final_selection proposal --suite S        what a stage needs bought and judged

    python -m theoeval.final_selection freeze --suite S [--from RUN]   save finished searches' candidates (reads live, free)
    python -m theoeval.final_selection verify                    replay finished searches against what they showed (reads live once, free)
    python -m theoeval.final_selection preview --run R           the setups that need no new answer, on earlier searches

    python -m theoeval.final_selection search --suite S --run R --paid --cap USD --authorized-by NAME
    python -m theoeval.final_selection ask --suite S --paid --cap USD --authorized-by NAME

    python -m theoeval.final_selection build --suite S --run R   every setup's list, from the saved answers
    python -m theoeval.final_selection judge-plan --run R        reuse earlier grades and plan the rest; sends nothing
    python -m theoeval.final_selection analyse --run R           score, measure and save for the dashboard

    python -m theoeval.final_selection build --suite stability-10 --run R-draw1 --draw 1   a repeat's lists (also 2)
    python -m theoeval.final_selection stability --run R         compare R with R-draw1 and R-draw2
                                                                 (--repeats-of R0 for a later stage)

Judging itself is the ordinary queue: ``python -m theoeval.judge judge --run R-judge``.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
import tempfile
from collections import defaultdict
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

from theoeval.final_selection.prompts import PRODUCTION, PROMPTS
from theoeval.suites.partitions import DEVELOPMENT_LADDER

REFUSED = 3
LIVE_READS = {"freeze", "verify", "search", "ask"}


def _gentle() -> None:
    """At most two database connections, so the live site keeps its own (docs/eval/runbook.md).
    A queued query waits instead of being dropped."""
    import importlib
    from unittest import mock

    pg = importlib.import_module("asyncpg")
    create, acquire = pg.create_pool, pg.pool.Pool.acquire
    mock.patch.object(pg, "create_pool", lambda *a, **k: create(*a, **{**k, "min_size": 1, "max_size": 2})).start()
    mock.patch.object(pg.pool.Pool, "acquire", lambda self, *, timeout=None:
                      acquire(self, timeout=None if timeout is None else max(timeout, 60.0))).start()


def _events(run_id: str, home: Path | None) -> dict[str, list[Any]]:
    from theoeval.artifacts import RunDir
    from theoeval.records import StageEvent

    out: dict[str, list[Any]] = defaultdict(list)
    for e in RunDir.open(run_id, home).iter(StageEvent):
        out[e.attempt_id].append(e)
    return out


def _paid(args: argparse.Namespace) -> Decimal | None:
    if not args.paid or not args.cap or not (args.authorized_by or "").strip():
        print("refused: this buys from a provider. It needs --paid, --cap USD and --authorized-by NAME, and Carter "
              "approves every one. `proposal` says what it would cost.", file=sys.stderr)
        return None
    try:
        cap = Decimal(args.cap)
    except InvalidOperation:
        cap = Decimal(0)
    if not cap.is_finite() or cap <= 0:
        print("refused: --cap takes a positive amount of dollars", file=sys.stderr)
        return None
    return cap


def cmd_status(home: Path | None) -> int:
    from theoeval.final_selection import responses
    from theoeval.final_selection.freeze import frozen_ids
    from theoeval.suites.suite import load_suite

    have = set(frozen_ids(home))
    for suite in DEVELOPMENT_LADDER:
        ids = load_suite(suite).case_ids
        frozen = [c for c in ids if c in have]
        answered = {p: sum(responses.chosen(c, p, home=home) is not None for c in frozen) for p in PROMPTS}
        print(f"{suite:15} {len(frozen):3} of {len(ids):3} frozen; answers: "
              + ", ".join(f"{p} {n}" for p, n in answered.items()))
    print(f"spent on answers so far: ${responses.spent(home)}")
    return 0


def cmd_freeze(suite: str, runs: list[str] | None, home: Path | None, experiment: str | None = None) -> int:
    from theoeval.final_selection import freeze_live as live
    from theoeval.final_selection.judging import graded_ids
    from theoeval.suites.partitions import refuse_holdout
    from theoeval.suites.suite import load_suite

    ids = load_suite(suite).case_ids
    refuse_holdout(ids)
    found = [f for f in live.find(runs or live.SOURCES, home) if f.attempt.case_id in ids]
    picked = live.choose(found, graded_ids(home), home, experiment=experiment)
    if not picked:
        print("nothing new to freeze")
        return 0
    saved = asyncio.run(live.freeze_all([(f, "frozen") for f in picked], home, experiment=experiment))
    print(f"{len(saved)} questions frozen: " + ", ".join(f.attempt.case_id for f in picked))
    return 0


def cmd_verify(home: Path | None) -> int:
    from theoeval.final_selection import freeze_live as live
    from theoeval.final_selection.freeze import path_for, read
    from theoeval.final_selection.verify import matches

    found = live.find(live.SOURCES, home)
    folder = {f.attempt.attempt_id + f.run_id: f"verify/{f.run_id}-{f.attempt.attempt_id.replace(':', '_')}" for f in found}
    todo = [(f, folder[f.attempt.attempt_id + f.run_id]) for f in found]
    missing = [t for t in todo if not path_for(t[0].attempt.case_id, home, t[1]).exists()]
    if missing:
        asyncio.run(live.freeze_all(missing, home))

    async def go() -> list[dict[str, Any]]:
        return [await matches(read(f.attempt.case_id, home, where), f.events) for f, where in todo]

    rows = asyncio.run(go())
    bad = [r for r in rows if not (r["same_list"] and r["same_decisions"])]
    print(f"{len(rows)} finished production searches replayed; {len(rows) - len(bad)} identical in every shown "
          f"passage, its place, and the reason for every cut; {len(bad)} differ")
    for r in bad:
        print(json.dumps(r))
    return 1 if bad else 0


def cmd_preview(run_id: str, home: Path | None) -> int:
    """The six setups that read production's ranking, using the ranking each frozen search
    recorded. Real passages, real earlier grades, no new answer."""
    from theoeval.export import export_run
    from theoeval.final_selection import analysis, build, judging
    from theoeval.final_selection.arms import ARMS, COHERE
    from theoeval.final_selection.freeze import frozen_ids, read
    from theoeval.final_selection.prompts import HOLISTIC
    from theoeval.final_selection.verify import recorded_ranking

    frozen = [read(c, home) for c in frozen_ids(home)]
    events = {r: _events(r, home) for r in {f.source["run_id"] for f in frozen}}

    async def rankings(f: Any) -> Any:
        recorded = recorded_ranking(f, events[f.source["run_id"]][f.source["attempt_id"]])
        return {COHERE: build.cohere_ranking(f), PRODUCTION: recorded}, {}

    async def go() -> Any:
        rd = await build.build_run(run_id, "development-75", frozen, home=home, rankings=rankings,
                                   arms=[a for a in ARMS if a.ranking != HOLISTIC],
                                   note="preview: production's ranking as recorded by earlier searches")
        _, reused = judging.reuse(run_id, home)
        export_run(rd)
        whole = await analysis.write(run_id, home)
        return whole, reused

    whole, reused = asyncio.run(go())
    c = whole["coverage"]
    print(f"run {run_id}: {c['questions']} questions; {reused} earlier grades reused; {c['graded']} of {c['passages']} "
          "candidates graded")
    return 0


def cmd_build(suite: str, run_id: str, draw: int, setups: str | None, home: Path | None) -> int:
    from theoeval.final_selection import arms, build
    from theoeval.final_selection.freeze import read
    from theoeval.suites.suite import load_suite

    if ("-draw" in run_id or draw) and not run_id.endswith(f"-draw{draw}"):
        print("refused: --draw N goes with a run named ...-drawN, and only with one", file=sys.stderr)
        return REFUSED
    rd = asyncio.run(build.build_run(run_id, suite, [read(c, home) for c in load_suite(suite).case_ids], home=home,
                                     rankings=lambda f: build.saved_rankings(f, home, draw),
                                     arms={"follow-up": arms.WITH_FOLLOW_UP, "final": arms.SHIPPABLE,
                                           "final-matched": arms.EVERY}.get(setups or "", arms.ARMS),
                                     uncut=setups == "final",
                                     note=f"repeat {draw} of the final AI step's answers" if draw else None))
    print(f"run {run_id}: {len(build.sidecars(rd))} questions, {len(rd.manifest().arms)} setups each, nothing sent")
    return 0


def cmd_judge_plan(run_id: str, home: Path | None) -> int:
    from theoeval.final_selection import judging

    _, reused = judging.reuse(run_id, home)
    prepared = judging.plan(run_id, home)
    print(f"{reused} earlier grades reused (in {run_id}-earlier)")
    left = judging.summary(prepared)
    if not left:
        print(f"nothing left to judge. Next: analyse --run {run_id}")
    for task, row in left.items():
        print(f"{task:11} {row['requests']:5} requests, about {row['tokens'] / 1e6:.1f}M tokens")
    for line in prepared.skipped:
        print(f"note: {line}")
    return 0


def cmd_analyse(run_id: str, home: Path | None) -> int:
    from theoeval.cli_ops import score_against_pool
    from theoeval.export import export_run
    from theoeval.artifacts import RunDir
    from theoeval.final_selection import analysis, judging

    try:
        label, _ = score_against_pool(run_id, home, pool=judging.POOL, version=judging.pool_version(run_id, home))
        print(f"scored against {label}")
    except SystemExit as exc:  # nothing scores yet: the page still shows what there is
        print(f"not scored: {exc}")
        export_run(RunDir.open(run_id, home))
    whole = asyncio.run(analysis.write(run_id, home))
    print(json.dumps(whole["coverage"], indent=1))
    return 0


def cmd_stability(run_id: str, repeats_of: str | None, home: Path | None) -> int:
    from theoeval.final_selection import stability

    got = asyncio.run(stability.write(run_id, home, repeats_of=repeats_of))
    print(f"{len(got['questions'])} questions, {got['answers']} answers each; "
          f"{got['winners']['questions']} fully graded every time")
    return 0


def cmd_follow_up(run_id: str, home: Path | None) -> int:
    from theoeval.final_selection import follow_up

    got = asyncio.run(follow_up.write(run_id, home))
    print(f"{got['questions']} questions; C5 differs from C4 on {got['guarantee']['changed']}")
    return 0


def cmd_final_study(run_id: str, matched: str | None, home: Path | None) -> int:
    from theoeval.final_selection import final_study

    got = asyncio.run(final_study.write(run_id, home, matched=matched))
    print(f"{got['questions']} questions, {len(got['comparisons'])} comparisons" + (f"; at equal length from {matched}" if matched else ""))
    return 0


def cmd_rehearse() -> int:
    from theoeval.final_selection.rehearsal import rehearse
    from theoeval.suites.suite import load_suite

    with tempfile.TemporaryDirectory(prefix="theoeval-rehearsal-") as home:
        whole = asyncio.run(rehearse(Path(home), load_suite("smoke-5").case_ids))
    c = whole["coverage"]
    print(f"rehearsal passed: {c['questions']} invented questions, {c['graded']} of {c['passages']} candidates graded, "
          f"{len(whole['comparisons'])} comparisons. Its numbers mean nothing.")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m theoeval.final_selection", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--home", type=Path, default=None)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("status", "rehearse", "prompts", "verify"):
        sub.add_parser(name)
    for name in ("freeze", "proposal", "search", "ask", "build"):
        sub.add_parser(name).add_argument("--suite", required=True, choices=(*DEVELOPMENT_LADDER, "stability-10", "fresh-30"))
    for name in ("search", "build", "preview", "judge-plan", "analyse", "stability", "follow-up", "final-study"):
        p = sub.choices.get(name) or sub.add_parser(name)
        p.add_argument("--run", required=True)
    sub.choices["stability"].add_argument("--repeats-of", help="the earlier stage's run whose -draw1 and -draw2 to read")
    sub.choices["final-study"].add_argument("--matched", help="the same setups at production's length (build --final-matched)")
    sub.choices["build"].add_argument("--draw", type=int, default=0, choices=(0, 1, 2))
    more = sub.choices["build"].add_mutually_exclusive_group()
    for flag, what in (("follow-up", "add setup C5, proposed after the 30 were read"),
                       ("final", "the six setups that keep the reader's limit per collection, each list as its own rules leave it"),
                       ("final-matched", "every setup of the experiment, cut to production's length")):
        more.add_argument(f"--{flag}", dest="setups", action="store_const", const=flag, help=what)
    sub.choices["freeze"].add_argument("--from", dest="runs", nargs="+")
    for name in ("freeze", "search"):
        sub.choices[name].add_argument("--set", dest="experiment", help="a set of searches of its own, for another corpus than Experiment 006's")
    for name in ("search", "ask"):
        p = sub.choices[name]
        p.add_argument("--paid", action="store_true")
        p.add_argument("--cap")
        p.add_argument("--authorized-by")
    sub.choices["ask"].add_argument("--draws", type=int, nargs="+", default=[0], help="0 is the experiment's answer; 1, 2 ... repeat it")
    sub.choices["ask"].add_argument("--cases", nargs="+", help="only these questions of the suite")
    a = ap.parse_args(argv)
    home: Path | None = a.home

    from theoeval import offline_settings

    if a.cmd in LIVE_READS:
        if (why := offline_settings.refuse_placeholders()) is not None:
            print(why, file=sys.stderr)
            return REFUSED
        _gentle()
    else:
        offline_settings.load()

    if a.cmd == "status":
        return cmd_status(home)
    if a.cmd == "rehearse":
        return cmd_rehearse()
    if a.cmd == "prompts":
        from theoeval.final_selection import prompts

        for name, v in prompts.versions().items():
            print(f"=== {name} ({v['words']} words, {v['sha256'][:12]})\n{v['text']}\n")
        print("=== difference\n" + "\n".join(prompts.diff()))
        return 0
    if a.cmd == "proposal":
        from theoeval.final_selection.proposal import render, render_repeats, repeats, stage

        print(render(asyncio.run(stage(a.suite, home))))
        if a.suite in ("development-30", "development-75"):
            print(render_repeats(asyncio.run(repeats(home))))
        return 0
    if a.cmd == "freeze":
        return cmd_freeze(a.suite, a.runs, home, a.experiment)
    if a.cmd == "verify":
        return cmd_verify(home)
    if a.cmd == "preview":
        return cmd_preview(a.run, home)
    if a.cmd == "build":
        return cmd_build(a.suite, a.run, a.draw, a.setups, home)
    if a.cmd == "judge-plan":
        return cmd_judge_plan(a.run, home)
    if a.cmd == "stability":
        return cmd_stability(a.run, a.repeats_of, home)
    if a.cmd == "follow-up":
        return cmd_follow_up(a.run, home)
    if a.cmd == "final-study":
        return cmd_final_study(a.run, a.matched, home)
    if a.cmd == "analyse":
        return cmd_analyse(a.run, home)

    from theoeval.final_selection import live_steps
    from theoeval.suites.suite import load_suite

    if (cap := _paid(a)) is None:
        return REFUSED
    if a.cmd == "search":
        if not live_steps.unfrozen(a.suite, home, experiment=a.experiment):
            print(f"nothing to buy: every question of {a.suite} is already searched and saved")
            return 0
        rd = live_steps.search(a.suite, a.run, cap_usd=cap, authorized_by=a.authorized_by.strip(), home=home,
                               experiment=a.experiment)
        print(f"run {rd.path.name}: searched. Next: freeze --suite {a.suite} --from {a.run}")
        return 0
    ids = [c for c in load_suite(a.suite).case_ids if a.cases is None or c in a.cases]
    done = asyncio.run(live_steps.ask(ids, PROMPTS, draws=a.draws, cap_usd=cap, authorized_by=a.authorized_by.strip(), home=home))
    print(json.dumps(done, indent=1))
    return 0 if not done["still_missing"] else 1


if __name__ == "__main__":
    sys.exit(main())
