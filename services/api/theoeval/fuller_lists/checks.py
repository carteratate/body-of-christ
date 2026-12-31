"""Experiment 023: two checks of the fuller lists before they may go live.

* ``NARROW``: the new sentence on the 30 saved searches of one or three collections.
* ``PADDED`` (named exp024 in the data): today's lists against the same lists with two fair passages added at the end, the
  best rated of those Terra read and left out. It shows whether the judge rewards length alone. Buys nothing.

Approved by Carter, 31 Dec 2026. Plan and results: docs/eval/experiment-023.md.
"""

from __future__ import annotations

import argparse
import asyncio
import dataclasses
import json
import sys
from decimal import Decimal
from functools import lru_cache
from pathlib import Path
from typing import Any

from theoeval.fathers_room.lists import Compared
from theoeval.fuller_lists import FULLER_LISTS
from theoeval.two_calls.confirm import FRESH, NARROWED, keys

ADDED, FAIR = 2, 2
NARROW = dataclasses.replace(FULLER_LISTS, experiment="exp023", cap=Decimal("0.75"), groups=(NARROWED,))


@lru_cache(maxsize=1)
def _left_out(home: Path | None) -> dict[str, tuple[str, ...]]:
    from app.rag.steps.types import RankedChunk

    from theoeval.fathers_room import reach
    from theoeval.final_selection import judging
    from theoeval.rerank_ab.live import frozen_of
    from theoeval.rerankers import study

    earlier, out = judging.earlier_grades(home), {}  # gigabytes: read once, and only the ids kept
    for key in keys(FRESH):
        was, case = reach.today(key, home), frozen_of(key, home).case_id
        by, shown = {c["chunk_id"]: RankedChunk(**c) for c in was["pool"]}, {c["chunk_id"] for c in was["shown"]}
        grades = study.grades_of({case: by}, earlier)[case]
        order = was["card_orders"][0]
        rated = {order[r["position"]]: r["score"] for r in json.loads(was["calls"][0]["text"])["results"]}
        out[key] = tuple(sorted((i for i in was["card_orders"][1] if i not in shown and grades.get(i) == FAIR), key=lambda i: (-rated[i], i)))
    return out


def left_out(key: str, home: Path | None = None) -> tuple[str, ...]:
    """The fair passages Terra read and did not show, best rated first."""
    return _left_out(home)[key]


def padded(key: str, home: Path | None = None) -> dict[str, Any]:
    from theoeval.fathers_room import reach

    was = reach.today(key, home)
    pool = {c["chunk_id"]: c for c in was["pool"]}
    return was | {"shown": [*was["shown"], *(pool[i] for i in left_out(key, home)[:ADDED])]}


PADDED = Compared("exp024", "Two more passages", "The live site's list and two more passages it had read.", padded, lambda home: {"openai": Decimal(0)}, (FRESH,), lambda k: len(left_out(k)) >= ADDED)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m theoeval.fuller_lists.checks", description="The padding check: `lists`, then the judge, then `read`.")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("lists")
    sub.add_parser("read").add_argument("--json", type=Path, required=True)
    a = ap.parse_args(argv)

    from theoeval import offline_settings

    offline_settings.load()
    from theoeval.fathers_room import lists
    from theoeval.live import production_providers
    from theoeval.terra_thinks.__main__ import line_up

    async def ready() -> None:
        async with production_providers():
            await line_up(PADDED)

    if a.cmd == "read":
        print(json.dumps(lists.write(a.json, of=PADDED), indent=1))
    else:
        print(f"{len(PADDED.keys(FRESH))} questions have {ADDED} fair passages to add")
        asyncio.run(ready())
    return 0


if __name__ == "__main__":
    sys.exit(main())
