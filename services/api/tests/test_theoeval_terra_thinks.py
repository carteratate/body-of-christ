"""Experiment 021: one setting differs from the live site, and spending stops at Carter's limit."""

from __future__ import annotations

import dataclasses

import pytest

from theoeval.fathers_room.lists import FATHERS_ROOM
from theoeval.fathers_room.searches import replayed
from theoeval.more_ways import reach as exp017
from theoeval.policy import PolicyRefused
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


async def test_spending_stops_at_carters_limit():
    with pytest.raises(PolicyRefused):
        await searches.buy(cap_usd=searches.CAP + 1, authorized_by="Carter")


def test_the_two_experiments_keep_their_lists_apart():
    assert not set(FATHERS_ROOM.arms.values()) & set(searches.COMPARED.arms.values())
