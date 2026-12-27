"""Rebuild a finished search's final candidates and save them (read-only, no paid call).

From a search that already ran: its stored retrieval and the Cohere scores its trace
recorded go back through production's own ``rerank.run``, which seats the candidates as it
did then. Three things are then read live and only read: vectors of possible
near-duplicates (Qdrant), the Summa articles and reader access (Postgres).

The corpus must still be the one the search read. ``freeze_cases`` compares its identity
before and after, and saves nothing if it moved.

Searches ranked before the switch to Rerank 5 (27 Dec 2026) need the code from before it:
production's keep floor and what one Cohere call reads both changed.
"""

from __future__ import annotations

import dataclasses
import json
from collections import defaultdict
from collections.abc import Iterable, Sequence
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest import mock

from theoeval.artifacts import RunDir, latest_attempts
from theoeval.final_selection.freeze import Frozen, card_order, path_for, write
from theoeval.hashing import sha256
from theoeval.records import Attempt, Manifest, StageEvent, corpus_doubtful
from theoeval.suites.cache import StageCache
from theoeval.suites.fingerprints import code_hashes
from theoeval.suites.suite import load_suite

PIPELINE = "hyde_cohere_luna_seats10t80_ftsminmatch"
# Finished live searches of production's setup, oldest first.
SOURCES = ("trial3-live", "stability-prod", "final-pick-30")


class FreezeError(RuntimeError):
    pass


@dataclasses.dataclass(frozen=True)
class Found:
    """One finished search whose candidates can be rebuilt."""

    run_id: str
    attempt: Attempt
    manifest: Manifest
    events: tuple[StageEvent, ...]
    capture_key: str
    capture: dict[str, Any]

    @property
    def cohere(self) -> dict[str, float]:
        return {e.passage_id: e.raw_score for e in self.events
                if e.stage == "cohere" and e.raw_score is not None and e.score_source == "cohere"}


def _captures(home: Path | None) -> dict[tuple[str, tuple[str, ...]], list[tuple[str, dict[str, Any]]]]:
    out: dict[tuple[str, tuple[str, ...]], list[tuple[str, dict[str, Any]]]] = defaultdict(list)
    base = StageCache(home).root / "retrieval"
    for path in sorted(base.glob("*/*.json")):
        entry = json.loads(path.read_text("utf-8"))
        out[(entry["inputs"]["question"], tuple(entry["inputs"]["search"]["collections"]))].append((path.stem, entry["value"]))
    return out


def find(runs: Sequence[str], home: Path | None = None) -> list[Found]:
    """Every healthy search of ``runs`` with a stored retrieval that holds exactly the
    passages Cohere scored in it."""
    questions = {c.case_id: c.question for c in load_suite("full-100").cases}
    stored = _captures(home)
    out: list[Found] = []
    for run_id in runs:
        rd = RunDir.open(run_id, home)
        events: dict[str, list[StageEvent]] = defaultdict(list)
        for e in rd.iter(StageEvent):
            events[e.attempt_id].append(e)
        for a in latest_attempts(rd.iter(Attempt)):
            if a.completion != "completed" or a.degradations or corpus_doubtful(a) or a.case_id not in questions:
                continue
            scored = {e.passage_id for e in events[a.attempt_id] if e.stage == "cohere"}
            fits = [(k, v) for k, v in stored[(questions[a.case_id], tuple(a.collections or ()))]
                    if scored and {c["chunk_id"] for cs in v["merged"].values() for c in cs} >= scored]
            if len(fits) == 1:
                out.append(Found(run_id, a, rd.manifest(), tuple(events[a.attempt_id]), *fits[0]))
            elif len(fits) > 1:
                raise FreezeError(f"{run_id} {a.attempt_id}: {len(fits)} stored retrievals fit it")
    return out


def _corpus(m: Manifest) -> dict[str, str]:
    return {"publication": m.corpus_publication, "vector_index": m.vector_index,
            "embedding_version": m.embedding_version}


