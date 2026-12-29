"""Experiment 019's commands, in order. Only ``buy`` spends money.

    python -m theoeval.more_room check                                     today's lists rebuilt from saved answers
    python -m theoeval.more_room buy --paid --cap USD --authorized-by WHO  both new setups, 30 questions
    python -m theoeval.more_room lists                                     the lists side by side, and the judging still to do
    python -m theoeval.more_room read --json PATH                          the results, and what the rule says

The library is the live one: set QDRANT_READ_COLLECTION=chunks_live.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path

REFUSED = 2


async def _check() -> int:
    from theoeval.live import production_providers
    from theoeval.more_room import searches
    from theoeval.two_calls.confirm import FRESH, keys

    async with production_providers():
        wrong = await searches.check(keys(FRESH))
    print("\n".join(wrong) or "today's setup rebuilds every saved list")
    return bool(wrong)


async def _buy(a, cap) -> int:
    from theoeval.live import production_providers
    from theoeval.more_room import searches

    async with production_providers():
        stopped = await searches.buy(cap_usd=cap, authorized_by=a.authorized_by.strip(), only=a.only, say=lambda s: print(s, flush=True))
    print(f"stopped: {stopped}" if stopped else "done", f"${searches.store().spent()} spent so far")
    return 1 if stopped else 0


async def _lists() -> int:
    from theoeval.final_selection import judging
    from theoeval.live import production_providers
    from theoeval.more_room import EXPERIMENT, lists
    from theoeval.more_ways import grading
    from theoeval.rerankers import lists as exp012

    async with production_providers():
        await lists.build()
        n = judging.summary(lists.judge_plan()).get("preference", {"requests": 0})["requests"]
        print(f"{lists.RUN}-judge: {n} comparisons, about {n * exp012.JUDGE_EACH / 1e6:.2f}M tokens")
        return await grading.queue("shown", lists.shown(), experiment=EXPERIMENT)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m theoeval.more_room", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("check")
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

    try:
        if a.cmd == "check":
            return asyncio.run(_check())
        if a.cmd == "buy":
            if (cap := _paid(a)) is None:
                return REFUSED
            _gentle()
            return asyncio.run(_buy(a, cap))
        if a.cmd == "lists":
            return asyncio.run(_lists())
        from theoeval.more_room import lists

        print(json.dumps(lists.write(a.json), indent=1))
    except (ArtifactError, PolicyRefused, BudgetExhausted) as exc:
        print(f"refused: {exc}", file=sys.stderr)
        return REFUSED
    return 0


if __name__ == "__main__":
    sys.exit(main())
