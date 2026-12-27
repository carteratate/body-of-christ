"""Cohere fan-out: one call per collection, real billed tokens, per-collection isolation."""
from __future__ import annotations

from unittest.mock import patch

import pytest

from app.config import settings
from app.rag.steps import degradation, rerank_cohere
from app.rag.steps.cost_tracker import CostTracker
from app.rag.steps.types import ChunkCandidate
from tests.helpers import chunk_candidate


def _cand(i: int, collection: str, content: str = "passage text") -> ChunkCandidate:
    return chunk_candidate(chunk_id=f"00000000-0000-0000-0000-{i:012d}", content=content,
                           collection=collection, rrf_score=1.0 - i * 0.01)


class _Result:
    def __init__(self, index: int, score: float) -> None:
        self.index, self.relevance_score = index, score


class _BilledUnits:
    def __init__(self, tokens) -> None:
        self.input_tokens = tokens


class _Meta:
    def __init__(self, tokens) -> None:
        self.billed_units = _BilledUnits(tokens)


class _Response:
    def __init__(self, n: int, tokens=1000) -> None:
        self.results = [_Result(i, 0.9 - i * 0.01) for i in range(n)]
        self.meta = _Meta(tokens)


class _StubClient:
    def __init__(self, tokens=1000, fail_on: set[str] | None = None) -> None:
        self.calls: list[dict] = []
        self.tokens = tokens
        self.fail_on = fail_on or set()

    async def rerank(self, *, model, query, documents, top_n, max_tokens_per_doc):
        self.calls.append({"model": model, "documents": documents, "max_tokens_per_doc": max_tokens_per_doc})
        if any(f in documents[0] for f in self.fail_on):
            raise RuntimeError("cohere 500")
        return _Response(len(documents), self.tokens)


async def test_one_call_per_collection():
    stub = _StubClient()
    candidates = {c: [_cand(i, c) for i in range(5)] for c in ("bible", "summa", "church-law")}
    with patch.object(rerank_cohere, "_client", stub):
        out = await rerank_cohere.run_per_collection(candidates, "q", 4, CostTracker())
    assert len(stub.calls) == 3
    assert set(out) == {"bible", "summa", "church-law"}


async def test_passes_max_tokens_per_doc_from_settings():
    stub = _StubClient()
    with patch.object(rerank_cohere, "_client", stub):
        await rerank_cohere.run_per_collection(
            {"bible": [_cand(0, "bible")]}, "q", 4, CostTracker(),
        )
    assert stub.calls[0]["max_tokens_per_doc"] == settings.cohere_max_tokens_per_doc


async def test_every_candidate_is_sent_to_rerank_5_pro_up_to_the_cap():
    """Long documents are not left out: a token bill has no unit to fit them into."""
    stub = _StubClient()
    with patch.object(rerank_cohere, "_client", stub):
        await rerank_cohere.run_per_collection(
            {"bible": [_cand(i, "bible", "x" * 4000) for i in range(90)],
             "summa": [_cand(i, "summa") for i in range(200)]}, "q", 4, CostTracker(),
        )
    assert [len(c["documents"]) for c in stub.calls] == [90, settings.cohere_max_pool]
    assert {c["model"] for c in stub.calls} == {"rerank-v5.0-pro"}


async def test_billed_tokens_are_summed_across_collections():
    stub = _StubClient(tokens=30_000)
    candidates = {c: [_cand(0, c)] for c in ("bible", "summa", "church-law")}
    tracker = CostTracker()
    with patch.object(rerank_cohere, "_client", stub):
        await rerank_cohere.run_per_collection(candidates, "q", 4, tracker)
    assert tracker.breakdown()["rerank_cohere"] == pytest.approx(3 * 30_000 * 0.05 / 1_000_000)


async def test_a_response_without_a_bill_is_priced_from_its_text_and_says_so():
    degradation.begin_degradation_accounting()
    tracker = CostTracker()
    with patch.object(rerank_cohere, "_client", _StubClient(tokens=None)):
        await rerank_cohere.run_per_collection(
            {"bible": [_cand(0, "bible", "x" * 4000)]}, "q", 4, tracker,
        )
    assert tracker.breakdown()["rerank_cohere"] == pytest.approx(1000 * 0.05 / 1_000_000, rel=0.05)
    assert degradation.degradations() == ["rerank_cohere:bible:billing_metadata_missing"]


def test_the_score_floors_are_on_rerank_5s_scale():
    """Rerank 4's 0.30 would drop about half of what Rerank 5 ranks well (Experiment 012).
    A collection Cohere failed on still fills its ten seats, under a strong real score."""
    assert settings.cohere_keep_score_floor == settings.cohere_include_floor == 0.02
    fallback = rerank_cohere._fallback_ranked([_cand(i, "bible") for i in range(10)])
    assert all(r.reranker_score >= settings.cohere_keep_score_floor for r in fallback)
    assert fallback[0].reranker_score < 0.3


async def test_one_failing_collection_falls_back_without_losing_the_others():
    stub = _StubClient(fail_on={"POISON"})
    candidates = {
        "bible": [_cand(0, "bible")],
        "summa": [_cand(1, "summa", "POISON")],
    }
    with patch.object(rerank_cohere, "_client", stub):
        out = await rerank_cohere.run_per_collection(candidates, "q", 4, CostTracker())
    assert len(out["bible"]) == 1
    # summa degrades to RRF order rather than disappearing.
    assert len(out["summa"]) == 1
    assert out["summa"][0].reranker_score > 0


