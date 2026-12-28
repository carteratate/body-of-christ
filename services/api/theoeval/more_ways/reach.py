"""One idea added to a saved search of today's: what the reranker then reads, what reaches the ranking, and what readers would see.

Everything but the idea is what today's search already found. A collection whose reading list the idea does not
change is not asked about again: the reranker's saved answer to exactly that text stands, so both sides share it.
"""

from __future__ import annotations

import contextlib
import contextvars
import dataclasses
import json
import time
from collections.abc import Callable, Iterator, Mapping, Sequence
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest import mock

from app.rag.steps.types import ChunkCandidate, RetrievalPath
from theoeval.artifacts import ArtifactError, atomic_write_text
from theoeval.hashing import sha256
from theoeval.live import CallBudget, PaidSession, _metered_transport
from theoeval.model_comparison.answers import Store
from theoeval.more_ways import ALL, ANGLES, EXPERIMENT, NAMED, STRAIGHT, better, library, naming, prompts
from theoeval.no_floor import live as exp015
from theoeval.policy import PolicyRefused, SpendPolicy
from theoeval.rerank_ab import live as exp013
from theoeval.suites.partitions import refuse_holdout

HOLD = Decimal("0.45")
ANGLE_TOKENS = 400
ANGLES_WORST = Decimal("0.01")
_CACHED: contextvars.ContextVar[list[float] | None] = contextvars.ContextVar("more_ways_cached", default=None)


class Stop(Exception):
    """The ranking was reached; the first stage needs no more."""


def ledger(idea: str, home: Path | None = None) -> Store:
    return Store(f"{EXPERIMENT}-{idea}", home)


def spent(home: Path | None = None) -> Decimal:
    return sum((s.spent() for s in (naming.store(home), *(ledger(i, home) for i in ALL))), Decimal(0))


def path_of(idea: str, key: str, whole: bool, home: Path | None = None) -> Path:
    return naming.store(home).folder / ("lists" if whole else "reach") / idea / f"{key}.json"


def saved(idea: str, key: str, whole: bool, home: Path | None = None) -> dict[str, Any] | None:
    path = path_of(idea, key, whole, home)
    return json.loads(path.read_text("utf-8")) if path.exists() else None


# --- the candidates ---------------------------------------------------------------------------


def _config() -> Any:
    from app.rag.pipeline import _PRODUCTION_PIPELINE
    from app.rag.pipelines.registry import PIPELINES

    return PIPELINES[_PRODUCTION_PIPELINE]


def _row(c: ChunkCandidate) -> dict[str, Any]:
    return {**{f: getattr(c, f) for f in ("content", "reference", "collection", "document_id", "document_title", "author", "anchor", "chapter_key",
                                          "position", "annotation", "unit_label", "voice")}, "id": c.chunk_id}


def merge(lists: Mapping[str, Sequence[Sequence[Any]]], keyword: Mapping[str, list[dict[str, Any]]], have: Mapping[str, ChunkCandidate],
          angles: Mapping[str, Sequence[Sequence[Any]]], quota: int) -> dict[str, list[ChunkCandidate]]:
    """Production's merge over the saved lists; the angles, when there are any, are one more vote."""
    from app.rag.pipelines import runner
    from app.rag.steps import rrf

    paths: dict[str, list[RetrievalPath]] = {}
    for source in (lists, angles):
        for name in sorted(source, key=lambda n: (n.split("/")[0], n.endswith("/query"), n)):
            col, label = name.split("/")
            family = "query" if label == "query" else "hyde" if label.startswith("hyde") else "angle"
            paths.setdefault(col, []).append(RetrievalPath(family=family, rows=[_row(have[i]) for i, _ in source[name]]))
    config = _config()
    return rrf.run(paths, dict(keyword), quota, top_n=runner._pool_sizes(config, quota)[1], k=config.retrieval.rrf_k)


def same_merge(rebuilt: Sequence[ChunkCandidate], today: Sequence[str]) -> bool:
    """The same passages in the same order. Production leaves equal scores in no fixed order, so those may differ."""
    score = {c.chunk_id: c.rrf_score for c in rebuilt}
    return set(score) == set(today) and all(score[a] >= score[b] - 1e-12 for a, b in zip(today, today[1:], strict=False))


