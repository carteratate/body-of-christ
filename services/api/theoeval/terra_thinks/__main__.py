"""Experiment 021's commands, in order. Only ``buy`` spends money, at OpenAI.

    python -m theoeval.terra_thinks buy --paid --cap USD --authorized-by WHO  Terra's new lists, 45 questions
    python -m theoeval.terra_thinks lists                                     the lists side by side, and the judging still to do
    python -m theoeval.terra_thinks read --json PATH                          the results, and what the rule says

``python -m theoeval.fathers_room check`` first: it rebuilds today's lists. The library is the live one: set QDRANT_READ_COLLECTION=chunks_live.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

REFUSED = 2


async def _run(a: Any, cap: Any, trial: Any) -> int:
    from theoeval.artifacts import safe_home
    from theoeval.fathers_room import lists
    from theoeval.fathers_room.searches import GROUPS
    from theoeval.final_selection import judging
    from theoeval.live import production_providers
    from theoeval.more_ways import grading
    from theoeval.terra_thinks import searches
    from theoeval.two_calls.confirm import keys

    async with production_providers():
        if a.cmd == "buy":
            stopped = await searches.buy(trial, cap_usd=cap, authorized_by=a.authorized_by.strip(), only=a.only, say=lambda s: print(s, flush=True))
            print(f"stopped: {stopped}" if stopped else "done", f"${trial.store().spent()} spent at OpenAI")
            return bool(stopped)
        for g in GROUPS:
            name = lists.run_of(g, trial.compared)
            runs = safe_home(None, "runs stay") / "runs"  # runs never change: a command that stopped goes on from what is there
            if (runs / f"{name}-judge").exists():
                print(f"{name}: already lined up")
                continue
            if not (runs / name / "manifest.json").exists():
                await lists.build(g, of=trial.compared)
            n = judging.summary(lists.judge_plan(g, of=trial.compared)).get("preference", {"requests": 0})["requests"]
            print(f"{name}-judge: {n} comparisons")
        # Each set of questions was searched in its own version of the library, and a run holds one version.
        every = lists.shown(of=trial.compared)
        for g in GROUPS:
            await grading.queue(f"shown-{g}", {k: every[k] for k in keys(g)}, experiment=trial.experiment)
        return 0


def main(argv: list[str] | None = None, which: Callable[[], Any] | None = None, prog: str = "python -m theoeval.terra_thinks", doc: str | None = __doc__) -> int:
    """``which``: another experiment's trial; without it, Experiment 021's."""
    ap = argparse.ArgumentParser(prog=prog, description=doc, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("buy")
    b.add_argument("--only", nargs="*")
    b.add_argument("--paid", action="store_true")
    b.add_argument("--cap")
    b.add_argument("--authorized-by")
    sub.add_parser("lists")
    sub.add_parser("read").add_argument("--json", type=Path, required=True)
    a = ap.parse_args(argv)

    from theoeval import offline_settings

    offline_settings.load()
    if (why := offline_settings.refuse_placeholders()) is not None:
        print(why, file=sys.stderr)
        return REFUSED

    from theoeval.artifacts import ArtifactError
    from theoeval.final_selection.__main__ import _gentle, _paid
    from theoeval.policy import BudgetExhausted, PolicyRefused
    from theoeval.terra_thinks.searches import TERRA_THINKS

    trial = which() if which else TERRA_THINKS

    try:
        if a.cmd == "read":
            from theoeval.fathers_room import lists

            print(json.dumps(lists.write(a.json, of=trial.compared), indent=1))
            return 0
        cap = None
        if a.cmd == "buy":
            if (cap := _paid(a)) is None:
                return REFUSED
            _gentle()
        return asyncio.run(_run(a, cap, trial))
    except (ArtifactError, PolicyRefused, BudgetExhausted) as exc:
        print(f"refused: {exc}", file=sys.stderr)
        return REFUSED


if __name__ == "__main__":
    sys.exit(main())
