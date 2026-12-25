"""Compare models for the final ranking step. Offline unless a command says otherwise.

    python -m theoeval.model_comparison plan SPEC          what it would ask, cost, take and reuse
    python -m theoeval.model_comparison rehearse SPEC      every step on invented data, in a throwaway folder
    python -m theoeval.model_comparison check SPEC         can each model be reached? (free look-ups, no answer bought)
    python -m theoeval.model_comparison ask SPEC --paid --cap USD --authorized-by NAME [--first-two]
    python -m theoeval.model_comparison status SPEC        what is answered, what failed, what was spent
    python -m theoeval.model_comparison build SPEC --run R      every model's list, from the saved answers
    python -m theoeval.model_comparison judge-plan --run R      reuse earlier grades and plan the rest; sends nothing
    python -m theoeval.model_comparison report --run R          score, compare and save for the dashboard

SPEC is a file, or the name of one in theoeval/model_comparison/specs. Without editing it:
--questions screening-10 (a suite) or --questions legacy-012 new-009, --models KEY ..., --repeat N.
Running ``ask`` again continues where it stopped. Judging is the ordinary queue:
``python -m theoeval.judge judge --run R-judge``. More: docs/eval/model-comparison.md.
"""

from __future__ import annotations

import argparse
import asyncio
import sys
import tempfile
from pathlib import Path
from typing import Any

REFUSED = 3
WITH_SPEC = ("plan", "rehearse", "check", "ask", "status", "build")


def _spec(a: argparse.Namespace) -> Any:
    from theoeval.model_comparison.spec import load

    q = a.questions
    if q and len(q) == 1:
        from theoeval.suites.suite import MANIFESTS

        q = q[0] if (MANIFESTS / f"{q[0]}.json").exists() else q
    return load(a.spec, questions=q, models=a.models, repetitions=a.repeat)


async def _check(plan: Any) -> int:
    from theoeval.model_comparison import providers
    from theoeval.model_comparison.answers import ask_for

    bad = 0
    longest = max(plan.case_ids, key=lambda c: len(plan.frozen[c].pool))
    for e in plan.spec.models:
        if e.saved_answers:
            continue
        adapter = None
        try:
            adapter = providers.ADAPTERS[e.provider](plan.spec.limits.timeout_seconds)
            words = f"reachable as {await adapter.available(e.model)}"
            if hasattr(adapter, "count"):
                n = await adapter.count(adapter.body(await ask_for(plan.frozen[longest], plan.spec.prompt_of(e), e)))
                words += f"; the longest question is {n} tokens"
        except Exception as exc:  # noqa: BLE001 - each model is reported by itself
            words, bad = f"NOT reachable: {providers.failure(exc).text if hasattr(exc, 'status_code') or hasattr(exc, 'response') else exc}", bad + 1
        finally:
            if adapter:
                await adapter.close()
        print(f"{e.key:34}{words}")
    return 1 if bad else 0


async def _ask(plan: Any, cap: Any, name: str, first_two: bool) -> int:
    from theoeval.model_comparison import providers
    from theoeval.model_comparison.answers import buy

    need = {e.provider for e in plan.spec.models if not e.saved_answers}
    adapters = {p: providers.ADAPTERS[p](plan.spec.limits.timeout_seconds) for p in sorted(need)}
    try:
        got = await buy(plan, cap_usd=cap, authorized_by=name, only=plan.first_pair() if first_two else None,
                        send=lambda p, body: adapters[p].send(body), say=lambda s: print(s, flush=True))
    finally:
        for x in adapters.values():
            await x.close()
    print(f"{got.asked} requests, {got.valid} usable answers")
    for k, why in got.left_alone.items():
        print(f"left alone: {k}: {why}")
    if got.stopped:
        print(f"stopped: {got.stopped}")
    return 1 if got.stopped or got.left_alone else 0


