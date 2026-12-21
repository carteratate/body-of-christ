"""#728 PR B: citation arms through the live runner, on stand-ins only.

eval2a's proposer (``FakeProposer``) and resolver answer through ``theoeval.citation_source``;
the proposer's call is reserved and settled like any paid call, shared across arms through
the stage cache, and each search writes the Citations view's ``CitationSummary``.
"""
from __future__ import annotations

import dataclasses
import json

import pytest

from app.citations import CitationIndex, PassageRow
from app.rag.steps.citation_retrieval import CitationConfig
from app.rag.steps.cost_tracker import CostTracker
from tests.test_citations import ROWS
from tests.test_theoeval_live import AUTHORIZER, CORPUS, full_access, no_clients, script
from theoeval import live
from theoeval.artifacts import read_jsonl
from theoeval.citation_source import CitationSetup, ProposerCitationSource, proposal_to_json
from theoeval.citation_view import CitationSummary
from theoeval.policy import PolicyRefused
from theoeval.ports import FakePassage, PortScript, fake_ports
from theoeval.proposer import FakeProposer, Proposer
from theoeval.records import ArmConfig, Attempt, ProviderSpan
from theoeval.suites.cache import StageCache
from theoeval.suites.plan import build_plan, registry_pipeline
from theoeval.suites.suite import load_suite

SUMMA = {"work": "Summa Theologiae", "locator": "II-II, q. 83, a. 2, co.", "author": "Thomas Aquinas"}
MISSING = {"work": "A Treatise Nobody Wrote", "locator": "4"}
SUMMA_IDS = {"st-ii-ii-83-2-2"}


def _arm(name: str) -> ArmConfig:
    c = registry_pipeline(name)
    assert c is not None
    return ArmConfig(arm_id=name, label=name, hyde=c.retrieval.hyde, dedicated_rerank=c.rerank.use_cohere,
                     listwise_rerank=c.rerank.llm_provider is not None, pipeline=name)


@pytest.fixture(autouse=True)
def no_fsync(monkeypatch):
    import os

    monkeypatch.setattr(os, "fsync", lambda fd: None)


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    import socket

    def refuse(*_a, **_k):
        raise AssertionError("these tests must not touch the network")

    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket, "getaddrinfo", refuse)
    monkeypatch.setattr(socket, "create_connection", refuse)


@pytest.fixture()
def home(tmp_path):
    return tmp_path / "home"


def make_plan(arms=("fastlane_111", "cite_rrf", "cite_alone_none"), n_cases=2, repetitions=1):
    suite = load_suite("smoke-10")
    suite = dataclasses.replace(suite, cases=suite.cases[:n_cases])
    return build_plan(suite, "fresh-visitor", [_arm(a) for a in arms], corpus=CORPUS, repetitions=repetitions)


def questions(plan) -> list[str]:
    from theoeval.live import _questions
    every = _questions(plan)
    return sorted({every[i.case_id] for i in plan.items})


def corpus_script() -> PortScript:
    """The live tests' corpus plus eval2a's resolver rows, so cited passages are visible."""
    base = script()
    extra = [FakePassage(r.passage_id, r.collection, r.document_id, r.title, f"text {r.passage_id}",
                         reference=r.reference, author=r.author, position=r.position) for r in ROWS]
    cohere = {col: dict(scores) for col, scores in base.cohere.items()}
    for r in ROWS:
        cohere.setdefault(r.collection, {})[r.passage_id] = 0.95  # a cited passage ranks well
    listwise = {**base.listwise, **{r.passage_id: 0.9 for r in ROWS}}
    return PortScript.of([*base.passages.values(), *extra], vector=base.vector, fts=base.fts,
                         cohere=cohere, listwise=listwise, hyde=base.hyde)


def setup_for(answers: dict, rows=ROWS, passages=None) -> tuple[CitationSetup, FakeProposer]:
    port = FakeProposer(answers)
    by_id = passages or corpus_script().passages
    setup = CitationSetup(Proposer(port, CitationIndex.from_rows(rows)),
                          rows=lambda ids: {i: by_id[i].vector_row() for i in ids if i in by_id})
    return setup, port


def run(plan, home, setup, *, run_id="cite", cap="500", **kw):
    with fake_ports(corpus_script()) as ports:
        rd = live.run_live(plan, cap_usd=cap, authorized_by=AUTHORIZER, run_id=run_id, home=home,
                           cache=StageCache(home), access=full_access, providers=no_clients,
                           citations=setup, **kw)
    return rd, ports