async def test_empty_candidates_makes_no_calls():
    stub = _StubClient()
    with patch.object(rerank_cohere, "_client", stub):
        out = await rerank_cohere.run_per_collection({"bible": []}, "q", 4, CostTracker())
    assert stub.calls == []
    assert out == {}


async def test_uninitialised_client_falls_back_to_rrf_results():
    degradation.begin_degradation_accounting()
    with patch.object(rerank_cohere, "_client", None):
        out = await rerank_cohere.run_per_collection(
            {"bible": [_cand(0, "bible")]}, "q", 4, CostTracker(),
        )

    assert len(out["bible"]) == 1
    assert out["bible"][0].score_source == "rrf_fallback"
    assert degradation.degradations() == [
        "rerank_cohere:bible:client_not_initialized"
    ]


async def test_annotation_is_carried_into_the_ranked_output():
    """A second-stage reranker needs the annotation; RankedChunk must not drop it."""
    stub = _StubClient()
    cand = _cand(0, "bible")
    cand.annotation = "SUMMARY: x\n[doctrinal | explicit]: y"
    with patch.object(rerank_cohere, "_client", stub):
        out = await rerank_cohere.run_per_collection(
            {"bible": [cand]}, "q", 4, CostTracker(),
        )
    assert out["bible"][0].annotation == cand.annotation
    assert "[doctrinal | explicit]" in stub.calls[0]["documents"][0]


# --- throttle + 429 retry: timing must stay interpretable ---

@pytest.mark.parametrize("waits, elapsed", [
    # Five tasks each "wait" 20s starting at the same instant: 20s elapsed, not 100s.
    pytest.param([(1000.0, 1020.0)] * 5, 20.0, id="concurrent"),
    pytest.param([(1000.0, 1010.0), (2000.0, 2005.0)], 15.0, id="disjoint"),
    # overlaps -> span is 1000..1020
    pytest.param([(1000.0, 1010.0), (1005.0, 1020.0)], 20.0, id="partial-overlap"),
    pytest.param([], 0.0, id="none"),
])
def test_throttle_accounting_merges_overlapping_waits_instead_of_summing(waits, elapsed):
    """Per-collection tasks wait CONCURRENTLY on one shared window. Summing their
    waits reported 5 x 20s inside a 20s span, and subtracting that from wall clock
    produced negative latencies in a real run — so overlapping intervals are merged.
    """
    rerank_cohere.begin_throttle_accounting()
    rerank_cohere._throttle_wait.get().extend(waits)
    assert rerank_cohere.throttle_wait_seconds() == pytest.approx(elapsed)


async def test_limiter_does_not_wait_when_the_window_has_expired():
    """A call older than the window is evicted, so it neither sleeps nor records a wait."""
    rerank_cohere.begin_throttle_accounting()
    with patch.object(settings, "cohere_max_calls_per_minute", 1):
        await rerank_cohere._rate_limiter.acquire()          # takes the only slot
        rerank_cohere._rate_limiter._calls[0] -= 61.0        # window already expired
        await rerank_cohere._rate_limiter.acquire()          # must NOT wait
    assert rerank_cohere.throttle_wait_seconds() == 0.0


async def test_429_is_retried_and_the_backoff_is_counted_not_hidden():
    import asyncio as _asyncio

    class _Boom(Exception):
        status_code = 429

    calls = {"n": 0}

    class _FlakyClient:
        async def rerank(self, **kw):
            calls["n"] += 1
            if calls["n"] == 1:
                raise _Boom("429 rate limited")
            return _Response(len(kw["documents"]))

    rerank_cohere.begin_throttle_accounting()
    slept: list[float] = []

    async def _no_sleep(s):
        slept.append(s)

    with (
        patch.object(rerank_cohere, "_client", _FlakyClient()),
        patch.object(_asyncio, "sleep", _no_sleep),
    ):
        out = await rerank_cohere.run_per_collection(
            {"bible": [_cand(0, "bible")]}, "q", 4, CostTracker(),
        )

    assert calls["n"] == 2, "429 was not retried"
    # A real Cohere score, not the fallback band -> the retry actually worked.
    assert out["bible"][0].reranker_score > 0.5
    assert rerank_cohere.throttle_wait_seconds() == pytest.approx(sum(slept))


async def test_non_429_errors_are_not_retried():
    """Only 429 is transient. Retrying a 400 or auth failure just delays the fallback."""
    calls = {"n": 0}

    class _BadRequest(Exception):
        status_code = 400

    class _AlwaysBad:
        async def rerank(self, **kw):
            calls["n"] += 1
            raise _BadRequest("bad request")

    with patch.object(rerank_cohere, "_client", _AlwaysBad()):
        out = await rerank_cohere.run_per_collection(
            {"bible": [_cand(0, "bible")]}, "q", 4, CostTracker(),
        )
    assert calls["n"] == 1
    # Degraded to the fallback band, which must not outrank a real score.
    assert out["bible"][0].reranker_score <= settings.cohere_fallback_score_base
