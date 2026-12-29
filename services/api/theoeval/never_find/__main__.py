"""``python -m theoeval.never_find <command>``, from ``services/api``. Paid commands need ``--authorized-by``."""

from __future__ import annotations

import argparse
import asyncio
import json
from datetime import date


async def _embeddings(a: argparse.Namespace) -> None:
    from theoeval.live import production_providers
    from theoeval.never_find import bible, embedders, library

    store = embedders.store()
    with store.alone():
        buyer = embedders.Buyer(store, embedders.policy_for(store, a.authorized_by))
        if a.command == "bible":
            await asyncio.gather(*(embedders.buy(e, buyer, ["bible"]) for e in embedders.ALL.values()))
            async with production_providers():
                got = await bible.run(buyer)
            print(json.dumps({k: v for k, v in got.items() if k != "ranks"}, indent=1))
        else:
            await asyncio.gather(*(embedders.buy(e, buyer) for e in embedders.ALL.values()))
            for e in embedders.ALL.values():
                library.save(e.name, embedders.gather(e)[1])
        print(f"${store.spent():.4f} spent in all")


async def _sweep(command: str, authorized_by: str) -> None:
    from theoeval.live import production_providers
    from theoeval.never_find import sweep
    from theoeval.two_calls.confirm import FRESH, keys

    async with production_providers():
        await (sweep.search_all if command == "search" else sweep.rate_all)(keys(FRESH), authorized_by)


async def _results(command: str) -> None:
    from theoeval.live import production_providers
    from theoeval.never_find import results
    from theoeval.two_calls.confirm import FRESH, keys

    async with production_providers():
        if command == "grade-sweep":
            await results.queue(keys(FRESH))
        else:
            print(json.dumps({k: v for k, v in (await results.read(keys(FRESH))).items() if k != "rows"}, indent=1))


async def _grade_hunt(name: str, keys: list[str]) -> None:
    from theoeval.artifacts import ArtifactError
    from theoeval.live import production_providers
    from theoeval.more_ways import grading
    from theoeval.never_find import EXPERIMENT, hunt

    wanted = {}
    for k in keys:
        if (got := hunt.finds(k)) is None:
            raise ArtifactError(f"{k}: its hunt has not finished")
        wanted[k] = [f["id"] for f in got]
    async with production_providers():
        await grading.queue(f"hunt-{name}", wanted, experiment=EXPERIMENT)


def main() -> None:
    p = argparse.ArgumentParser(prog="theoeval.never_find")
    sub = p.add_subparsers(dest="command", required=True)
    sub.add_parser("library")
    for name in ("bible", "embed"):
        sub.add_parser(name).add_argument("--authorized-by", required=True)
    h = sub.add_parser("hunt")
    h.add_argument("keys", nargs="+")
    h.add_argument("--authorized-by", required=True)
    h.add_argument("--max-tokens", type=int, required=True)
    h.add_argument("--extra-usage-off-confirmed", required=True, type=date.fromisoformat, metavar="YYYY-MM-DD")
    for name in ("search", "rate"):
        sub.add_parser(name).add_argument("--authorized-by", required=True)
    sub.add_parser("grade-sweep", help="prepare the run that grades what the sweep needs, blind; sends nothing")
    sub.add_parser("read", help="where great passages died, and the models compared")
    r = sub.add_parser("readers", help="two blind readers on every missed exceptional passage")
    r.add_argument("--max-tokens", type=int, required=True)
    r.add_argument("--extra-usage-off-confirmed", required=True, type=date.fromisoformat, metavar="YYYY-MM-DD")
    g = sub.add_parser("grade-hunt", help="prepare the run that grades the finds, blind; sends nothing")
    g.add_argument("name")
    g.add_argument("keys", nargs="+")
    a = p.parse_args()
    if a.command == "hunt":
        from theoeval.never_find import hunt

        hunt.confirm_no_extra_usage(a.extra_usage_off_confirmed)
        hunt.hunt(a.keys, a.authorized_by, a.max_tokens)
        return
    if a.command == "readers":
        from theoeval.never_find import hunt, readers, results

        hunt.confirm_no_extra_usage(a.extra_usage_off_confirmed)
        jobs, questions, text = results.sittings()
        readers.read_all(jobs, questions, text, a.max_tokens)
    elif a.command == "grade-hunt":
        asyncio.run(_grade_hunt(a.name, a.keys))
    elif a.command in ("search", "rate"):
        asyncio.run(_sweep(a.command, a.authorized_by))
    elif a.command in ("grade-sweep", "read"):
        asyncio.run(_results(a.command))
    elif a.command == "library":
        from theoeval.live import production_providers
        from theoeval.never_find import library

        async def build() -> None:
            async with production_providers():
                print(await library.build(), await library.catalogue())

        asyncio.run(build())
    else:
        asyncio.run(_embeddings(a))


if __name__ == "__main__":
    main()