def ties_as_today(merged: Sequence[ChunkCandidate], today: Sequence[str]) -> list[ChunkCandidate]:
    """Equal scores in the order today's saved list has them, so that order adds no difference of its own."""
    at = {i: n for n, i in enumerate(today)}
    return sorted(merged, key=lambda c: (-round(c.rrf_score, 12), at.get(c.chunk_id, len(at)), c.chunk_id))


async def write_angles(question: str, collections: Sequence[str], session: PaidSession) -> dict[str, Any]:
    """The three searches, and what each finds in every collection."""
    import asyncio

    from app.config import settings
    from app.rag.collection_scope import CollectionScope
    from app.rag.steps import embed, hyde_luna, retrieve_vector

    schema = {"type": "json_schema", "json_schema": {"name": "more_searches", "strict": True, "schema": prompts.ANGLES_SCHEMA}}

    async def run(t: Any) -> str:
        text, i, o = await hyde_luna._complete(prompts.ANGLES, question, model=settings.hyde_luna_model, max_tokens=ANGLE_TOKENS, what="angles", response_format=schema)
        t.record("call", settings.hyde_luna_model, i, o)
        return text

    began = time.perf_counter()
    texts = prompts.read_angles(await session.call("hyde", ANGLES_WORST, None, run, lambda e: False))
    wrote = time.perf_counter()
    vectors = await asyncio.gather(*(session.call("embed", naming.EMBED_WORST, None, lambda t, s=s: embed.run(s, t), lambda e: False) for s in texts))
    embedded = time.perf_counter()

    async def find(col: str, n: int) -> tuple[str, list[list[Any]]]:
        scores: dict[str, float] = {}
        rows = await retrieve_vector._search_vector(CollectionScope(col), vectors[n], depth(), f"angle_{n}", scores=scores)
        return f"{col}/angle_{n}", [[r["id"], round(scores[r["id"]], 6)] for r in rows]

    lists = dict(await asyncio.gather(*(find(c, n) for c in collections for n in range(3))))
    return {"texts": texts, "lists": lists, "model": settings.hyde_luna_model, "seconds": {"write": wrote - began, "embed": embedded - wrote, "search": time.perf_counter() - embedded}}


def depth() -> int:
    from app.rag.pipelines import runner

    return runner._pool_sizes(_config(), 5)[0]


async def keyword_rows(question: str, collections: Sequence[str], quota: int) -> dict[str, list[dict[str, Any]]]:
    """Today's keyword search, run again: only its counts were saved. Free."""
    from app.rag.pipelines import runner
    from app.rag.steps import retrieve_fts

    config = _config()
    return await retrieve_fts.run(question, list(collections), quota, k=runner._pool_sizes(config, quota)[0], mode=config.retrieval.fts_mode)


def lead(base: Mapping[str, list[ChunkCandidate]], first: Mapping[str, list[ChunkCandidate]], question: str) -> dict[str, list[ChunkCandidate]]:
    """The named passages at the front of what the reranker reads, taking the place of as many at its end."""
    from app.rag.steps import citation_retrieval as cr

    config = cr.CitationConfig(mode="cohere_pool", placement="substitute", cap=99)
    out, _ = cr.lead(dict(base), cr.Admitted(config, [c for cs in first.values() for c in cs], [], {}, {}), question)
    return {c: out[c] if first.get(c) else base[c] for c in out}


# --- the reranker, asked only about what changed ----------------------------------------------


def answers(key: str, home: Path | None = None) -> dict[str, list[float]]:
    """Text sent -> the reranker's scores, from every saved version of this search."""
    seen = [naming.today(key, home), *(g for i in ALL for w in (False, True) if (g := saved(i, key, w, home)) is not None)]
    return {c["sent"]: c["scores"] for s in seen for c in s["cohere"] if c.get("scores")}


