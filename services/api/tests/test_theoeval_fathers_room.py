"""Experiment 020: what is left out of the search, how a list goes on, who gets a place, and the rule."""

from __future__ import annotations

import pytest

from theoeval.fathers_room.reach import continued, is_objection, passes, reading, seats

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
