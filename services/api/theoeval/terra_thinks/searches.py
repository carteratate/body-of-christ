"""Today's saved searches with only the second ranking call asked again. Experiment 021 changes its reasoning; 022 its instructions."""

from __future__ import annotations

import contextlib
import dataclasses
import json
import time
from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any
from unittest import mock

from theoeval.artifacts import ArtifactError, atomic_write_text
from theoeval.fathers_room import reach as saved_search
from theoeval.fathers_room import searches as exp020
from theoeval.fathers_room.lists import Compared
from theoeval.live import CallBudget, PaidSession, _metered_transport
from theoeval.model_comparison.answers import Store
from theoeval.more_ways import reach as exp017
from theoeval.policy import PolicyRefused, SpendPolicy
from theoeval.rerank_ab import live as exp013
from theoeval.terra_thinks import EFFORT, EXPERIMENT
from theoeval.two_calls.confirm import keys

HOLD = Decimal("0.30")           # held for one search: the answer, and the one more the site asks for when it is unusable
PATIENCE = 60.0                  # seconds; the site gives up after 20, so slower answers are counted apart


@dataclass(frozen=True)
class Trial:
    """One change to the second ranking call, and Carter's limit at OpenAI."""

    experiment: str
    cap: Decimal
    name: str
    what: str
    change: Callable[[], contextlib.AbstractContextManager[None]]
    asked: Callable[[Mapping[str, Any], Mapping[str, Any]], bool]  # (today's call, the new one): exactly the change and nothing else?
    groups: tuple[str, ...] = exp020.GROUPS

    def store(self, home: Path | None = None) -> Store:
        return Store(self.experiment, home)

    def path_of(self, key: str, home: Path | None = None) -> Path:
        return self.store(home).folder / "lists" / f"{key}.json"

    def saved(self, key: str, home: Path | None = None) -> dict[str, Any]:
        path = self.path_of(key, home)
        if not path.exists():
            raise ArtifactError(f"{key}: not bought yet")
        return json.loads(path.read_text("utf-8"))

    @property
    def compared(self) -> Compared:
        return Compared(self.experiment, self.name, self.what, self.saved, lambda home: {"openai": self.store(home).spent()}, self.groups)


def thinking() -> Any:
    """The live site's settings, with the second call's reasoning raised."""
    config = exp017._config()
    return dataclasses.replace(config, two_calls=dataclasses.replace(config.two_calls, effort=EFFORT))


@contextlib.contextmanager
def _thinks() -> Iterator[None]:
    config = thinking()
    with mock.patch.object(exp017, "_config", lambda: config):
        yield


TERRA_THINKS = Trial(EXPERIMENT, Decimal("3"), "Terra thinks first", "The second ranking call runs at medium reasoning.", _thinks,
                     lambda was, now: (now["system"], now["reasoning"]) == (was["system"], EFFORT))


async def run(trial: Trial, key: str, session: PaidSession, home: Path | None = None) -> dict[str, Any]:
    from app.config import settings

    was = saved_search.today(key, home)
    with trial.change(), mock.patch.object(settings, "arrange_timeout_s", PATIENCE):
        got = await exp020.run(key, session, home, today=True, saved_calls=1)
    before, now = was["calls"][-1], got["calls"][-1]
    if (now["model"], now["user"]) != (before["model"], before["user"]) or not trial.asked(before, now):
        raise ArtifactError("the second call was asked something else than today's with the one change")
    if got["degradations"]:
        raise ArtifactError(f"the search fell back: {got['degradations']}")
    return got


async def buy(trial: Trial, *, cap_usd: Decimal, authorized_by: str, only: Sequence[str] | None = None, home: Path | None = None, say: Callable[[str], None] = lambda _: None) -> str | None:
    """One search at a time, so its seconds are its own. ``cap_usd`` covers the experiment. Safe to start again."""
    from app.rag.steps.llm_rerank import openai_provider

    if cap_usd > trial.cap:
        raise PolicyRefused(f"{trial.experiment} may spend ${trial.cap}; ${cap_usd} is more")
    ledger, failed = trial.store(home), 0
    todo = [k for k in only or [k for g in trial.groups for k in keys(g)] if not trial.path_of(k, home).exists()]
    assert openai_provider._client is not None
    # One request a call, never sent again behind our back, so a call's hold covers one request.
    once = openai_provider._client.with_options(max_retries=0)
    with ledger.alone(), _metered_transport(), mock.patch.object(openai_provider, "_client", once), mock.patch.object(exp013, "TRIES", 1):
        money = SpendPolicy("paid", cap_usd, authorized_by)
        money._spent = ledger.spent()
        for k in todo:
            if money._spent + HOLD > cap_usd:
                return f"${money._spent} of ${cap_usd} spent: the next search's worst case no longer fits"
            session, mark, why, got = PaidSession(money), f"list:{k}:{time.time_ns()}", None, {}
            session.begin(f"{trial.experiment}:{k}", CallBudget(requests={"listwise": 3}))
            ledger.log(id=mark, state="reserved", usd=str(HOLD))
            try:
                got = await run(trial, k, session, home)
            except Exception as exc:  # noqa: BLE001 - left for the next start
                why = f"{type(exc).__name__}: {exc}"
            finally:
                ledger.log(id=mark, state="settled", usd=str(session.spent), known=all(x.usage_known for x in session.spans))
            if session.exhausted is not None:
                raise session.exhausted
            if why is not None:
                say(f"{k}: left for the next start: {why}")
                failed += 1
                if failed == 3:
                    return "three searches failed"
                continue
            got |= {"spans": [{"stage": x.stage, "usd": str(x.cost_usd), "known": x.usage_known} for x in session.spans], "at": datetime.now(UTC).isoformat()}
            atomic_write_text(trial.path_of(k, home), json.dumps(got, ensure_ascii=False, indent=1) + "\n")
            call = got["calls"][-1]
            say(f"{k}: {len(got['shown'])} shown, {call['seconds']:.1f} s, {call['output_tokens']} tokens written, ${session.spent:.4f}, {len(got['calls']) - 1} answers")
    return f"{failed} searches failed" if failed else None
