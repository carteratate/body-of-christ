"""How many passages a search shows when the reader sent no number (steps/site_choice)."""
from unittest.mock import AsyncMock, patch

import pytest
from pydantic import ValidationError

from app.models.search import SearchRequest
from app.rag.search_plan import resolve_search_plan
from app.rag.steps import site_choice
from app.rag.steps.types import RankedChunk


def _chunk(n: int, score: float, collection: str = "papal", source: str = "luna", **kw) -> RankedChunk:
    return RankedChunk(
        chunk_id=f"{collection}-{n}", content="text", reference=None, collection=collection,
        document_id=kw.pop("document_id", f"doc-{collection}-{n}"),
        document_title=kw.pop("document_title", f"Work {collection} {n}"), author=None,
        reranker_score=score, include=True, score_source=source, **kw)


def _ids(chunks):
    return [c.chunk_id for c in chunks]


def test_strong_passages_are_shown_up_to_the_maximum_with_no_limit_per_collection():
    ranked = [_chunk(n, 0.95 - n * 0.01) for n in range(30)]
    assert _ids(site_choice.run(ranked, ["papal"])) == _ids(ranked[:site_choice.MAX_PASSAGES])


def test_passages_under_the_cut_off_are_left_out_once_there_are_enough():
    ranked = [_chunk(n, 0.9) for n in range(6)] + [_chunk(9, 0.59)]
    assert len(site_choice.run(ranked, ["papal"])) == 6


def test_a_thin_result_is_filled_to_the_minimum_with_the_best_of_the_rest():
    ranked = [_chunk(0, 0.9)] + [_chunk(n, 0.5 - n * 0.01) for n in range(1, 9)]
    assert _ids(site_choice.run(ranked, ["papal"])) == _ids(ranked[:site_choice.MIN_PASSAGES])


def test_a_missing_collection_keeps_a_place_and_the_list_stays_at_the_maximum_and_in_order():
    ranked = [_chunk(n, 0.95 - n * 0.01) for n in range(25)] + [_chunk(0, 0.4, "bible"), _chunk(1, 0.35, "bible")]
    shown = site_choice.run(ranked, ["papal", "bible", "councils"])
    assert len(shown) == site_choice.MAX_PASSAGES
    assert [c.chunk_id for c in shown if c.collection == "bible"] == ["bible-0"]
    assert [c.reranker_score for c in shown] == sorted((c.reranker_score for c in shown), reverse=True)


def test_making_room_never_removes_another_collections_only_passage():
    ranked = [_chunk(n, 0.95 - n * 0.01) for n in range(19)] + [_chunk(0, 0.61, "summa"), _chunk(0, 0.4, "bible")]
    shown = site_choice.run(ranked, ["papal", "summa", "bible"])
    assert {"summa-0", "bible-0"} <= set(_ids(shown)) and len(shown) == site_choice.MAX_PASSAGES


@pytest.mark.parametrize("source", ["cohere", "rrf_fallback"])
def test_the_cut_off_is_not_applied_to_scores_from_another_scale(source):
    ranked = [_chunk(n, 0.4, source=source) for n in range(12)]
    assert len(site_choice.run(ranked, ["papal"])) == 12


def test_nothing_fit_to_show_stays_empty():
    assert site_choice.run([], ["papal"]) == []


def test_a_request_without_a_number_lets_the_site_choose():
    body = SearchRequest(query="q", filters={"collections": ["bible", "summa"]})
    plan = resolve_search_plan(["bible", "summa"], body.quota)
    assert body.quota is None and plan.site_chooses and not plan.focused
    assert not plan.one_collection_in_depth
    assert resolve_search_plan(["bible"], None).one_collection_in_depth


def test_a_page_loaded_before_the_change_may_still_send_its_number():
    assert SearchRequest(query="q", filters={"collections": ["bible"]}, quota=10).quota == 10
    with pytest.raises(ValidationError):
        SearchRequest(query="q", filters={"collections": ["bible"]}, quota=7)


async def test_the_runner_drops_the_limits_per_work_and_per_collection():
    """End to end through the runner: six strong passages of one work all show, which
    the limits (2 per work, 3 to 5 per collection) would have cut."""
    from app.rag.pipelines import runner
    from app.rag.pipelines.registry import PIPELINES

    ranked = [_chunk(n, 0.9 - n * 0.01, document_id="d", document_title="One Work", position=n * 100)
              for n in range(6)]
    plan = resolve_search_plan(["papal"], None)
    with (patch.object(runner.embed, "run", AsyncMock(return_value=[0.0])),
          patch.object(runner.hyde_s25, "run", AsyncMock(return_value={})),
          patch.object(runner.retrieve_vector, "run", AsyncMock(return_value={})),
          patch.object(runner.retrieve_fts, "run", AsyncMock(return_value={})),
          patch.object(runner.fetch_positions, "run", AsyncMock(return_value={})),
          patch.object(runner.rerank, "run", AsyncMock(return_value=(ranked, ranked)))):
        result = await runner.run(
            PIPELINES["hyde_cohere_luna_seats10t80_ftsminmatch"], "q", ["papal"], None,
            search_plan=plan)
    assert _ids(result.chunks) == _ids(ranked)
    assert result.delivery_outcome == "complete"
