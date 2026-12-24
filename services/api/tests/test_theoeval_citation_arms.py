"""Citation-directed retrieval's arms (#728), offline: the runner-port fakes and a fixture
citation source; no model, no network.

Each arm must use the citations exactly as its configuration says, keep search's guards
(resolver eligibility, the search's collections, Postgres visibility), never change
production, and leave a trace of every citation's lifecycle and the fallback fields.
"""
from __future__ import annotations

import dataclasses
import random

import pytest

from app.rag.pipelines import runner
from app.rag.pipelines.registry import (
    CITATION_ARMS, FASTLANE_CONTROL, PIPELINES, citation_arm, citation_arm_name,
)
from app.rag.pipelines.trace import StageTrace
from app.rag.steps import citation_retrieval as cr
from app.rag.steps.citation_retrieval import CitationConfig
from tests.runner_scenarios import _bible, _fathers, _summa, healthy, snapshot
from theoeval.citations import FakeAnswer, FakeCitation, FakeCitationSource
from theoeval.ports import FakePassage, fake_ports
from theoeval.records import ArmConfig
from theoeval.suites.plan import registry_pipeline, retrieval_shape

Q = "why pray if God knows everything"
COLS = ["summa", "church-fathers", "bible"]


def script():
    """The healthy scenario plus passages no retrieval path finds: s9 and b9 (eligible),
    f9 (hidden in Postgres) and k1 (a collection the search does not cover)."""
    s = healthy()
    extra = [_summa(9, "I answer that", key="ST.I.Q2.A3"), _bible(9),
             dataclasses.replace(_fathers(9, doc="ench"), hidden=True),
             FakePassage("k1", "catechism", "doc-ccc", "Catechism", "ccc 2559", position=1)]
    for p in extra:
        s.passages[p.chunk_id] = p
    s.cohere["summa"]["s9"] = 0.95
    s.cohere["bible"]["b9"] = 0.15
    s.cohere["church-fathers"]["f9"] = 0.5
    assert isinstance(s.listwise, dict)
    s.listwise.update({"s9": 0.97, "b9": 0.3, "f9": 0.5})
    return s


def answer(**kw) -> FakeAnswer:
    """s9 (new), s1 (retrieval found it too), b9 (new, low), a resolver-ineligible s4,
    the hidden f9, the out-of-scope k1, an unresolved citation and a repeat of s1."""
    return FakeAnswer([
        FakeCitation("ST I q.2 a.3", passage_ids=("s9",)),
        FakeCitation("ST I q.1 a.1", passage_ids=("s1",), ineligible={"s4": "retired"}),
        FakeCitation("Ps 9", passage_ids=("b9",)),
        FakeCitation("Enchiridion 9", passage_ids=("f9",)),
        FakeCitation("CCC 2559", passage_ids=("k1",)),
        FakeCitation("Summa Contra Gentiles I 5", outcome="corpus_gap", reason="work not in corpus"),
        FakeCitation("ST I q.1 a.1 again", passage_ids=("s1",)),
    ], **kw)


async def run(config, *, ans: FakeAnswer | None = None, trace: bool = True, scr=None):
    scr = scr or script()
    source = FakeCitationSource(scr.passages, {Q: ans if ans is not None else answer()})
    st = StageTrace() if trace else None
    random.seed(1234)
    from app.rag.search_plan import resolve_search_plan

    plan = resolve_search_plan(COLS, 3)
    with fake_ports(scr) as ports, cr.use_source(source):
        result = await runner.run(config, Q, list(plan.collections), plan.quota, search_plan=plan,
                                  **({"trace": st} if st is not None else {}))
    return result, ports, st, source


def ids(result) -> list[str]:
    return [c.chunk_id for c in result.chunks]


def citations_stage(st):
    (stage,) = st.stage_named("citations")
    return stage


def kinds(ports) -> set[str]:
    return {c[0] for c in ports.calls}


# --- the arms -------------------------------------------------------------------------------


