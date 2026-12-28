"""Named passages (Experiment 017): what joins the ranking, and that a search never needs them."""
import asyncio
import contextlib
import dataclasses
import json
import random
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest

from app.citations import Citation, CitationIndex, PassageRow
from app.config import settings
from app.rag.collection_scope import CollectionScope
from app.rag.constants import CANONICAL_COLLECTIONS
from app.rag.pipeline import _PRODUCTION_PIPELINE
from app.rag.pipelines import runner
from app.rag.pipelines.registry import PIPELINES
from app.rag.pipelines.trace import StageTrace
from app.rag.search_plan import resolve_search_plan
from app.rag.steps import arrange, named_passages, named_prompt
from app.rag.steps.llm_rerank.base import ScoreResult
from app.rag.steps.types import RankedChunk
from tests.runner_scenarios import healthy, listwise_raises
from theoeval.ports import fake_ports

PRODUCTION = PIPELINES[_PRODUCTION_PIPELINE]
WITHOUT = PIPELINES["hyde_cohere_luna_seats10t80_ftsminmatch_arranged"]
NINE = sorted(CANONICAL_COLLECTIONS)


def _row(n, verse, title="Romans", collection="bible", **kw):
    return PassageRow(f"{title}-{verse}", f"d{n}", collection, title, None, f"{title} 8:{verse}",
                      f"{title} 8", None, position=verse, **kw)


INDEX = CitationIndex.from_rows([_row(1, v) for v in range(1, 9)] + [
    PassageRow("rn-19", "d2", "papal", "Rerum Novarum", "Leo XIII", "Rerum Novarum §19", None, "§19",
               position=19, genre="encyclical", issuer="leo-xiii")])


def _names(*places):
    return json.dumps({"citations": [{"work": w, "locator": at, "author": ""} for w, at in places]})


# --- what was tested is what ships ---------------------------------------------------------


def test_the_prompt_and_settings_are_the_ones_experiment_017_tested():
    """A changed prompt or setting is a new method: test it, then change both."""
    from theoeval.more_ways import better, naming, prompts
    from theoeval.more_ways.rules import BETTER

    for collections in (NINE, NINE[:3], *([c] for c in NINE)):
        assert named_prompt.system(collections) == better.naming(collections)
        assert named_prompt.limits(len(collections)) == better.LIMITS[len(collections)]
    assert named_prompt.SCHEMA == prompts.NAME_SCHEMA
    how = naming.HOW[BETTER]
    assert (PRODUCTION.naming.model, PRODUCTION.naming.effort, named_passages.MAX_OUTPUT_TOKENS) == (
        how.model, how.reasoning, how.max_output_tokens)
    assert (named_passages.CLOSEST, named_passages.MOST_PASSAGES) == (naming.CLOSEST, better.MOST_PASSAGES)


def test_naming_is_the_only_change_to_production():
    assert dataclasses.replace(PRODUCTION, name=WITHOUT.name, naming=None) == WITHOUT
    with pytest.raises(ValueError, match="need two-call"):
        dataclasses.replace(PRODUCTION, two_calls=None)


def test_every_collection_is_described_and_every_number_of_them_has_limits():
    assert set(named_prompt.HOLDS) == set(CANONICAL_COLLECTIONS)
    assert [named_prompt.limits(n) for n in range(1, 10)] == [
        (8, 8), (4, 8), (4, 12), (4, 16), *[(4, 20)] * 5]


@pytest.mark.parametrize("bad", ["no", "[]", '{"citations": 1}', '{"citations": ["Romans"]}', "{}"])
def test_an_answer_of_another_shape_is_refused(bad):
    with pytest.raises(ValueError):
        named_prompt.read(bad)


# --- from names to places ------------------------------------------------------------------


def _places(named, collections=("bible", "papal"), scopes=()):
    cites = [Citation(n, w, at) for n, (w, at) in enumerate(named, 1)]
    return named_passages._places(cites, INDEX, collections, {s.collection: s for s in scopes})


def test_a_place_we_do_not_hold_is_skipped_and_each_collection_has_a_limit():
    verses = [("Romans", f"8:{v}") for v in range(1, 7)]
    assert _places([("No Such Book", "1"), *verses, ("Rerum Novarum", "19")]) == [
        *[(f"Romans-{v}",) for v in range(1, 5)], ("rn-19",)]
    assert _places([("Rerum Novarum", "19")], ["bible"]) == []


