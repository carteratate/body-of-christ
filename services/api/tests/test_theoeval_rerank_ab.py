"""Experiment 013: production's own code on made-up reranker scores, the spending limits, and the rule."""
from __future__ import annotations

from decimal import Decimal

import pytest

from app.rag.pipelines import runner
from app.rag.steps.rerank_docs import cohere_document
from app.rag.steps.types import ChunkCandidate
from theoeval.live import CallBudget, PaidSession, _metered_transport
from theoeval.policy import BudgetExhausted, PolicyRefused, SpendPolicy
from theoeval.rerank_ab import live, proof
from theoeval.rerank_ab.compare import decide
from theoeval.rerank_ab.sheet import differences, sheet

pytestmark = pytest.mark.usefixtures("offline")


def _capture(**collections: int) -> runner.Retrieved:
    merged = {c: [ChunkCandidate(chunk_id=f"{c}-{i}", content=f"⟦{c}-{i}⟧ text", collection=c, document_id=f"doc-{c}-{i}", document_title=f"Work {i}", author="A",
                                 reference=None, anchor=None, chapter_key=None, position=None, rrf_score=1.0 - i / 200) for i in range(n)] for c, n in collections.items()}
    return runner.Retrieved(merged=merged, pre_enrichment=merged, timings=[], degradation_events=[], recovery_events=[], cost_breakdown={})


async def _search(score, session=None, **collections: int):
    capture = _capture(**collections)
    of = {cohere_document(c): score(c.collection, i) for cs in capture.merged.values() for i, c in enumerate(cs)}
    with proof.made_up("test", of.__getitem__):
        return await live.run_search("a question", list(collections), capture, session)


def _kept(got, collection):
    return [int(i.rsplit("-", 1)[1]) for i in got["seats"][collection]["kept"]]


async def test_passages_under_the_cut_off_are_dropped_and_one_exactly_on_it_stays():
    got = await _search(lambda c, i: {0: 0.5, 1: 0.0199, 2: 0.02, 3: 0.03}.get(i, 0.001), papal=30)
    assert _kept(got, "papal") == [0, 3, 2]
    assert not proof.problems(got) and not got["degradations"]


async def test_no_collection_ever_gets_more_than_its_places():
    for n, places in ((1, 25), (3, 25), (6, 13), (9, 10)):
        cols = ["papal", "councils", "church-fathers", "theologians", "church-law", "catechism", "summa", "roman-curia", "bible"][:n]
        got = await _search(lambda c, i: 0.9 - i / 1000, **dict.fromkeys(cols, 60))
        assert {len(s["kept"]) for s in got["seats"].values()} == {places}
        assert _kept(got, "papal") == list(range(places))
        assert all(c["documents"] == 60 for c in got["cohere"])  # it still read every candidate
        assert not proof.problems(got)


async def test_a_collection_wholly_under_the_cut_off_still_sends_its_best():
    got = await _search(lambda c, i: 0.8 if c == "papal" else 0.019 if i == 7 else 0.0, papal=20, councils=20)
    assert _kept(got, "councils") == [7] and len(got["pool"]) == 21
    assert not proof.problems(got)


async def test_the_proof_notices_a_search_that_is_not_the_live_sites():
    got = await _search(lambda c, i: 0.9 - i / 1000, papal=40)
    got["seats"]["papal"]["kept"].pop()
    assert any("passed on 24" in p for p in proof.problems(got))
    got = await _search(lambda c, i: 0.9 - i / 1000, papal=40)
    got["cohere"][0]["model"] = "rerank-v4.0-pro"
    assert any("asked otherwise" in p for p in proof.problems(got))


async def test_the_live_search_uses_no_amount_and_two_calls():
    got = await _search(lambda c, i: 0.9 - i / 1000, papal=40)
    assert [(c["model"], c["reasoning"], c["max_output_tokens"]) for c in got["calls"]] == [("gpt-6-luna", "none", 8192), ("gpt-6.1-terra", "low", 8192)]
    assert got["contract"].startswith("two-calls") and 1 <= len(got["shown"]) <= 20


async def test_each_reranker_call_is_matched_to_its_own_collection():
    got = await _search(lambda c, i: {"papal": 0.9, "councils": 0.6, "bible": 0.3}[c] - i / 1000, papal=30, councils=30, bible=30)
    assert {c["collection"]: c["scores"][0] for c in got["cohere"]} == {"papal": 0.9, "councils": 0.6, "bible": 0.3}


async def test_every_paid_call_is_held_first_and_a_cap_stops_the_search():
    session = PaidSession(SpendPolicy("paid", Decimal("1"), "test"))
    session.begin("s", CallBudget(requests={"cohere": 3, "listwise": 3}))
    with _metered_transport():
        await _search(lambda c, i: 0.9, session, papal=20, councils=20)
    assert [s.stage for s in session.spans] == ["cohere", "cohere", "listwise", "listwise"]
    assert session.exhausted is None and 0 < session.spent < Decimal("0.01")
    poor = PaidSession(SpendPolicy("paid", Decimal("0.0001"), "test"))
    poor.begin("s", CallBudget(requests={"cohere": 3, "listwise": 3}))
    with _metered_transport():
        await _search(lambda c, i: 0.9, poor, papal=20)
    assert isinstance(poor.exhausted, BudgetExhausted)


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
    assert one["reranker"] == "rerank-v5.0-pro" and one["places"] == {1: 25, 3: 25, 9: 10}
    assert differences(one, {**one, "reranker": "x"}) == {"reranker": ("rerank-v5.0-pro", "x")}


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