def test_every_configuration_is_an_arm_beside_production_never_in_it():
    assert all(p.citation is None for p in PIPELINES.values())
    names = {(a.citation.mode, a.citation.downstream, a.citation.placement) for a in CITATION_ARMS.values()}
    assert names == {("alone", d, None) for d in ("none", "cohere", "llm", "both")} | {
        ("rrf", None, None), ("cohere_pool", None, "expand"), ("cohere_pool", None, "substitute"),
        ("listwise_seats", None, "expand"), ("listwise_seats", None, "substitute")}
    for name, arm in CITATION_ARMS.items():
        assert citation_arm(name) == arm and registry_pipeline(name) == arm
        assert citation_arm_name(arm.citation) == name
        assert arm.retrieval == FASTLANE_CONTROL.retrieval
        if arm.citation.mode != "alone" or arm.citation.downstream == "both":
            assert arm.rerank == FASTLANE_CONTROL.rerank, name  # only the citations differ
    arm = citation_arm("cite_seats_sub_c4_A0_claude-opus-5-5")
    assert (arm.citation.cap, arm.citation.level, arm.citation.proposer_model) == (4, "A0", "claude-opus-5-5")
    assert registry_pipeline("cite_nonsense") is None


@pytest.mark.parametrize("bad", [
    dict(mode="alone"), dict(mode="rrf", downstream="both"), dict(mode="cohere_pool"),
    dict(mode="rrf", placement="expand"), dict(mode="rrf", cap=0), dict(mode="rrf", level="A9"),
    dict(mode="listwise_seats", placement="squeeze"), dict(mode="rrf", proposer_model="a_b"),
])
def test_a_meaningless_configuration_is_refused(bad):
    with pytest.raises(ValueError):
        CitationConfig(**bad)


async def test_without_a_source_a_citation_arm_refuses_to_run():
    from app.rag.search_plan import resolve_search_plan

    plan = resolve_search_plan(COLS, 3)
    with fake_ports(script()), pytest.raises(runner.PipelineExecutionError) as failed:
        await runner.run(CITATION_ARMS["cite_rrf_c8_A2_luna"], Q, list(plan.collections), 3, search_plan=plan)
    assert failed.value.stage == "citations" and isinstance(failed.value.__cause__, cr.NoCitationSource)


@pytest.mark.parametrize("downstream,stages", [
    ("none", set()), ("cohere", {"cohere"}), ("llm", {"listwise"}), ("both", {"cohere", "listwise"}),
])
async def test_configuration_1_retrieves_nothing_and_reranks_as_chosen(downstream, stages):
    result, ports, st, _ = await run(citation_arm(f"cite_alone_{downstream}"))
    called = kinds(ports)
    assert not called & {"embed", "hyde", "vector", "fts"}  # no retrieval at all
    assert ("cohere" in called) == ("cohere" in stages)
    assert ("listwise" in called) == ("listwise" in stages)
    # Only eligible citation passages, in scope and visible, ever appear.
    assert set(ids(result)) <= {"s9", "s1", "b9"} and ids(result)
    if downstream == "none":
        assert ids(result)[:1] == ["s9"]  # citation order is the ranking


async def test_zero_citations_is_an_answer_not_an_error():
    result, ports, st, _ = await run(citation_arm("cite_alone_none"), ans=FakeAnswer([]))
    assert ids(result) == []
    info = citations_stage(st).info
    assert info["fallback"]["zero_citations"] and info["fallback"]["below_threshold"] == {
        "1": True, "3": True, "5": True, "8": True}
    other, _, _, _ = await run(citation_arm("cite_rrf"), ans=FakeAnswer([]))
    control, _, _, _ = await run(FASTLANE_CONTROL, ans=FakeAnswer([]))
    assert ids(other) == ids(control)


async def test_2a_citations_vote_in_fusion_as_one_more_family():
    _, _, st, _ = await run(citation_arm("cite_rrf"))
    inject = {s.collection: s for s in st.stage_named("citation_inject")}
    added = {d.passage_id for s in inject.values() for d in s.decisions if d.decision == "added"}
    assert added == {"s9", "b9"}  # new to the fused pool
    s1 = next(d for d in inject["summa"].decisions if d.passage_id == "s1")
    fuse_s1 = next(d for s in st.stage_named("fuse", "summa") for d in s.decisions if d.passage_id == "s1")
    assert s1.score > fuse_s1.score  # its citation vote adds to its RRF score


async def test_2b_substitute_leads_cohere_with_the_citations_within_the_same_calls():
    _, ports, st, _ = await run(citation_arm("cite_cohere_sub"))
    control_ports = (await run(FASTLANE_CONTROL))[1]
    cohere_calls = [c for c in ports.calls if c[0] == "cohere"]
    assert len(cohere_calls) == len([c for c in control_ports.calls if c[0] == "cohere"])
    summa = next(s for s in st.stage_named("citation_inject", "summa"))
    assert [d.passage_id for d in summa.decisions if d.decision in ("added", "kept")][:2] == ["s9", "s1"]


