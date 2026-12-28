"""Qdrant vector search per collection across all HyDE + query vectors."""
from __future__ import annotations

import asyncio
import logging
from collections.abc import Coroutine
from typing import Any, Mapping

from app.config import settings
from app.rag.pipelines import trace as stage_trace
from app.rag.collection_scope import CollectionScope
from app.rag.qdrant_client import get_qdrant_client, read_collection, searchable_indexed
from app.rag.steps import degradation
from app.rag.steps.types import RetrievalPath

logger = logging.getLogger(__name__)


def search_params(oversampling: float | None = None, rescore: bool | None = None):
    """Qdrant search params for quantized collections; None takes the setting.

    Against an int8-quantized collection, HNSW finds `limit * oversampling` candidates
    on the quantized vectors and, with `rescore`, re-scores them on the originals
    before returning `limit`. A collection without quantization ignores both, so the
    same query works before and after a publish creates a quantized collection."""
    from qdrant_client.models import QuantizationSearchParams, SearchParams

    return SearchParams(quantization=QuantizationSearchParams(
        rescore=settings.qdrant_rescore if rescore is None else rescore,
        oversampling=settings.qdrant_oversampling if oversampling is None else oversampling,
    ))


async def _search_vector(
    scope: CollectionScope,
    vec: list[float],
    limit: int,
    label: str,
    params=None,
    scores: dict[str, float] | None = None,
) -> list[dict]:
    """One Qdrant search. `scores`, given only while a stage trace is active, receives
    each returned point's similarity by id; the rows themselves never change.

    There is no minimum similarity: a 0.50 one hid passages readers should see, so the
    reranker decides what is relevant (docs/eval/experiment-015.md)."""
    from qdrant_client.models import FieldCondition, MatchValue

    collection = scope.collection

    client = get_qdrant_client()
    if client is None:
        raise RuntimeError("Qdrant client not initialised")

    # Only an explicit `searchable = false` hides a point (corpus cleanup 2.2b). A point
    # without the field does not match `must_not`, so it stays searchable; retired
    # passages are absent from a published collection. Strict mode refuses the filter
    # until the field is indexed, so it waits for the index.
    must_not = (
        [FieldCondition(key="searchable", match=MatchValue(value=False))]
        if await searchable_indexed() else None
    )
    response = await client.query_points(
        collection_name=read_collection(),
        query=vec,
        query_filter=scope.to_qdrant_filter(must_not),
        search_params=params if params is not None else search_params(),
        limit=limit,
        with_payload=True,
    )
    results: list[dict] = []
    for r in response.points:
        payload = r.payload or {}
        # Drop only a malformed point (missing required field), not the whole
        # strategy result — a single bad Qdrant payload shouldn't erase recall.
        if any(payload.get(k) is None for k in ("content", "collection", "document_id", "document_title")):
            logger.warning("retrieve_vector: skipping point %s with incomplete payload", r.id)
            degradation.record(
                "retrieve_vector", "incomplete_payload", "candidate_omitted",
                scope=collection, details={"point_id": str(r.id), "strategy": label},
            )
            continue
        if scores is not None and getattr(r, "score", None) is not None:
            scores[str(r.id)] = r.score  # as Qdrant gave it: nothing here may raise
        results.append({
            "id": str(r.id),
            "content": payload["content"],
            "reference": payload.get("reference"),
            "collection": payload["collection"],
            "document_id": payload["document_id"],
            "document_title": payload["document_title"],
            "author": payload.get("author"),
            "anchor": payload.get("anchor"),
            "chapter_key": payload.get("chapter_key"),
            # Present only for collections the payload reconcile has run for;
            # fetch_positions backfills it from Postgres for the rest.
            "unit_label": payload.get("unit_label"),
            # Written by 2.2w on every point; fetch_positions backfills a point without it.
            "voice": payload.get("voice"),
            "position": None,
            "annotation": None,
        })
    return results


