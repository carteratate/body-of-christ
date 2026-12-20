"""The paid live run's code path (#695, step 4b), on fakes with the network blocked.

No real provider is called: the runner-port fakes (`theoeval/ports.py`) sit under the paid
seams, so every reservation, settlement, capture and refusal runs for real while each
"provider" answers from a script. The money is the production price of the usage the
fakes report (`cost_tracker`'s pinned rates), so reservations and settlements are real
arithmetic on fake calls.
"""
from __future__ import annotations

import contextlib
import dataclasses
import socket
from collections.abc import Mapping
from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path

import pytest

from theoeval import live
from theoeval.artifacts import RunDir, latest_attempts
from theoeval.policy import BudgetExhausted, PolicyRefused
from theoeval.ports import FakePassage, PortScript, fake_ports
from theoeval.records import ArmConfig, Attempt, Passage, ProviderSpan, StageEvent
from theoeval.suites.cache import StageCache
from theoeval.suites.defaults import recorded
from theoeval.suites.fingerprints import code_hashes, stage_fingerprint
from theoeval.suites.plan import (
    CorpusIdentity, ExecutionPlan, build_plan, retrieval_models, retrieval_settings, retrieval_shape,
)
from theoeval.suites.suite import load_suite

CORPUS = CorpusIdentity("test-publication", "test-index", "test-embedding")
AUTHORIZER = "test-operator"


@pytest.fixture(autouse=True)
def no_fsync(monkeypatch):
    """Each appended record is fsynced (artifacts.py); thousands of them make these tests
    slow on some disks, and durability is not what they test."""
    import os

    monkeypatch.setattr(os, "fsync", lambda fd: None)


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    def refuse(*_a, **_k):
        raise AssertionError("the live run's tests must not touch the network")

    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket, "getaddrinfo", refuse)
    monkeypatch.setattr(socket, "create_connection", refuse)


# --- a plan that carries its capture inputs ---------------------------------------------------
# eval2a's follow-up adds ExecutionPlan.capture_inputs; until it lands, this test builds the
# same mapping and proves every input rebuilds its item's key, so the two cannot drift.


@dataclass(frozen=True)
class _PlanWithInputs(ExecutionPlan):
    capture_inputs: Mapping[str, dict] = field(default_factory=dict)


def _arms() -> list[ArmConfig]:
    def arm(arm_id, code, pipeline):
        return ArmConfig(arm_id=arm_id, label=arm_id, hyde=code[0] == "1", dedicated_rerank=code[1] == "1",
                         listwise_rerank=code[2] == "1", pipeline=pipeline)
    return [arm("f111", "111", "fastlane_111"), arm("f110", "110", "fastlane_110"),
            arm("f011", "011", "fastlane_011")]


def make_plan(n_cases: int = 2) -> _PlanWithInputs:
    suite = load_suite("smoke-10")
    suite = dataclasses.replace(suite, cases=suite.cases[:n_cases])
    impl = code_hashes("retrieval")
    plan = build_plan(suite, "fresh-visitor", _arms(), corpus=CORPUS, implementation=impl)
    models, settings = retrieval_models(), retrieval_settings()
    questions = {c.case_id: c.question for c in suite.cases}
    arms = {a.arm_id: a for a in plan.arms}
    inputs: dict[str, dict] = {}
    for item in plan.items:
        value = {"question": questions[item.case_id], "search": item.search, "corpus": CORPUS,
                 "retrieval_shape": retrieval_shape(arms[item.arm_id]), "settings": settings,
                 "models": models, "prompts": {}, "implementation": impl, "draw": item.repetition}
        assert stage_fingerprint("retrieval", value) == item.capture_key
        inputs[item.capture_key] = value
    fields = {f.name: getattr(plan, f.name) for f in dataclasses.fields(ExecutionPlan)}
    return _PlanWithInputs(**fields, capture_inputs=inputs)


# --- providers ---------------------------------------------------------------------------------


def script() -> PortScript:
    """Four passages in every fresh-visitor collection, every provider healthy."""
    passages, vector, fts, cohere = [], {}, {}, {}
    for col in recorded()["collections"]:
        ids = [f"{col}-{n}" for n in range(4)]
        passages += [FakePassage(i, col, f"doc-{col}", f"Work {col}", f"text {i}", position=10 * n,
                                 chapter_key=f"{col}.{n}") for n, i in enumerate(ids)]
        vector[(col, "query")] = ids
        vector[(col, "hyde")] = ids[::-1]
        fts[col] = ids[:2]
        cohere[col] = {i: round(0.9 - 0.1 * n, 2) for n, i in enumerate(ids)}
    listwise = {p.chunk_id: 0.8 for p in passages}
    return PortScript.of(passages, vector=vector, fts=fts, cohere=cohere, listwise=listwise,
                         hyde={c: 1 for c in recorded()["collections"]})