async def test_2b_expand_scores_the_unseen_citations_in_one_more_call_and_keeps_the_rest():
    _, ports, st, _ = await run(citation_arm("cite_cohere_expand"))
    control = (await run(FASTLANE_CONTROL))[1]
    extra = len([c for c in ports.calls if c[0] == "cohere"]) - len([c for c in control.calls if c[0] == "cohere"])
    assert extra == 2  # summa (s9) and bible (b9); s1 Cohere had already scored
    inject = st.stage_named("citation_inject")
    assert {d.passage_id for s in inject for d in s.decisions if d.decision == "added"} == {"s9", "b9"}
    assert not [d for s in inject for d in s.decisions if d.decision == "dropped"]


@pytest.mark.parametrize("placement", ["expand", "substitute"])
async def test_2c_reserves_listwise_seats_past_cohere(placement):
    arm = citation_arm(f"cite_seats_{'sub' if placement == 'substitute' else 'expand'}")
    _, ports, st, _ = await run(arm)
    (inject,) = st.stage_named("citation_inject")
    before = [d for d in inject.decisions if d.decision in ("kept", "dropped")]
    after = [d for d in inject.decisions if d.decision in ("kept", "added")]
    added = {d.passage_id for d in inject.decisions if d.decision == "added"}
    assert added and added <= {"s9", "b9"}
    if placement == "expand":
        assert len(after) == len(before) + len(added)
    else:
        assert len(after) == len(before)  # a matched budget: one seat for one
        dropped = [d for d in inject.decisions if d.decision == "dropped"]
        assert dropped and all(d.reason == "citation_substituted" for d in dropped)
    listwise = [c for c in ports.calls if c[0] == "listwise"]
    assert listwise and all(pid in repr(listwise[0]) for pid in added)


# --- guards ---------------------------------------------------------------------------------


@pytest.mark.parametrize("name", sorted(CITATION_ARMS))
async def test_no_arm_lets_an_ineligible_passage_through(name):
    result, ports, st, _ = await run(CITATION_ARMS[name])
    seen = {d.passage_id for s in st.stages for d in s.decisions}
    assert not seen & {"s4", "k1", "f9"} - _retrieved_anyway(st)
    assert not set(ids(result)) & {"s4", "k1", "f9"}


def _retrieved_anyway(st) -> set[str]:
    # The healthy scenario's own retrieval finds s4; only citations must not add it.
    return {d.passage_id for s in st.stages if s.stage.startswith("retrieve:") for d in s.decisions}


async def test_the_lifecycle_says_what_became_of_every_citation():
    _, _, st, _ = await run(citation_arm("cite_rrf"))
    info = citations_stage(st).info
    by_raw = {c["raw"]: c for c in info["lifecycle"]}
    status = {p["id"]: p["status"] for c in info["lifecycle"] for p in c["passages"] if p["status"] != "duplicate"}
    assert status == {"s9": "admitted", "s1": "admitted", "s4": "ineligible:retired", "b9": "admitted",
                      "f9": "not_searchable", "k1": "out_of_scope"}
    assert by_raw["ST I q.1 a.1 again"]["passages"][0]["status"] == "duplicate"
    assert by_raw["Summa Contra Gentiles I 5"]["outcome"] == "corpus_gap"
    found = {p["id"]: p["found_by_retrieval"] for c in info["lifecycle"] for p in c["passages"]
             if "found_by_retrieval" in p}
    assert found["s1"] and not found["s9"]
    assert [c["rank"] for c in info["lifecycle"]] == list(range(1, 8))
    assert info["proposal"]["usage"] == {"input": 900, "output": 60} and info["proposal"]["level"] == "A2"
    assert [d.passage_id for d in citations_stage(st).decisions] == ["s9", "s1", "b9"]


async def test_the_fallback_fields_count_resolved_passages_before_the_cap():
    _, _, st, _ = await run(citation_arm("cite_rrf_c1"), ans=answer(exact_reference=True))
    fb = citations_stage(st).info["fallback"]
    # s9, s1, b9 and the hidden f9 are eligible by the resolver; f9 fails visibility later.
    assert fb["resolved_eligible"] == 4 and fb["admitted"] == 1 and fb["exact_reference"]
    assert fb["below_threshold"] == {"1": False, "3": False, "5": True, "8": True}
    status = {p["id"]: p["status"] for c in citations_stage(st).info["lifecycle"] for p in c["passages"]}
    assert status["s9"] == "admitted" and status["b9"] == "over_cap"


