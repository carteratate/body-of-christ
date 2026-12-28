"""Naming passages: three ways to ask, the lookup, and what they found that today's search did not read."""

from __future__ import annotations

import asyncio
import json
import random
import time
from collections.abc import Awaitable, Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from statistics import median
from typing import Any

from app.citations import CitationIndex, resolve

from theoeval.artifacts import ArtifactError, atomic_write_text
from theoeval.live import CallBudget, PaidSession, _metered_transport
from theoeval.model_comparison.answers import Store
from theoeval.model_comparison.spec import catalog
from theoeval.more_ways import EXPERIMENT, better, library, prompts
from theoeval.more_ways.rules import BETTER, LISTED, MEMORY, OPTIONS, TERRA, namer
from theoeval.no_floor import NEW as LIVE_SIDE
from theoeval.no_floor import live as exp015
from theoeval.policy import PolicyRefused, SpendPolicy
from theoeval.suites.partitions import refuse_holdout
from theoeval.two_calls.confirm import FRESH, keys

CAP = Decimal("7")             # Carter's limit for the whole experiment
HOLD = Decimal("0.40")         # held in the ledger for one question, in case the process dies during it
TRIES = 3                      # requests a provider's SDK may send for one call
AT_ONCE = 3                    # questions asked at the same time
CLOSEST = 3                    # passages kept of a place that covers more
EMBED_WORST = Decimal("0.001")


@dataclass(frozen=True)
class Asks:
    model: str
    reasoning: str
    max_output_tokens: int
    sees_works: bool = False


HOW = {MEMORY: Asks("gpt-6-luna", "none", 2_000), LISTED: Asks("gpt-6-luna", "none", 2_000, True), TERRA: Asks("gpt-6.1-terra", "low", 6_000),
       BETTER: Asks("gpt-6.1-terra", "low", 2_500)}


def store(home: Path | None = None) -> Store:
    return Store(EXPERIMENT, home)


def today(key: str, home: Path | None = None) -> dict[str, Any]:
    """Today's saved search: Experiment 015's side without the similarity cut-off, which is what the site runs."""
    got = exp015.saved(key, home)
    if got is None:
        raise ArtifactError(f"{key}: no saved search")
    return got["sides"][LIVE_SIDE]


def read_today(side: Mapping[str, Any]) -> set[str]:
    """The passages the reranker read: the top of each collection's list, as many as it was sent."""
    return {i for c in side["cohere"] for i in side["candidates"][c["collection"]][: c["documents"]]}


async def look_up(citations: Sequence[Any], index: CitationIndex, collections: Sequence[str],
                  close: Callable[[Sequence[str]], Awaitable[Mapping[str, float]]], limits: tuple[int, int] | None = None) -> tuple[list[dict[str, Any]], dict[str, list[str]]]:
    """Each reference and what became of it, and the passages kept per collection, in the order named."""
    # The second prompt also sets a total, and wants every place's passages closest first.
    each, most = limits or (prompts.each(collections), len(citations))
    rows, kept, used = [], {}, {}
    for c in citations:
        r = resolve(c, index, scope=frozenset(collections))
        row = {"work": c.work, "locator": c.locator, "author": c.author, "outcome": r.outcome, "reason": r.reason, "covers": len(r.passage_ids), "kept": []}
        rows.append(row)
        if not r.passage_ids:
            continue
        col = r.collections[r.passage_ids[0]]
        row["collection"] = col
        if used.get(col, 0) >= each or sum(used.values()) >= most:
            row["outcome"] = "over the number asked for"
            continue
        used[col] = used.get(col, 0) + 1
        ids = list(r.passage_ids)
        if len(ids) > (1 if limits else CLOSEST):
            near = await close(ids)
            ids = sorted(near, key=lambda i: (-near[i], i))[:CLOSEST]
        row["kept"] = ids
        mine = kept.setdefault(col, [])
        mine += [i for i in ids if i not in mine]
    return rows, kept


