"""Experiment 013: the spending limit, the searches, and the rule. Its live side needs the code of 4ec4cb75."""
from __future__ import annotations

from decimal import Decimal

import pytest

from theoeval.policy import PolicyRefused
from theoeval.rerank_ab import live
from theoeval.rerank_ab.compare import decide
from theoeval.rerank_ab.sheet import differences, sheet

pytestmark = pytest.mark.usefixtures("offline")


async def test_the_live_side_refuses_a_site_that_is_not_on_rerank_5_pro(tmp_path):
    """The site went back to Rerank 4 Pro on 27 Dec 2026, so today's code no longer makes this experiment's new lists."""
    with pytest.raises(PolicyRefused, match="4ec4cb75"):
        await live.buy(cap_usd=Decimal("1"), authorized_by="test", home=tmp_path)
    with pytest.raises(PolicyRefused, match="4ec4cb75"):
        await live.run_search("a question", ["papal"], None)


async def test_buying_refuses_more_than_the_limit(tmp_path):
    with pytest.raises(PolicyRefused, match="4"):
        await live.buy(cap_usd=Decimal("4.01"), authorized_by="test", home=tmp_path)


def test_the_searches_are_experiment_012s_75_and_none_is_held_out():
    every = live.searches()
    assert len(every) == 75 and sorted(live.in_order()) == sorted(every)
    assert sum(k.endswith(".narrow") for k in every) == 30


def test_two_sheets_of_one_code_do_not_differ_and_a_change_is_named():
    one = sheet()
    assert not differences(one, sheet())
    assert differences(one, {**one, "reranker": "x"}) == {"reranker": (one["reranker"], "x")}


# --- the rule ---------------------------------------------------------------------------------

Q = [f"q{i}" for i in range(20)]
FAMILY = {q: q for q in Q}


def _points(mean: float) -> dict[str, float]:
    return {q: mean + (1 if i % 2 else -1) for i, q in enumerate(Q)}


def test_the_rule_goes_back_when_the_new_lists_clearly_lose():
    got = decide({q: "today" if i < 14 else "new" if i < 16 else "tie" for i, q in enumerate(Q)}, _points(0), FAMILY)
    assert got["verdict"] == "go back to Rerank 4 Pro" and got["lean"] < 0 and got["chance"] < 0.05


def test_the_rule_goes_back_on_points_alone():
    assert decide(dict.fromkeys(Q, "tie"), _points(-2), FAMILY)["verdict"] == "go back to Rerank 4 Pro"


def test_otherwise_it_keeps_the_new_reranker_even_when_that_wins():
    for results in (dict.fromkeys(Q, "tie"), {q: "today" if i < 6 else "new" if i < 10 else "tie" for i, q in enumerate(Q)}, dict.fromkeys(Q, "new")):
        assert decide(results, _points(0), FAMILY)["verdict"] == "keep Rerank 5 Pro"


def test_a_questions_two_searches_count_as_one():
    got = decide({"q0": "new", "q0.narrow": "today", "q1": "today"}, _points(0), FAMILY)
    assert got["questions"] == 2 and got["lean"] == -0.5