async def test_a_skipped_visibility_check_drops_every_citation_passage():
    scr = script()
    scr.positions_error = ConnectionError("pool down")
    result, _, st, _ = await run(citation_arm("cite_alone_none"), scr=scr)
    assert ids(result) == []
    status = {p["id"]: p["status"] for c in citations_stage(st).info["lifecycle"] for p in c["passages"]
              if p["status"] != "duplicate"}
    assert status["s9"] == status["s1"] == status["b9"] == "visibility_unchecked"


async def test_tracing_changes_nothing_an_arm_decides():
    for name in sorted(CITATION_ARMS):
        on = await run(CITATION_ARMS[name], trace=True)
        off = await run(CITATION_ARMS[name], trace=False)
        assert snapshot(on[0], on[1].calls) == snapshot(off[0], off[1].calls), name


def test_configuration_1_has_its_own_capture_shape_and_the_rest_share_productions():
    def shape(name):
        arm = registry_pipeline(name)
        return retrieval_shape(ArmConfig(arm_id=name[:20], label=name, hyde=arm.retrieval.hyde,
                                         dedicated_rerank=arm.rerank.use_cohere,
                                         listwise_rerank=arm.rerank.llm_provider is not None, pipeline=name))

    control = retrieval_shape(ArmConfig(arm_id="ctl", label="ctl", hyde=True, dedicated_rerank=True,
                                        listwise_rerank=True, pipeline=FASTLANE_CONTROL.name))
    assert shape("cite_rrf_c8_A2_luna") == control  # the same retrieval, reused
    assert "citation_alone" in shape("cite_alone_both_c25_A2_luna")


def test_citation_arms_refuse_to_run_paid_and_through_the_shared_runner():
    import asyncio

    from app.rag.compare import shared_runner
    from theoeval import live
    from theoeval.policy import PolicyRefused

    arm = ArmConfig(arm_id="c1", label="c", hyde=True, dedicated_rerank=True, listwise_rerank=True,
                    pipeline="cite_rrf_c8_A2_luna")
    with pytest.raises(PolicyRefused, match="needs a citation setup"):
        live._pipeline(arm)  # the paid CLI passes none: no live proposer port exists
    with pytest.raises(ValueError, match="citation arms"):
        asyncio.run(shared_runner.capture(Q, COLS, 3, [CITATION_ARMS["cite_rrf_c8_A2_luna"]]))


async def test_the_citation_stages_become_stage_events_and_their_summary_keeps_the_lifecycle():
    from theoeval.trace_adapter import stage_events, stage_summaries

    _, _, st, _ = await run(citation_arm("cite_seats_sub"))
    events = stage_events(st, "a-1")
    assert {"citations", "citation_inject"} <= {e.stage for e in events}
    (summary,) = [s for s in stage_summaries(st) if s["stage"] == "citations"]
    assert summary["info"]["lifecycle"] and summary["info"]["fallback"]["resolved_eligible"] == 4


def _rc(pid, col, score):
    from app.rag.steps.types import RankedChunk

    return RankedChunk(chunk_id=pid, content=pid, reference=None, collection=col, document_id="d",
                       document_title="t", author=None, reranker_score=score, include=True)


def _admitted(mode, placement, pids):
    from app.rag.steps.types import ChunkCandidate

    cands = [ChunkCandidate(chunk_id=p, content=p, reference=None, collection="summa", document_id="d",
                            document_title="t", author=None, rrf_score=0.1) for p in pids]
    cfg = CitationConfig(mode=mode, placement=placement)
    return cr.Admitted(cfg, cands, [], {}, {})


def test_2c_substitution_never_takes_a_collections_only_seat_and_frees_no_more_than_it_fills():
    pool = [_rc("a1", "summa", 0.9), _rc("a2", "summa", 0.2), _rc("b1", "bible", 0.05)]
    hook = cr.RerankHook(_admitted("listwise_seats", "substitute", ["c1", "c2", "c3"]))
    out = hook.seat(pool, {})
    # b1 has the lowest score but is bible's only seat, so only a2 goes, and only one
    # citation joins: the pool size is matched.
    assert [r.chunk_id for r in out] == ["a1", "b1", "c1"]


