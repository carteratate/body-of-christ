"""Stage tracing in the real runner, and the eight Fastlane arms (#690, step 2B).

Three claims, each on the runner-port fakes (`theoeval/ports.py`), offline:

1. Tracing changes nothing. Every scenario in `runner_scenarios` (ties, partial
   failures, malformed and failed listwise calls, lookups that fail, the minimum floor,
   the collection guarantee, Cohere's unit trim, focused search) decides the same with
   tracing on as off, and both match runs recorded from master's runner before any
   observer existed (`fixtures/runner_trace_golden.json`).

   The golden comparison runs in a subprocess with PYTHONHASHSEED=0 because production
   is not deterministic across processes: `rrf._rrf_merge` sorts a `set` of ids, so an
   RRF score tie orders by the per-process string hash, and `rrf.run` iterates a set of
   collections, so their order (Cohere calls, a cross-collection score tie) does too.
   In-process, on and off are compared to each other directly.

2. Every narrowing emits events a reader can check: who it kept, dropped (and why),
   merged into whom, added, or attached.

3. All eight Fastlane arms run offline, a disabled stage makes zero calls, and "111" is
   the pinned production control, in configuration and in behaviour.
"""
from __future__ import annotations

import dataclasses
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from app.rag.pipeline import _PRODUCTION_PIPELINE
from app.rag.pipelines.registry import (
    FASTLANE_ARMS, FASTLANE_CONTROL, FASTLANE_LLM_SEATS, PIPELINES, fastlane_arm,
)
from app.rag.pipelines.trace import StageTrace
from app.rag.steps import rerank
from app.rag.steps.rerank import FastlaneRerankConfig, RerankConfig
from theoeval.records import STAGES, StageEvent
from theoeval.trace_adapter import stage_events, stage_summaries
from tests.runner_scenarios import SCENARIOS, Scenario, run_scenario

API = Path(__file__).resolve().parents[1]
_BY_NAME = {s.name: s for s in SCENARIOS}


def _canonical(snapshot: dict) -> dict:
    return json.loads(json.dumps(snapshot, sort_keys=True))


async def _traced(name: str, pipeline=None) -> tuple[dict, StageTrace]:
    trace = StageTrace()
    snap = await run_scenario(_BY_NAME[name], pipeline=pipeline, trace=trace)
    return snap, trace


def _decisions(trace: StageTrace, stage: str, collection: str | None = None) -> dict:
    out = {}
    for s in trace.stage_named(stage, collection):
        for d in s.decisions:
            out[d.passage_id] = d
    return out


def _ids(snapshot: dict) -> list[str]:
    return [c["chunk_id"] for c in snapshot["result"]["chunks"]]


# --- 1. tracing changes nothing --------------------------------------------------------


def test_traced_and_untraced_runs_match_master_golden(tmp_path):
    env = {
        "PATH": os.environ.get("PATH", ""),
        "PYTHONHASHSEED": "0",
        "PYTHONPATH": str(API),
        # conftest's stubs; the empty working directory keeps a developer's .env out.
        "DATABASE_URL": "postgresql://test:test@localhost:5432/test",
        "SUPABASE_PROJECT_URL": "https://test.supabase.co",
        "ANTHROPIC_API_KEY": "test-key",
        "QDRANT_URL": "http://localhost:6333",
        "QDRANT_API_KEY": "test-key",
        "OPENAI_API_KEY": "test-key",
        "COHERE_MAX_CALLS_PER_MINUTE": "0",
    }
    proc = subprocess.run(
        [sys.executable, "-m", "tests.runner_scenarios", "--check"],
        cwd=tmp_path, env=env, capture_output=True, text=True, timeout=300,
    )
    assert proc.returncode == 0, proc.stdout[-2000:] + proc.stderr[-2000:]


@pytest.mark.parametrize("scenario", SCENARIOS, ids=lambda s: s.name)
async def test_tracing_on_decides_what_tracing_off_decides(scenario: Scenario):
    off = await run_scenario(scenario)
    on, trace = await _traced(scenario.name)
    assert _canonical(on) == _canonical(off)
    if "error" not in on:
        assert trace.stages, "a traced run that finished recorded nothing"


