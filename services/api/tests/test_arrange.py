"""The second ranking call: which list it may show, and what stands in when it gives none."""
import asyncio
import dataclasses
import json
import random
from unittest.mock import AsyncMock, patch

import pytest

from app.config import settings
from app.rag.pipeline import _PRODUCTION_PIPELINE
from app.rag.pipelines import runner
from app.rag.pipelines.registry import PIPELINES
from app.rag.pipelines.trace import StageTrace
from app.rag.search_plan import resolve_search_plan
from app.rag.steps import arrange, degradation
from app.rag.steps.cost_tracker import CostTracker
from app.rag.steps.llm_rerank import openai_provider
from app.rag.steps.llm_rerank.base import ScoreResult
from app.rag.steps.types import RankedChunk
from tests.runner_scenarios import healthy, listwise_raises
from theoeval.ports import fake_ports

PRODUCTION = PIPELINES[_PRODUCTION_PIPELINE]
CONFIG = PRODUCTION.two_calls


def _chunk(n: int, score: float = 0.9, collection: str = "papal", source: str = "luna", **kw) -> RankedChunk:
    return RankedChunk(
        chunk_id=f"{collection}-{n}", content=f"text {n}", reference=None, collection=collection,
        document_id=f"doc-{n}", document_title=f"Work {n}", author=None,
        reranker_score=score, score_source=source, **kw)


def _ids(chunks):
    return [c.chunk_id for c in chunks]


def _answers(*replies):
    """The model's replies in turn: a list of positions, raw text, or an exception."""
    return AsyncMock(side_effect=[
        r if isinstance(r, BaseException)
        else ScoreResult(r if isinstance(r, str) else json.dumps({"positions": r}), 1000, 50)
        for r in replies])


async def _run(deduped, call, collections=("papal",)):
    degradation.begin_degradation_accounting()
    tracker = CostTracker()
    with (patch.object(arrange, "call_provider", call),
          patch.object(openai_provider, "_client", object()),
          patch.object(random, "shuffle", lambda cards: None)):
        got = await arrange.run(list(deduped), "q", list(collections), CONFIG, tracker)
    return got, tracker


async def test_the_list_is_the_models_choice_in_the_models_order():
    cards = [_chunk(n, 0.9 - n * 0.1) for n in range(4)]
    got, tracker = await _run(cards, _answers([2, 0]))
    assert _ids(got) == ["papal-2", "papal-0"]
    assert tracker.breakdown() == {"arrange": pytest.approx((1000 * 1.00 + 50 * 5.00) / 1e6)}
    assert not degradation.events()


async def test_the_model_sees_no_scores_and_a_shuffled_shortlist():
    call = _answers([0])
    cards = [_chunk(n, 0.8765) for n in range(3)]
    with patch.object(random, "shuffle", side_effect=lambda x: x.reverse()) as shuffled, \
            patch.object(arrange, "call_provider", call), \
            patch.object(openai_provider, "_client", object()):
        got = await arrange.run(cards, "q", ["papal"], CONFIG, CostTracker())
    assert shuffled.called and _ids(got) == ["papal-2"]
    assert "0.8765" not in call.await_args.args[2]


def test_the_shortlist_is_the_best_thirty_plus_the_best_of_a_missing_collection():
    cards = [_chunk(n) for n in range(35)] + [
        _chunk(0, 0.4, "bible"), _chunk(1, 0.35, "bible"), _chunk(0, 0.33, "summa")]
    assert _ids(arrange.shortlist(cards, ["papal", "bible"])) == [*_ids(cards[:30]), "bible-0"]


@pytest.mark.parametrize("bad", [
    "not json", '{"other": []}', '{"positions": [true]}', '{"positions": ["1"]}',
    [], [9], [-1], [0, 0], list(range(21)),
], ids=str)
async def test_an_unusable_answer_is_asked_for_once_more_then_the_sites_rule_stands_in(bad):
    cards = [_chunk(n) for n in range(25 if isinstance(bad, list) and len(bad) > 20 else 5)]
    got, tracker = await _run(cards, _answers(bad, [1]))
    assert _ids(got) == ["papal-1"]
    assert tracker.breakdown()["arrange"] == pytest.approx(2 * 0.00125)  # both were billed
    assert not degradation.events() and len(degradation.recovery_events()) == 1

    got, _ = await _run(cards, _answers(bad, bad))
    assert got is None
    assert [e.stage for e in degradation.events()] == ["arrange"]


async def test_a_failed_call_is_recorded_and_leaves_the_sites_rule():
    got, _ = await _run([_chunk(0), _chunk(1)], _answers(ConnectionError("down")))
    assert got is None and degradation.degradations() == ["arrange:ConnectionError"]