class _RecordedCohere:
    """Answers production's Cohere calls with the scores the search recorded."""

    def __init__(self, scores: dict[str, float], merged: dict[str, list[Any]]) -> None:
        from app.rag.steps.rerank_cohere import cohere_document

        self.scores = scores
        self.ids: dict[str, set[str]] = defaultdict(set)
        for chunks in merged.values():
            for c in chunks:
                self.ids[cohere_document(c)].add(c.chunk_id)

    async def rerank(self, *, documents: list[str], **_kw: Any) -> Any:
        results = []
        for i, d in enumerate(documents):
            scores = {self.scores[x] for x in self.ids[d] if x in self.scores}
            if len(scores) != 1:
                raise FreezeError(f"{len(scores)} recorded scores for one candidate")
            results.append(SimpleNamespace(index=i, relevance_score=scores.pop()))
        return SimpleNamespace(results=results, meta=SimpleNamespace(billed_units=SimpleNamespace(input_tokens=1)))


async def seat(found: Found, question: str) -> tuple[list[Any], list[Any]]:
    """(every scored candidate best first, the seated pool as the final step received it)."""
    from app.rag.pipelines import runner
    from app.rag.pipelines.registry import PIPELINES
    from app.rag.steps import degradation, rerank, rerank_cohere
    from app.rag.steps.cost_tracker import CostTracker
    from app.rag.steps.llm_rerank import listwise

    capture = runner.Retrieved.from_json(found.capture)
    seen: dict[str, Any] = {}
    real = rerank_cohere.run_per_collection

    async def keep_all(*a: Any, **kw: Any) -> Any:
        seen["all"] = await real(*a, **kw)
        return seen["all"]

    async def keep_pool(pool: list[Any], *_a: Any, **_kw: Any) -> list[Any]:
        seen["pool"] = [dataclasses.replace(c) for c in pool]
        return pool

    async def no_wait() -> None:
        return None

    degradation.begin_degradation_accounting(degradation.DegradationPolicy.ALLOW)
    with (mock.patch.object(rerank_cohere, "_client", _RecordedCohere(found.cohere, capture.merged)),
          mock.patch.object(rerank_cohere, "_rate_limiter", SimpleNamespace(acquire=no_wait)),
          mock.patch.object(rerank_cohere, "run_per_collection", keep_all),
          mock.patch.object(listwise, "rerank_pool", keep_pool)):
        await rerank.run(PIPELINES[PIPELINE].rerank, capture.merged, question, found.attempt.quota or 3, CostTracker())
    if degradation.degradations():
        raise FreezeError(f"{found.attempt.attempt_id}: the replay degraded: {degradation.degradations()}")
    scored = [c for chunks in seen["all"].values() for c in chunks]
    scored.sort(key=lambda c: c.reranker_score, reverse=True)  # rerank.run's own order
    recorded = {e.passage_id for e in found.events if e.stage == "seat_trim" and e.decision == "kept"}
    if recorded and {c.chunk_id for c in seen["pool"]} != recorded:
        raise FreezeError(f"{found.attempt.attempt_id}: the seated candidates differ from the ones it recorded")
    return scored, seen["pool"]


def _close(scored: Iterable[Any]) -> set[str]:
    """Passages the near-duplicate check could ask about: two within 2 positions in one work."""
    from app.rag.dedup import _POSITION_PROXIMITY

    by_doc: dict[str, list[Any]] = defaultdict(list)
    for c in scored:
        if c.position is not None:
            by_doc[c.document_id].append(c)
    out: set[str] = set()
    for chunks in by_doc.values():
        chunks.sort(key=lambda c: c.position)
        for i, a in enumerate(chunks):
            for b in chunks[i + 1:]:
                if b.position - a.position > _POSITION_PROXIMITY:
                    break
                out |= {a.chunk_id, b.chunk_id}
    return out


