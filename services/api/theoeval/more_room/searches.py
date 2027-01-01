"""One saved search under each setup, by the site's own code from the reranker's saved scores on.

The first ranking call is asked again only when its passages change, so ``today`` and ``longer`` share one set of ratings.
"""

from __future__ import annotations

import contextlib
import json
import time
from collections.abc import Callable, Iterator, Mapping, Sequence
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest import mock

from theoeval.artifacts import ArtifactError, atomic_write_text
from theoeval.hashing import sha256
from theoeval.live import CallBudget, PaidSession, _metered_transport
from theoeval.model_comparison.answers import Store
from theoeval.more_room import EXPERIMENT, LONGER, READS, SHARED, TODAY
from theoeval.more_room.rules import share
from theoeval.more_ways import STRAIGHT, library, reach
from theoeval.policy import PolicyRefused, SpendPolicy
from theoeval.rerank_ab import live as exp013
from theoeval.suites.partitions import refuse_holdout
from theoeval.two_calls.confirm import FRESH, keys

CAP = Decimal("3")              # Carter's limit for the whole experiment
HOLD = Decimal("0.60")          # held for one search in the ledger, in case the process dies during it


def store(home: Path | None = None) -> Store:
    return Store(EXPERIMENT, home)


def today(key: str, home: Path | None = None) -> dict[str, Any]:
    refuse_holdout([key])
    run = reach.saved(STRAIGHT, key, True, home)
    if run is None:
        raise ArtifactError(f"{key}: the site's own search is not saved")
    return run


def path_of(setup: str, key: str, home: Path | None = None) -> Path:
    return store(home).folder / "lists" / setup / f"{key}.json"


def saved(setup: str, key: str, home: Path | None = None) -> dict[str, Any]:
    if setup == TODAY:
        return today(key, home)
    path = path_of(setup, key, home)
    if not path.exists():
        raise ArtifactError(f"{setup}, {key}: not bought yet")
    return json.loads(path.read_text("utf-8"))


# --- what each setup changes -------------------------------------------------------------------


def shared_pool(per_collection: Mapping[str, Sequence[Any]], *_: Any) -> list[Any]:
    """Stands where the site gives each collection its places. As there, one with nothing over the cut-off sends its best."""
    from app.config import settings

    over = {c: [r for r in v if r.reranker_score >= settings.cohere_keep_score_floor] or list(v[:1]) for c, v in per_collection.items() if v}
    got = share({c: [r.reranker_score for r in v] for c, v in over.items()})
    return sorted((r for c, v in over.items() for r in v[: got[c]]), key=lambda r: r.reranker_score, reverse=True)


def in_order(ids: Sequence[str]) -> SimpleNamespace:
    """A stand-in for ``random`` that lays the cards out as a saved call did."""
    at = {i: n for n, i in enumerate(ids)}

    def shuffle(cards: list[Any]) -> None:
        if {c.chunk_id for c in cards} != set(at):
            raise ArtifactError("the saved call read other passages")
        cards.sort(key=lambda c: at[c.chunk_id])

    return SimpleNamespace(shuffle=shuffle)


def saved_answer(call: Mapping[str, Any]) -> Callable[..., Any]:
    """A ranking call that gives the saved answer, free, and only to exactly the saved request."""
    from app.rag.steps.llm_rerank.base import ScoreResult

    async def answer(provider: Any, system: str, user: str, max_tokens: int, schema: Any = None) -> Any:
        if (provider.model_id, sha256(system), sha256(user)) != (call["model"], call["system"], call["user"]):
            raise ArtifactError("the request is not the one the saved answer was given to")
        return ScoreResult(call["text"], 0, 0, completion_error=call["error"])

    return answer


@contextlib.contextmanager
def as_setup(setup: str, was: Mapping[str, Any], replay: bool = False) -> Iterator[None]:
    """The site's code with one setup's change. ``replay``: today's two saved answers, for the free check."""
    from app.rag.steps import arrange, rerank
    from app.rag.steps.llm_rerank import listwise

    with contextlib.ExitStack() as on:
        on.enter_context(mock.patch.object(arrange, "SHORTLIST", READS[setup]))
        if setup == SHARED:
            on.enter_context(mock.patch.object(rerank, "_llm_pool_from", shared_pool))
        else:
            on.enter_context(mock.patch.object(listwise, "random", in_order(was["card_orders"][0])))
            on.enter_context(mock.patch.object(listwise, "call_provider", saved_answer(was["calls"][0])))
        if replay:
            on.enter_context(mock.patch.object(arrange, "random", in_order(was["card_orders"][1])))
            on.enter_context(mock.patch.object(arrange, "call_provider", saved_answer(was["calls"][-1])))
        yield