async def test_tracing_off_records_nothing_and_leaves_no_active_trace():
    from app.rag.pipelines import trace as stage_trace

    await run_scenario(_BY_NAME["healthy"])
    assert stage_trace.current() is None
    trace = StageTrace()
    await run_scenario(_BY_NAME["healthy"], trace=trace)
    assert stage_trace.current() is None  # deactivated after the run


# --- 2. every narrowing emits checkable events -------------------------------------------


@pytest.mark.parametrize("scenario", SCENARIOS, ids=lambda s: s.name)
async def test_every_event_is_a_valid_stage_event(scenario: Scenario):
    _, trace = await _traced(scenario.name)
    assert not trace.errors, trace.errors  # a hook that raised dropped its stage
    events = stage_events(trace, attempt_id="att-1")
    assert all(isinstance(e, StageEvent) for e in events)
    assert {s.stage for s in trace.stages} <= set(STAGES)
    ids = {s.stage_id for s in trace.stages}
    assert len(ids) == len(trace.stages), "stage ids repeat"
    for s in trace.stages:
        assert set(s.parent_ids) <= ids, f"{s.stage_id} names an unknown parent"
    assert len(stage_summaries(trace)) == len(trace.stages)


async def test_healthy_run_traces_each_stage_in_order():
    _, trace = await _traced("healthy")
    order = [s.stage for s in trace.stages]
    first = {stage: order.index(stage) for stage in dict.fromkeys(order)}
    expected = ["hyde", "retrieve:hyde", "retrieve:query", "retrieve:fts", "fuse",
                "eligibility", "collection_trim", "cohere", "seat_trim", "listwise",
                "dedup", "source_cap", "collection_guarantee", "quota_cap",
                "attach_context", "display"]
    assert [s for s in sorted(first, key=first.get) if s in expected] == expected


async def test_retrieval_paths_and_hyde_are_labelled_and_parented():
    _, trace = await _traced("healthy")
    bible_hyde = trace.stage_named("hyde", "bible")[0]
    assert bible_hyde.info == {"vectors": 2}
    paths = {s.path_label: s for s in trace.stage_named("retrieve:hyde", "bible")}
    assert set(paths) == {"hyde", "hyde_1"}
    assert all(s.parent_ids == (bible_hyde.stage_id,) for s in paths.values())
    assert [d.passage_id for d in paths["hyde_1"].decisions] == ["b2", "b3"]
    query = trace.stage_named("retrieve:query", "bible")[0]
    assert query.path == "query" and query.parent_ids == ()
    fuse = trace.stage_named("fuse", "bible")[0]
    assert set(fuse.parent_ids) == {s.stage_id for s in trace.stages
                                    if s.collection == "bible"
                                    and s.stage.startswith("retrieve:")}


async def test_a_failed_path_is_a_stage_with_no_passages():
    _, trace = await _traced("failures")
    failed = [s for s in trace.stage_named("retrieve:hyde", "bible")
              if s.path_label == "hyde_1"]
    assert failed and failed[0].info == {"failed": "TimeoutError"}
    assert failed[0].decisions == []


async def test_eligibility_names_why_a_passage_left():
    _, trace = await _traced("failures")
    bible = _decisions(trace, "eligibility", "bible")
    summa = _decisions(trace, "eligibility", "summa")
    assert (bible["b2"].decision, bible["b2"].reason) == ("dropped", "not_in_corpus")
    assert (summa["s2"].decision, summa["s2"].reason) == ("dropped", "not_searchable")
    events = {(e.stage, e.passage_id): e for e in stage_events(trace, "a")}
    assert events[("eligibility", "b2")].eligible is False
    assert events[("eligibility", "b1")].eligible is True