@contextlib.contextmanager
def only_what_changed(known: Mapping[str, list[float]], seen: exp013.Seen, session: PaidSession | None) -> Iterator[None]:
    from app.rag.steps import budget, rerank_cohere
    from app.rag.steps.rerank_docs import cohere_document

    real = rerank_cohere._rerank_one_collection
    with exp013.watched(seen, session, exp015.rerank_4_worst):
        ask, retry = rerank_cohere._rerank_one_collection, rerank_cohere._rerank_with_retry

        async def one(collection: str, candidates: list[Any], query: str, tracker: Any, semaphore: Any) -> Any:
            docs = [cohere_document(c) for c in candidates]
            docs = docs[: budget.cohere_pool([budget.estimate_tokens(d) for d in docs], budget.estimate_tokens(query))]
            sent = sha256(json.dumps([query, *docs], ensure_ascii=False))
            if sent not in known:
                return await ask(collection, candidates, query, tracker, semaphore)
            seen.cohere.append({"collection": collection, "candidates": len(candidates), "documents": len(docs), "sent": sent, "scores": known[sent], "saved": True,
                                "model": rerank_cohere.COHERE_RERANK_MODEL})
            token = _CACHED.set(known[sent])
            try:
                return await real(collection, candidates, query, tracker, semaphore)
            finally:
                _CACHED.reset(token)

        async def with_retry(**kw: Any) -> Any:
            scores = _CACHED.get()
            if scores is None:
                return await retry(**kw)
            if len(scores) != len(kw["documents"]):
                raise ArtifactError("a saved answer does not fit what was sent")
            return SimpleNamespace(results=[SimpleNamespace(index=i, relevance_score=s) for i, s in enumerate(scores)],
                                   meta=SimpleNamespace(billed_units=SimpleNamespace(search_units=1)))

        with mock.patch.object(rerank_cohere, "_rerank_one_collection", one), mock.patch.object(rerank_cohere, "_rerank_with_retry", with_retry):
            yield


async def rank(question: str, collections: Sequence[str], merged: Mapping[str, list[ChunkCandidate]], known: Mapping[str, list[float]],
               session: PaidSession | None, whole: bool, straight: Sequence[ChunkCandidate] = ()) -> dict[str, Any]:
    """Production's runner from the merged lists on: to the ranking, or (``whole``) to the reader's list.
    ``straight``: passages that join what the first ranking call reads without the reranker's say."""
    from app.rag.pipelines import runner
    from app.rag.search_plan import resolve_search_plan
    from app.rag.steps import citation_retrieval
    from app.rag.steps.llm_rerank import listwise

    plan, seen = resolve_search_plan(list(collections), None), exp013.Seen()
    if list(plan.collections) != list(collections):
        raise ArtifactError(f"the site would search {plan.collections}, not {collections}")
    start = runner.Retrieved(merged={c: list(v) for c, v in merged.items()}, pre_enrichment={c: list(v) for c, v in merged.items()}, timings=[],
                             degradation_events=[], recovery_events=[], cost_breakdown={})

    async def stop(pool: list[Any], *_: Any, **__: Any) -> Any:
        seen.pool = [dataclasses.replace(c) for c in pool]
        raise Stop

    got, orders, build = None, [], listwise._build_prompt

    def noted(cards: list[Any]) -> str:
        orders.append([c.chunk_id for c in cards])
        return build(cards)

    with only_what_changed(known, seen, session), mock.patch.object(listwise, "_build_prompt", noted):
        ranked = listwise.rerank_pool

        async def joined(pool: list[Any], *a: Any, **kw: Any) -> Any:
            there = {c.chunk_id for c in pool}
            return await (ranked if whole else stop)([*pool, *(citation_retrieval._ranked(c) for c in straight if c.chunk_id not in there)], *a, **kw)

        try:
            with mock.patch.object(listwise, "rerank_pool", joined):
                got = await runner.run(config=_config(), query=question, collections=list(plan.collections), quota=plan.quota, search_plan=plan, retrieved=start)
        except runner.PipelineExecutionError as exc:
            if whole or not isinstance(exc.__cause__, Stop):
                raise ArtifactError(f"the search failed: {exc.__cause__!r}") from exc
    if any(not c.get("scores") for c in seen.cohere):
        raise ArtifactError("the reranker failed on a collection")
    out = {"candidates": {c: [x.chunk_id for x in v] for c, v in merged.items()}, "cohere": seen.cohere, "calls": seen.calls, "card_orders": orders, "pool": [dataclasses.asdict(c) for c in seen.pool]}
    if got is not None:
        out |= {"shown": [dataclasses.asdict(c) for c in got.chunks], "degradations": got.degradations, "timings": {t.step: t.duration_s for t in got.step_timings}}
    return out


# --- one search with one idea -----------------------------------------------------------------