def test_2c_expansion_adds_every_unseated_citation_and_drops_nothing():
    pool = [_rc("a1", "summa", 0.9), _rc("b1", "bible", 0.05)]
    hook = cr.RerankHook(_admitted("listwise_seats", "expand", ["a1", "c1"]))
    out = hook.seat(pool, {})
    assert {r.chunk_id for r in out} == {"a1", "b1", "c1"}
    assert next(r for r in out if r.chunk_id == "c1").score_source == "citation"


# --- review round 1 -------------------------------------------------------------------------


def _status(st) -> dict[str, str]:
    return {p["id"]: p["status"] for c in citations_stage(st).info["lifecycle"] for p in c["passages"]
            if p["status"] != "duplicate"}


async def _run_scoped(config, scopes, scope_fields, ans=None):
    from app.rag.collection_scope import CollectionScope
    from app.rag.search_plan import resolve_search_plan

    scr = script()
    source = FakeCitationSource(scr.passages, {Q: ans or answer()}, scope_fields=scope_fields)
    plan = resolve_search_plan(COLS, 3)
    plan = dataclasses.replace(plan, scopes=tuple(CollectionScope(c, **kw) for c, kw in scopes.items()))
    st = StageTrace()
    random.seed(1234)
    with fake_ports(scr), cr.use_source(source):
        result = await runner.run(config, Q, list(plan.collections), 3, search_plan=plan, trace=st)
    return result, st


async def test_a_scoped_search_admits_no_cited_passage_its_scope_excludes():
    # summa's work doc-summa excluded; bible's "wisdom" genre excluded: b9 is wisdom, and
    # s1/s9 are in the excluded work. A row without its genre cannot be checked.
    result, st = await _run_scoped(
        citation_arm("cite_alone_none"),
        {"summa": {"excluded_documents": frozenset({"doc-summa"})},
         "bible": {"excluded_genres": frozenset({"wisdom"})}},
        {"b9": {"genre": "wisdom", "issuer": None}})
    status = _status(st)
    assert status["s9"] == status["s1"] == status["b9"] == "excluded_by_scope"
    assert ids(result) == []
    _, st = await _run_scoped(citation_arm("cite_alone_none"),
                              {"bible": {"excluded_genres": frozenset({"wisdom"})}}, {})
    assert _status(st)["b9"] == "scope_unchecked" and _status(st)["s9"] == "admitted"
    _, st = await _run_scoped(citation_arm("cite_alone_none"),
                              {"bible": {"excluded_genres": frozenset({"wisdom"})}},
                              {"b9": {"genre": None, "issuer": None}})
    assert _status(st)["b9"] == "admitted"  # no genre: search's rule, never excluded


async def test_one_orphan_drops_only_itself():
    scr = script()
    scr.passages["s9"] = dataclasses.replace(scr.passages["s9"], orphan=True)
    result, _, st, _ = await run(citation_arm("cite_alone_none"), scr=scr)
    status = _status(st)
    assert status["s9"] == "not_in_corpus" and status["s1"] == status["b9"] == "admitted"
    assert set(ids(result)) == {"s1", "b9"}


async def test_the_cap_counts_only_passages_every_guard_let_through():
    ans = FakeAnswer([FakeCitation("Enchiridion 9", passage_ids=("f9",)),
                      FakeCitation("ST I q.2 a.3", passage_ids=("s9",))])
    result, _, st, _ = await run(citation_arm("cite_alone_none_c1"), ans=ans)
    assert _status(st) == {"f9": "not_searchable", "s9": "admitted"} and ids(result) == ["s9"]
    fb = citations_stage(st).info["fallback"]
    assert (fb["resolved_eligible"], fb["resolved_visible"], fb["admitted"]) == (2, 1, 1)


async def test_a_resolver_ineligible_id_never_enters_even_if_also_listed_as_resolved():
    ans = FakeAnswer([FakeCitation("ST I q.2 a.3", passage_ids=("s9", "s1"), ineligible={"s9": "retired"})])
    result, _, st, _ = await run(citation_arm("cite_alone_none"), ans=ans)
    assert _status(st) == {"s9": "ineligible:retired", "s1": "admitted"} and ids(result) == ["s1"]