async def rebuild(found: Found, question: str) -> Frozen:
    from app.rag.qdrant_client import get_qdrant_client, read_collection
    from app.rag.steps import fetch_context, stitch
    from theoeval.live import documents_access

    scored, pool = await seat(found, question)
    close = sorted(_close(scored))
    client = get_qdrant_client()
    if client is None:
        raise FreezeError("Qdrant is not connected")
    points = await client.retrieve(collection_name=read_collection(), ids=close, with_vectors=True,
                                   with_payload=["embed_sha256"]) if close else []
    vectors = {str(p.id): list(p.vector) for p in points if p.vector is not None}
    if missing := set(close) - set(vectors):
        raise FreezeError(f"{found.attempt.case_id}: Qdrant has no vector for {len(missing)} candidates")
    needed = stitch.articles_needed(pool)
    articles = await fetch_context.articles(needed)
    if missing := needed - {k for _, k in articles}:
        raise FreezeError(f"{found.attempt.case_id}: no Summa passages for {sorted(missing)[:2]}")
    documents = sorted({c.document_id for c in scored})
    access = await documents_access(documents)
    if set(access) != set(documents):
        raise FreezeError(f"{found.attempt.case_id}: {len(documents) - len(access)} documents are no longer there")
    ids = [c.chunk_id for c in pool]
    return Frozen(
        case_id=found.attempt.case_id, question=question, collections=tuple(found.attempt.collections or ()),
        quota=found.attempt.quota or 3, corpus=_corpus(found.manifest), pipeline=PIPELINE,
        source={"run_id": found.run_id, "attempt_id": found.attempt.attempt_id, "capture_key": found.capture_key},
        code={**code_hashes("rerank"), **{f"seats:{k}": v for k, v in _seat_code().items()}},
        scored=[dataclasses.asdict(c) for c in scored], pool=ids, order=card_order(found.attempt.case_id, ids),
        vectors=vectors, prefixed=sorted(str(p.id) for p in points if (p.payload or {}).get("embed_sha256")),
        summa=[{"document_id": d, "chapter_key": k, "parts": [dataclasses.asdict(c) for c in parts]}
               for (d, k), parts in sorted(articles.items())],
        access=dict(sorted(access.items())),
    )


def _seat_code() -> dict[str, str]:
    from theoeval.suites.fingerprints import API_ROOT

    rel = "app/rag/steps/budget.py"
    return {rel: sha256((API_ROOT / rel).read_text("utf-8"))}


async def freeze_all(todo: Sequence[tuple[Found, str]], home: Path | None = None, *, experiment: str | None = None) -> list[str]:
    """Rebuild and save each (search, folder). Returns what was saved."""
    from app.db import close_pool, init_pool
    from app.rag.qdrant_client import close_qdrant, init_qdrant
    from theoeval import corpus_identity
    from theoeval.final_selection.live_steps import check_corpus

    for found, folder in todo:  # before anything is opened: a set never holds two corpora
        if folder == "frozen":
            check_corpus(_corpus(found.manifest), home, experiment=experiment)
    questions = {c.case_id: c.question for c in load_suite("full-100").cases}
    built: list[tuple[Frozen, str]] = []
    await init_pool()
    init_qdrant()
    try:
        before = (await corpus_identity.patiently(corpus_identity.resolve)).to_json()
        if wrong := sorted({f.run_id for f, _ in todo if _corpus(f.manifest) != before}):
            raise FreezeError(f"the live corpus {before} is not the one {', '.join(wrong)} searched")
        for found, folder in todo:
            built.append((await rebuild(found, questions[found.attempt.case_id]), folder))
        if (await corpus_identity.patiently(corpus_identity.resolve)).to_json() != before:
            raise FreezeError("the corpus changed while the candidates were read; nothing was saved")
    finally:
        await close_qdrant()
        await close_pool()
    return [str(write(f, home, folder, experiment=experiment)) for f, folder in built]


def choose(found: Sequence[Found], graded: dict[str, set[str]], home: Path | None = None, *,
           experiment: str | None = None) -> list[Found]:
    """One search per question not frozen yet: the one with the most passages already graded
    (how many, never how well), then the earliest."""
    best: dict[str, tuple[int, int, Found]] = {}
    for n, f in enumerate(found):
        case = f.attempt.case_id
        if path_for(case, home, experiment=experiment).exists():
            continue
        seated = {e.passage_id for e in f.events if e.stage == "seat_trim" and e.decision == "kept"}
        rank = (len(seated & graded.get(case, set())), -n)
        if case not in best or rank > best[case][:2]:
            best[case] = (*rank, f)
    return [f for _, _, f in (best[c] for c in sorted(best))]