async def test_cohere_unit_trim_drops_what_one_search_unit_cannot_hold():
    _, trace = await _traced("long_documents")
    trim = trace.stage_named("collection_trim", "church-fathers")[0]
    dropped = [d for d in trim.decisions if d.decision == "dropped"]
    kept = [d for d in trim.decisions if d.decision == "kept"]
    assert dropped and kept
    assert {d.reason for d in dropped} == {"cohere_unit_budget"}
    assert {d.cutoff for d in trim.decisions} == {len(kept)}
    cohere = trace.stage_named("cohere", "church-fathers")[0]
    assert {d.passage_id for d in cohere.decisions} == {d.passage_id for d in kept}
    assert {d.score_source for d in cohere.decisions} == {"cohere"}


async def test_a_cohere_failure_keeps_rrf_order_and_says_so():
    _, trace = await _traced("failures")
    trim = trace.stage_named("collection_trim", "church-fathers")[0]
    cohere = trace.stage_named("cohere", "church-fathers")[0]
    assert trim.info == cohere.info == {"fallback": "RuntimeError"}
    assert all(d.decision == "kept" for d in trim.decisions + cohere.decisions)
    assert {d.score_source for d in cohere.decisions} == {"rrf_fallback"}
    assert [d.input_rank for d in cohere.decisions] == [d.output_rank for d in cohere.decisions]


async def test_seat_trim_names_the_keep_floor():
    _, trace = await _traced("healthy")
    seats = _decisions(trace, "seat_trim", "bible")
    assert (seats["b4"].decision, seats["b4"].reason) == ("dropped", "below_keep_floor")
    assert trace.stage_named("seat_trim", "bible")[0].info == {"seats": 25, "allocation": 3}


async def test_listwise_reorders_every_seat_and_flags_its_fallback():
    _, trace = await _traced("healthy")
    listwise = trace.stage_named("listwise")[0]
    assert set(listwise.parent_ids) == {s.stage_id for s in trace.stage_named("seat_trim")}
    assert all(d.decision == "kept" for d in listwise.decisions)
    assert {d.score_source for d in listwise.decisions} == {"luna"}
    assert listwise.info == {}
    for name in ("failures", "listwise_down", "listwise_raises"):
        _, trace = await _traced(name)
        assert trace.stage_named("listwise")[0].info == {"fallback": "upstream_order_used"}


async def test_dedup_merges_a_near_duplicate_and_drops_under_the_include_floor():
    _, trace = await _traced("healthy")
    dedup = _decisions(trace, "dedup")
    assert (dedup["f2"].decision, dedup["f2"].merged_into) == ("merged", "f1")
    assert (dedup["s2"].decision, dedup["s2"].reason) == ("dropped", "below_include_floor")
    cap = _decisions(trace, "source_cap")
    assert (cap["f4"].decision, cap["f4"].reason, cap["f4"].source_cap) == (
        "dropped", "per_source_cap", 2)


async def test_guarantee_floor_quota_and_display():
    _, trace = await _traced("one_collection_below")
    added = [d for d in trace.stage_named("collection_guarantee")[0].decisions
             if d.decision == "added"]
    assert [(d.collection, d.reason) for d in added] == [("bible", "collection_guarantee")]

    snap, trace = await _traced("nothing_passes")
    floor = trace.stage_named("min_floor")[0]
    assert floor.decisions and {d.reason for d in floor.decisions} == {"minimum_floor"}
    display = trace.stage_named("display")[0]
    assert [d.passage_id for d in display.decisions] == _ids(snap)

    # Which Fathers passage goes depends on an RRF-fallback tie (the module docstring).
    _, trace = await _traced("failures")
    dropped = [d for d in _decisions(trace, "quota_cap").values() if d.decision == "dropped"]
    assert [(d.collection, d.reason, d.cutoff) for d in dropped] == [
        ("church-fathers", "quota_cap", 3)]


async def test_attached_context_names_its_card():
    _, trace = await _traced("healthy")
    stage = trace.stage_named("attach_context")[0]
    assert stage.parent_ids == (trace.stage_named("quota_cap")[0].stage_id,)
    (d,) = stage.decisions
    assert (d.passage_id, d.decision, d.attached_to, d.relation) == (
        "s3", "attached", "s1", "answered_by")


# --- 3. Fastlane --------------------------------------------------------------------------


