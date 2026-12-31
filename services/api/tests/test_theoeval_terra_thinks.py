"""Experiments 021 and 022: one thing differs from the live site, and spending stops at Carter's limit."""

from __future__ import annotations

import dataclasses

import pytest

from theoeval.fathers_room.lists import FATHERS_ROOM
from theoeval.fathers_room.searches import replayed
from theoeval.more_ways import reach as exp017
from theoeval.policy import PolicyRefused
from theoeval.fuller_lists import NOW, WAS, FULLER_LISTS, fuller
from theoeval.fuller_lists.checks import NARROW, PADDED
from theoeval.terra_thinks import searches

pytestmark = pytest.mark.usefixtures("offline")


def test_only_the_second_calls_reasoning_differs_from_the_site():
    live, new = exp017._config(), searches.thinking()
    assert (live.two_calls.effort, new.two_calls.effort) == ("low", "medium")
    assert dataclasses.replace(new, two_calls=dataclasses.replace(new.two_calls, effort="low")) == live


def test_the_first_answer_is_replayed_and_the_second_is_asked():
    from app.rag.steps import arrange
    from app.rag.steps.llm_rerank import listwise

    first, second = listwise.call_provider, arrange.call_provider
    call = {"model": "m", "system": "", "user": "", "text": "", "error": None}
    with replayed({"card_orders": [["a"], ["a"]], "calls": [call, call]}, calls=1):
        assert listwise.call_provider is not first and arrange.call_provider is second
        assert arrange.random is not listwise.random


@pytest.mark.parametrize("trial", [searches.TERRA_THINKS, FULLER_LISTS, NARROW])
async def test_spending_stops_at_carters_limit(trial):
    with pytest.raises(PolicyRefused):
        await searches.buy(trial, cap_usd=trial.cap + 1, authorized_by="Carter")


def test_the_experiments_keep_their_lists_apart():
    arms = [a for c in (FATHERS_ROOM, searches.TERRA_THINKS.compared, FULLER_LISTS.compared, NARROW.compared, PADDED) for a in c.arms.values()]
    assert len(set(arms)) == 10


def test_fuller_lists_change_one_sentence_of_the_instructions():
    from app.rag.steps import arrange

    live = arrange.arrange_prompt([])
    with fuller():
        new = arrange.arrange_prompt([])
    assert live.count(WAS) == 1 and new == live.replace(WAS, NOW) and arrange.arrange_prompt([]) == live


def test_padding_adds_the_two_best_rated_left_out_passages_at_the_end(monkeypatch):
    from theoeval.fathers_room import reach
    from theoeval.fuller_lists import checks

    pool = [{"chunk_id": i} for i in "abcd"]
    monkeypatch.setattr(reach, "today", lambda key, home=None: {"pool": pool, "shown": [pool[1]]})
    monkeypatch.setattr(checks, "left_out", lambda key, home=None: ("d", "a", "c"))
    assert [c["chunk_id"] for c in checks.padded("q")["shown"]] == ["b", "d", "a"]
