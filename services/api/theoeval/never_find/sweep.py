"""The sweep: the same searches through all three embedding models, and GPT-6 Luna's rating of everything they or the site found.

OpenAI has a ledger and a limit of its own here: $5, what Carter allowed from his balance on 28 Dec 2026.
"""

from __future__ import annotations

import asyncio
import contextvars
import json
import random
import time
from collections.abc import Callable, Mapping, Sequence
from decimal import Decimal
from pathlib import Path
from typing import Any
from unittest import mock

import numpy as np

from theoeval.artifacts import ArtifactError, atomic_write_text
from theoeval.model_comparison.answers import Store
from theoeval.model_comparison.spec import catalog
from theoeval.more_ways import ANGLES, STRAIGHT, naming, reach
from theoeval.more_ways import library as live_library
from theoeval.never_find import EXPERIMENT, embedders, hunt, library
from theoeval.policy import PolicyRefused, SpendPolicy
from theoeval.suites.partitions import refuse_holdout

OPENAI_CAP = Decimal("5")
DEPTH, KEPT = 100, 100      # each search's list, and what one model keeps of a collection after merging them
CARDS = 80                  # passages Luna rates in one call, about what a live search sends
LUNA = "gpt-6-luna"
AT_ONCE = 6                 # calls in flight, so what they hold stays small beside the limit
TRIES = 3
WRITING_HOLD = Decimal("0.05")   # one question's made-up answers, which cost a third of a cent
EMBED_PER_MILLION = Decimal("0.13")
_WRITTEN: contextvars.ContextVar[list[str]] = contextvars.ContextVar("never_find_written")


def openai_store(home: Path | None = None) -> Store:
    return Store(f"{EXPERIMENT}-openai", home)


def openai_policy(home: Path | None, authorized_by: str, cap_usd: Decimal = OPENAI_CAP) -> SpendPolicy:
    if cap_usd > OPENAI_CAP:
        raise PolicyRefused(f"the rest of Experiment 018 may spend ${OPENAI_CAP} at OpenAI; ${cap_usd} is more")
    policy = SpendPolicy("paid", cap_usd, authorized_by)
    policy._spent = openai_store(home).spent()
    return policy


def path_of(kind: str, key: str, home: Path | None = None, suffix: str = "json") -> Path:
    return library.folder(home).parent / "sweep" / kind / f"{key}.{suffix}"


def run_of(key: str, home: Path | None = None) -> dict[str, Any]:
    refuse_holdout([key])
    run = reach.saved(STRAIGHT, key, True, home)
    if run is None:
        raise ArtifactError(f"{key}: the site's own search is not saved")
    return run


# --- the searches -----------------------------------------------------------------------------


async def _note(text: str, _tracker: Any = None) -> list[float]:
    """Stands where the site embeds a made-up answer, and keeps its words."""
    _WRITTEN.get().append(text)
    return [0.0]


async def write(key: str, policy: SpendPolicy, home: Path | None = None) -> dict[str, list[str]]:
    """The site's made-up answers for each collection, written again by its own step."""
    from app.rag.pipelines import runner
    from app.rag.steps import degradation, hyde_s25
    from app.rag.steps.cost_tracker import CostTracker

    path = path_of("made-up", key, home)
    if path.exists():
        return json.loads(path.read_text("utf-8"))
    run, store = run_of(key, home), openai_store(home)
    overrides: dict[str, Any] = dict(runner.hyde_overrides(reach._config().retrieval))
    held, name, tracker = policy.reserve(WRITING_HOLD), f"made-up:{key}:{time.time_ns()}", CostTracker()
    store.log(id=name, state="reserved", usd=str(held))
    degradation.begin_degradation_accounting()

    async def one(col: str) -> tuple[str, list[str]]:
        texts: list[str] = []
        _WRITTEN.set(texts)  # this task's own list, whatever else is being written
        await hyde_s25.run(run["question"], [col], tracker, **overrides)
        return col, texts

    out = dict(await asyncio.gather(*(asyncio.create_task(one(c)) for c in run["collections"])))
    if (problems := degradation.events()) or not all(out.values()):
        raise ArtifactError(f"{key}: the made-up answers failed: {problems}")
    usd = Decimal(str(tracker.total_cost()))
    store.log(id=name, state="settled", usd=str(usd), known=True)
    policy.settle(held, usd)
    atomic_write_text(path, json.dumps(out, indent=1, ensure_ascii=False) + "\n")
    return out