async def ask(option: str, question: str, collections: Sequence[str], index: CitationIndex, session: PaidSession) -> dict[str, Any]:
    from app.rag.steps.llm_rerank.openai_provider import OpenAIProvider

    how = HOW[option]
    system = better.naming(collections) if option == BETTER else prompts.naming(collections, library.works(index, collections) if how.sees_works else "")
    sent = len(system.encode()) + len(question.encode()) + 1_000
    p = catalog().models[how.model].price(sent)
    worst = (sent * max(p.input, p.cache_write) + how.max_output_tokens * p.output) * TRIES / Decimal(1_000_000)
    provider = OpenAIProvider(how.model, how.reasoning, name="namer", schema_name="named_passages")

    async def run(t: Any) -> Any:
        r = await provider.score(system, question, how.max_output_tokens, prompts.NAME_SCHEMA)
        t.record("call", how.model, input_tokens=r.input_tokens, output_tokens=r.output_tokens, cached_tokens=r.cached_tokens, cache_write_tokens=r.cache_write_tokens)
        return r

    began = time.perf_counter()
    r = await session.call("citations", worst, None, run, lambda e: False)
    out = {"option": option, "model": how.model, "reasoning": how.reasoning, "seconds": time.perf_counter() - began, "text": r.text, "error": r.completion_error,
           "input_tokens": r.input_tokens, "output_tokens": r.output_tokens, "cached_tokens": r.cached_tokens, "cache_write_tokens": r.cache_write_tokens,
           "usd": str(session.spans[-1].cost_usd), "fresh_usd": str((r.input_tokens * p.input + r.output_tokens * p.output) / Decimal(1_000_000)), "system": system if not how.sees_works else None}
    citations = []
    if out["error"] is None:
        try:
            citations = prompts.read_names(r.text)
        except (ValueError, KeyError, TypeError, AttributeError) as exc:
            out["error"] = f"unreadable: {exc}"
    return out | {"citations": citations}


def path_of(key: str, home: Path | None = None, second: bool = False) -> Path:
    return store(home).folder / ("naming-2" if second else "naming") / f"{key}.json"


def saved(key: str, home: Path | None = None, second: bool = False) -> dict[str, Any] | None:
    """What was named: by the three options with the first prompt, or (``second``) by Terra with the second."""
    path = path_of(key, home, second)
    return json.loads(path.read_text("utf-8")) if path.exists() else None


async def buy(*, options: Sequence[str] = OPTIONS, todo: Sequence[str] | None = None, cap_usd: Decimal, authorized_by: str, home: Path | None = None,
              say: Callable[[str], None] = lambda _: None) -> str | None:
    """Each question's named passages from each option, asked in a random order. Safe to start again."""
    from app.rag.steps import embed

    if cap_usd > CAP:
        raise PolicyRefused(f"Experiment 017 may spend ${CAP}; ${cap_usd} is more")
    second = BETTER in options
    if second and len(options) > 1:
        raise ValueError("the two prompts are kept apart")
    todo = [k for k in (keys(FRESH) if todo is None else todo) if saved(k, home, second) is None]
    refuse_holdout([k.removesuffix(".narrow") for k in todo])
    ledger, index, failed = store(home), await library.index(), 0

    async def one(k: str, session: PaidSession) -> None:
        nonlocal failed
        question, collections = exp015.asked(k, home)
        session.begin(f"naming:{k}", CallBudget(requests={"embed": 4, "citations": TRIES}))
        mark, got = f"naming:{k}:{time.time_ns()}", {}
        ledger.log(id=mark, state="reserved", usd=str(HOLD))
        try:
            vector = await session.call("embed", EMBED_WORST, None, lambda t: embed.run(question, t), lambda e: False)
            for option in random.Random(f"{EXPERIMENT}:{k}").sample(list(options), len(options)):
                x = await ask(option, question, collections, index, session)
                x["citations"], x["kept"] = await look_up(x["citations"], index, collections, lambda ids: library.closeness(ids, vector),
                                                              better.LIMITS[len(collections)] if second else None)
                got[option] = x
        except Exception as exc:  # noqa: BLE001 - a question that failed is left for the next start
            if session.exhausted is not None:
                raise session.exhausted from exc
            failed += 1
            say(f"{k}: left for the next start: {type(exc).__name__}: {exc}")
            return
        finally:
            ledger.log(id=mark, state="settled", usd=str(session.spent), known=all(s.usage_known for s in session.spans))
        atomic_write_text(path_of(k, home, second), json.dumps({"key": k, "question": question, "collections": list(collections), "vector": vector, "options": got,
                                                        "at": datetime.now(UTC).isoformat()}, ensure_ascii=False, indent=1) + "\n")
        say(f"{k}: " + ", ".join(f"{o} named {len(x['citations'])}, kept {sum(map(len, x['kept'].values()))}" + (f" ({x['error']})" if x["error"] else "")
                                 for o, x in got.items()) + f", ${session.spent:.4f}")

    with ledger.alone(), _metered_transport():
        policy = SpendPolicy("paid", cap_usd, authorized_by)
        policy._spent = ledger.spent()
        for i in range(0, len(todo), AT_ONCE):
            if policy._spent + AT_ONCE * HOLD > cap_usd:
                return f"${policy._spent} of ${cap_usd} spent: the next questions' worst case no longer fits"
            if failed >= 3:
                return f"{failed} questions failed"
            await asyncio.gather(*(one(k, PaidSession(policy)) for k in todo[i : i + AT_ONCE]))
    return f"{failed} questions failed" if failed else None


