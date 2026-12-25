"""run_search_pipeline must treat DB persistence as best-effort.

Results are streamed to the client before persistence runs, so a DB failure
during the searches/retrievals insert (or the explanation UPDATE) must NOT
turn a successful search into a user-facing error.
"""
import asyncio

from unittest.mock import AsyncMock, MagicMock, patch

from app.rag.pipeline import _persist_empty_search, run_search_pipeline
from app.rag.pipelines.runner import PipelineExecutionError
from app.rag.search_plan import resolve_search_plan
from app.rag.steps.types import RankedChunk
from tests.fake_pool import mock_pool
from tests.helpers import no_explanation


_USER = "00000000-0000-0000-0000-000000000abc"


def _chunk(cid: str) -> RankedChunk:
    return RankedChunk(
        chunk_id=cid,
        content="content",
        reference="Gen 1:1",
        collection="bible",
        document_id="00000000-0000-0000-0000-000000000099",
        document_title="Genesis",
        author=None,
        reranker_score=0.9,
    )


def _pool() -> MagicMock:
    """A pool whose writes succeed."""
    conn = MagicMock()
    conn.execute = AsyncMock()
    conn.executemany = AsyncMock()
    return mock_pool(conn)


def _failing_pool():
    """A pool whose connection raises on every write (simulates DB failure)."""
    conn = MagicMock()
    conn.execute = AsyncMock(side_effect=Exception("db boom"))
    conn.executemany = AsyncMock(side_effect=Exception("db boom"))
    pool = mock_pool(conn)
    return pool


def _runner(chunks: int = 1, **fields) -> AsyncMock:
    """A run_pipeline that returns `chunks` passages and sets only the given fields."""
    result = MagicMock(**fields)
    result.chunks = [_chunk(f"00000000-0000-0000-0000-{index:012d}") for index in range(chunks)]
    return AsyncMock(return_value=result)


async def _events(run, pool=None, **request) -> list[dict]:
    """Every event of a search whose compute is `run` and whose database is `pool`."""
    request = {"query": "grace", "collections": ["bible"], "translation": "CPDV",
               "quota": 3, "user_id": _USER, **request}
    with patch("app.rag.pipeline.run_pipeline", run), \
         patch("app.rag.pipeline.get_pool", return_value=pool), \
         patch("app.rag.pipeline.stream_explanation", no_explanation):
        return [event async for event in run_search_pipeline(**request)]


def _saved_filters(pool: MagicMock) -> dict:
    conn = pool.acquire.return_value.__aenter__.return_value
    return next(
        call for call in conn.execute.await_args_list
        if "INSERT INTO searches" in call.args[0]
    ).args[4]


async def test_focused_plan_reaches_runner_and_emits_delivery_metadata():
    plan = resolve_search_plan(["bible"], 10)
    run = _runner(10, outcome="success", collection_outcomes={"bible": "results"},
                  delivery_outcome="complete", total_cost=0.1, context={})

    events = await _events(run, quota=10, user_id=None, search_plan=plan)

    assert run.await_args.kwargs["search_plan"] is plan
    assert sum(event["type"] == "chunk" for event in events) == 10
    done = next(event for event in events if event["type"] == "done")
    assert done["requested_quota"] == 10
    assert done["delivery_outcome"] == "complete"


async def test_focused_fallback_reason_is_saved_with_search_for_history():
    pool = _pool()
    events = await _events(
        _runner(outcome="success", collection_outcomes={"bible": "results"},
                delivery_outcome="minimum_floor", total_cost=0.1, context={}),
        pool, quota=10)

    done = next(event for event in events if event["type"] == "done")
    assert done["persisted"] is True
    saved = _saved_filters(pool)
    assert saved["delivery_outcome"] == "minimum_floor"
    assert saved["quota"] == 10


async def test_search_outcomes_are_saved_with_search_for_history():
    pool = _pool()
    outcomes = {"bible": "results", "catechism": "retrieval_failed"}
    await _events(
        _runner(outcome="degraded_success", collection_outcomes=outcomes,
                delivery_outcome="complete", total_cost=0.1, context={}),
        pool, collections=["bible", "catechism"], quota=5)

    saved = _saved_filters(pool)
    assert saved["outcome"] == "degraded_success"
    assert saved["collection_outcomes"] == {
        "bible": "results",
        "catechism": "retrieval_failed",
    }


