"""The experiment's two paid steps, both behind ``--paid``, a cap and a name.

``search`` buys the retrieval of questions not frozen yet, through the evaluation
platform's own paid runner. It runs the setup without the final AI step (arm 110), whose
retrieval is production's, because the experiment asks the model itself, on the frozen
cards. ``ask`` sends those requests to the model.

A set of searches is one corpus. When the live one has moved on, new questions start a set
of their own (``--set exp010-searches``), with its own folder, its own cap and runs named after it.
"""

from __future__ import annotations

import dataclasses
from collections.abc import Collection, Sequence
from decimal import Decimal
from pathlib import Path
from typing import Any

from theoeval.artifacts import ArtifactError, RunDir
from theoeval.final_selection import EXPERIMENT
from theoeval.final_selection.freeze import frozen_ids, read
from theoeval.final_selection.responses import MODEL, REASONING, Request, Want, buy, search_spent, spending, spent
from theoeval.policy import PolicyRefused
from theoeval.suites.partitions import refuse_holdout
from theoeval.suites.suite import load_suite


def unfrozen(suite: str, home: Path | None = None, *, experiment: str | None = None) -> list[str]:
    have = set(frozen_ids(home, experiment=experiment))
    return [c for c in load_suite(suite).case_ids if c not in have]


def search_plan(suite: str, corpus: Any, home: Path | None = None, *, experiment: str | None = None, scenario: str = "fresh-visitor",
                only: Collection[str] | None = None) -> Any:
    """The paid plan for ``suite``'s questions that are not frozen yet, or for ``only`` these of them."""
    from theoeval.suites.__main__ import EIGHT_ARMS
    from theoeval.suites.plan import build_plan

    refuse_holdout(load_suite(suite).case_ids)
    todo = set(unfrozen(suite, home, experiment=experiment))
    whole = load_suite(suite)
    part = dataclasses.replace(whole, cases=tuple(c for c in whole.cases if c.case_id in todo and (only is None or c.case_id in only)))
    return build_plan(part, scenario, [a for a in EIGHT_ARMS if a.code == "110"], corpus=corpus)


def check_corpus(now: dict[str, str], home: Path | None = None, *, experiment: str | None = None) -> None:
    """Refuse a live corpus that is not the one every frozen question came from: the new
    searches could never be compared with them."""
    if other := sorted(c for c in frozen_ids(home, experiment=experiment) if read(c, home, experiment=experiment).corpus != now):
        raise PolicyRefused(f"the live corpus is {now}, but {len(other)} frozen questions ({other[0]}, ...) came from "
                            f"{read(other[0], home, experiment=experiment).corpus}; nothing was bought")


def search_cap(run_id: str, cap_usd: Decimal, home: Path | None = None, *, experiment: str | None = None) -> Decimal:
    """The part of the experiment's cap this search run may use: what the answers and the
    other search runs have not. A run being resumed keeps the cap it was started with."""
    name = experiment or EXPERIMENT
    if not run_id.startswith(name):
        raise PolicyRefused(f"name the run {name}-...: its cost counts toward the experiment's cap by that name")
    left = cap_usd - spent(home, experiment=experiment) - search_spent(home, but=run_id, experiment=experiment)
    if left <= 0:
        raise PolicyRefused(f"the experiment has spent its ${cap_usd} cap")
    try:
        started = RunDir.open(run_id, home).manifest().cap_usd
    except ArtifactError:
        return left
    if started is None or started > left:
        raise PolicyRefused(f"run {run_id} was started with a ${started} cap, and ${left} of the experiment's is left")
    return started


def search(suite: str, run_id: str, *, cap_usd: Decimal, authorized_by: str, home: Path | None = None,
           experiment: str | None = None, scenario: str = "fresh-visitor", only: Collection[str] | None = None) -> Any:
    from theoeval import corpus_identity
    from theoeval.forecast import MAX_CARD_TOKENS
    from theoeval.live import run_live
    from theoeval.suites.cache import StageCache

    with spending(home):
        corpus = corpus_identity.resolve_now()
        check_corpus(corpus.to_json(), home, experiment=experiment)
        return run_live(search_plan(suite, corpus, home, experiment=experiment, scenario=scenario, only=only),
                        cap_usd=search_cap(run_id, cap_usd, home, experiment=experiment),
                        authorized_by=authorized_by, run_id=run_id, home=home, cache=StageCache(home),
                        max_card_tokens=MAX_CARD_TOKENS)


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

    luna = openai_provider.PROVIDER.with_overrides(MODEL, REASONING)

    async def send(r: Request) -> Any:
        return await luna.score(r.system, r.user, r.max_tokens, r.schema)

    try:
        wants = [Want(c, p, d) for d in draws for c in case_ids for p in prompts]
        return await buy(wants, frozen, cap_usd=cap_usd, authorized_by=authorized_by, send=send, home=home,
                         concurrency=concurrency)
    finally:
        await openai_provider.close()
