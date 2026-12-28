"""Prove that Experiment 012's saved "today" lists are what the live site gave just before PR #882.

Run as a file, with the code before #882 first on the path, from a folder holding the API's .env:

    PYTHONPATH=<checkout of 8e38d1ce>/services/api python theoeval/rerank_ab/old_side.py OUT.json

That code's own runner replays the 75 saved searches with the recorded Rerank 4 scores and the saved model
answers, cards in the saved order. Every request must be the one that was answered and every list the one
that was saved. Reads the live library (vectors of near-duplicates, Summa articles); buys nothing.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import sys
from collections import defaultdict
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest import mock


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


async def replay() -> dict[str, Any]:
    from app.config import settings
    from app.db import close_pool, init_pool
    from app.rag.pipeline import _PRODUCTION_PIPELINE
    from app.rag.pipelines import runner
    from app.rag.pipelines.registry import PIPELINES
    from app.rag.pipelines.trace import StageTrace
    from app.rag.qdrant_client import close_qdrant, init_qdrant
    from app.rag.search_plan import resolve_search_plan
    from app.rag.steps import arrange, rerank_cohere
    from app.rag.steps.llm_rerank import listwise, openai_provider
    from app.rag.steps.llm_rerank.base import ScoreResult
    from app.rag.steps.rerank_docs import cohere_document
    from theoeval.model_comparison.answers import Store
    from theoeval.rerankers import lists
    from theoeval.suites.cache import StageCache
    from theoeval.two_calls import arrange as saved_arrange
    from theoeval.two_calls import confirm

    await init_pool()
    init_qdrant()
    plan, wrong, rows = lists.Plan(), defaultdict(list), {}
    try:
        for g in confirm.SETS:
            shown = lists.shown(g, None)
            for k in plan.of(g):
                f = plan.frozen[f"{k}.{lists.TODAY}"]
                score = {c["chunk_id"]: c["reranker_score"] for c in f.scored}
                found = next((StageCache(None).root / "retrieval").glob(f"*/{f.source['capture_key']}.json"))
                capture = runner.Retrieved.from_json(json.loads(found.read_text("utf-8"))["value"])
                merged = capture.merged
                by: dict[tuple[str, str], set[str]] = defaultdict(set)
                for cs in merged.values():
                    for c in cs:
                        by[(c.collection, cohere_document(c))].add(c.chunk_id)
                sent, calls = [], []

                class Recorded:
                    async def rerank(self, *, model: str, query: str, documents: list[str], top_n: int, max_tokens_per_doc: int) -> Any:
                        col = next(c for c in merged if (c, documents[0]) in by)
                        values = [{score[x] for x in by[(col, d)] if x in score} for d in documents]
                        if any(len(v) != 1 for v in values):
                            raise RuntimeError("a candidate has no single recorded score")
                        sent.append({"collection": col, "model": model, "documents": len(documents), "max_tokens_per_doc": max_tokens_per_doc, "question": query == f.question})
                        return SimpleNamespace(results=[SimpleNamespace(index=i, relevance_score=v.pop()) for i, v in enumerate(values)],
                                               meta=SimpleNamespace(billed_units=SimpleNamespace(search_units=1, input_tokens=1)))

                place = {p: n for n, p in enumerate(f.order)}
                answers = {a["model"]: a for a in (json.loads(p.read_text("utf-8")) for p in (Store("exp012").folder / "answers" / f"{k}.today").glob("*.json"))}

                async def answer(provider: Any, system: str, user: str, max_tokens: int, schema: Any) -> Any:
                    a = answers[provider.model_id]
                    same = {"reasoning": provider.reasoning_effort == a["reasoning"], "output limit": max_tokens == a["max_output_tokens"],
                            "instructions": _sha(system) == a["system_sha256"], "cards": _sha(user) == a["user_sha256"],
                            "answer format": _sha(json.dumps(schema, sort_keys=True)) == a["schema_sha256"]}
                    calls.append({"model": provider.model_id, "reasoning": provider.reasoning_effort, "max_output_tokens": max_tokens, "schema": a["schema_sha256"],
                                  "seconds": a["seconds"], "tries": a["try_no"]})
                    for what, ok in same.items():
                        if not ok:
                            wrong[f"{provider.model_id}: {what}"].append(k)
                    return ScoreResult(a["text"], a["prompt_tokens"], a["output_tokens"])

                def first_order(cards: list[Any]) -> None:
                    cards.sort(key=lambda c: place[c.chunk_id])

                def second_order(cards: list[Any]) -> None:
                    cards[:] = saved_arrange.laid_out(f.case_id, cards)

                site, trace = resolve_search_plan(list(f.collections), None), StageTrace()
                with (mock.patch.object(rerank_cohere, "_client", Recorded()), mock.patch.object(settings, "cohere_max_calls_per_minute", 0),
                      mock.patch.object(listwise, "random", SimpleNamespace(shuffle=first_order)), mock.patch.object(arrange, "random", SimpleNamespace(shuffle=second_order)),
                      mock.patch.object(listwise, "call_provider", answer), mock.patch.object(arrange, "call_provider", answer),
                      mock.patch.object(openai_provider, "_client", object())):
                    got = await runner.run(config=PIPELINES[_PRODUCTION_PIPELINE], query=f.question, collections=list(site.collections), quota=site.quota,
                                           search_plan=site, trace=trace, retrieved=capture)
                kept = {d.passage_id for s in trace.stage_named("seat_trim") for d in s.decisions if d.decision == "kept"}
                checks = {"the list": [c.chunk_id for c in got.chunks] == shown[f.case_id][lists.TODAY], "the passages passed on": kept == set(f.pool),
                          "what the reranker read": {d.passage_id for s in trace.stage_named("cohere") for d in s.decisions} == set(score),
                          "two model calls, no fallback": len(calls) == 2 and not got.degradations, "the collections": list(site.collections) == list(f.collections)}
                for what, ok in checks.items():
                    if not ok:
                        wrong[what].append(k)
                rows[k] = {"cohere": sent, "calls": calls, "passed_on": len(kept), "shown": len(got.chunks)}
    finally:
        await close_qdrant()
        await close_pool()
    return {"searches": rows, "wrong": dict(wrong)}


if __name__ == "__main__":
    import sheet  # beside this file; the path may hold a theoeval that has no rerank_ab

    logging.disable(logging.WARNING)
    out = {"sheet": sheet.sheet(), "overridden": sheet.overridden(), **asyncio.run(replay())}
    Path(sys.argv[1]).write_text(json.dumps(out, indent=1, default=str) + "\n", "utf-8")
    print(f"{len(out['searches'])} searches replayed;", out["wrong"] or "every list, passage passed on and request is the saved one")