def summaries(rd) -> list[CitationSummary]:
    return read_jsonl(rd.path / "citation_summaries.jsonl", CitationSummary).records


# --- refusals -------------------------------------------------------------------------------


def test_a_citation_arm_without_a_setup_refuses_before_anything_is_written(home):
    with fake_ports(corpus_script()) as ports, pytest.raises(PolicyRefused, match="citation setup"):
        live.run_live(make_plan(), cap_usd="500", authorized_by=AUTHORIZER, run_id="r", home=home,
                      access=full_access, providers=no_clients)
    assert ports.calls == []
    assert not (home / "runs" / "r").exists()


def test_without_a_setup_the_proposer_is_unpriced_and_the_approval_refuses():
    sheet = live.approval(make_plan(), cap_usd="500")
    assert not sheet["can_start"] and "citation proposer" in sheet["refusals"][0]


def test_with_a_setup_the_proposer_has_its_own_worst_case_in_the_approval():
    setup, _ = setup_for({})
    plan = make_plan()
    sheet = live.approval(plan, cap_usd="500", citations=setup)
    assert sheet["can_start"], sheet["refusals"]
    stage = next(s for s in sheet["forecast"]["stages"] if s["stage"] == "citations")
    cited = [i for i in plan.items if i.arm_id.startswith("cite_")]
    assert stage["requests_max"] == len(cited) and stage["model"] == "gpt-5.6-luna"
    assert stage["worst_usd"] > stage["expected_usd"] > 0
    item = cited[0]
    budget = live.item_budget(plan, item, cached_keys=frozenset(), citations=setup)
    assert budget.citations > 0 and budget.total >= budget.citations


# --- the run ---------------------------------------------------------------------------------


def test_citation_arms_run_and_share_one_proposal_per_question(home):
    plan = make_plan()
    setup, port = setup_for({q: [SUMMA, MISSING] for q in questions(make_plan())})
    rd, _ = run(plan, home, setup)
    attempts = [a for a in rd.iter(Attempt) if a.finished_at]
    assert {a.completion for a in attempts} <= {"completed", "degraded"}, [a.reason for a in attempts]
    # One proposer call per question, however many citation arms asked it.
    assert len(port.calls) == len(questions(plan))
    spans = [s for s in rd.iter(ProviderSpan) if s.stage == "citations"]
    paid, copies = [s for s in spans if not s.cache_hit], [s for s in spans if s.cache_hit]
    assert len(paid) == len(questions(plan)) and len(copies) == len(questions(plan))
    assert all(s.cost_usd and s.cost_usd > 0 and s.model == "gpt-5.6-luna" for s in paid)
    assert all(s.cost_usd == 0 and s.parent_span_id in {p.span_id for p in paid} for s in copies)
    # Every citation arm's search wrote its lifecycle for the Citations view.
    sums = summaries(rd)
    cited = {a.attempt_id for a in attempts if a.arm_id.startswith("cite_")}
    assert {s.attempt_id for s in sums} == cited
    for s in sums:
        outcomes = [c["outcome"] for c in s.lifecycle]
        assert outcomes[0] == "resolved" and outcomes[1] != "resolved"
        assert {p["id"] for p in s.lifecycle[0]["passages"]} == SUMMA_IDS
        assert s.fallback["admitted"] == 1 and s.proposal["model"] == "gpt-5.6-luna"
        assert s.proposal["error"] is None


def test_configuration_one_shows_only_the_cited_passage(home):
    plan = make_plan(arms=("cite_alone_none",), n_cases=1)
    setup, _ = setup_for({q: [SUMMA] for q in questions(plan)})
    rd, ports = run(plan, home, setup)
    a = next(a for a in rd.iter(Attempt) if a.finished_at)
    assert a.completion in ("completed", "degraded")
    assert ports.count("vector") == 0 and ports.count("embed") == 0  # nothing retrieved
    from theoeval.records import StageEvent
    kept = {e.passage_id for e in rd.iter(StageEvent) if e.stage == "citations" and e.decision == "kept"}
    assert kept == SUMMA_IDS


def test_a_repetition_draws_its_own_proposal(home):
    plan = make_plan(arms=("cite_rrf",), n_cases=1, repetitions=2)
    setup, port = setup_for({q: [SUMMA] for q in questions(plan)})
    run(plan, home, setup)
    assert len(port.calls) == 2


