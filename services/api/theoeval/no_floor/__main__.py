"""Experiment 015's commands, in order. Only ``buy`` spends money.

    python -m theoeval.no_floor buy --shard 0|1|2, then 3 for what is left --paid --cap USD --authorized-by WHO [--only KEY ...]
    python -m theoeval.no_floor lists                 the lists side by side, and the judging still to do
    python -m theoeval.no_floor read --json PATH

The library is the live one: set QDRANT_READ_COLLECTION=chunks_live.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path

REFUSED = 2


async def _buy(shard: int, cap, who: str, only: list[str] | None) -> int:
    from theoeval.live import production_providers
    from theoeval.no_floor import live

    async with production_providers():
        stopped = await live.buy(shard, cap_usd=cap, authorized_by=who, only=only, say=lambda s: print(s, flush=True))
    if stopped:
        print(f"stopped: {stopped}")
    return 1 if stopped else 0


async def _lists() -> int:
    from theoeval.final_selection import judging
    from theoeval.live import production_providers
    from theoeval.no_floor import compare
    from theoeval.rerankers import lists as exp012
    from theoeval.rerankers import study
    from theoeval.two_calls.confirm import SETS

    async with production_providers():
        for g in SETS:
            await compare.build(g)
            n = judging.summary(compare.judge_plan(g, None)).get("preference", {"requests": 0})["requests"]
            print(f"{compare.run_of(g)}-judge: {n} comparisons, about {n * exp012.JUDGE_EACH / 1e6:.2f}M tokens")
        if missing := compare.ungraded(None):
            run = await study.grading_run(compare.SHOWN_RUN, missing)
            print(f"{study.plan_grading(run.path.name).run.path.name}: {sum(len(i) for _, i in missing.values())} grades")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m theoeval.no_floor", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("buy")
    b.add_argument("--shard", type=int, required=True, choices=(0, 1, 2, 3))
    b.add_argument("--paid", action="store_true")
    b.add_argument("--cap")
    b.add_argument("--authorized-by")
    b.add_argument("--only", nargs="*")
    sub.add_parser("lists")
    sub.add_parser("read").add_argument("--json", type=Path, required=True)
    a = ap.parse_args(argv)

    from theoeval import offline_settings

    offline_settings.load()
    if a.cmd != "read" and (why := offline_settings.refuse_placeholders()) is not None:
        print(why, file=sys.stderr)
        return REFUSED

    from theoeval.artifacts import ArtifactError
    from theoeval.final_selection.__main__ import _gentle, _paid
    from theoeval.policy import BudgetExhausted, PolicyRefused

    try:
        if a.cmd == "buy":
            if (cap := _paid(a)) is None:
                return REFUSED
            _gentle()
            return asyncio.run(_buy(a.shard, cap, a.authorized_by.strip(), a.only))
        if a.cmd == "lists":
            return asyncio.run(_lists())
        from theoeval.no_floor import compare

        d = asyncio.run(compare.read_all())
        a.json.write_text(json.dumps(d, ensure_ascii=False, indent=1), "utf-8")
        print(json.dumps({k: v for k, v in d.items() if k not in ("searches", "expected")}, indent=1, default=str))
    except (ArtifactError, PolicyRefused, BudgetExhausted) as exc:
        print(f"refused: {exc}", file=sys.stderr)
        return REFUSED
    return 0


if __name__ == "__main__":
    sys.exit(main())