def new_to_today(key: str, home: Path | None = None) -> dict[str, list[str]]:
    """Option -> the passages it named that today's reranker never read."""
    got = saved(key, home)
    if got is None:
        raise ArtifactError(f"{key}: nobody has named passages yet")
    read = read_today(today(key, home))
    return {o: [i for ids in x["kept"].values() for i in ids if i not in read] for o, x in got["options"].items()}


def compared(home: Path | None = None) -> dict[str, Any]:
    """Every option over the 30 questions: what it named, what was found, what today's search did not read, and those passages' grades."""
    from theoeval.final_selection import judging
    from theoeval.rerankers import study

    earlier, out = judging.earlier_grades(home), {o: {"strong_or_exceptional": {}} for o in OPTIONS}
    rows: dict[str, list[dict[str, Any]]] = {o: [] for o in OPTIONS}
    lacking = 0
    have = asyncio.run(_texts(home))
    for k in keys(FRESH):
        fresh, side = new_to_today(k, home), today(k, home)
        listed = {i for v in side["candidates"].values() for i in v}
        ids = {i for v in fresh.values() for i in v}
        grades = study.grades_of({k: {i: have[i] for i in ids}}, earlier)[k]
        lacking += len(ids - set(grades))
        for o, x in saved(k, home)["options"].items():  # type: ignore[index]
            g = [grades.get(i) for i in fresh[o]]
            out[o]["strong_or_exceptional"][k] = sum(v is not None and v >= 3 for v in g)
            rows[o].append({"named": len(x["citations"]), "found": sum(bool(c["covers"]) for c in x["citations"]), "passages": sum(map(len, x["kept"].values())),
                            "not read today": len(fresh[o]), "not even found today": sum(i not in listed for i in fresh[o]),
                            **{n: sum(v == s for v in g) for n, s in (("exceptional", 4), ("strong", 3), ("fair", 2), ("weak", 1), ("useless", 0))},
                            "seconds": x["seconds"], "usd": float(x["usd"]), "fresh_usd": float(x["fresh_usd"]), "unusable": int(x["error"] is not None)})
    for o in OPTIONS:
        out[o]["totals"] = {m: sum(r[m] for r in rows[o]) for m in rows[o][0] if m != "seconds"}
        out[o]["seconds"] = {"median": median(r["seconds"] for r in rows[o]), "longest": max(r["seconds"] for r in rows[o])}
    result: dict[str, Any] = {"options": out, "ungraded": lacking}
    if not lacking:
        result["rule"] = namer({o: out[o]["strong_or_exceptional"] for o in OPTIONS})
    return result


async def _texts(home: Path | None) -> dict[str, Any]:
    from theoeval.live import production_providers

    async with production_providers():
        return await library.passages({i for k in keys(FRESH) for v in new_to_today(k, home).values() for i in v})
