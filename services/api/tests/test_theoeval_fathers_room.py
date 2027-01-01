"""Experiment 020: what is left out of the search, how a list goes on, who gets a place, and the rule."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from theoeval.fathers_room.reach import continued, is_objection, passes, reading, seats
from theoeval.fathers_room.searches import CAP, policy, scored, seated
from theoeval.policy import PolicyRefused

pytestmark = pytest.mark.usefixtures("offline")


def test_only_the_summas_objections_are_left_out():
    assert is_objection("summa", "Objection 2")
    assert not is_objection("summa", "Reply to Objection 2")
    assert not is_objection("summa", "I answer that")
    assert not is_objection("summa", None)
    assert not is_objection("theologians", "Objection 2")


def test_saved_results_stay_first_and_the_gaps_are_filled():
    assert continued(["a", "x", "b"], ["b", "c", "x", "d", "e"], 4, {"x"}) == ["a", "b", "c", "d"]


def test_a_second_call_reads_on_from_where_the_first_stopped():
    docs = ["word " * 300] * 200
    one, two = reading(docs, "why?", 1), reading(docs, "why?", 2)
    assert two == [one[0], one[0]]
    assert reading(docs[:3], "why?", 2) == [3]


def test_places_go_to_the_best_over_the_cut_off_or_to_the_single_best():
    score = {"a": 0.9, "b": 0.5, "c": 0.31, "d": 0.2}
    assert seats("dcba", score, 2, 0.3) == ["a", "b"]
    assert seats("dcba", score, 9, 0.3) == ["a", "b", "c"]
    assert seats("d", score, 9, 0.3) == ["d"]


def test_step_two_needs_fifteen_more_exceptional_passages():
    assert passes(15) and not passes(14)


def _chunk(i: str, score: float):
    return SimpleNamespace(chunk_id=i, reranker_score=score)


def test_each_collection_keeps_its_own_number_of_places():
    many = [_chunk(f"p{n}", 0.9 - n / 100) for n in range(30)]
    pool = seated({"church-fathers": 22, "church-law": 4})({"church-fathers": many, "church-law": many, "papal": many, "bible": [_chunk("b", 0.2), _chunk("c", 0.1)], "summa": []})
    assert len(pool) == 22 + 4 + 10 + 1
    assert [c.reranker_score for c in pool] == sorted((c.reranker_score for c in pool), reverse=True)


async def test_saved_scores_order_what_cohere_read_and_nothing_else(monkeypatch):
    from app.rag.steps import rerank_cohere

    monkeypatch.setattr(rerank_cohere, "_as_ranked", lambda c, s: _chunk(c.chunk_id, s))
    got = await scored({"summa": ["a", "b"]}, {"summa": {"a": 0.4, "b": 0.8}})({"bible": [], "summa": [_chunk(i, 0) for i in "abc"]}, "q", 5, None)
    assert {c: [(x.chunk_id, x.reranker_score) for x in v] for c, v in got.items()} == {"summa": [("b", 0.8), ("a", 0.4)]}  # c was not read


def test_openai_spending_stops_at_carters_limit():
    with pytest.raises(PolicyRefused):
        policy(CAP + 1, "Carter", None)
