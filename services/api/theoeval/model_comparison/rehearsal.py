"""A whole comparison on invented material: no network, no subscription, no money.

Any spec can be rehearsed. Its questions get invented candidates, each model is played by a
stand-in that reads the request in its provider's own format, and the stand-in judge grades.
Each stand-in now and then breaks the answer contract or is told to wait, as real ones do. The
numbers mean nothing."""

from __future__ import annotations

import random
from collections import Counter
from decimal import Decimal
from pathlib import Path
from typing import Any

from theoeval.final_selection import analysis, judging, responses
from theoeval.final_selection.freeze import write
from theoeval.final_selection.prompts import PRODUCTION
from theoeval.final_selection.rehearsal import StandInModel, frozen_question, judge_with_stand_in
from theoeval.hashing import sha256
from theoeval.model_comparison import answers, build, report
from theoeval.model_comparison.providers import Reply, Tokens
from theoeval.model_comparison.spec import Plan, Spec, case_ids


class Busy(Exception):
    """A provider's "too many requests", as its SDK would raise it."""

    status_code = 429
    message = "rehearsed: too many requests"


def read_body(provider: str, body: dict[str, Any]) -> tuple[str, str]:
    """(instructions, cards) from a request in any provider's format."""
    if provider == "openai":
        return body["messages"][0]["content"], body["messages"][1]["content"]
    if provider == "anthropic":
        return body["system"], body["messages"][0]["content"]
    return body["systemInstruction"]["parts"][0]["text"], body["contents"][0]["parts"][0]["text"]


class StandIn:
    def __init__(self) -> None:
        self.asked: Counter[str] = Counter()
        self.players: dict[str, StandInModel] = {}

    async def __call__(self, provider: str, body: dict[str, Any]) -> Reply:
        system, user = read_body(provider, body)
        name = f"{body['model']}:{body.get('reasoning_effort') or body.get('output_config') or body.get('generationConfig')}"
        key = sha256(name + user)
        self.asked[key] += 1
        if int(key[:4], 16) % 7 == 0 and self.asked[key] == 1:
            raise Busy
        got = await self.players.setdefault(name, StandInModel(name))(responses.Request(system + name, user, {}, 0, "", ""))
        text = got.text
        if int(key[4:8], 16) % 9 == 0 and self.asked[key] == 1:
            text = text[: len(text) // 2]
        return Reply(text, Tokens(len(user) // 4, 300 + random.Random(key).randrange(900), reasoning=100), body["model"], f"rehearsal-{key[:8]}")


async def rehearse(spec: Spec, home: Path, *, judge: bool = True) -> dict[str, Any]:
    """Every step for ``spec`` under ``home``. Returns the model report."""
    from theoeval.cli_ops import score_against_pool
    from theoeval.export import export_run

    ids = case_ids(spec)
    frozen = {c: frozen_question(c) for c in ids}
    for f in frozen.values():
        write(f, home)
    if any(e.saved_answers for e in spec.models):
        await responses.buy([responses.Want(c, PRODUCTION) for c in ids], frozen, cap_usd=Decimal(50), authorized_by="rehearsal",
                            send=StandInModel(), home=home)
    plan = Plan(spec, home)

    async def no_wait(_: float) -> None: ...

    await answers.buy(plan, cap_usd=spec.limits.max_usd, authorized_by="rehearsal", send=StandIn(), sleep=no_wait)
    run_id = f"{spec.experiment}-rehearsal"
    rd = await build.build(plan, run_id)
    judging.reuse(run_id, home)
    prepared = judging.plan(run_id, home)
    if judge:
        judge_with_stand_in(prepared.run, home)
        score_against_pool(run_id, home, pool=judging.POOL, version=judging.pool_version(run_id, home))
    else:
        export_run(rd)
    await analysis.write(run_id, home)
    return await report.write(run_id, home)
