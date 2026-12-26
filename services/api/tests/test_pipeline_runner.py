import dataclasses

import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from app.rag.pipelines.registry import PIPELINES
from app.rag.pipelines import runner
from app.rag.search_plan import resolve_search_plan
from app.rag.steps.rerank import LLM_RERANK_CONTRACT_VERSION
from app.rag.steps.types import RankedChunk, PipelineResult


def test_registry_configs_have_required_fields():
    for name, config in PIPELINES.items():
        assert config.name == name
        # Every pipeline runs Cohere; RerankConfig rejects one that does not.
        assert config.rerank.use_cohere
        assert config.rerank.mode in {"cohere_only", "both"}


def test_focused_bible_keeps_standard_per_path_retrieval_depth():
    assert runner._pool_sizes(PIPELINES["hyde_cohere_luna"], 10) == (50, 100)


def test_production_pipeline_is_registered():
    """pipeline.py's production choice must exist, or every live search 500s."""
    from app.rag.pipeline import _PRODUCTION_PIPELINE

    assert _PRODUCTION_PIPELINE in PIPELINES


def _outcome_case(name, collections, outcome, expected, *, event=None, **fields):
    """One search for _classify_outcomes. Without `fields`, every collection retrieved a
    candidate, ranked it and delivered it. `event` is (stage, scope, reason, action)."""
    retrieved = {collection: [MagicMock()] for collection in collections}
    arguments = {
        "collections": collections,
        "pre_enrichment": retrieved,
        "candidates": retrieved,
        "ranked_count": len(collections),
        "ranked_collections": set(collections),
        "final_collections": set(collections),
        "events": [dict(zip(("stage", "scope", "reason", "action"), event))] if event else [],
        **fields,
    }
    return pytest.param(arguments, outcome, expected, id=name)


_NOTHING_RETRIEVED = {"pre_enrichment": {}, "candidates": {}}
_NOTHING_RANKED = {"ranked_count": 0, "ranked_collections": set(), "final_collections": set()}


@pytest.mark.parametrize("arguments, outcome, collection_outcomes", [
    _outcome_case("empty_healthy_retrieval_is_not_misclassified_as_threshold_filtering",
                  ["bible"], "no_candidates", {"bible": "no_candidates"},
                  **_NOTHING_RETRIEVED, **_NOTHING_RANKED),
    _outcome_case("empty_degraded_retrieval_is_a_failure",
                  ["bible"], "retrieval_failed", {"bible": "retrieval_failed"},
                  event=("retrieve_vector", "bible/query", "TimeoutError", "path_omitted"),
                  **_NOTHING_RETRIEVED, **_NOTHING_RANKED),
    _outcome_case("candidates_lost_during_enrichment_are_corpus_sync_failure",
                  ["bible"], "corpus_sync_failed", {"bible": "corpus_sync_failed"},
                  event=("fetch_positions", None, "orphaned_candidates", "candidates_omitted"),
                  candidates={"bible": []}, **_NOTHING_RANKED),
    _outcome_case("candidates_without_ranked_output_are_ranking_failure",
                  ["bible"], "ranking_failed", {"bible": "ranking_failed"},
                  **_NOTHING_RANKED),
    _outcome_case("unranked_collection_in_partial_success_is_not_called_below_threshold",
                  ["bible", "summa"], "degraded_success",
                  {"bible": "results", "summa": "ranking_failed"},
                  ranked_count=1, ranked_collections={"bible"}, final_collections={"bible"}),
    _outcome_case("successful_ranking_fallback_is_visible_but_not_called_failure",
                  ["bible"], "degraded_success", {"bible": "results_degraded"},
                  event=("rerank_cohere", "bible", "TimeoutError", "rrf_fallback_used")),
    _outcome_case("cost_accounting_event_does_not_degrade_success",
                  ["bible"], "success", {"bible": "results"},
                  event=("rerank_cohere", "bible", "billing_metadata_missing", "cost_estimated")),
    _outcome_case("global_terminal_fallback_marks_all_returned_collections_degraded",
                  ["bible", "summa"], "degraded_success",
                  {"bible": "results_degraded", "summa": "results_degraded"},
                  event=("rerank_listwise_luna", None, "incomplete_output",
                         "upstream_order_used")),
    _outcome_case("partial_retrieval_path_failure_marks_returned_results_degraded",
                  ["bible"], "degraded_success", {"bible": "results_degraded"},
                  event=("retrieve_vector", "bible/query", "TimeoutError", "path_omitted")),
    _outcome_case("skipped_position_enrichment_marks_results_degraded",
                  ["bible"], "degraded_success", {"bible": "results_degraded"},
                  event=("fetch_positions", "bible", "pool_unavailable", "enrichment_skipped")),
    _outcome_case("collection_scoped_hyde_failure_marks_results_degraded",
                  ["bible", "summa"], "degraded_success",
                  {"bible": "results", "summa": "results_degraded"},
                  event=("hyde_embed", "summa", "TimeoutError", "vector_omitted")),
    _outcome_case("global_hyde_failure_marks_all_results_degraded_for_legacy_events",
                  ["bible", "summa"], "degraded_success",
                  {"bible": "results_degraded", "summa": "results_degraded"},
                  event=("hyde", None, "RuntimeError", "collection_omitted")),
])
def test_classify_outcomes(arguments, outcome, collection_outcomes):
    assert runner._classify_outcomes(**arguments) == (outcome, collection_outcomes)