async def run(
    query_vec: list[float] | None,
    hyde_vecs: dict[str, list[list[float]]],
    collections: list[str],
    quota: int,
    user_id: str | None = None,
    k: int | None = None,
    scopes: Mapping[str, CollectionScope] | None = None,
    oversampling: float | None = None,
    rescore: bool | None = None,
    query_path: bool = True,
) -> dict[str, list[RetrievalPath]]:
    """Run all Qdrant vector searches per collection.

    hyde_vecs may be {} (S4/hyde_none) — falls back to query_vec only.
    scopes narrows a collection to some genres or issuers (5.1a); a collection
    without one is searched whole.
    Returns col → ranked paths labeled as HyDE or original query.
    user_id is accepted but unused (retained for caller compatibility).
    oversampling and rescore are the quantized-search params (`search_params`);
    None takes the settings.
    """
    # Pipelines supply k from budget.retrieval_k(); None, for direct callers, falls
    # back to quota * candidate_multiplier.
    n = k if k is not None else quota * settings.candidate_multiplier
    params = search_params(oversampling, rescore)
    trace = stage_trace.current()
    # Each path's outcome, recorded once every collection is done so the trace lists
    # them in the order the collections were asked for, not the order they finished.
    path_log: dict[str, list[tuple[str, object]]] = {}
    # Each list's similarities by (collection, label), kept only while tracing.
    similarity: dict[tuple[str, str], dict[str, float]] = {}

    def _search(col: str, scope: CollectionScope, vec: list[float], label: str) -> Coroutine[Any, Any, list[dict]]:
        if trace is None:
            return _search_vector(scope, vec, n, label, params)
        scores = similarity.setdefault((col, label), {})
        return _search_vector(scope, vec, n, label, params, scores=scores)

    async def _search_collection(col: str) -> tuple[str, list[RetrievalPath]]:
        scope = (scopes or {}).get(col) or CollectionScope(col)
        col_vecs = hyde_vecs.get(col, [])
        coros = []
        labels = []
        for i, vec in enumerate(col_vecs):
            label = "hyde" if i == 0 else f"hyde_{i}"
            coros.append(_search(col, scope, vec, label))
            labels.append(label)
        if query_path and query_vec is not None:  # off only in a path-subset ablation
            coros.append(_search(col, scope, query_vec, "query"))
            labels.append("query")

        raw = await asyncio.gather(*coros, return_exceptions=True)
        if trace is not None:
            path_log[col] = list(zip(labels, raw))
        strategy_lists: list[RetrievalPath] = []
        for label, result in zip(labels, raw):
            if isinstance(result, BaseException):
                logger.warning("retrieve_vector: %s/%s failed: %s", col, label, result)
                degradation.record(
                    "retrieve_vector", type(result).__name__, "path_omitted",
                    scope=f"{col}/{label}", details={"message": str(result)[:300]},
                )
            else:
                strategy_lists.append(RetrievalPath(
                    family="query" if label == "query" else "hyde", rows=result,
                ))
        return col, strategy_lists

    results = await asyncio.gather(
        *[_search_collection(col) for col in collections],
        return_exceptions=True,
    )
    if trace is not None:
        _trace_paths(trace, collections, path_log, similarity)
    output: dict[str, list[RetrievalPath]] = {}
    for item in results:
        if isinstance(item, BaseException):
            logger.warning("retrieve_vector: collection search failed: %s", item)
            degradation.record(
                "retrieve_vector", type(item).__name__, "collection_omitted",
                details={"message": str(item)[:300]},
            )
            continue
        col, strategy_lists = item
        if strategy_lists:
            output[col] = strategy_lists
    return output


@stage_trace.guarded
def _trace_paths(
    trace: stage_trace.StageTrace, collections: list[str],
    path_log: dict[str, list[tuple[str, object]]],
    similarity: dict[tuple[str, str], dict[str, float]] | None = None,
) -> None:
    """One stage per vector list: `retrieve:hyde` (labels hyde, hyde_1, ...) under the
    collection's HyDE stage, or `retrieve:query`. A failed list is a stage with no
    passages and the failure in `info`."""
    for col in collections:
        hyde_parent = trace.stage_ids("hyde", col)[-1:]
        for label, result in path_log.get(col, []):
            family = "query" if label == "query" else "hyde"
            parents = () if family == "query" else hyde_parent
            if isinstance(result, BaseException):
                trace.open(f"retrieve:{family}", collection=col, parents=parents,
                           path=family, path_label=label,
                           info={"failed": type(result).__name__})
            else:
                trace.ranked(f"retrieve:{family}", result, collection=col,  # type: ignore[arg-type]
                             parents=parents, path=family, path_label=label,
                             scores=(similarity or {}).get((col, label)),
                             score_source="qdrant_similarity")