def test_control_is_production_and_111_is_the_control():
    # The arms always send a quota, for which production makes no second ranking call.
    assert FASTLANE_CONTROL == dataclasses.replace(
        PIPELINES[_PRODUCTION_PIPELINE], name=FASTLANE_CONTROL.name, two_calls=None)
    assert dataclasses.replace(FASTLANE_ARMS["111"], name=FASTLANE_CONTROL.name) == (
        FASTLANE_CONTROL)
    assert fastlane_arm("control") is FASTLANE_CONTROL
    assert sorted(FASTLANE_ARMS) == [f"{n:03b}" for n in range(8)]
    assert not set(a.name for a in FASTLANE_ARMS.values()) & set(PIPELINES)
    with pytest.raises(ValueError, match="unknown Fastlane arm"):
        fastlane_arm("112")


def test_fastlane_arms_toggle_one_stage_per_bit():
    for bits, arm in FASTLANE_ARMS.items():
        hyde, cohere, llm = (b == "1" for b in bits)
        assert arm.retrieval.hyde is hyde
        assert arm.retrieval.fts and arm.retrieval.fts_mode == "min_match"
        assert arm.rerank.use_cohere is cohere
        assert (arm.rerank.llm_provider == "luna") is llm
        assert arm.rerank.mode == {
            (False, False): "fusion_only", (False, True): "listwise_only",
            (True, False): "cohere_only", (True, True): "both"}[(cohere, llm)]
        assert isinstance(arm.rerank, FastlaneRerankConfig) is (not cohere)


def test_production_still_refuses_a_pipeline_without_cohere():
    with pytest.raises(ValueError, match="must enable Cohere"):
        RerankConfig(use_cohere=False, llm_provider=None)
    with pytest.raises(ValueError, match="arms without Cohere"):
        FastlaneRerankConfig(use_cohere=True, llm_provider=None)
    with pytest.raises(ValueError, match="needs terminal_seats"):
        FastlaneRerankConfig(use_cohere=False, llm_provider="luna")
    with pytest.raises(ValueError, match="only applies"):
        FastlaneRerankConfig(use_cohere=False, llm_provider=None,
                             terminal_seats=FASTLANE_LLM_SEATS)


def test_contract_versions():
    assert rerank.contract_version(FASTLANE_ARMS["000"].rerank) == "rrf-order-v1"
    assert rerank.contract_version(FASTLANE_ARMS["001"].rerank) == (
        rerank.LLM_RERANK_CONTRACT_VERSION)
    assert rerank.contract_version(FASTLANE_ARMS["010"].rerank) == (
        rerank.COHERE_RERANK_CONTRACT_VERSION)


def _count(snapshot: dict, port: str, label: str | None = None) -> int:
    return sum(1 for c in snapshot["calls"]
               if c[0] == port and (label is None or c[2] == label))


@pytest.mark.parametrize("bits", sorted(FASTLANE_ARMS))
@pytest.mark.parametrize("scenario", ["healthy", "focused"])
async def test_every_arm_runs_offline_and_a_disabled_stage_makes_no_call(bits, scenario):
    snap, trace = await _traced(scenario, pipeline=FASTLANE_ARMS[bits])
    assert "error" not in snap, snap.get("error")
    assert not trace.errors, trace.errors
    assert _ids(snap), "an arm returned nothing on a healthy script"
    hyde, cohere, llm = (b == "1" for b in bits)
    assert (_count(snap, "hyde") > 0) is hyde
    assert (_count(snap, "vector", "hyde") > 0) is hyde
    assert (_count(snap, "cohere") > 0) is cohere
    assert (_count(snap, "listwise") > 0) is llm
    stages = {s.stage for s in trace.stages}
    assert ("hyde" in stages) is hyde
    assert ({"collection_trim", "cohere"} <= stages) is cohere
    assert ("cohere" in stages) is cohere
    assert ("listwise" in stages) is llm
    assert ("seat_trim" in stages) is llm
    assert snap["result"]["degradations"] == []