async def run(setup: str, key: str, session: PaidSession | None, home: Path | None = None, replay: bool = False) -> dict[str, Any]:
    was = today(key, home)
    merged, extra = await reach.prepare(STRAIGHT, key, None, None, home)
    named = await library.passages(extra["straight"]) if extra["straight"] else {}
    with as_setup(setup, was, replay):
        got = await reach.rank(was["question"], was["collections"], merged, {c["sent"]: c["scores"] for c in was["cohere"]}, session, True, [named[i] for i in extra["straight"]])
    if not all(c.get("saved") for c in got["cohere"]):
        raise ArtifactError("the reranker was asked again, though nothing it reads has changed")
    if len(got["calls"]) < 2 or len(got["card_orders"]) < 2:
        raise ArtifactError(f"{len(got['calls'])} ranking calls answered, not 2: {got['degradations']}")
    return {"key": key, "setup": setup, "question": was["question"], "collections": was["collections"], **got, "extra": extra}


async def check(keys_: Sequence[str], home: Path | None = None) -> list[str]:
    """Free. Today's setup, run from the saved answers, gives today's saved list card for card; what differs is returned."""
    wrong = []
    for k in keys_:
        was = today(k, home)
        try:
            got = await run(TODAY, k, None, home, replay=True)
        except ArtifactError as exc:
            wrong.append(f"{k}: {exc}")
            continue
        for what in ("candidates", "card_orders"):
            if got[what] != was[what]:
                wrong.append(f"{k}: other {what}")
        if [c["chunk_id"] for c in got["shown"]] != [c["chunk_id"] for c in was["shown"]]:
            wrong.append(f"{k}: another list")
    return wrong


async def buy(*, cap_usd: Decimal, authorized_by: str, home: Path | None = None, only: Sequence[str] | None = None, say: Callable[[str], None] = lambda _: None) -> str | None:
    """Both new setups, question by question. ``cap_usd`` covers everything the experiment has spent. Safe to start again."""
    from app.rag.steps.llm_rerank import openai_provider

    if cap_usd > CAP:
        raise PolicyRefused(f"Experiment 019 may spend ${CAP}; ${cap_usd} is more")
    ledger, failed = store(home), 0
    todo = [(k, s) for k in only or keys(FRESH) for s in (LONGER, SHARED) if not path_of(s, k, home).exists()]
    assert openai_provider._client is not None
    # One request a call, never sent again behind our back, so a call's hold covers one request.
    once = openai_provider._client.with_options(max_retries=0)
    with ledger.alone(), _metered_transport(), mock.patch.object(openai_provider, "_client", once), mock.patch.object(exp013, "TRIES", 1):
        policy = SpendPolicy("paid", cap_usd, authorized_by)
        policy._spent = ledger.spent()
        for k, s in todo:
            if policy._spent + HOLD > cap_usd:
                return f"${policy._spent} of ${cap_usd} spent: the next search's worst case no longer fits"
            session, mark, why, got = PaidSession(policy), f"{s}:{k}:{time.time_ns()}", None, {}
            session.begin(f"{s}:{k}", CallBudget(requests={"listwise": 3}))
            ledger.log(id=mark, state="reserved", usd=str(HOLD))
            try:
                got = await run(s, k, session, home)
            except Exception as exc:  # noqa: BLE001 - left for the next start
                why = f"{type(exc).__name__}: {exc}"
            finally:
                ledger.log(id=mark, state="settled", usd=str(session.spent), known=all(x.usage_known for x in session.spans))
            if session.exhausted is not None:
                raise session.exhausted
            if why is not None:
                say(f"{s} {k}: left for the next start: {why}")
                failed += 1
                if failed == 3:
                    return "three searches failed"
                continue
            got |= {"spans": [{"stage": x.stage, "usd": str(x.cost_usd), "known": x.usage_known} for x in session.spans], "at": datetime.now(UTC).isoformat()}
            atomic_write_text(path_of(s, k, home), json.dumps(got, ensure_ascii=False, indent=1) + "\n")
            say(f"{s} {k}: {len(got['pool'])} rated, {len(got['card_orders'][1])} read, {len(got['shown'])} shown, {got['calls'][-1]['seconds']:.1f} s, ${session.spent:.4f}, fell back: {got['degradations'] or 'no'}")
    return f"{failed} searches failed" if failed else None