async def full_access(document_ids):
    return {d: "full" for d in document_ids}


@contextlib.asynccontextmanager
async def no_clients():
    yield


@pytest.fixture()
def home(tmp_path) -> Path:
    return tmp_path / "home"


def run(plan, home, *, cap="500", ports_script=None, run_id="live-test", **kw):
    with fake_ports(ports_script or script()) as ports:
        rd = live.run_live(plan, cap_usd=cap, authorized_by=AUTHORIZER, run_id=run_id, home=home,
                           cache=StageCache(home), access=full_access, providers=no_clients, **kw)
    return rd, ports


def _latest(rd: RunDir) -> list[Attempt]:
    return latest_attempts(rd.iter(Attempt))


# --- refusals before any call ---------------------------------------------------------------


@pytest.mark.parametrize("cap,who", [(None, AUTHORIZER), ("0", AUTHORIZER), ("10", ""), ("10", None)])
def test_a_paid_run_refuses_without_a_cap_and_an_authorizer(home, cap, who):
    with fake_ports(script()) as ports, pytest.raises(PolicyRefused):
        live.run_live(make_plan(), cap_usd=cap, authorized_by=who, run_id="r", home=home,  # type: ignore[arg-type]
                      access=full_access, providers=no_clients)
    assert ports.calls == []
    assert not (home / "runs" / "r").exists()


def test_a_cap_below_the_worst_case_refuses_to_start(home):
    plan = make_plan()
    sheet = live.approval(plan, cap_usd="0.01")
    assert not sheet["can_start"] and "below the worst case" in sheet["refusals"][0]
    with pytest.raises(PolicyRefused, match="below the worst case"):
        run(plan, home, cap="0.01")


def test_an_unpriced_model_refuses_a_paid_run(home, monkeypatch):
    from app.config import settings

    monkeypatch.setattr(settings, "rerank_luna_model", "a-model-with-no-price")
    sheet = live.approval(make_plan(), cap_usd="500")
    assert not sheet["can_start"] and "unbounded" in sheet["refusals"][0]
    with pytest.raises(PolicyRefused, match="unbounded"):
        run(make_plan(), home)


def test_a_plan_without_capture_inputs_is_refused(home):
    plan = make_plan()
    fields = {f.name: getattr(plan, f.name) for f in dataclasses.fields(ExecutionPlan)}
    with pytest.raises(PolicyRefused, match="capture inputs"):
        run(ExecutionPlan(**fields), home)


def test_the_approval_shows_the_worst_case_and_the_manifest(home):
    sheet = live.approval(make_plan(), cap_usd="500")
    assert sheet["can_start"] and Decimal(sheet["worst_case_usd"]) > 0
    assert sheet["manifest"]["mode"] == "paid" and sheet["manifest"]["cap_usd"] == "500"
    assert sheet["forecast"]["bounded"] and sheet["dry_run"]["live_calls"].startswith("none")


# --- the run ------------------------------------------------------------------------------------


def test_every_paid_call_is_reserved_and_settled(home):
    plan = make_plan()
    rd, ports = run(plan, home)
    attempts = _latest(rd)
    assert len(attempts) == len(plan.items)
    assert all(a.completion == "completed" and a.source == "live" for a in attempts)
    assert all(a.reserved_usd == 0 and a.spend_usd is not None and a.spend_usd > 0 for a in attempts)
    # Each attempt was first appended with its whole worst case held.
    first = {}
    for a in rd.iter(Attempt):
        first.setdefault(a.attempt_id, a)
    assert all(a.completion == "running" and a.reserved_usd > 0 for a in first.values())
    spans = list(rd.iter(ProviderSpan))
    assert spans and {s.billing for s in spans} == {"paid"}
    for a in attempts:
        mine = [s for s in spans if s.attempt_id == a.attempt_id]
        assert sum((s.cost_usd or Decimal(0)) for s in mine) == a.spend_usd
    assert {s.stage for s in spans} == {"embed", "hyde", "cohere", "listwise"}
    assert rd.manifest().mode == "paid" and rd.manifest().authorized_by == AUTHORIZER
    events = list(rd.iter(StageEvent))
    passages = {p.passage_id for p in rd.iter(Passage)}
    assert events and {e.passage_id for e in events} <= passages
    assert (rd.path / "tables").exists()


