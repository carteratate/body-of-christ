"""Experiment 017: the approved prompts, the lookup, and the rules."""

from __future__ import annotations

import asyncio
import dataclasses
import json
from decimal import Decimal
from types import SimpleNamespace
from unittest import mock

import pytest

from app.citations import CitationIndex, PassageRow
from app.rag.constants import CANONICAL_COLLECTIONS
from app.rag.steps import citation_retrieval
from app.rag.steps.types import ChunkCandidate
from theoeval.more_ways import ANGLES, TODAY, better, naming, prompts, reach, rules
from theoeval.policy import PolicyRefused

pytestmark = pytest.mark.usefixtures("offline")

NINE = sorted(CANONICAL_COLLECTIONS)


def test_the_naming_prompt_is_the_approved_one_and_changes_only_where_it_should():
    p = prompts.naming(NINE)
    assert "Name up to 2 passages for each collection listed below" in p and "listed below." not in p.split("How to cite")[1]
    assert p.endswith('Answer with JSON only: {"citations": [{"work": "...", "locator": "...", "author": "..."}]}')
    assert "up to 4 " in prompts.naming(NINE[:3]) and "up to 8 " in prompts.naming(NINE[:1])
    assert prompts.naming(NINE, "WORKS").replace("WORKS\n\n", "") == p


def test_answers_are_read_and_a_bad_one_refused():
    (c,) = prompts.read_names('{"citations": [{"work": "Romans", "locator": "8:28", "author": ""}, {"work": " ", "locator": "1", "author": ""}]}')
    assert (c.work, c.locator, c.author) == ("Romans", "8:28", None)
    assert prompts.read_angles('{"searches": ["a", "b", "c"]}') == ["a", "b", "c"]
    with pytest.raises(ValueError):
        prompts.read_angles('{"searches": ["a", "b", ""]}')


def _index():
    return CitationIndex.from_rows([PassageRow(f"r{v}", "d1", "bible", "Romans", None, f"Romans 8:{v}", "Romans 8", None, position=v) for v in range(1, 9)])


async def test_a_wide_place_keeps_its_three_closest_and_an_unknown_one_is_dropped():
    async def close(ids):
        return {i: float(i[1:]) for i in ids}

    names = prompts.read_names('{"citations": [{"work": "Romans", "locator": "8:1-6", "author": ""}, {"work": "No Such Book", "locator": "1", "author": ""},'
                               ' {"work": "Romans", "locator": "8:6", "author": ""}, {"work": "Romans", "locator": "8:7", "author": ""}]}')
    rows, kept = await naming.look_up(names, _index(), NINE, close)
    assert kept == {"bible": ["r6", "r5", "r4"]}  # the second place repeats one, the third is over two
    assert [bool(r["kept"]) for r in rows] == [True, False, True, False] and rows[3]["outcome"] == "over the number asked for"


Q = [f"q{i}" for i in range(30)]


def _found(memory, listed, terra):
    return {o: {q: (n if i < 10 else 0) for i, q in enumerate(Q)} for o, n in zip(rules.OPTIONS, (memory, listed, terra), strict=True)}


def test_the_cheapest_namer_stands_unless_a_dearer_one_clearly_finds_more():
    assert rules.namer(_found(1, 1, 1))["namer"] == rules.MEMORY
    assert rules.namer(_found(1, 2, 2))["namer"] == rules.LISTED
    assert rules.namer(_found(1, 1, 2))["namer"] == rules.TERRA
    few = _found(1, 1, 1)
    few[rules.TERRA] |= {"q20": 1, "q21": 1, "q22": 1}  # three alone may be luck
    assert rules.namer(few)["namer"] == rules.MEMORY


def test_an_idea_moves_on_only_with_a_gain_beyond_luck_and_no_loss():
    assert rules.moves_on([1] * 5 + [0] * 25, [0] * 30)["moves on"]
    assert not rules.moves_on([1] * 4 + [0] * 26, [0] * 30)["moves on"]
    assert not rules.moves_on([1] * 5 + [0] * 25, [-1] + [0] * 29)["moves on"]


def test_an_idea_is_recommended_when_the_judge_leans_to_it_and_points_do_not_drop():
    flat = {q: 1.0 if i % 2 else -1.0 for i, q in enumerate(Q)}
    fam = {q: q for q in Q}
    won = {q: ANGLES if i < 8 else "tie" for i, q in enumerate(Q)}
    assert rules.recommend(won, flat, fam, ANGLES, TODAY)["recommend"]
    assert not rules.recommend(won, {q: -1.0 for q in Q}, fam, ANGLES, TODAY)["recommend"]
    assert not rules.recommend({q: TODAY if i < 8 else "tie" for i, q in enumerate(Q)}, flat, fam, ANGLES, TODAY)["recommend"]


def _c(i, score=0.0, col="bible"):
    return ChunkCandidate(chunk_id=i, content=f"text {i}", reference=i, collection=col, document_id="d", document_title="D", author=None, rrf_score=score, position=1)


def test_named_passages_lead_and_push_out_as_many_from_the_end(monkeypatch):
    base = {"bible": [_c(str(n)) for n in range(10)], "summa": [_c("s", col="summa")]}
    monkeypatch.setattr("app.rag.steps.budget.cohere_pool", lambda sizes, q: min(6, len(sizes)))
    out = reach.lead(base, {"bible": [_c("new"), _c("3")]}, "q")
    assert [c.chunk_id for c in out["bible"]] == ["new", "3", "0", "1", "2", "4"]  # six read before, six now: 5 left
    assert out["summa"] == base["summa"]


