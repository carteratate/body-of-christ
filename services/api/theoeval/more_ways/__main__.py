"""Experiment 017's commands, in order. Only commands taking ``--paid`` spend money.

    python -m theoeval.more_ways name --paid --cap USD --authorized-by WHO     three ways of naming passages, 30 questions
    python -m theoeval.more_ways grade-names                                   the run that grades what today's search did not read
    python -m theoeval.more_ways names --json PATH                             who names passages, by the rule
    python -m theoeval.more_ways reach --idea named|angles [--namer NAME] --paid --cap USD --authorized-by WHO
    python -m theoeval.more_ways grade-reach                                   the run that grades what either idea moves
    python -m theoeval.more_ways reached --json PATH                           which ideas go on, by the rule
    python -m theoeval.more_ways straight --paid --cap USD --authorized-by WHO   named passages past the reranker, 75 searches
    python -m theoeval.more_ways straight-lists                                the lists side by side, and the judging still to do
    python -m theoeval.more_ways straight-read --json PATH                     whether to recommend it, by the rule

The library is the live one: set QDRANT_READ_COLLECTION=chunks_live.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path

REFUSED = 2


async def _name(cap, who: str) -> int:
    from theoeval.live import production_providers
    from theoeval.more_ways import naming

    async with production_providers():
        stopped = await naming.buy(cap_usd=cap, authorized_by=who, say=lambda s: print(s, flush=True))
    print(f"stopped: {stopped}" if stopped else f"done, ${naming.store().spent()} spent so far")
    return 1 if stopped else 0


async def _grade_names() -> int:
    from theoeval.live import production_providers
    from theoeval.more_ways import grading, naming
    from theoeval.two_calls.confirm import FRESH, keys

    async with production_providers():
        return await grading.queue("names", {k: {i for v in naming.new_to_today(k).values() for i in v} for k in keys(FRESH)})


async def _reach(a, cap) -> int:
    from theoeval.live import production_providers
    from theoeval.more_ways import reach
    from theoeval.two_calls.confirm import FRESH, keys

    async with production_providers():
        stopped = await reach.buy(a.idea, a.only or keys(FRESH), whole=False, namer=a.namer, cap_usd=cap, authorized_by=a.authorized_by.strip(), say=lambda s: print(s, flush=True))
    print(f"stopped: {stopped}" if stopped else f"done, ${reach.spent()} spent so far")
    return 1 if stopped else 0


async def _grade_reach() -> int:
    from theoeval.live import production_providers
    from theoeval.more_ways import IDEAS, grading, reach
    from theoeval.two_calls.confirm import FRESH, keys

    async with production_providers():
        return await grading.queue("reach", {k: {i for idea in IDEAS for ids in reach.moved(idea, k) for i in ids} for k in keys(FRESH)})


async def _straight(a, cap) -> int:
    from theoeval.live import production_providers
    from theoeval.more_ways import STRAIGHT, lists, naming, reach
    from theoeval.more_ways.rules import BETTER
    from theoeval.two_calls.confirm import keys

    who, say = a.authorized_by.strip(), lambda s: print(s, flush=True)
    async with production_providers():
        stopped = await naming.buy(options=[BETTER], todo=[k for g in lists.GROUPS for k in keys(g)], cap_usd=naming.store().spent() + cap, authorized_by=who, say=say)
        if stopped is None:
            stopped = await reach.buy(STRAIGHT, [k for g in lists.GROUPS for k in keys(g)], whole=True, namer=None, cap_usd=cap, authorized_by=who, say=say)
    print(f"stopped: {stopped}" if stopped else f"done, ${reach.spent()} spent so far")
    return 1 if stopped else 0


async def _straight_lists(grades_only: bool) -> int:
    from theoeval.final_selection import judging
    from theoeval.live import production_providers
    from theoeval.more_ways import STRAIGHT, grading, lists
    from theoeval.rerankers import lists as exp012
    from theoeval.two_calls.confirm import keys

    async with production_providers():
        for g in [] if grades_only else lists.GROUPS:
            await lists.build(STRAIGHT, g)
            n = judging.summary(lists.judge_plan(STRAIGHT, g)).get("preference", {"requests": 0})["requests"]
            print(f"{lists.run_of(STRAIGHT, g)}-judge: {n} comparisons, about {n * exp012.JUDGE_EACH / 1e6:.2f}M tokens")
        wide = lists.shown_wide(STRAIGHT)
        for g in lists.WIDE:  # one run holds one version of the library's record, and the two sets have different ones
            await grading.queue(f"straight-shown-{g}", {k: wide[k] for k in keys(g)})
        return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m theoeval.more_ways", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    n = sub.add_parser("name")
    n.add_argument("--paid", action="store_true")
    n.add_argument("--cap")
    n.add_argument("--authorized-by")
    sub.add_parser("grade-names")
    sub.add_parser("names").add_argument("--json", type=Path, required=True)
    r = sub.add_parser("reach")
    r.add_argument("--idea", required=True, choices=("named", "angles"))
    r.add_argument("--namer")
    r.add_argument("--only", nargs="*")
    r.add_argument("--paid", action="store_true")
    r.add_argument("--cap")
    r.add_argument("--authorized-by")
    sub.add_parser("grade-reach")
    sub.add_parser("reached").add_argument("--json", type=Path, required=True)
    t = sub.add_parser("straight")
    t.add_argument("--paid", action="store_true")
    t.add_argument("--cap")
    t.add_argument("--authorized-by")
    sub.add_parser("straight-lists").add_argument("--grades-only", action="store_true")
    sub.add_parser("straight-read").add_argument("--json", type=Path, required=True)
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
        if a.cmd == "name":
            if (cap := _paid(a)) is None:
                return REFUSED
            _gentle()
            return asyncio.run(_name(cap, a.authorized_by.strip()))
        if a.cmd == "grade-names":
            return asyncio.run(_grade_names())
        if a.cmd == "reach":
            if (cap := _paid(a)) is None:
                return REFUSED
            _gentle()
            return asyncio.run(_reach(a, cap))
        if a.cmd == "straight":
            if (cap := _paid(a)) is None:
                return REFUSED
            _gentle()
            return asyncio.run(_straight(a, cap))
        if a.cmd == "straight-lists":
            return asyncio.run(_straight_lists(a.grades_only))
        if a.cmd == "straight-read":
            from theoeval.more_ways import STRAIGHT, lists

            f = lists.read_all(STRAIGHT)
            a.json.write_text(json.dumps(f, ensure_ascii=False, indent=1), "utf-8")
            print(json.dumps({k: v for k, v in f.items() if k != "searches"}, indent=1))
            return 0
        if a.cmd == "grade-reach":
            return asyncio.run(_grade_reach())
        if a.cmd == "reached":
            from theoeval.more_ways import IDEAS, reach

            e = {i: reach.reached(i) for i in IDEAS}
            a.json.write_text(json.dumps(e, ensure_ascii=False, indent=1), "utf-8")
            print(json.dumps({i: {k: v for k, v in x.items() if k != "rows"} for i, x in e.items()}, indent=1))
            return 0
        from theoeval.more_ways import naming

        d = naming.compared()
        a.json.write_text(json.dumps(d, ensure_ascii=False, indent=1), "utf-8")
        print(json.dumps({"options": {o: {k: v for k, v in x.items() if k != "strong_or_exceptional"} for o, x in d["options"].items()}, "ungraded": d["ungraded"], "rule": d.get("rule")}, indent=1))
    except (ArtifactError, PolicyRefused, BudgetExhausted) as exc:
        print(f"refused: {exc}", file=sys.stderr)
        return REFUSED
    return 0


if __name__ == "__main__":
    sys.exit(main())