def test_a_range_too_wide_to_be_a_place_is_skipped_and_uses_up_no_limit(monkeypatch):
    monkeypatch.setattr(named_passages, "WIDEST_PLACE", 5)
    assert _places([("Romans", "8:1-8"), *[("Romans", f"8:{v}") for v in range(1, 5)]]) == [
        (f"Romans-{v}",) for v in range(1, 5)]


@pytest.mark.parametrize("excluded, kept", [
    ({"excluded_genres": {"encyclical"}}, False), ({"excluded_issuers": {"leo-xiii"}}, False),
    ({"excluded_documents": {"d2"}}, False), ({"excluded_genres": {"motu-proprio"}}, True),
])
def test_a_name_outside_what_the_reader_chose_is_left_out(excluded, kept):
    scope = CollectionScope("papal", **{k: frozenset(v) for k, v in excluded.items()})
    assert bool(_places([("Rerum Novarum", "19")], scopes=[scope])) is kept
    assert _places([("Romans", "8:1")], scopes=[scope]) == [("Romans-1",)]


async def test_a_wide_place_gives_its_closest_passages(monkeypatch):
    points = [SimpleNamespace(id="far", vector=[0.0, 5.0]), SimpleNamespace(id="near", vector=[2.0, 0.1])]
    client = SimpleNamespace(retrieve=AsyncMock(return_value=points))
    monkeypatch.setattr(named_passages, "get_qdrant_client", lambda: client)
    assert await named_passages._closest(["far", "near"], [1.0, 0.0]) == ["near", "far"]


# --- through the runner --------------------------------------------------------------------


def _passage(pid, collection="bible"):
    return RankedChunk(chunk_id=pid, content=f"text of {pid}", reference=pid, collection=collection,
                       document_id=pid, document_title="Romans", author=None, reranker_score=0.0,
                       include=True, score_source=named_passages.SCORE_SOURCE)


async def _rates_all(provider, system, user, max_tokens, schema):
    cards = user.split("Passages:\n", 1)[1].splitlines()
    return ScoreResult(json.dumps({"results": [
        {"position": n, "score": 0.9} for n in range(len(cards))]}), 100, 10)


async def _search(namer, *, script=None, quota=None, config=PRODUCTION, index=INDEX, trace=None):
    """Production on the fakes. `namer` answers the naming call; the second call shows every card."""
    seen = SimpleNamespace(rated=[], named=0)

    async def name(provider, system, user, max_tokens, schema):
        seen.named += 1
        return await namer() if callable(namer) else ScoreResult(namer, 1000, 100)

    async def second(provider, system, user, max_tokens, schema):
        cards = user.split("Passages:\n", 1)[1].splitlines()
        return ScoreResult(json.dumps({"positions": list(range(min(20, len(cards))))}), 100, 10)

    async def closest(ids, vector):
        return sorted(ids, reverse=True)

    async def passages(ids):
        return [_passage(i) for i in ids]

    real = named_passages.Names.join

    async def join(self, pool):
        got = await real(self, pool)
        seen.rated = [c.chunk_id for c in got if c.chunk_id not in {x.chunk_id for x in pool}]
        return got

    plan = resolve_search_plan(["summa", "church-fathers", "bible"], quota)
    rated = patch("app.rag.steps.llm_rerank.listwise.call_provider", _rates_all)
    with (fake_ports(script or healthy()), contextlib.nullcontext() if script else rated, patch.object(arrange, "call_provider", second),
          patch.object(named_passages, "call_provider", name), patch.object(named_passages, "_index", index),
          patch.object(named_passages, "_closest", closest), patch.object(named_passages, "_passages", passages),
          patch.object(named_passages.Names, "join", join),
          patch.object(random, "shuffle", lambda cards: None)):
        result = await runner.run(config, "q", list(plan.collections), plan.quota, search_plan=plan, trace=trace)
    return result, seen


def _shown(result):
    return {c.chunk_id for c in result.chunks}


