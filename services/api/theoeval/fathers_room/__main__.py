"""Experiment 020, in order. ``buy`` and ``buy-more`` spend money at Cohere, ``write`` and ``buy-lists`` at OpenAI.

    python -m theoeval.fathers_room find                                      what search finds under the idea
    python -m theoeval.fathers_room buy --paid --cap USD --authorized-by WHO  Cohere's missing scores
    python -m theoeval.fathers_room grades                                    the grades still to give
    python -m theoeval.fathers_room results --json PATH                       what gained and lost a place, and the rule

Step 2, each paid one with --paid --cap USD --authorized-by WHO:

    python -m theoeval.fathers_room check               today's lists rebuilt from saved answers
    python -m theoeval.fathers_room write               the 15 extra questions' made-up answers
    python -m theoeval.fathers_room find-more           what search finds for them
    python -m theoeval.fathers_room buy-more            Cohere's missing scores for them
    python -m theoeval.fathers_room buy-lists           the idea's lists, 45 questions
    python -m theoeval.fathers_room lists               the lists side by side, and the judging still to do
    python -m theoeval.fathers_room read --json PATH    the results, and what the rule says

The library is the live one: set QDRANT_READ_COLLECTION=chunks_live.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path
from typing import Any

REFUSED = 2


async def _run(a: Any, cap: Any) -> int:
    from theoeval.fathers_room import DEPTH, EXPERIMENT, reach
    from theoeval.live import production_providers
    from theoeval.more_ways import grading
    from theoeval.two_calls.confirm import FRESH, NEW, keys

    if a.cmd in ("check", "write", "find-more", "buy-lists", "lists"):
        return await _step_2(a, cap)
    async with production_providers():
        if a.cmd == "find":
            lib = reach.Library()
            for k in keys(FRESH):
                got = await reach.find(k, lib)
                print(k, {c: {n: v if n != "ids" else len(v) for n, v in got[c].items()} | {"to score": len(reach.unscored(k)[c])} for c in DEPTH}, flush=True)
        elif a.cmd in ("buy", "buy-more"):
            await reach.buy(cap_usd=cap, group=NEW if a.cmd == "buy-more" else FRESH, authorized_by=a.authorized_by.strip(), say=lambda s: print(s, flush=True))
            print(f"${reach.store().spent()} spent so far")
        elif a.cmd == "grades":
            return await grading.queue("places", {k: {i for m in reach.moves(k).values() for v in m.values() for i in v} for k in keys(FRESH)}, experiment=EXPERIMENT)
        else:
            got = await reach.results()
            a.json.write_text(json.dumps(got, indent=1), "utf-8")
            print(json.dumps({n: v for n, v in got.items() if n != "rows"}, indent=1))
    return 0


async def _step_2(a: Any, cap: Any) -> int:
    from theoeval.fathers_room import EXPERIMENT, lists, searches
    from theoeval.final_selection import judging
    from theoeval.live import production_providers
    from theoeval.more_ways import grading
    from theoeval.two_calls.confirm import keys

    def say(line: str) -> None:
        print(line, flush=True)

    async with production_providers():
        if a.cmd == "check":
            wrong = await searches.check([k for g in searches.GROUPS for k in keys(g)])
            say("\n".join(wrong) or "today's search rebuilds every saved list")
            return bool(wrong)
        if a.cmd == "find-more":
            await searches.find(say=say)
        elif a.cmd == "write":
            await searches.write(cap_usd=cap, authorized_by=a.authorized_by.strip(), say=say)
        elif a.cmd == "buy-lists":
            stopped = await searches.buy(cap_usd=cap, authorized_by=a.authorized_by.strip(), only=a.only, say=say)
            say(f"{f'stopped: {stopped}' if stopped else 'done'}; ${searches.store().spent()} spent at OpenAI")
            return bool(stopped)
        else:
            for g in searches.GROUPS:
                await lists.build(g)
                n = judging.summary(lists.judge_plan(g)).get("preference", {"requests": 0})["requests"]
                say(f"{lists.run_of(g)}-judge: {n} comparisons")
            return await grading.queue("shown", lists.shown(), experiment=EXPERIMENT)
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m theoeval.fathers_room", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("find")
    paid = ("buy", "write", "buy-more", "buy-lists")
    for name in paid:
        b = sub.add_parser(name)
        b.add_argument("--paid", action="store_true")
        b.add_argument("--cap")
        b.add_argument("--authorized-by")
    b.add_argument("--only", nargs="*")
    for name in ("grades", "check", "find-more", "lists"):
        sub.add_parser(name)
    for name in ("results", "read"):
        sub.add_parser(name).add_argument("--json", type=Path, required=True)
    a = ap.parse_args(argv)

    from theoeval import offline_settings

    offline_settings.load()
    if (why := offline_settings.refuse_placeholders()) is not None:
        print(why, file=sys.stderr)
        return REFUSED

    from theoeval.artifacts import ArtifactError
    from theoeval.final_selection.__main__ import _gentle, _paid
    from theoeval.policy import BudgetExhausted, PolicyRefused

    cap = None
    if a.cmd in paid:
        if (cap := _paid(a)) is None:
            return REFUSED
        _gentle()
    try:
        if a.cmd == "read":
            from theoeval.fathers_room import lists

            print(json.dumps(lists.write(a.json), indent=1))
            return 0
        return asyncio.run(_run(a, cap))
    except (ArtifactError, PolicyRefused, BudgetExhausted) as exc:
        print(f"refused: {exc}", file=sys.stderr)
        return REFUSED


if __name__ == "__main__":
    sys.exit(main())