async def test_a_slow_call_is_given_up(monkeypatch):
    async def forever(*_):
        await asyncio.sleep(60)

    monkeypatch.setattr(settings, "arrange_timeout_s", 0.01)
    got, _ = await _run([_chunk(0), _chunk(1)], forever)
    assert got is None and degradation.degradations() == ["arrange:TimeoutError"]


@pytest.mark.parametrize("cards", [
    [], [_chunk(0)], [_chunk(n, source="cohere") for n in range(5)],
], ids=["nothing", "one", "first call failed"])
async def test_no_second_call_without_two_rated_passages(cards):
    call = _answers()
    got, _ = await _run(cards, call)
    assert got is None and not call.called and not degradation.events()


def test_what_ships_is_what_experiment_011_tested():
    """A changed prompt or setting is a new method: test it, then change both."""
    from theoeval.final_selection.prompts import DIRECT, system_for
    from theoeval.two_calls import arrange as tested
    from theoeval.two_calls.study import B, FIRST, second

    for voices in ([None], ["rejected", "condemned"]):
        cards = [_chunk(n, voice=v) for n, v in enumerate(voices)]
        assert arrange.rating_prompt(cards) == system_for(DIRECT, cards)
        assert arrange.arrange_prompt(cards) == tested.system_for(tested.CURRENT, cards)
    assert arrange.SCHEMA == tested.SCHEMA and arrange.SHORTLIST == tested.SHORTLIST
    terra = second(B, tested.CURRENT)
    assert (CONFIG.rating_effort, CONFIG.model, CONFIG.effort) == (
        FIRST.reasoning, terra.model, terra.reasoning)


# --- through the runner ---------------------------------------------------------------------


async def _search(script, answer, quota=None, trace=None):
    """Production's pipeline on the fakes. `answer` picks from the shortlist's passage IDs."""
    seen = {}

    async def second(provider, system, user, max_tokens, schema):
        cards = [json.loads(line)["source_material"] for line in user.split("Passages:\n", 1)[1].splitlines()]
        seen.update(model=provider.model_id, effort=provider.reasoning_effort, cards=cards)
        if isinstance(answer, BaseException):
            raise answer
        return ScoreResult(json.dumps({"positions": answer(cards)}), 100, 10)

    plan = resolve_search_plan(["summa", "church-fathers", "bible"], quota)
    with fake_ports(script) as ports, patch.object(arrange, "call_provider", second):
        first = ports.call_provider
        prompts = []

        async def spy(provider, system, *rest):
            prompts.append((provider.reasoning_effort, system))
            return await first(provider, system, *rest)

        with patch("app.rag.steps.llm_rerank.listwise.call_provider", spy):
            result = await runner.run(PRODUCTION, "q", list(plan.collections), plan.quota,
                                      search_plan=plan, trace=trace)
    return result, seen, prompts


async def test_a_search_is_rated_then_arranged():
    trace = StageTrace()
    result, seen, prompts = await _search(healthy(), lambda cards: [len(cards) - 1, 0], trace=trace)
    assert len(result.chunks) == 2
    assert (seen["model"], seen["effort"]) == ("gpt-6.1-terra", "low")
    ((effort, system),) = prompts
    assert effort == "none" and system == arrange.rating_prompt([])
    assert result.rerank_contract_version == arrange.CONTRACT_VERSION
    assert "arrange" in result.cost_breakdown and result.cost_eligible
    assert result.outcome == "success" and result.quality_eligible
    (stage,) = trace.stage_named("second_call")
    assert [d.passage_id for d in stage.decisions if d.decision == "kept"] == _ids(result.chunks)
    assert not trace.stage_named("site_choice")


async def test_when_the_second_call_fails_readers_still_get_the_sites_list():
    result, _, _ = await _search(healthy(), ConnectionError("down"))
    scores = [c.reranker_score for c in result.chunks]
    assert scores and scores == sorted(scores, reverse=True) and min(scores) >= 0.60
    # Recorded for monitoring; the reader is not told the search went wrong.
    assert result.degradations == ["arrange:ConnectionError"]
    assert result.outcome == "success"


async def test_when_the_first_call_fails_the_second_is_not_made():
    result, seen, _ = await _search(listwise_raises(), lambda cards: [0])
    assert not seen and result.chunks and result.outcome == "degraded_success"


async def test_a_search_with_a_quota_ranks_in_one_call():
    result, seen, prompts = await _search(healthy(), lambda cards: [0], quota=3)
    assert not seen and prompts[0][0] == "medium" and prompts[0][1] != arrange.rating_prompt([])
    assert result.chunks and "arrange" not in result.cost_breakdown


def test_two_calls_need_the_luna_reranker():
    with pytest.raises(ValueError, match="needs the Luna"):
        dataclasses.replace(PIPELINES["hyde_cohere"], two_calls=arrange.ArrangeConfig())