async def test_persist_failure_does_not_fail_search():
    events = await _events(_runner(), _failing_pool())

    types = [e["type"] for e in events]
    assert "chunk" in types, "results must still be streamed"
    assert "done" in types, "done must still be emitted despite persist failure"
    assert "error" not in types, "a persist failure must NOT surface as a failed search"
    done = next(event for event in events if event["type"] == "done")
    assert done["persisted"] is False
    assert done["search_id"] is None


async def test_pool_unavailable_still_returns_results():
    """No DB pool at all → still stream chunks + done, no error."""
    events = await _events(_runner(), pool=None)

    types = [e["type"] for e in events]
    assert "chunk" in types
    assert "done" in types
    assert "error" not in types
    done = next(event for event in events if event["type"] == "done")
    assert done["persisted"] is False
    assert done["search_id"] is None


async def test_hung_persistence_is_bounded_and_results_still_complete():
    class HangingAcquire:
        async def __aenter__(self):
            await asyncio.Future()

        async def __aexit__(self, *args):
            return False

    pool = MagicMock()
    pool.acquire.return_value = HangingAcquire()
    with patch("app.rag.pipeline._PERSIST_TIMEOUT_SECONDS", 0.01):
        events = await _events(_runner(), pool)

    done = next(event for event in events if event["type"] == "done")
    assert done["persisted"] is False
    assert done["search_id"] is None


async def test_hung_empty_persistence_is_bounded():
    pool = MagicMock()

    async def hang(*args, **kwargs):
        await asyncio.Future()

    pool.execute = hang
    with patch("app.rag.pipeline.get_pool", return_value=pool), \
         patch("app.rag.pipeline._PERSIST_TIMEOUT_SECONDS", 0.01):
        persisted = await _persist_empty_search(
            search_id="00000000-0000-0000-0000-000000000004",
            user_id=_USER,
            query="grace",
            collections=["bible"],
            translation="CPDV",
            quota=3,
            collection_outcomes={"bible": "no_candidates"},
        )

    assert persisted is False


async def test_slow_runner_emits_heartbeat_before_results():
    """Long retrieval/reranking work must not leave the SSE connection idle."""
    run = _runner(0, outcome="no_candidates", collection_outcomes={"bible": "no_candidates"})

    async def slow_pipeline(**kwargs):
        await asyncio.sleep(0.025)
        return await run(**kwargs)

    with patch("app.rag.pipeline._PIPELINE_HEARTBEAT_SECONDS", 0.005):
        events = await _events(slow_pipeline, user_id=None)

    heartbeats = [
        event for event in events
        if event["type"] == "status" and event.get("heartbeat")
    ]
    assert heartbeats
    assert events[-1]["type"] == "done"
    assert events[-1]["outcome"] == "no_candidates"


async def test_empty_search_outcomes_are_saved_for_history():
    pool = MagicMock()
    pool.execute = AsyncMock()
    events = await _events(
        _runner(0, outcome="no_candidates", delivery_outcome="complete",
                collection_outcomes={"bible": "no_candidates", "catechism": "below_threshold"}),
        pool, collections=["bible", "catechism"])

    assert events[-1]["outcome"] == "no_candidates"
    saved_filters = pool.execute.await_args.args[4]
    assert saved_filters["outcome"] == "no_candidates"
    assert saved_filters["collection_outcomes"] == {
        "bible": "no_candidates",
        "catechism": "below_threshold",
    }


async def test_unexpected_empty_outcome_cannot_break_search_completion():
    pool = MagicMock()
    pool.execute = AsyncMock()
    events = await _events(
        _runner(0, outcome="no_candidates", delivery_outcome="complete",
                collection_outcomes={"bible": "future_outcome"}),
        pool)

    assert events[-1]["type"] == "done"
    assert events[-1]["outcome"] == "no_candidates"
    assert events[-1]["persisted"] is False
    pool.execute.assert_not_awaited()


async def test_empty_degraded_pipeline_emits_error_not_done():
    events = await _events(
        _runner(0, outcome="retrieval_failed", collection_outcomes={"bible": "retrieval_failed"}),
        user_id=None)

    assert events[-1]["type"] == "error"
    assert events[-1]["code"] == "retrieval_failed"
    assert not any(event["type"] == "done" for event in events)


async def test_embedding_exception_has_specific_failure_stage():
    events = await _events(AsyncMock(side_effect=PipelineExecutionError("embed")), user_id=None)

    assert events[-1] == {
        "type": "error",
        "code": "embedding_failed",
        "stage": "embedding",
        "detail": "The query could not be prepared for semantic retrieval.",
    }