def test_a_shared_capture_is_bought_once(home):
    plan = make_plan()
    rd, ports = run(plan, home)
    captures = {i.capture_key for i in plan.items}
    assert len(captures) < len(plan.items)  # f111 and f110 share a retrieval shape
    assert ports.count("embed") == len(captures)
    hyde_captures = {i.capture_key for i in plan.items if i.arm_id != "f011"}
    assert ports.count("hyde") == len(hyde_captures)
    assert StageCache(home).keys("retrieval") == frozenset(captures)


def test_a_rerun_rebuys_no_retrieval(home):
    plan = make_plan()
    run(plan, home, run_id="first")
    rd, ports = run(plan, home, run_id="second")
    assert all(a.completion == "completed" for a in _latest(rd))
    for port in ("embed", "hyde", "vector", "fts", "positions"):
        assert ports.count(port) == 0, port
    assert {s.stage for s in rd.iter(ProviderSpan)} == {"cohere", "listwise"}
    # A replayed capture still traces its retrieval stages.
    stages = {e.stage for e in rd.iter(StageEvent)}
    assert {"retrieve:query", "fuse", "eligibility"} <= stages


def test_a_degraded_capture_is_not_cached(home):
    s = script()
    s.vector[("summa", "hyde")] = TimeoutError("qdrant timed out")
    plan = make_plan(1)
    rd, ports = run(plan, home, ports_script=s)
    # The two HyDE arms share a capture that recorded the failed path: neither caches it,
    # so each bought its own. The no-HyDE arm's capture was healthy and is cached.
    no_hyde = {i.capture_key for i in plan.items if i.arm_id == "f011"}
    assert StageCache(home).keys("retrieval") == frozenset(no_hyde)
    assert ports.count("embed") == len(plan.items)


def test_a_failed_call_settles_at_its_reservation(home):
    s = script()
    s.cohere["summa"] = RuntimeError("cohere 500")
    rd, _ = run(make_plan(1), home, ports_script=s)
    spans = [sp for sp in rd.iter(ProviderSpan) if sp.stage == "cohere"]
    failed = [sp for sp in spans if not sp.usage_known]
    assert failed and all(sp.cost_usd and sp.cost_usd > 0 for sp in failed)
    healthy = [sp for sp in spans if sp.usage_known]
    assert healthy and max(sp.cost_usd for sp in healthy) < min(sp.cost_usd for sp in failed)  # type: ignore[type-var]


# --- the cap --------------------------------------------------------------------------------------


def test_an_item_the_cap_cannot_cover_is_not_started(home, monkeypatch):
    plan = make_plan()
    real = live.item_budget
    calls = {"n": 0}

    def budget(*a, **kw):
        calls["n"] += 1
        b = real(*a, **kw)
        return b if calls["n"] < 3 else dataclasses.replace(b, total=Decimal("1000000"))

    monkeypatch.setattr(live, "item_budget", budget)
    with pytest.raises(BudgetExhausted, match="resumable"):
        run(plan, home)
    rd = RunDir.open("live-test", home)
    attempts = _latest(rd)
    assert len(attempts) == 2 and all(a.completion == "completed" for a in attempts)


def test_a_call_above_its_reservation_stops_the_run_after_recording_it(home, monkeypatch):
    real = live.item_budget

    def tiny(*a, **kw):
        b = real(*a, **kw)
        return dataclasses.replace(b, embed=Decimal("0.000001"))

    monkeypatch.setattr(live, "item_budget", tiny)
    with pytest.raises(BudgetExhausted, match="above its worst case"):
        run(make_plan(), home)
    rd = RunDir.open("live-test", home)
    (a,) = _latest(rd)
    assert a.completion == "failed" and a.reason == "budget_exhausted" and a.reserved_usd == 0
    assert a.spend_usd and a.spend_usd > Decimal("0.000001")