async def test_runner_returns_pipeline_result():
    config = PIPELINES["nohyde_cohere_haiku"]
    fake_chunk = RankedChunk(
        chunk_id="00000000-0000-0000-0000-000000000001",
        content="test", reference=None, collection="bible",
        document_id="d1", document_title="T", author=None, reranker_score=0.9,
    )
    with (
        patch("app.rag.steps.embed.run", new=AsyncMock(return_value=[0.1] * 1536)),
        patch("app.rag.steps.hyde_none.run", new=AsyncMock(return_value={})),
        patch("app.rag.steps.retrieve_vector.run", new=AsyncMock(return_value={})),
        patch("app.rag.steps.retrieve_fts.run", new=AsyncMock(return_value={})),
        patch("app.rag.steps.rrf.run", return_value={"bible": []}),
        patch("app.rag.steps.rerank.run", new=AsyncMock(return_value=([fake_chunk], [fake_chunk]))),
        patch("app.rag.steps.dedup.run", new=AsyncMock(return_value=[fake_chunk])),
        patch("app.rag.steps.collection_guarantee.run", return_value=[fake_chunk]),
        patch("app.rag.steps.quota_cap.run", return_value=[fake_chunk]),
    ):
        result = await runner.run(config, "test query", ["bible"], quota=4)

    assert isinstance(result, PipelineResult)
    assert result.pipeline == "nohyde_cohere_haiku"
    # Against the constant, not a literal: this asserts the runner PROPAGATES the
    # version, which is what would silently break. Pinning the value here instead
    # would make every deliberate methodology bump look like a regression, while
    # a runner that dropped the field entirely would still pass.
    assert result.rerank_contract_version == LLM_RERANK_CONTRACT_VERSION
    assert result.rerank_contract_version is not None
    assert len(result.chunks) == 1
    assert result.total_cost >= 0
    assert len(result.step_timings) > 0


async def test_runner_drives_a_cohere_pipeline_end_to_end():
    """Cohere pipelines were previously unexercised through the runner, which let a
    rerank return-type change break them while the suite stayed green."""
    config = PIPELINES["hyde_cohere_haiku"]
    fake_chunk = RankedChunk(
        chunk_id="00000000-0000-0000-0000-000000000002",
        content="test", reference=None, collection="bible",
        document_id="d1", document_title="T", author=None, reranker_score=0.8,
    )
    with (
        patch("app.rag.steps.embed.run", new=AsyncMock(return_value=[0.1] * 1536)),
        patch("app.rag.steps.hyde_s25.run", new=AsyncMock(return_value={})) as hyde_step,
        patch("app.rag.steps.retrieve_vector.run", new=AsyncMock(return_value={})),
        patch("app.rag.steps.retrieve_fts.run", new=AsyncMock(return_value={})),
        patch("app.rag.steps.rrf.run", return_value={"bible": []}),
        patch("app.rag.steps.rerank_cohere.run_per_collection",
              new=AsyncMock(return_value={"bible": [fake_chunk]})),
        patch("app.rag.steps.llm_rerank.listwise.rerank_pool",
              new=AsyncMock(return_value=[fake_chunk])),
    ):
        result = await runner.run(config, "test query", ["bible"], quota=4)

    assert isinstance(result, PipelineResult)
    assert result.pipeline == "hyde_cohere_haiku"
    assert [c.chunk_id for c in result.chunks] == [fake_chunk.chunk_id]
    assert "all_bible_genres" not in hyde_step.await_args.kwargs