@pytest.mark.parametrize("scenario", SCENARIOS, ids=lambda s: s.name)
async def test_arm_111_runs_exactly_as_the_control(scenario: Scenario):
    if scenario.pipeline != FASTLANE_CONTROL.name:
        pytest.skip("the scenario pins another pipeline")
    control = await run_scenario(scenario, pipeline=FASTLANE_CONTROL)
    arm = await run_scenario(scenario, pipeline=FASTLANE_ARMS["111"])
    if "result" in arm:
        assert arm["result"]["pipeline"] == "fastlane_111"
        arm["result"]["pipeline"] = control["result"]["pipeline"]
    assert _canonical(arm) == _canonical(control)


async def test_fusion_only_returns_rrf_order_unscored():
    snap, trace = await _traced("healthy", pipeline=FASTLANE_ARMS["100"])
    chunks = snap["result"]["chunks"]
    assert {c["score_source"] for c in chunks} == {"rrf"}
    assert all(c["include"] for c in chunks)
    scores = [c["reranker_score"] for c in chunks]
    assert scores == sorted(scores, reverse=True)
    assert snap["result"]["rerank_contract_version"] == "rrf-order-v1"
    fuse_scores = {d.passage_id: d.score for s in trace.stage_named("fuse")
                   for d in s.decisions if d.decision == "kept"}
    assert all(c["reranker_score"] == fuse_scores[c["chunk_id"]] for c in chunks)


async def test_listwise_only_seats_each_collection_in_rrf_order():
    # One collection of thirty: 80 seats // 1 collection, capped at 25.
    snap, trace = await _traced("long_documents", pipeline=FASTLANE_ARMS["101"])
    (seat,) = trace.stage_named("seat_trim", "church-fathers")
    kept = [d for d in seat.decisions if d.decision == "kept"]
    dropped = [d for d in seat.decisions if d.decision == "dropped"]
    assert len(kept) == 25 and len(dropped) == 5
    assert [d.input_rank for d in kept] == list(range(1, 26))
    assert {(d.reason, d.cutoff) for d in dropped} == {("beyond_seats", 25)}
    assert seat.info == {"seats": 25, "allocation": 25}
    (call,) = [c for c in snap["calls"] if c[0] == "listwise"]
    assert len(call[1]) == 25
    # Three collections share the 80: 26 each, held to the maximum of 25.
    assert FASTLANE_LLM_SEATS.per_collection(3) == 25
    assert FASTLANE_LLM_SEATS.per_collection(8) == 10


async def test_listwise_only_failure_keeps_rrf_order_as_results():
    snap, trace = await _traced("listwise_raises", pipeline=FASTLANE_ARMS["101"])
    assert trace.stage_named("listwise")[0].info == {"fallback": "upstream_order_used"}
    chunks = snap["result"]["chunks"]
    assert chunks and {c["score_source"] for c in chunks} == {"rrf"}


# --- 4. input ranks, failing hooks, merges and omissions --------------------------------


async def test_fusion_input_ranks_count_each_passage_once():
    _, trace = await _traced("healthy")
    for stage in trace.stage_named("fuse"):
        ranks = sorted(d.input_rank for d in stage.decisions)
        assert ranks == list(range(1, len(ranks) + 1)), stage.stage_id
    _, trace = await _traced("failures")
    assert trace.stage_named("fuse", "bible")[0].info == {"paths": 3}  # hyde_1 failed


async def test_a_failing_recorder_hook_changes_nothing(monkeypatch):
    scenario = _BY_NAME["healthy"]
    off = await run_scenario(scenario)

    def boom(self, *args, **kwargs):
        raise RuntimeError("recorder bug")

    monkeypatch.setattr(StageTrace, "narrow", boom)
    monkeypatch.setattr(StageTrace, "ranked", boom)
    on, trace = await _traced("healthy")
    assert _canonical(on) == _canonical(off)
    assert trace.errors and all("recorder bug" in e for e in trace.errors)