def test_a_stopped_run_resumes_and_carries_its_spend(home, monkeypatch):
    plan = make_plan()
    real = live.item_budget
    calls = {"n": 0}

    def budget(*a, **kw):
        calls["n"] += 1
        b = real(*a, **kw)
        return b if calls["n"] != 2 else dataclasses.replace(b, total=Decimal("1000000"))

    monkeypatch.setattr(live, "item_budget", budget)
    with pytest.raises(BudgetExhausted):
        run(plan, home)
    spent_before = sum(a.spend_usd or 0 for a in _latest(RunDir.open("live-test", home)))
    monkeypatch.setattr(live, "item_budget", real)
    rd, _ = run(plan, home)
    attempts = _latest(rd)
    assert len(attempts) == len(plan.items) and all(a.completion == "completed" for a in attempts)
    assert sum(a.spend_usd or 0 for a in attempts) > spent_before


def test_a_resume_refuses_a_different_cap_or_authorizer(home):
    plan = make_plan(1)
    run(plan, home)
    with pytest.raises(PolicyRefused, match="different cap"):
        run(plan, home, cap="600")
    with fake_ports(script()), pytest.raises(PolicyRefused, match="different cap"):
        live.run_live(plan, cap_usd="500", authorized_by="someone-else", run_id="live-test", home=home,
                      access=full_access, providers=no_clients)


def test_a_crash_mid_request_blocks_the_resume(home):
    plan = make_plan(1)
    rd, _ = run(plan, home)
    last = _latest(rd)[0]
    rd.append(last.model_copy(update={"completion": "running", "reserved_usd": Decimal("1")}))
    with pytest.raises(PolicyRefused, match="still holds"):
        run(plan, home)


# --- the runner's replay ------------------------------------------------------------------------


@pytest.mark.parametrize("name", ["healthy", "failures", "focused_bible"])
async def test_a_replayed_capture_reranks_exactly_as_a_fresh_run(name):
    import random

    from app.rag.pipelines import runner
    from app.rag.pipelines.registry import PIPELINES
    from app.rag.pipelines.trace import StageTrace
    from app.rag.search_plan import resolve_search_plan
    from tests.runner_scenarios import SCENARIOS, snapshot

    sc = next(s for s in SCENARIOS if s.name == name)
    plan = resolve_search_plan(sc.collections, sc.quota)
    config = PIPELINES[sc.pipeline]
    captured: list[runner.Retrieved] = []

    async def once(**kw) -> tuple[dict, StageTrace, list]:
        trace = StageTrace()
        random.seed(1234)
        with fake_ports(sc.script()) as ports:
            result = await runner.run(config, "q", list(plan.collections), plan.quota, search_plan=plan,
                                      trace=trace, **kw)
        return snapshot(result, []), trace, ports.calls

    fresh, fresh_trace, fresh_calls = await once(on_retrieved=captured.append)
    restored = runner.Retrieved.from_json(captured[0].to_json())
    replay, replay_trace, replay_calls = await once(retrieved=restored)
    for snap in (fresh, replay):
        snap["result"].pop("cost_breakdown"); snap["result"].pop("total_cost")
    assert replay == fresh
    assert [(s.stage_id, s.parent_ids, s.decisions) for s in replay_trace.stages] == [
        (s.stage_id, s.parent_ids, s.decisions) for s in fresh_trace.stages]
    retrieval_ports = {"embed", "hyde", "vector", "fts", "positions"}
    assert not [c for c in replay_calls if c[0] in retrieval_ports]
    assert [c for c in replay_calls if c[0] not in retrieval_ports] == [
        c for c in fresh_calls if c[0] not in retrieval_ports]


def test_a_resume_counts_the_earlier_spend_against_the_cap(home, monkeypatch):
    """The policy is rebuilt from the stored attempts (SpendPolicy.from_manifest): an item
    whose worst case fits the cap alone, but not the cap less what was spent, is refused."""
    plan = make_plan()
    real = live.item_budget
    calls = {"n": 0}

    def stop_second(*a, **kw):
        calls["n"] += 1
        b = real(*a, **kw)
        return b if calls["n"] != 2 else dataclasses.replace(b, total=Decimal("1000000"))

    monkeypatch.setattr(live, "item_budget", stop_second)
    with pytest.raises(BudgetExhausted):
        run(plan, home)
    spent = sum((a.spend_usd or Decimal(0)) for a in _latest(RunDir.open("live-test", home)))
    assert spent > 0
    cap = Decimal("500")

    def just_over(*a, **kw):
        return dataclasses.replace(real(*a, **kw), total=cap - spent + Decimal("0.000001"))

    monkeypatch.setattr(live, "item_budget", just_over)
    with pytest.raises(BudgetExhausted, match=f"spent {spent}"):
        run(plan, home)
    assert len(_latest(RunDir.open("live-test", home))) == 1  # nothing new started