async def prepare(idea: str, key: str, session: PaidSession | None, namer: str | None, home: Path | None = None) -> tuple[dict[str, list[ChunkCandidate]], dict[str, Any]]:
    """The merged lists with the idea added, and what the idea contributed."""
    from app.rag.search_plan import resolve_search_plan

    question, collections = exp015.asked(key, home)
    side = naming.today(key, home)
    base_ids = side["candidates"]
    if idea == STRAIGHT:
        have = await library.passages({i for v in base_ids.values() for i in v})
        return {c: [have[i] for i in v] for c, v in base_ids.items()}, {"straight": go_straight(key, home)}
    if idea == NAMED:
        got = naming.saved(key, home)
        if got is None or namer not in got["options"]:
            raise ArtifactError(f"{key}: {namer} has not named passages")
        kept = got["options"][namer]["kept"]
        have = await library.passages({i for v in (*base_ids.values(), *kept.values()) for i in v})
        base = {c: [have[i] for i in v] for c, v in base_ids.items()}
        return lead(base, {c: [have[i] for i in v] for c, v in kept.items()}, question), {"namer": namer, "kept": kept}
    before = saved(idea, key, False, home)
    if before is not None:
        extra = before["extra"]
    else:
        assert session is not None
        extra = await write_angles(question, collections, session)
    quota = resolve_search_plan(list(collections), None).step_quota
    keyword = await keyword_rows(question, collections, quota)
    have = await library.passages({i for ls in (side["lists"], extra["lists"]) for v in ls.values() for i, _ in v} | {r["id"] for v in keyword.values() for r in v})
    plain = merge(side["lists"], keyword, have, {}, quota)
    extra["same without angles"] = {c: same_merge(plain.get(c, []), v) for c, v in base_ids.items()}
    if not all(extra["same without angles"].values()):
        raise ArtifactError(f"{key}: today's merge does not rebuild: {[c for c, ok in extra['same without angles'].items() if not ok]}")
    return {c: ties_as_today(v, base_ids.get(c, [])) for c, v in merge(side["lists"], keyword, have, extra["lists"], quota).items()}, extra


def go_straight(key: str, home: Path | None = None) -> list[str]:
    """The named passages we hold, at most 30: the closest of every place in the order named, then the second closest, then the third."""
    from theoeval.more_ways.rules import BETTER

    got = naming.saved(key, home, True)
    if got is None:
        raise ArtifactError(f"{key}: no passages have been named")
    kept = [c["kept"] for c in got["options"][BETTER]["citations"]]
    return list(dict.fromkeys(ids[n] for n in range(naming.CLOSEST) for ids in kept if n < len(ids)))[: better.MOST_PASSAGES]


async def buy(idea: str, todo: Sequence[str], *, whole: bool, namer: str | None, cap_usd: Decimal, authorized_by: str, home: Path | None = None,
              say: Callable[[str], None] = lambda _: None) -> str | None:
    """One idea's searches, one at a time. ``cap_usd`` is for this command. Safe to start again."""
    if spent(home) + cap_usd > naming.CAP:
        raise PolicyRefused(f"Experiment 017 may spend ${naming.CAP}; ${spent(home)} is spent, so ${cap_usd} more is too much")
    todo = [k for k in todo if saved(idea, k, whole, home) is None]
    refuse_holdout([k.removesuffix(".narrow") for k in todo])
    store, failed = ledger(idea, home), 0
    with store.alone(), _metered_transport():
        policy = SpendPolicy("paid", cap_usd, authorized_by)
        for k in todo:
            if policy._spent + HOLD > cap_usd:
                return f"${policy._spent} of ${cap_usd} spent: the next search's worst case no longer fits"
            question, collections = exp015.asked(k, home)
            session = PaidSession(policy)
            session.begin(f"{idea}:{k}", CallBudget(requests={"embed": 4, "hyde": naming.TRIES, "cohere": exp013.TRIES, "listwise": exp013.TRIES}))
            mark, why, got = f"{idea}:{k}:{time.time_ns()}", None, {}
            store.log(id=mark, state="reserved", usd=str(HOLD))
            try:
                merged, extra = await prepare(idea, k, session, namer, home)
                named = extra.get("straight", [])
                texts = await library.passages(named) if named else {}
                got = await rank(question, collections, merged, answers(k, home), session, whole, [texts[i] for i in named])
                if idea == STRAIGHT and not all(c.get("saved") for c in got["cohere"]):
                    raise ArtifactError("the reranker was asked again, though nothing it reads has changed")
            except Exception as exc:  # noqa: BLE001 - left for the next start
                why = f"{type(exc).__name__}: {exc}"
            finally:
                store.log(id=mark, state="settled", usd=str(session.spent), known=all(s.usage_known for s in session.spans))
            if session.exhausted is not None:
                raise session.exhausted
            if why is not None:
                say(f"{k}: left for the next start: {why}")
                failed += 1
                if failed == 3:
                    return "three searches failed"
                continue
            row = {"key": k, "idea": idea, "question": question, "collections": list(collections), **got, "extra": extra,
                   "spans": [{"stage": s.stage, "usd": str(s.cost_usd), "known": s.usage_known} for s in session.spans], "at": datetime.now(UTC).isoformat()}
            atomic_write_text(path_of(idea, k, whole, home), json.dumps(row, ensure_ascii=False, indent=1) + "\n")
            old = {c["chunk_id"] for c in naming.today(k, home)["pool"]}
            new = {c["chunk_id"] for c in row["pool"]}
            say(f"{k}: {len(new - old)} new passages reach the ranking, {len(old - new)} leave, asked again about {sum(not c.get('saved') for c in row['cohere'])} of {len(row['cohere'])} collections"
                + (f", merge rebuilt in {sum(extra['same without angles'].values())}" if idea == ANGLES else "") + (f", {len(row['shown'])} shown" if whole else "") + f", ${session.spent:.4f}")
    return f"{failed} searches failed" if failed else None