def test_a_merge_chain_names_its_final_survivor():
    from types import SimpleNamespace

    from app.rag import dedup

    def chunk(cid):
        return SimpleNamespace(chunk_id=cid, collection="summa", include=True,
                               reranker_score=0.5, score_source="luna")

    a, b, c = chunk("A"), chunk("B"), chunk("C")
    trace = StageTrace()
    dedup._trace(trace, [c, a, b], [c], [c], {"B": "A", "A": "C"}, 2)
    merged = {d.passage_id: d.merged_into for d in trace.stage_named("dedup")[0].decisions
              if d.decision == "merged"}
    assert merged == {"A": "C", "B": "C"}


def test_an_opaque_omission_is_not_selected():
    from types import SimpleNamespace

    def chunk(cid):
        return SimpleNamespace(chunk_id=cid, collection="summa", reranker_score=0.5,
                               score_source="luna")

    trace = StageTrace()
    stage = trace.narrow("listwise", [chunk("A"), chunk("B")], [chunk("A")],
                         reason="unused", opaque=True)
    gone = stage.decisions[-1]
    assert (gone.passage_id, gone.decision, gone.reason) == ("B", "not_selected", None)
    (event,) = [e for e in stage_events(trace, "a") if e.passage_id == "B"]
    assert event.decision == "not_selected"


# --- G10: a vector list's raw similarity ------------------------------------------------------


async def test_a_traced_vector_list_carries_qdrant_similarity():
    from theoeval.ports import similarity

    _, trace = await _traced("healthy")
    for st in trace.stages:
        if st.stage in ("retrieve:query", "retrieve:hyde") and st.decisions:
            assert [(d.score, d.score_source) for d in st.decisions] == [
                (similarity(d.output_rank), "qdrant_similarity") for d in st.decisions], st.stage_id
    # Keyword search's rank is ordinal only: reading ts_rank would change production's SQL.
    assert all(d.score is None for st in trace.stage_named("retrieve:fts") for d in st.decisions)
    events = [e for e in stage_events(trace, "a") if e.stage == "retrieve:query"]
    assert events and all(e.raw_score is not None and e.score_source == "qdrant_similarity" for e in events)


async def test_an_untraced_search_asks_qdrant_exactly_as_before():
    """Production passes no `scores`: the call is master's, argument for argument."""
    from unittest import mock

    from theoeval.ports import FakePorts

    seen: list[dict] = []
    real = FakePorts.search_vector

    async def spy(self, *args, **kwargs):
        seen.append(kwargs)
        return await real(self, *args, **kwargs)

    with mock.patch.object(FakePorts, "search_vector", spy):
        await run_scenario(_BY_NAME["healthy"])
        untraced = list(seen)
        seen.clear()
        await run_scenario(_BY_NAME["healthy"], trace=StageTrace())
    assert untraced and all("scores" not in kw for kw in untraced)
    assert seen and all("scores" in kw for kw in seen)  # the spy is on the right seam


async def test_the_real_vector_search_reports_similarity_without_changing_its_rows(monkeypatch):
    from types import SimpleNamespace

    from app.rag.collection_scope import CollectionScope
    from app.rag.steps import retrieve_vector

    payload = {"content": "c", "collection": "summa", "document_id": "d", "document_title": "t"}
    points = [SimpleNamespace(id="p1", score=0.91, payload=payload),
              SimpleNamespace(id="bad", score=0.80, payload={"content": "c"}),  # incomplete: skipped
              SimpleNamespace(id="p2", score=0.52, payload=payload)]

    async def query_points(**_):
        return SimpleNamespace(points=points)

    async def not_indexed():
        return False

    monkeypatch.setattr(retrieve_vector, "get_qdrant_client", lambda: SimpleNamespace(query_points=query_points))
    monkeypatch.setattr(retrieve_vector, "searchable_indexed", not_indexed)
    monkeypatch.setattr(retrieve_vector, "read_collection", lambda: "chunks_test")
    scope = CollectionScope("summa")
    plain = await retrieve_vector._search_vector(scope, [0.0], 5, "query")
    scores: dict[str, float] = {}
    traced = await retrieve_vector._search_vector(scope, [0.0], 5, "query", scores=scores)
    assert traced == plain and [r["id"] for r in plain] == ["p1", "p2"]
    assert scores == {"p1": 0.91, "p2": 0.52}  # a skipped point leaves no score