def _status(plan: Any) -> int:
    from theoeval.model_comparison.answers import Store, items
    from theoeval.model_comparison.report import reliability, reused

    store = Store(plan.spec.experiment, plan.home)
    wanted = asyncio.run(items(plan, store))
    for e in plan.spec.models:
        mine = [i for i in wanted if i.entry.key == e.key]
        if not mine:
            print(f"{e.key:34}answers saved by {e.saved_answers}")
            continue
        r = reliability(mine)
        fast = sum(1 for i in mine if i.answer and reused(i.answer))
        print(f"{e.key:34}{r['first_try'] + r['after_retry']} of {len(mine)} answered ({r['first_try']} at the first try); "
              f"{sum(i.answer is None for i in mine)} without an answer{'; ' + str(r['kinds']) if r['kinds'] else ''}"
              + (f"; {fast} from a prompt the provider remembered, so not timed for any model" if fast else ""))
    print(f"spent so far: ${store.spent():.4f}")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m theoeval.model_comparison", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--home", type=Path, default=None)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in WITH_SPEC:
        p = sub.add_parser(name)
        p.add_argument("spec")
        p.add_argument("--questions", nargs="+")
        p.add_argument("--models", nargs="+")
        p.add_argument("--repeat", type=int)
    for name in ("judge-plan", "report"):
        sub.add_parser(name)
    for name in ("build", "judge-plan", "report"):
        sub.choices[name].add_argument("--run", required=True)
    p = sub.choices["ask"]
    p.add_argument("--paid", action="store_true")
    p.add_argument("--cap")
    p.add_argument("--authorized-by")
    p.add_argument("--first-two", action="store_true", help="only the shortest and the longest question")
    a = ap.parse_args(argv)

    from theoeval import offline_settings

    offline_settings.load()
    if a.cmd in ("ask", "check") and (why := offline_settings.refuse_placeholders()) is not None:
        print(why, file=sys.stderr)
        return REFUSED

    from pydantic import ValidationError

    from theoeval.artifacts import ArtifactError
    from theoeval.model_comparison.spec import Plan, SpecError
    from theoeval.policy import PolicyRefused

    try:
        if a.cmd in ("judge-plan", "report"):
            from theoeval.final_selection.__main__ import cmd_analyse, cmd_judge_plan

            if a.cmd == "judge-plan":
                return cmd_judge_plan(a.run, a.home)
            from theoeval.model_comparison import report

            code = cmd_analyse(a.run, a.home)
            got = asyncio.run(report.write(a.run, a.home))
            print(f"{len(got['models'])} models on {len(got['questions']['scored'])} fully graded questions")
            return code
        spec = _spec(a)
        if a.cmd == "rehearse":
            from theoeval.model_comparison.rehearsal import rehearse

            with tempfile.TemporaryDirectory(prefix="theoeval-rehearsal-") as home:
                got = asyncio.run(rehearse(spec, Path(home)))
            print(f"rehearsal passed: {len(got['models'])} models, {len(got['questions']['scored'])} invented questions scored, "
                  f"{len(got['questions']['left_out'])} left out. Its numbers mean nothing.")
            return 0
        plan = Plan(spec, a.home)
        if a.cmd == "plan":
            from theoeval.model_comparison.estimate import estimate, render

            print(render(asyncio.run(estimate(plan))))
            return 0
        if a.cmd == "check":
            return asyncio.run(_check(plan))
        if a.cmd == "status":
            return _status(plan)
        if a.cmd == "build":
            from theoeval.model_comparison.build import build

            rd = asyncio.run(build(plan, a.run))
            print(f"run {rd.path.name}: {len(rd.manifest().scope['frozen'])} questions, {len(rd.manifest().arms)} models, nothing sent")
            for c, who in rd.manifest().scope["left_out"].items():
                print(f"left out: {c}, no answer from {', '.join(who)}")
            return 0
        from theoeval.final_selection.__main__ import _paid

        if (cap := _paid(a)) is None:
            return REFUSED
        return asyncio.run(_ask(plan, cap, a.authorized_by.strip(), a.first_two))
    except (SpecError, ArtifactError, PolicyRefused, ValidationError) as exc:
        print(f"refused: {exc}", file=sys.stderr)
        return REFUSED


if __name__ == "__main__":
    sys.exit(main())