# --- what the first stage says -----------------------------------------------------------------


def moved(idea: str, key: str, home: Path | None = None) -> tuple[list[str], list[str]]:
    """The passages the idea brings to the ranking, and those it pushes out."""
    got = saved(idea, key, False, home)
    if got is None:
        raise ArtifactError(f"{idea}, {key}: not bought yet")
    old, new = ([c["chunk_id"] for c in x["pool"]] for x in (naming.today(key, home), got))
    return [i for i in new if i not in set(old)], [i for i in old if i not in set(new)]


def reached(idea: str, home: Path | None = None) -> dict[str, Any]:
    """Grades of what an idea brings to the ranking and of what it pushes out; the rest is the same on both sides."""
    from collections import Counter

    from theoeval.final_selection import judging
    from theoeval.more_ways.rules import moves_on
    from theoeval.rerankers import study
    from theoeval.two_calls.confirm import FRESH, keys

    earlier, rows, by_col, usd = judging.earlier_grades(home), {}, {}, Decimal(0)
    for k in keys(FRESH):
        came, left = moved(idea, k, home)
        got = saved(idea, k, False, home)
        assert got is not None
        usd += sum(Decimal(s["usd"]) for s in got["spans"])
        have = {c["chunk_id"]: _chunk(c) for x in (naming.today(k, home), got) for c in x["pool"]}
        grades = study.grades_of({k: {i: have[i] for i in (*came, *left)}}, earlier)[k]
        if missing := set((*came, *left)) - set(grades):
            raise ArtifactError(f"{idea}, {k}: {len(missing)} passages have no grade")
        rows[k] = {"came": {i: grades[i] for i in came}, "left": {i: grades[i] for i in left}, "passages": [len(naming.today(k, home)["pool"]), len(got["pool"])]}
        for name, ids, sign in (("came", came, 1), ("left", left, -1)):
            for i in ids:
                c = by_col.setdefault(have[i].collection, Counter())
                c[f"{name} {grades[i]}"] += 1
                c["exceptional"] += sign * (grades[i] == 4)
                c["good"] += sign * (grades[i] >= 3)

    def less(row: Mapping[str, Any], floor: int) -> int:
        return sum(g >= floor for g in row["came"].values()) - sum(g >= floor for g in row["left"].values())

    rule = moves_on([less(r, 4) for r in rows.values()], [less(r, 3) for r in rows.values()])
    totals = {n: dict(sorted(Counter(g for r in rows.values() for g in r[n].values()).items(), reverse=True)) for n in ("came", "left")}
    return {"idea": idea, "rule": rule, "totals": totals, "questions": {"more exceptional": sum(less(r, 4) > 0 for r in rows.values()), "fewer": sum(less(r, 4) < 0 for r in rows.values())},
            "by collection": {c: dict(v) for c, v in sorted(by_col.items())}, "usd": float(usd), "rows": rows}


def _chunk(c: Mapping[str, Any]) -> Any:
    from app.rag.steps.types import RankedChunk

    return RankedChunk(**c)
