"""Step 2: the whole idea to the reader's list, by the site's own code from Cohere's scores on.

Only the made-up answers of the 15 extra questions and the two ranking calls are bought, at OpenAI, on a ledger of their
own. Today's side is the list Experiment 017 saved.
"""

from __future__ import annotations

import asyncio
import contextlib
import dataclasses
import json
import time
from collections.abc import Callable, Iterator, Mapping, Sequence
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any
from unittest import mock

from theoeval.artifacts import ArtifactError, atomic_write_text
from theoeval.fathers_room import DEPTH, EXPERIMENT, PLACES, TODAY_PLACES
from theoeval.fathers_room import reach as step1
from theoeval.live import CallBudget, PaidSession, _metered_transport
from theoeval.model_comparison.answers import Store
from theoeval.more_room.searches import in_order, saved_answer
from theoeval.more_ways import STRAIGHT, library, naming
from theoeval.more_ways import reach as exp017
from theoeval.policy import PolicyRefused, SpendPolicy
from theoeval.rerank_ab import live as exp013
from theoeval.two_calls.confirm import FRESH, NEW, keys

CAP = Decimal("1.40")            # Carter's limit at OpenAI, all of it for step 2
HOLD = Decimal("0.15")           # held for one search, in case the process dies during it
WRITING_HOLD = Decimal("0.02")   # two made-up answers and their vectors, about a tenth of a cent
REBUILT = "today's merge rebuilt"
GROUPS = (NEW, FRESH)            # the questions that played no part in the design come first


def store(home: Path | None = None) -> Store:
    return Store(f"{EXPERIMENT}-openai", home)


def policy(cap_usd: Decimal, authorized_by: str, home: Path | None) -> SpendPolicy:
    if cap_usd > CAP:
        raise PolicyRefused(f"step 2 may spend ${CAP} at OpenAI; ${cap_usd} is more")
    out = SpendPolicy("paid", cap_usd, authorized_by)
    out._spent = store(home).spent()
    return out


def path_of(key: str, home: Path | None = None) -> Path:
    return step1.path_of("lists", key, home)


def saved(key: str, home: Path | None = None) -> dict[str, Any]:
    return step1._read("lists", key, home)


# --- the extra questions' made-up answers ---------------------------------------------------------


async def write(*, cap_usd: Decimal, authorized_by: str, home: Path | None = None, say: Callable[[str], None] = lambda _: None) -> None:
    """The site's made-up answers for the Summa and the Fathers, written again, and their vectors. Safe to start again."""
    from app.rag.pipelines import runner
    from app.rag.steps import degradation, embed, hyde_s25
    from app.rag.steps.cost_tracker import CostTracker

    ledger, words = store(home), []

    async def note(text: str, _: Any = None) -> list[float]:
        words.append(text)
        return [0.0]

    with ledger.alone(), _metered_transport():
        money = policy(cap_usd, authorized_by, home)
        for key in keys(NEW):
            if (path := step1.path_of("written", key, home)).exists():
                continue
            named = naming.saved(key, home, True)
            assert named is not None
            question, tracker, mark, texts = step1.today(key, home)["question"], CostTracker(), f"written:{key}:{time.time_ns()}", {}
            held = money.reserve(WRITING_HOLD)
            ledger.log(id=mark, state="reserved", usd=str(held))
            degradation.begin_degradation_accounting()
            for c in DEPTH:
                words.clear()
                with mock.patch.object(hyde_s25, "embed_run", note):
                    await hyde_s25.run(question, [c], tracker, **runner.hyde_overrides(exp017._config().retrieval))
                if len(words) != 1 or degradation.events():
                    raise ArtifactError(f"{key}, {c}: {len(words)} made-up answers, {degradation.events()}")
                texts[c] = words[0]
            vectors = {c: await embed.run(t, tracker) for c, t in texts.items()}
            usd = Decimal(str(tracker.total_cost()))
            ledger.log(id=mark, state="settled", usd=str(usd), known=True)
            money.settle(held, usd)
            atomic_write_text(path, json.dumps({"question": named["vector"], "texts": texts, "vectors": vectors, "usd": str(usd)}, ensure_ascii=False) + "\n")
            say(f"{key}: written, ${usd:.5f}")


# --- the idea in the site's code --------------------------------------------------------------------


def seated(places: Mapping[str, int]) -> Callable[..., list[Any]]:
    """Stands where the site gives each collection its 10 places. As there, one with nothing over the cut-off sends its best."""
    from app.config import settings

    def pool(per_collection: Mapping[str, Sequence[Any]], *_: Any) -> list[Any]:
        kept = {c: [r for r in v if r.reranker_score >= settings.cohere_keep_score_floor][: places.get(c, TODAY_PLACES)] or list(v[:1]) for c, v in per_collection.items()}
        return sorted((r for v in kept.values() for r in v), key=lambda r: r.reranker_score, reverse=True)

    return pool


def scored(reads: Mapping[str, Sequence[str]], score: Mapping[str, Mapping[str, float]]) -> Callable[..., Any]:
    """Stands where the site asks the reranker, and gives the saved scores. ``reads``: what Cohere reads of each collection, in order."""
    from app.rag.steps import rerank_cohere

    async def run(candidates: dict[str, list[Any]], *_: Any) -> dict[str, list[Any]]:
        out = {}
        for c, v in candidates.items():
            by = {x.chunk_id: x for x in v}
            if v:
                out[c] = sorted((rerank_cohere._as_ranked(by[i], score[c][i]) for i in reads[c]), key=lambda r: r.reranker_score, reverse=True)
        return out

    return run