def searches(run: Mapping[str, Any], made_up: Mapping[str, Sequence[str]], angles: Sequence[str]) -> tuple[list[str], dict[str, list[tuple[str, int]]]]:
    """Every text once, and for each collection its searches: (family, text's place)."""
    texts = [run["question"], *angles]
    plan: dict[str, list[tuple[str, int]]] = {}
    for col in run["collections"]:
        plan[col] = [("query", 0), *(("angle", 1 + n) for n in range(len(angles)))]
        for t in made_up[col]:
            plan[col].append(("hyde", len(texts)))
            texts.append(t)
    return texts, plan


async def embed(key: str, buyer: embedders.Buyer, policy: SpendPolicy, home: Path | None = None) -> dict[str, np.ndarray]:
    """Every search as each model reads it; saved, so each is bought once."""
    from app.rag.steps import embed as ours

    path = path_of("vectors", key, home, "npz")
    if not path.exists():
        angles = reach.saved(ANGLES, key, False, home)
        if angles is None:
            raise ArtifactError(f"{key}: the extra angles are not saved")
        texts, _ = searches(run_of(key, home), await write(key, policy, home), angles["extra"]["texts"])
        held = policy.reserve(sum(len(t.encode()) + 16 for t in texts) * EMBED_PER_MILLION / 1_000_000)
        openai_store(home).log(id=f"embed:{key}:{time.time_ns()}", state="reserved", usd=str(held))
        got = {library.OURS: np.asarray(await asyncio.gather(*(ours.run(t) for t in texts)), dtype=np.float32)}
        policy.settle(held, held)
        for e in embedders.ALL.values():
            got[e.name] = await buyer.embed(e, texts, e.query, f"{e.name}:sweep:{key}")
        path.parent.mkdir(parents=True, exist_ok=True)
        np.savez(path, allow_pickle=False, **got)
    with np.load(path) as f:
        return {k: f[k] for k in f.files}


def merge(lists: Sequence[tuple[str, Sequence[str]]], k: int, keep: int = KEPT) -> list[str]:
    """The site's merge: a passage scores 1 / (k + place) in each kind of search, its best place among searches of one kind."""
    best: dict[str, dict[str, float]] = {}
    for family, ids in lists:
        for place, i in enumerate(ids, 1):
            mine = best.setdefault(i, {})
            mine[family] = max(mine.get(family, 0.0), 1 / (k + place))
    return sorted(best, key=lambda i: (-sum(best[i].values()), i))[:keep]


def find(key: str, asked: Mapping[str, np.ndarray], rows: Sequence[Mapping[str, str]], home: Path | None = None) -> dict[str, dict[str, Any]]:
    """Model -> collection -> what the question alone finds, and what all its searches find together."""
    path = path_of("lists", key, home)
    if path.exists():
        return json.loads(path.read_text("utf-8"))
    run, angles = run_of(key, home), reach.saved(ANGLES, key, False, home)
    assert angles is not None
    _, plan = searches(run, json.loads(path_of("made-up", key, home).read_text("utf-8")), angles["extra"]["texts"])
    collection, k = np.asarray([r["collection"] for r in rows]), reach._config().retrieval.rrf_k
    if k is None:
        from app.config import settings

        k = settings.rrf_k
    out: dict[str, dict[str, Any]] = {}
    for model, v in asked.items():
        unit = v / np.linalg.norm(v, axis=1, keepdims=True)
        scores = np.asarray(library.vectors(model, home) @ unit.T.astype(np.float32))
        out[model] = {}
        for col, mine in plan.items():
            at = np.flatnonzero(collection == col)
            lists = [(f, [rows[int(n)]["id"] for n in at[np.argsort(-scores[at, s], kind="stable")[:DEPTH]]]) for f, s in mine]
            out[model][col] = {"question": lists[0][1], "all": merge(lists, k)}
    atomic_write_text(path, json.dumps(out) + "\n")
    return out


# --- Luna's ratings ---------------------------------------------------------------------------


def site_found(key: str, home: Path | None = None) -> set[str]:
    """Everything the site's own search turned up, by any route."""
    run = run_of(key, home)
    return ({i for v in run["candidates"].values() for i in v} | set(run["card_orders"][0]) | {i for v in naming.today(key, home)["lists"].values() for i, _ in v})


def pool(key: str, home: Path | None = None) -> list[str]:
    lists = json.loads(path_of("lists", key, home).read_text("utf-8"))
    swept = {i for m in lists.values() for c in m.values() for i in (*c["all"], *c["question"][:10])}
    return sorted(swept | site_found(key, home) | {f["id"] for f in hunt.finds(key, home) or []})


