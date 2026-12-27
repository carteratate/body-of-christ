"""Experiment 011's part 1 on invented questions: no network, no subscription, no money.

The stand-in for the second call now and then lists a passage twice; for one question it always
does, so the fallback is walked through too. The numbers mean nothing."""

from __future__ import annotations

import json
from collections.abc import Sequence
from pathlib import Path
from typing import Any
from unittest import mock

from theoeval.final_selection import judging
from theoeval.final_selection.freeze import write
from theoeval.final_selection.rehearsal import frozen_question, judge_with_stand_in, merit
from theoeval.hashing import sha256
from theoeval.model_comparison.answers import Item, Store, buy
from theoeval.model_comparison.providers import Reply, Tokens
from theoeval.model_comparison.rehearsal import StandIn
from theoeval.suites.suite import load_suite
from theoeval.two_calls import study


class Arranger(StandIn):
    def __init__(self, stubborn: str = "") -> None:
        super().__init__()
        self.stubborn = stubborn  # a question whose second call never gives a usable list

    async def __call__(self, provider: str, body: dict[str, Any]) -> Reply:
        if body["response_format"]["json_schema"]["name"] != "passage_order":
            return await super().__call__(provider, body)
        user = body["messages"][1]["content"]
        key = sha256(body["model"] + user)
        self.asked[key] += 1
        cards = [json.loads(x) for x in user.split("Passages:\n", 1)[1].splitlines() if x]
        worth = {c["position"]: merit(c["source_material"][c["source_material"].index("Invented passage"):].strip()) for c in cards}
        said = sorted((p for p, w in worth.items() if w > 1), key=lambda p: (-worth[p], sha256(f"{body['model']}{p}")))[:20] or [0]
        if (self.stubborn and self.stubborn in user) or (int(key[:4], 16) % 5 == 0 and self.asked[key] == 1):
            said.append(said[0])
        return Reply(json.dumps({"positions": said}), Tokens(len(user) // 4, 900), body["model"], f"rehearsal-{key[:8]}")


async def rehearse(home: Path, case_ids: Sequence[str] | None = None) -> dict[str, Any]:
    ids = list(case_ids or load_suite("smoke-5").case_ids)
    for c in ids:
        write(frozen_question(c), home)
    send = Arranger(stubborn=f"rehearsing {ids[0]}.")

    async def no_wait(_: float) -> None: ...

    with mock.patch.object(study, "EARLIER", dict.fromkeys(study.EARLIER, study.EXPERIMENT)):  # nothing was saved before a rehearsal
        plan = study.plan_for(home, ids)

        async def first(store: Store) -> list[Item]:
            return [await study._rating(plan, store, c, study.FIRST) for c in ids]

        async def rest(store: Store) -> list[Item]:
            return study.in_turn(await study.cases(plan, store=store))

        for wanted in (first, first, rest, rest):  # twice each, as a stopped session is started again
            await buy(plan, cap_usd=study.CAP, authorized_by="rehearsal", send=send, sleep=no_wait, wanted=wanted)
        rd = await study.build(plan, "exp011-rehearsal")
    # Invented passages carry no earlier grades, so a stand-in judge gives them first.
    judging.reuse(rd.path.name, home)
    judge_with_stand_in(judging.plan(rd.path.name, home, pairs=(), sets=False).run, home)
    winner = (await study.read(rd.path.name, home))["pick"]
    judge_with_stand_in(study.judge_plan(rd.path.name, home, winner).run, home)
    return await study.read(rd.path.name, home)