async def test_focused_plan_controls_runner_budget_cap_and_final_count():
    config = PIPELINES["hyde_cohere_luna"]
    chunks = [
        RankedChunk(
            chunk_id=f"chunk-{index}", content="test", reference=None,
            collection="bible", document_id=f"doc-{index}",
            document_title=f"Title {index}", author=None,
            reranker_score=1 - index / 100,
        )
        for index in range(12)
    ]
    rerank_step = AsyncMock(return_value=(chunks, chunks))
    dedup_step = AsyncMock(return_value=chunks)

    with (
        patch("app.rag.steps.embed.run", new=AsyncMock(return_value=[0.1] * 1536)),
        patch("app.rag.steps.hyde_s25.run", new=AsyncMock(return_value={"bible": [[0.2]] * 8})) as hyde_step,
        patch("app.rag.steps.retrieve_vector.run", new=AsyncMock(return_value={})) as vector_step,
        patch("app.rag.steps.retrieve_fts.run", new=AsyncMock(return_value={})),
        patch("app.rag.steps.rrf.run", return_value={"bible": []}),
        patch("app.rag.steps.rerank.run", new=rerank_step),
        patch("app.rag.steps.dedup.run", new=dedup_step),
        patch("app.rag.steps.collection_guarantee.run", return_value=chunks),
    ):
        result = await runner.run(
            config, "test query", ["bible"], quota=10,
            search_plan=resolve_search_plan(["bible"], 10),
        )

    assert rerank_step.await_args.kwargs["terminal_candidate_budget"] == 25
    assert hyde_step.await_args.kwargs["all_bible_genres"] is True
    assert vector_step.await_args.kwargs["k"] == 50
    assert dedup_step.await_args.kwargs["per_source_cap"] == 4
    assert dedup_step.await_args.kwargs["focused"] is True
    assert len(result.chunks) == 10
    assert result.delivery_outcome == "complete"


@pytest.mark.parametrize(
    ("delivered", "quota", "used_floor", "expected"),
    [
        (10, 10, False, "complete"),
        (7, 10, False, "underfilled"),
        (5, 10, True, "minimum_floor"),
    ],
)
def test_delivery_outcome_distinguishes_focused_completion(
    delivered: int, quota: int, used_floor: bool, expected: str,
):
    assert runner._delivery_outcome(delivered, quota, used_floor) == expected


@pytest.mark.parametrize("expected_k", [None, 60])
async def test_runner_passes_the_pipelines_own_rrf_k_to_the_merge(expected_k):
    """The production path has to honour the per-pipeline k, or the axis is inert.

    `None` is passed through deliberately rather than resolved here: `rrf.run`
    owns the fallback to the configured default, so there is one place that
    decides what an unpinned pipeline scores with.
    """
    control = PIPELINES["hyde_cohere_luna"]
    config = dataclasses.replace(
        control, retrieval=dataclasses.replace(control.retrieval, rrf_k=expected_k),
    )
    with (
        patch("app.rag.steps.embed.run", new=AsyncMock(return_value=[0.1] * 1536)),
        patch("app.rag.steps.hyde_s25.run", new=AsyncMock(return_value={})),
        patch("app.rag.steps.retrieve_vector.run", new=AsyncMock(return_value={})),
        patch("app.rag.steps.retrieve_fts.run", new=AsyncMock(return_value={})),
        patch("app.rag.steps.rrf.run", return_value={"bible": []}) as rrf_step,
        patch("app.rag.steps.rerank.run", new=AsyncMock(return_value=([], []))),
    ):
        await runner.run(config, "test query", ["bible"], quota=4)

    assert rrf_step.call_args.kwargs["k"] == expected_k
