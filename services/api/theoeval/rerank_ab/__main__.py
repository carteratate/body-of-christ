"""Experiment 013's commands, in order. Only ``buy`` spends money, and only with --paid, a cap and a name.

    PYTHONPATH=<8e38d1ce>/services/api python theoeval/rerank_ab/old_side.py OLD.json    the old side's proof
    python -m theoeval.rerank_ab proof --old OLD.json        both sides compared; the 75 searches on made-up answers
    python -m theoeval.rerank_ab buy --paid --cap USD --authorized-by WHO
    python -m theoeval.rerank_ab lists                       the lists side by side, and the judging still to do
    python -m theoeval.rerank_ab read --json PATH

The library is the live one: set QDRANT_READ_COLLECTION=chunks_live.
"""

from __future__ import annotations

import argparse
import asyncio
import contextlib
import json
import sys
from collections.abc import AsyncIterator
from pathlib import Path

REFUSED = 2


@contextlib.asynccontextmanager
async def _library(models: bool = False) -> AsyncIterator[None]:
    from app.db import close_pool, init_pool
    from app.rag.qdrant_client import close_qdrant, init_qdrant
    from app.rag.steps import rerank_cohere
    from app.rag.steps.llm_rerank import openai_provider

    await init_pool()
    init_qdrant()
    if models:
        rerank_cohere.init_cohere()
        openai_provider.init()
    try:
        yield
    finally:
        if models:
            await openai_provider.close()
            await rerank_cohere.close_cohere()
        await close_qdrant()
        await close_pool()


async def _proof(old_path: Path) -> int:
    from theoeval.rerank_ab import proof

    old = json.loads(old_path.read_text("utf-8"))
    got = proof.sides(old)
    async with _library():
        got["rehearsal"] = await proof.rehearse(None, old)
    got["old side"] = {"searches": len(old["searches"]), "wrong": old["wrong"]}
    path = proof.save(None, got)
    print(json.dumps({k: v for k, v in got.items() if k != "new"}, indent=1, default=str))
    print(path)
    return 1 if got["rehearsal"] or old["wrong"] else 0


async def _buy(cap, who: str) -> int:
    from theoeval.rerank_ab import live

    async with _library(models=True):
        stopped = await live.buy(cap_usd=cap, authorized_by=who, say=lambda s: print(s, flush=True))
    if stopped:
        print(f"stopped: {stopped}")
    return 1 if stopped else 0


async def _lists() -> int:
    from theoeval.final_selection import judging
    from theoeval.rerank_ab import compare, live
    from theoeval.rerankers import lists as exp012
    from theoeval.rerankers import study
    from theoeval.two_calls.confirm import SETS

    async with _library():
        gone = sum([await compare.freeze(k) for k in sorted(live.searches())])
    print(f"{gone} passages passed on are gone from the library or changed")
    plan = exp012.Plan()
    for g in SETS:
        await compare.build(plan, g)
        n = judging.summary(compare.judge_plan(g, None)).get("preference", {"requests": 0})["requests"]
        print(f"{compare.run_of(g)}-judge: {n} comparisons, about {n * exp012.JUDGE_EACH / 1e6:.2f}M tokens")
    if missing := compare.ungraded(None):
        n = sum(len(i) for _, i in missing.values())
        run = await study.grading_run(compare.SHOWN_RUN, missing)
        print(f"{study.plan_grading(run.path.name).run.path.name}: {n} grades, about {n * study.JUDGE_EACH / 1e6:.2f}M tokens")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m theoeval.rerank_ab", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("proof", "buy", "lists", "read"):
        sub.add_parser(name)
    sub.choices["proof"].add_argument("--old", type=Path, required=True)
    sub.choices["buy"].add_argument("--paid", action="store_true")
    sub.choices["buy"].add_argument("--cap")
    sub.choices["buy"].add_argument("--authorized-by")
    sub.choices["read"].add_argument("--json", type=Path, required=True)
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
        if a.cmd == "proof":
            _gentle()
            return asyncio.run(_proof(a.old))
        if a.cmd == "buy":
            if (cap := _paid(a)) is None:
                return REFUSED
            _gentle()
            return asyncio.run(_buy(cap, a.authorized_by.strip()))
        if a.cmd == "lists":
            return asyncio.run(_lists())
        from theoeval.rerank_ab import compare
        from theoeval.rerankers import lists as exp012

        d = asyncio.run(compare.read_all(exp012.Plan()))
        a.json.write_text(json.dumps(d, ensure_ascii=False, indent=1), "utf-8")
        print(json.dumps({k: v for k, v in d.items() if k != "searches"}, indent=1, default=str))
    except (ArtifactError, PolicyRefused, BudgetExhausted) as exc:
        print(f"refused: {exc}", file=sys.stderr)
        return REFUSED
    return 0


if __name__ == "__main__":
    sys.exit(main())
