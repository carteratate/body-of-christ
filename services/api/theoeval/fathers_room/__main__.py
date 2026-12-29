"""Experiment 020, step 1, in order. Only ``buy`` spends money, at Cohere.

    python -m theoeval.fathers_room find                                      what search finds under the idea
    python -m theoeval.fathers_room buy --paid --cap USD --authorized-by WHO  Cohere's missing scores
    python -m theoeval.fathers_room grades                                    the grades still to give
    python -m theoeval.fathers_room results --json PATH                       what gained and lost a place, and the rule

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
    from theoeval.two_calls.confirm import FRESH, keys

    async with production_providers():
        if a.cmd == "find":
            lib = reach.Library()
            for k in keys(FRESH):
                got = await reach.find(k, lib)
                print(k, {c: {n: v if n != "ids" else len(v) for n, v in got[c].items()} | {"to score": len(reach.unscored(k)[c])} for c in DEPTH}, flush=True)
        elif a.cmd == "buy":
            await reach.buy(cap_usd=cap, authorized_by=a.authorized_by.strip(), say=lambda s: print(s, flush=True))
            print(f"${reach.store().spent()} spent so far")
        elif a.cmd == "grades":
            return await grading.queue("places", {k: {i for m in reach.moves(k).values() for v in m.values() for i in v} for k in keys(FRESH)}, experiment=EXPERIMENT)
        else:
            got = await reach.results()
            a.json.write_text(json.dumps(got, indent=1), "utf-8")
            print(json.dumps({n: v for n, v in got.items() if n != "rows"}, indent=1))
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m theoeval.fathers_room", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("find")
    b = sub.add_parser("buy")
    b.add_argument("--paid", action="store_true")
    b.add_argument("--cap")
    b.add_argument("--authorized-by")
    sub.add_parser("grades")
    sub.add_parser("results").add_argument("--json", type=Path, required=True)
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
    if a.cmd == "buy":
        if (cap := _paid(a)) is None:
            return REFUSED
        _gentle()
    try:
        return asyncio.run(_run(a, cap))
    except (ArtifactError, PolicyRefused, BudgetExhausted) as exc:
        print(f"refused: {exc}", file=sys.stderr)
        return REFUSED


if __name__ == "__main__":
    sys.exit(main())