async def test_2b_substitution_displaces_the_tail_cohere_would_have_read():
    _, ports, st, _ = await run(citation_arm("cite_cohere_sub"))
    control = (await run(FASTLANE_CONTROL))[1]
    def sent(ps, col):
        return [c for c in ps.calls if c[0] == "cohere" and c[1] == col]
    summa = next(s for s in st.stage_named("citation_inject", "summa"))
    displaced = summa.info["displaced"]
    assert displaced and all(d.decision == "dropped" for d in summa.decisions if d.passage_id in displaced)
    n_control = len(sent(control, "summa")[0][2]) if sent(control, "summa") else None
    n_arm = len(sent(ports, "summa")[0][2]) if sent(ports, "summa") else None
    assert n_control == n_arm  # the same number of documents read: a matched budget


async def test_2b_expansion_reports_its_own_cost_and_time():
    _, _, st, _ = await run(citation_arm("cite_cohere_expand"))
    for s in st.stage_named("citation_inject"):
        inc = s.info["incremental"]
        assert inc["cost_usd"] >= 0 and "seconds" in inc and inc["breakdown"]


async def test_found_by_retrieval_is_unknown_when_nothing_was_retrieved():
    _, _, st, _ = await run(citation_arm("cite_alone_none"))
    assert {p["found_by_retrieval"] for c in citations_stage(st).info["lifecycle"] for p in c["passages"]} == {None}
    _, _, st, _ = await run(citation_arm("cite_rrf"))
    found = {p["id"]: p["found_by_retrieval"] for c in citations_stage(st).info["lifecycle"] for p in c["passages"]}
    assert found["s1"] is True and found["s9"] is False and found["s4"] is True  # s4: a path found it


async def test_every_stage_descends_from_the_citations_in_configuration_1_and_injection_names_them():
    _, _, st, _ = await run(citation_arm("cite_alone_both"))
    cites = citations_stage(st).stage_id
    roots = [s for s in st.stages if not s.parent_ids and s.stage_id != cites]
    assert roots == []
    _, _, st, _ = await run(citation_arm("cite_seats_sub"))
    (inject,) = st.stage_named("citation_inject")
    assert citations_stage(st).stage_id in inject.parent_ids


def test_2c_substitution_never_evicts_a_seated_citation():
    pool = [_rc("c1", "summa", 0.01), _rc("a1", "summa", 0.9), _rc("a2", "summa", 0.5)]
    hook = cr.RerankHook(_admitted("listwise_seats", "substitute", ["c1", "c2"]))
    out = hook.seat(pool, {})
    assert {r.chunk_id for r in out} == {"c1", "a1", "c2"}  # a2 went, not the seated c1


async def test_run_from_candidates_refuses_a_citation_arm():
    with pytest.raises(ValueError, match="citation arms"):
        await runner.run_from_candidates(citation_arm("cite_rrf"), {}, Q, COLS, 3)


async def test_the_fallback_thresholds_count_visible_passages_not_merely_eligible_ones():
    # Three eligible (s9, f9, b9) but f9 is hidden: 2 visible, so "below 3" fires.
    ans = FakeAnswer([FakeCitation("a", passage_ids=("s9",)), FakeCitation("b", passage_ids=("f9",)),
                      FakeCitation("c", passage_ids=("b9",))])
    _, _, st, _ = await run(citation_arm("cite_rrf"), ans=ans)
    fb = citations_stage(st).info["fallback"]
    assert (fb["resolved_eligible"], fb["resolved_visible"]) == (3, 2)
    assert fb["below_threshold"]["3"] is True and fb["below_threshold"]["1"] is False


async def test_found_by_retrieval_counts_a_passage_a_path_found_even_when_fusion_cut_it(monkeypatch):
    from app.config import settings

    # A one-deep fusion cut, and s8 fourth on the query path (past every path's top three
    # that fusion always admits): a path found it, fusion cut it.
    monkeypatch.setattr(settings, "cohere_max_pool", 1)
    scr = script()
    scr.passages["s8"] = _summa(8, "Reply to Objection 2")
    scr.vector[("summa", "query")] = ["s1", "s3", "s4", "s8"]
    scr.cohere["summa"]["s8"] = 0.3
    assert isinstance(scr.listwise, dict)
    scr.listwise["s8"] = 0.3
    ans = FakeAnswer([FakeCitation("ST I q.1 a.1 ad 2", passage_ids=("s8",))])
    _, _, st, _ = await run(citation_arm("cite_rrf"), ans=ans, scr=scr)
    fused = {d.passage_id for s in st.stage_named("fuse", "summa") for d in s.decisions if d.decision == "kept"}
    assert "s8" not in fused
    (entry,) = citations_stage(st).info["lifecycle"]
    assert entry["passages"][0]["found_by_retrieval"] is True