def test_the_angles_are_one_more_vote_and_no_angles_is_todays_merge():
    have = {i: _c(i) for i in "abcxyz"}
    lists = {"bible/query": [["a", 0.9], ["b", 0.8]], "bible/hyde": [["b", 0.9], ["c", 0.8]]}
    plain = reach.merge(lists, {}, have, {}, 5)["bible"]
    assert reach.same_merge(plain, ["b", "a", "c"]) and not reach.same_merge(plain, ["c", "a", "b"]) and not reach.same_merge(plain, ["b", "a"])
    angles = {f"bible/angle_{n}": [["x", 0.7], ["a", 0.6]] for n in range(3)}
    more = {c.chunk_id: c.rrf_score for c in reach.merge(lists, {}, have, angles, 5)["bible"]}
    assert more["x"] == pytest.approx(1 / 21)  # found by all three angles, still one vote
    assert more["a"] == pytest.approx(1 / 21 + 1 / 22)


def test_equal_scores_keep_todays_order():
    got = reach.ties_as_today([_c("a", 0.5), _c("b", 0.5), _c("n", 0.5), _c("z", 0.9)], ["b", "a"])
    assert [c.chunk_id for c in got] == ["z", "b", "a", "n"]


async def test_the_reranker_is_asked_only_about_a_list_that_changed():
    from app.rag.steps import rerank_cohere
    from theoeval.hashing import sha256
    from theoeval.rerank_ab.live import Seen
    from app.rag.steps.rerank_docs import cohere_document

    same, other, asked = [_c("a"), _c("b")], [_c("c", col="summa")], []

    async def retry(**kw):
        asked.append(kw["documents"])
        return SimpleNamespace(results=[SimpleNamespace(index=0, relevance_score=0.4)], meta=SimpleNamespace(billed_units=SimpleNamespace(search_units=1)))

    known = {sha256(json.dumps(["q", *map(cohere_document, same)], ensure_ascii=False)): [0.2, 0.9]}
    seen = Seen()
    with mock.patch.object(rerank_cohere, "_rerank_with_retry", retry), reach.only_what_changed(known, seen, None):
        got = [await rerank_cohere._rerank_one_collection(c[0].collection, c, "q", mock.MagicMock(), asyncio.Semaphore(1)) for c in (same, other)]
    assert [(c.chunk_id, c.reranker_score) for c in got[0]] == [("b", 0.9), ("a", 0.2)] and got[1][0].reranker_score == 0.4
    assert len(asked) == 1 and [bool(c.get("saved")) for c in seen.cohere] == [True, False]


async def test_buying_refuses_more_than_the_limit(tmp_path):
    with pytest.raises(PolicyRefused):
        await reach.buy(ANGLES, [], whole=False, namer=None, cap_usd=Decimal("7.01"), authorized_by="test", home=tmp_path)


async def test_named_passages_go_past_the_reranker_and_nothing_else_changes(monkeypatch):
    from app.rag.pipelines import runner
    from app.rag.steps.llm_rerank import listwise

    base = [_c("a"), _c("b")]
    read = []

    async def run(**kw):
        pool = [dataclasses.replace(citation_retrieval._ranked(c), score_source="cohere", reranker_score=0.9) for c in kw["retrieved"].merged["bible"]]
        await listwise.rerank_pool(pool, "q", None, None)
        return SimpleNamespace(chunks=pool, degradations=[], step_timings=[])

    async def ranked(pool, *a, **kw):
        read.extend(c.chunk_id for c in pool)
        return pool

    monkeypatch.setattr(runner, "run", run)
    monkeypatch.setattr(listwise, "rerank_pool", ranked)
    got = await reach.rank("q", ["bible"], {"bible": base}, {}, None, True, [_c("b"), _c("new")])
    assert read == ["a", "b", "new"] and [c["chunk_id"] for c in got["pool"]] == read


def test_at_most_thirty_named_passages_each_places_closest_first(monkeypatch):
    rows = [{"kept": [f"{n}a", f"{n}b", f"{n}c"]} for n in range(20)]
    monkeypatch.setattr(naming, "saved", lambda k, h=None, second=False: {"options": {rules.BETTER: {"citations": rows}}} if second else None)
    assert reach.go_straight("q") == [f"{n}a" for n in range(20)] + [f"{n}b" for n in range(10)]


def test_the_second_prompt_describes_only_what_is_searched_and_sets_the_limits():
    nine = better.naming(NINE)
    assert set(better.HOLDS) == set(NINE) and all(t in nine for t in better.HOLDS.values())
    assert "up to 4 from any one collection and no more than 20 in all" in nine and "{" not in nine.split("Answer with JSON")[0]
    three, one = better.naming(["bible", "summa", "papal"]), better.naming(["summa"])
    assert "no more than 12 in all" in three and "Councils:" not in three
    assert "up to 8. Name fewer" in one and "Bible:" not in one


async def test_the_second_prompts_total_is_held_too():
    async def close(ids):
        return {i: float(i[1:]) for i in ids}

    names = prompts.read_names(json.dumps({"citations": [{"work": "Romans", "locator": f"8:{v}", "author": ""} for v in range(1, 6)]}))
    _, kept = await naming.look_up(names, _index(), NINE, close, (4, 3))
    assert kept == {"bible": ["r1", "r2", "r3"]}