def test_a_second_run_reuses_the_proposals_and_pays_nothing_for_them(home):
    plan = make_plan(arms=("cite_rrf",), n_cases=1)
    setup, port = setup_for({q: [SUMMA] for q in questions(plan)})
    run(plan, home, setup, run_id="first")
    rd, _ = run(plan, home, setup, run_id="second")
    assert len(port.calls) == 1
    spans = [s for s in rd.iter(ProviderSpan) if s.stage == "citations"]
    assert spans and all(s.cache_hit and s.parent_span_id.startswith("first/") for s in spans)


def test_a_failed_proposer_call_costs_its_reservation_is_not_cached_and_the_search_goes_on(home):
    plan = make_plan(arms=("cite_rrf",), n_cases=1)
    setup, port = setup_for({})  # NotScripted: the port's call fails
    rd, _ = run(plan, home, setup, run_id="first")
    a = next(a for a in rd.iter(Attempt) if a.finished_at)
    assert a.completion in ("completed", "degraded")  # 2a falls back to production's candidates
    span = next(s for s in rd.iter(ProviderSpan) if s.stage == "citations")
    assert not span.usage_known and span.cost_usd and span.cost_usd > 0  # the whole reservation
    (s,) = summaries(rd)
    assert s.proposal["error"].startswith("the call failed") and s.fallback["zero_citations"]
    run(plan, home, setup, run_id="second")
    assert len(port.calls) == 2  # asked again: a failure is never shared


def test_an_unreadable_answer_is_that_draws_answer_and_is_shared(home):
    plan = make_plan(arms=("cite_rrf", "cite_cohere_sub"), n_cases=1)
    setup, port = setup_for({q: "not json at all" for q in questions(plan)})
    rd, _ = run(plan, home, setup)
    assert len(port.calls) == 1
    assert all(s.proposal["error"] == "no JSON object in the answer" for s in summaries(rd))


def test_a_damaged_cached_proposal_is_bought_again(home):
    plan = make_plan(arms=("cite_rrf",), n_cases=1)
    setup, port = setup_for({q: [SUMMA] for q in questions(plan)})
    run(plan, home, setup, run_id="first")
    for f in (home / "cache").rglob("*.json"):
        entry = json.loads(f.read_text("utf-8"))
        if entry.get("stage") == "proposal":
            entry["value"]["proposal"] = {"nonsense": True}
            f.write_text(json.dumps(entry, sort_keys=True) + "\n", "utf-8")
    rd, _ = run(plan, home, setup, run_id="second")
    assert len(port.calls) == 2
    assert all(a.completion in ("completed", "degraded") for a in rd.iter(Attempt) if a.finished_at)


# --- the adapter ------------------------------------------------------------------------------


def _scoped(scope_fields_known: bool) -> list[PassageRow]:
    return [dataclasses.replace(r, genre="treatise", issuer=None, scope_fields_known=scope_fields_known)
            if r.passage_id in SUMMA_IDS else r for r in ROWS]


@pytest.mark.parametrize("known", [True, False])
async def test_genre_and_issuer_reach_the_row_only_when_the_index_knows_them(known):
    setup, _ = setup_for({"q": [SUMMA]}, rows=_scoped(known))
    found = await ProposerCitationSource(setup).retrieve(
        "q", collections=["summa"], config=CitationConfig(mode="rrf"), cost_tracker=CostTracker())
    (row,) = found.rows.values()
    if known:
        assert row["genre"] == "treatise" and row["issuer"] is None
    else:
        assert "genre" not in row and "issuer" not in row


async def test_the_adapter_records_the_proposers_usage_and_the_resolvers_verdicts():
    setup, _ = setup_for({"q": [SUMMA, MISSING]})
    tracker = CostTracker()
    found = await ProposerCitationSource(setup).retrieve(
        "q", collections=["summa", "catechism"], config=CitationConfig(mode="rrf"), cost_tracker=tracker)
    assert tracker.total_cost() > 0 and "citation_proposer" in tracker.breakdown()
    assert [c.outcome for c in found.citations][0] == "resolved"
    assert found.citations[1].outcome != "resolved" and set(found.rows) == SUMMA_IDS
    assert found.model == "gpt-5.6-luna" and found.error is None
    assert json.loads(found.citations[0].raw)["work"] == "Summa Theologiae"


def test_a_proposal_survives_its_cache_round_trip():
    from theoeval.citation_source import proposal_from_json

    setup, _ = setup_for({"q": [SUMMA]})
    p = setup.proposer.propose("q", collections=("summa",), level="A2", model="luna")
    assert proposal_from_json(json.loads(json.dumps(proposal_to_json(p)))) == p
