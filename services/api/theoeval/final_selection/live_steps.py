"""The experiment's two paid steps, both behind ``--paid``, a cap and a name.

``search`` buys the retrieval of questions not frozen yet, through the evaluation
platform's own paid runner. It runs the setup without the final AI step (arm 110), whose
retrieval is production's, because the experiment asks the model itself, on the frozen
cards. ``ask`` sends those requests to the model.
"""

from __future__ import annotations

import dataclasses
from collections.abc import Sequence
from decimal import Decimal
from pathlib import Path
from typing import Any

from theoeval.final_selection.freeze import frozen_ids, read
from theoeval.final_selection.responses import Request, Want, buy
from theoeval.suites.partitions import refuse_holdout
from theoeval.suites.suite import load_suite


def unfrozen(suite: str, home: Path | None = None) -> list[str]:
    have = set(frozen_ids(home))
    return [c for c in load_suite(suite).case_ids if c not in have]


def search_plan(suite: str, corpus: Any, home: Path | None = None) -> Any:
    """The paid plan for ``suite``'s questions that are not frozen yet."""
    from theoeval.suites.__main__ import EIGHT_ARMS
    from theoeval.suites.plan import build_plan

    refuse_holdout(load_suite(suite).case_ids)
    todo = set(unfrozen(suite, home))
    whole = load_suite(suite)
    part = dataclasses.replace(whole, cases=tuple(c for c in whole.cases if c.case_id in todo))
    return build_plan(part, "fresh-visitor", [a for a in EIGHT_ARMS if a.code == "110"], corpus=corpus)


def search(suite: str, run_id: str, *, cap_usd: Decimal, authorized_by: str, home: Path | None = None) -> Any:
    from theoeval import corpus_identity
    from theoeval.forecast import MAX_CARD_TOKENS
    from theoeval.live import run_live
    from theoeval.suites.cache import StageCache

    plan = search_plan(suite, corpus_identity.resolve_now(), home)
    return run_live(plan, cap_usd=cap_usd, authorized_by=authorized_by, run_id=run_id, home=home,
                    cache=StageCache(home), max_card_tokens=MAX_CARD_TOKENS)


async def ask(case_ids: Sequence[str], prompts: Sequence[str], *, draws: Sequence[int] = (0,), cap_usd: Decimal,
              authorized_by: str, home: Path | None = None, concurrency: int = 2) -> dict[str, Any]:
    """Buy the missing answers. The client never retries by itself: a request is reserved,
    sent once and settled."""
    from app.rag.steps.llm_rerank import openai_provider

    refuse_holdout(case_ids)
    frozen = {c: read(c, home) for c in case_ids}
    openai_provider.init()
    assert openai_provider._client is not None
    openai_provider._client = openai_provider._client.with_options(max_retries=0, timeout=180.0)

    async def send(r: Request) -> Any:
        return await openai_provider.PROVIDER.score(r.system, r.user, r.max_tokens, r.schema)

    try:
        wants = [Want(c, p, d) for d in draws for c in case_ids for p in prompts]
        return await buy(wants, frozen, cap_usd=cap_usd, authorized_by=authorized_by, send=send, home=home,
                         concurrency=concurrency)
    finally:
        await openai_provider.close()