@contextlib.contextmanager
def replayed(was: Mapping[str, Any], calls: int = 2) -> Iterator[None]:
    """Today's saved answers, given only to exactly the saved requests. ``calls=1``: the second is asked, over the same cards in the same order."""
    from app.rag.steps import arrange
    from app.rag.steps.llm_rerank import listwise

    with contextlib.ExitStack() as on:
        for step, n in ((listwise, 0), (arrange, 1)):
            on.enter_context(mock.patch.object(step, "random", in_order(was["card_orders"][n])))
            if n < calls:
                on.enter_context(mock.patch.object(step, "call_provider", saved_answer(was["calls"][-n])))
        yield


async def run(key: str, session: PaidSession | None, home: Path | None = None, today: bool = False, saved_calls: int = 2) -> dict[str, Any]:
    """One search with the idea; or (``today``) today's own through the same code, with its ``saved_calls`` first answers saved."""
    from app.rag.steps import rerank, rerank_cohere

    was = step1.today(key, home)
    merged, extra = await exp017.prepare(STRAIGHT, key, None, None, home)
    reads = {c["collection"]: was["candidates"][c["collection"]][: c["documents"]] for c in was["cohere"]}
    if not today:
        found = step1._read("found", key, home)
        reads |= {c: found[c]["ids"][: sum(found[c]["reads"])] for c in DEPTH}
        have = await library.passages({i for c in DEPTH for i in found[c]["ids"]})
        merged |= {c: [have[i] for i in found[c]["ids"]] for c in DEPTH}
    # A few passages were corrected in the library since; both sides read them as today's search did.
    text = {c["chunk_id"]: c["content"] for c in was["pool"]}

    def as_then(c: Any) -> Any:
        return dataclasses.replace(c, content=text.get(c.chunk_id, c.content))

    merged = {c: [as_then(x) for x in v] for c, v in merged.items()}
    score = {c: step1.scores(key, c, home) for c in reads}
    if missing := [i for c in reads for i in reads[c] if i not in score[c]]:
        raise ArtifactError(f"{key}: Cohere has not scored {len(missing)} passages")
    named = {i: as_then(c) for i, c in (await library.passages(extra["straight"])).items()}
    with (mock.patch.object(rerank_cohere, "run_per_collection", scored(reads, score)), mock.patch.object(rerank, "_llm_pool_from", seated({} if today else PLACES)),
          replayed(was, saved_calls) if today else contextlib.nullcontext()):
        got = await exp017.rank(was["question"], was["collections"], merged, {}, session, True, [named[i] for i in extra["straight"]])
    if got["cohere"]:
        raise ArtifactError("the reranker was asked, though every score is saved")
    if len(got["calls"]) < 2 or len(got["card_orders"]) < 2:
        raise ArtifactError(f"{len(got['calls'])} ranking calls answered, not 2: {got['degradations']}")
    return {"key": key, "question": was["question"], "collections": was["collections"], **got, "extra": extra, "reads": {c: len(v) for c, v in reads.items()}}


async def check(keys_: Sequence[str], home: Path | None = None) -> list[str]:
    """Free. Today's search through this code gives today's saved list, card for card; what differs is returned."""
    wrong = []
    for k in keys_:
        was = step1.today(k, home)
        try:
            got = await run(k, None, home, today=True)
        except ArtifactError as exc:
            wrong.append(f"{k}: {exc}")
            continue
        wrong += [f"{k}: other {w}" for w in ("candidates", "card_orders") if got[w] != was[w]]
        wrong += [f"{k}: other {w}" for w in ("pool", "shown") if [c["chunk_id"] for c in got[w]] != [c["chunk_id"] for c in was[w]]]
    return wrong


async def buy(*, cap_usd: Decimal, authorized_by: str, only: Sequence[str] | None = None, home: Path | None = None, say: Callable[[str], None] = lambda _: None) -> str | None:
    """The idea's lists, one search at a time. ``cap_usd`` covers all of step 2 at OpenAI. Safe to start again."""
    from app.rag.steps.llm_rerank import openai_provider

    ledger, failed = store(home), 0
    todo = [k for k in only or [k for g in GROUPS for k in keys(g)] if not path_of(k, home).exists()]
    assert openai_provider._client is not None
    # One request a call, never sent again behind our back, so a call's hold covers one request.
    once = openai_provider._client.with_options(max_retries=0)
    with ledger.alone(), _metered_transport(), mock.patch.object(openai_provider, "_client", once), mock.patch.object(exp013, "TRIES", 1):
        money = policy(cap_usd, authorized_by, home)
        for k in todo:
            if money._spent + HOLD > cap_usd:
                return f"${money._spent} of ${cap_usd} spent: the next search's worst case no longer fits"
            session, mark, why, got = PaidSession(money), f"list:{k}:{time.time_ns()}", None, {}
            session.begin(f"exp020:{k}", CallBudget(requests={"listwise": 3}))
            ledger.log(id=mark, state="reserved", usd=str(HOLD))
            try:
                got = await run(k, session, home)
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
            atomic_write_text(path_of(k, home), json.dumps(got, ensure_ascii=False, indent=1) + "\n")
            say(f"{k}: {len(got['pool'])} rated, {len(got['shown'])} shown, {got['calls'][0]['seconds']:.1f} + {got['calls'][-1]['seconds']:.1f} s, ${session.spent:.4f}, fell back: {got['degradations'] or 'no'}")
    return f"{failed} searches failed" if failed else None


async def find(home: Path | None = None, say: Callable[[str], None] = lambda _: None) -> None:
    """Free. What search finds under the idea for the 15 extra questions."""
    lib = await asyncio.to_thread(step1.Library, home)
    for k in keys(NEW):
        got = await step1.find(k, lib, home)
        for c in DEPTH:
            say(f"{k}, {c}: reads {got[c]['reads']}, {len(step1.unscored(k, home)[c])} to score, today's merge rebuilt: {got[c][REBUILT]}")