def deal(key: str, ids: Sequence[str]) -> list[list[str]]:
    """Calls of about equal size, each a random mix of collections and finders."""
    order = sorted(ids)
    random.Random(f"{EXPERIMENT}:{key}").shuffle(order)
    calls = -(-len(order) // CARDS)
    return [order[n::calls] for n in range(calls)]


async def rate(key: str, policy: SpendPolicy, provider: Any, home: Path | None = None) -> dict[str, float]:
    """The site's first ranking call, with its own prompt, over everything found."""
    from app.config import settings
    from app.rag.steps import arrange, citation_retrieval
    from app.rag.steps.llm_rerank import listwise

    ids, path = pool(key, home), path_of("ratings", key, home)
    done: dict[str, float] = json.loads(path.read_text("utf-8")) if path.exists() else {}
    if not (left := [i for i in ids if i not in done]):
        return done
    have, question, store = await live_library.passages(left), run_of(key, home)["question"], openai_store(home)
    if gone := set(left) - set(have):
        raise ArtifactError(f"{key}: {len(gone)} passages left the library")
    price = catalog().models[LUNA]

    async def one(ids: list[str]) -> dict[str, float]:
        cards = [citation_retrieval._ranked(have[i]) for i in ids]
        system, user = arrange.rating_prompt(cards), f"Query: {question}\n\nPassages:\n{listwise._build_prompt(cards)}"
        sent = len(system.encode()) + len(user.encode()) + 4_000
        p = price.price(sent)
        problem = ""
        for _ in range(TRIES):
            # The provider's own client may send a request again, so each hold covers that many.
            held, name = policy.reserve(TRIES * (sent * max(p.input, p.cache_write) + settings.llm_rerank_max_tokens * p.output) / Decimal(1_000_000)), f"rate:{key}:{time.time_ns()}"
            store.log(id=name, state="reserved", usd=str(held))
            try:
                r = await provider.score(system, user, settings.llm_rerank_max_tokens, listwise.score_schema(len(cards)))
            except Exception as exc:  # what it cost is unknown: the whole hold stays counted
                policy.settle(held, held)
                problem = repr(exc)[:200]
                continue
            usd = (r.input_tokens * max(p.input, p.cache_write) + r.output_tokens * p.output) / Decimal(1_000_000)
            store.log(id=name, state="settled", usd=str(usd), known=True)
            policy.settle(held, usd)
            try:
                if r.completion_error:
                    raise ValueError(r.completion_error)
                return {i: listwise.strict_score(x) for i, x in zip(ids, listwise.decode_results(r.text, len(cards)), strict=True)}
            except ValueError as exc:
                problem = str(exc)[:200]
        raise ArtifactError(f"{key}: Luna gave no usable ratings: {problem}")

    problem: BaseException | None = None
    gate = asyncio.Semaphore(AT_ONCE)

    async def in_turn(ids: list[str]) -> dict[str, float]:
        async with gate:
            return await one(ids)

    for got in await asyncio.gather(*(in_turn(c) for c in deal(key, left)), return_exceptions=True):
        if isinstance(got, BaseException):
            problem = got
            continue
        done |= got
        atomic_write_text(path, json.dumps(done) + "\n")
    if len(done) < len(ids):
        raise ArtifactError(f"{key}: {len(ids) - len(done)} passages have no rating yet") from problem
    return done


async def search_all(keys: Sequence[str], authorized_by: str, home: Path | None = None, say: Callable[[str], None] = print) -> None:
    """The searches of every question. Safe to start again."""
    from app.rag.steps import hyde_s25

    store, mine = embedders.store(home), openai_store(home)
    with mine.alone(), mock.patch.object(hyde_s25, "embed_run", _note):
        policy, buyer = openai_policy(home, authorized_by), embedders.Buyer(store, embedders.policy_for(store, authorized_by))
        rows, gate = library.passages(home), asyncio.Semaphore(3)

        async def one(key: str) -> tuple[str, dict[str, np.ndarray]]:
            async with gate:
                return key, await embed(key, buyer, policy, home)

        for job in asyncio.as_completed([one(k) for k in keys]):
            key, asked = await job
            find(key, asked, rows, home)
        say(f"{len(keys)} questions searched; OpenAI ${mine.spent():.3f} of ${OPENAI_CAP}")


async def rate_all(keys: Sequence[str], authorized_by: str, home: Path | None = None, say: Callable[[str], None] = print) -> None:
    from app.rag.steps.llm_rerank.openai_provider import OpenAIProvider

    if waiting := [k for k in keys if hunt.finds(k, home) is None]:
        raise ArtifactError(f"their hunts have not finished: {waiting}")
    mine = openai_store(home)
    with mine.alone():
        policy, provider = openai_policy(home, authorized_by), OpenAIProvider(LUNA, "none", name="luna")
        for key in keys:
            got = await rate(key, policy, provider, home)
            say(f"{key}: {len(got)} passages rated; OpenAI ${mine.spent():.3f} of ${OPENAI_CAP}")