async def test_named_passages_are_rated_and_can_be_shown():
    trace = StageTrace()
    result, seen = await _search(_names(("Romans", "8:1-5"), ("Romans", "8:7")), trace=trace)
    # The closest of each place first, then the second and third closest of the wide one.
    assert seen.rated == ["Romans-5", "Romans-7", "Romans-4", "Romans-3"]
    assert _shown(result) & set(seen.rated)
    assert result.outcome == "success" and not result.recovery_events and result.cost_eligible
    assert result.cost_breakdown["named_passages"] == pytest.approx((1000 * 1.00 + 100 * 5.00) / 1e6)
    assert {"named_passages", "named_passages_wait"} <= {t.step for t in result.step_timings}
    assert not trace.errors
    (stage,) = trace.stage_named("named_passages")
    assert [d.passage_id for d in stage.decisions if d.decision == "added"] == seen.rated


async def _fails():
    raise ConnectionError("down")


async def _never():
    await asyncio.sleep(60)


async def _cut_off():
    return ScoreResult("", 1000, 2500, completion_error="cut off")


@pytest.mark.parametrize("namer, reason", [
    (_fails, "ConnectionError"), (_never, "TimeoutError"), (_cut_off, "ValueError"), ("not json", "JSONDecodeError"),
])
async def test_a_search_without_usable_names_is_todays_search(namer, reason, monkeypatch):
    monkeypatch.setattr(settings, "naming_wait_s", 0.05)
    result, seen = await _search(namer)
    today, _ = await _search("", config=WITHOUT)
    assert seen.rated == [] and _shown(result) == _shown(today)
    assert result.outcome == "success" and result.quality_eligible and not result.degradations
    (event,) = [e for e in result.recovery_events if e["stage"] == "named_passages"]
    assert (event["reason"], event["action"]) == (reason, "searched_without_names")


async def test_a_call_slow_to_stop_does_not_hold_the_search(monkeypatch):
    released = asyncio.Event()

    async def stubborn():
        try:
            await asyncio.sleep(60)
        finally:
            await released.wait()

    monkeypatch.setattr(settings, "naming_wait_s", 0.05)
    result, _ = await asyncio.wait_for(_search(stubborn), 5)
    assert result.chunks and named_passages._RUNNING
    released.set()
    for _ in range(5):
        await asyncio.sleep(0)
    assert not named_passages._RUNNING


async def test_before_the_table_has_loaded_nobody_is_asked():
    result, seen = await _search(_names(("Romans", "8:1")), index=None)
    assert seen.named == 0 and result.chunks
    assert [e["reason"] for e in result.recovery_events] == ["table_not_loaded"]


async def test_a_search_with_a_quota_names_nothing():
    result, seen = await _search(_names(("Romans", "8:1")), quota=3)
    assert seen.named == 0 and result.chunks and not result.recovery_events


async def test_when_the_rating_fails_unrated_names_are_not_shown():
    result, seen = await _search(_names(("Romans", "8:1")), script=listwise_raises())
    assert seen.rated == ["Romans-1"]
    assert result.chunks and not _shown(result) & set(seen.rated)


async def test_a_reader_who_leaves_stops_the_call():
    stopped = asyncio.Event()

    async def namer():
        try:
            await asyncio.sleep(60)
        finally:
            stopped.set()

    task = asyncio.create_task(_search(namer))
    while not task.done() and not any("Names._find" in repr(t) for t in asyncio.all_tasks()):
        await asyncio.sleep(0)
    for _ in range(20):
        await asyncio.sleep(0)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    for _ in range(5):
        await asyncio.sleep(0)
    assert stopped.is_set()


# --- the table -----------------------------------------------------------------------------


class _Pool:
    def __init__(self):
        self.changed, self.reads = 1, 0

    def acquire(self):
        return self

    async def __aenter__(self):
        return self

    async def __aexit__(self, *_):
        return None

    async def fetchval(self, sql):
        return self.changed

    def transaction(self, readonly):
        assert readonly
        return self

    async def cursor(self, sql):
        self.reads += 1
        self.left = 1
        return self

    async def fetch(self, n, timeout=None):
        self.left -= 1
        return [] if self.left < 0 else [{k: getattr(_row(1, 1), k) for k in (
            "passage_id", "document_id", "collection", "title", "author", "reference", "chapter_label",
            "unit_label", "position", "genre", "issuer")}]


async def test_the_table_is_read_again_only_after_the_library_changes(monkeypatch):
    pool = _Pool()
    monkeypatch.setattr(named_passages, "get_pool", lambda: pool)
    named_passages.forget()
    try:
        assert await named_passages.load() and named_passages.is_loaded()
        assert not await named_passages.load() and pool.reads == 1
        pool.changed = 2
        assert await named_passages.load() and pool.reads == 2
    finally:
        named_passages.forget()
