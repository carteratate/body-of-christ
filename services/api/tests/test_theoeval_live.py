"""The paid live run's code path (#695, step 4b), on fakes with the network blocked.

No real provider is called: the runner-port fakes (`theoeval/ports.py`) sit under the paid
seams, so every reservation, settlement, capture and refusal runs for real while each
"provider" answers from a script. The money is the production price of the usage the
fakes report (`cost_tracker`'s pinned rates), so reservations and settlements are real
arithmetic on fake calls.
"""
from __future__ import annotations

import contextlib
import json
import dataclasses
import socket
from decimal import Decimal
from pathlib import Path

import pytest

from theoeval import corpus_identity, live
from theoeval.artifacts import RunDir, latest_attempts
from theoeval.calibration.sources import Source
from theoeval.forecast import MAX_CARD_TOKENS
from theoeval.policy import BudgetExhausted, PolicyRefused, SpendPolicy, WorstCaseExceeded
from theoeval.ports import FakePassage, PortScript, fake_ports
from theoeval.records import ArmConfig, Attempt, Passage, ProviderSpan, StageEvent, corpus_doubtful
from theoeval.suites.cache import CacheError, StageCache
from theoeval.suites.defaults import recorded
from theoeval.suites.fingerprints import stage_fingerprint
from theoeval.suites.plan import (
    CorpusIdentity, ExecutionPlan, build_plan,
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


# --- the plan -----------------------------------------------------------------------------------


def _arms() -> list[ArmConfig]:
    def arm(arm_id, code, pipeline):
        return ArmConfig(arm_id=arm_id, label=arm_id, hyde=code[0] == "1", dedicated_rerank=code[1] == "1",
                         listwise_rerank=code[2] == "1", pipeline=pipeline)
    return [arm("f111", "111", "fastlane_111"), arm("f110", "110", "fastlane_110"),
            arm("f011", "011", "fastlane_011")]


def plan_suite(n_cases: int):
    suite = load_suite("smoke-10")
    return dataclasses.replace(suite, cases=suite.cases[:n_cases])


def make_plan(n_cases: int = 2) -> ExecutionPlan:
    suite = plan_suite(n_cases)
    plan = build_plan(suite, "fresh-visitor", _arms(), corpus=CORPUS)
    assert all(stage_fingerprint("retrieval", plan.capture_inputs[i.capture_key]) == i.capture_key
               for i in plan.items)
    return plan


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


async def same_corpus():
    return CORPUS


def run_live(plan, **kw):
    """``live.run_live`` on a corpus that stays the plan's, unless the test names another."""
    return live.run_live(plan, **{"corpus": (same_corpus, same_corpus), **kw})


@pytest.fixture()
def home(tmp_path) -> Path:
    return tmp_path / "home"


def run(plan, home, *, cap="500", ports_script=None, run_id="live-test", **kw):
    with fake_ports(ports_script or script()) as ports:
        rd = run_live(plan, cap_usd=cap, authorized_by=AUTHORIZER, run_id=run_id, home=home,
                           cache=StageCache(home), access=full_access, providers=no_clients, **kw)
    return rd, ports


def _latest(rd: RunDir) -> list[Attempt]:
    return latest_attempts(rd.iter(Attempt))


# --- refusals before any call ---------------------------------------------------------------


@pytest.mark.parametrize("cap,who", [(None, AUTHORIZER), ("0", AUTHORIZER), ("10", ""), ("10", None)])
def test_a_paid_run_refuses_without_a_cap_and_an_authorizer(home, cap, who):
    with fake_ports(script()) as ports, pytest.raises(PolicyRefused):
        run_live(make_plan(), cap_usd=cap, authorized_by=who, run_id="r", home=home,  # type: ignore[arg-type]
                      access=full_access, providers=no_clients)
    assert ports.calls == []
    assert not (home / "runs" / "r").exists()


def test_a_cap_below_the_worst_case_refuses_to_start(home):
    plan = make_plan()
    sheet = live.approval(plan, cap_usd="0.01")
    assert not sheet["can_start"] and "below the next search's worst case" in sheet["refusals"][0]
    with pytest.raises(PolicyRefused, match="below the next search's worst case"):
        run(plan, home, cap="0.01")
    assert not (home / "runs" / "live-test").exists()  # a refused run writes nothing


def test_an_unpriced_model_refuses_a_paid_run(home, monkeypatch):
    from app.config import settings

    monkeypatch.setattr(settings, "rerank_luna_model", "a-model-with-no-price")
    sheet = live.approval(make_plan(), cap_usd="500")
    assert not sheet["can_start"] and "unbounded" in sheet["refusals"][0]
    with pytest.raises(PolicyRefused, match="unbounded"):
        run(make_plan(), home)


def test_a_plan_without_capture_inputs_is_refused(home):
    with pytest.raises(PolicyRefused, match="capture inputs"):
        run(dataclasses.replace(make_plan(), capture_inputs={}), home)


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
    paid = [s for s in rd.iter(ProviderSpan) if not s.cache_hit]
    assert {s.stage for s in paid} == {"cohere", "listwise"}
    # The retrieval each attempt reused is there as shared work: nothing spent again.
    shared = [s for s in rd.iter(ProviderSpan) if s.cache_hit]
    assert shared and {s.stage for s in shared} <= {"embed", "hyde"}
    assert all(s.cost_usd == 0 and s.standalone_cost_usd is not None and s.parent_span_id for s in shared)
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
    with pytest.raises(BudgetExhausted, match="Stopped at the cap after 2 of"):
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
    with pytest.raises(WorstCaseExceeded, match="above its worst case") as stop:
        run(make_plan(), home)
    assert "the bound the cap relies on was wrong" in str(stop.value)
    assert "Stopped at the cap" not in str(stop.value)  # not reported as an ordinary stop
    rd = RunDir.open("live-test", home)
    (a,) = _latest(rd)
    assert a.completion == "abandoned" and a.reason == "budget_exhausted" and a.reserved_usd == 0
    assert a.spend_usd and a.spend_usd > Decimal("0.000001")
    # It bought nothing after the call that overshot.
    assert {sp.stage for sp in rd.iter(ProviderSpan)} == {"embed"}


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
        run_live(plan, cap_usd="500", authorized_by="someone-else", run_id="live-test", home=home,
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


# --- review round 1 ---------------------------------------------------------------------------


def test_a_replayed_attempt_claims_no_latency_or_cost_comparison(home):
    plan = make_plan(1)
    rd, _ = run(plan, home)
    attempts = {a.arm_id: a for a in _latest(rd)}
    buyer_first = min((i for i in plan.items if i.arm_id in ("f111", "f110")), key=lambda i: i.seq)
    buyer, replayer = attempts[buyer_first.arm_id], attempts[({"f111", "f110"} - {buyer_first.arm_id}).pop()]
    assert buyer.latency_eligible and buyer.reason is None
    assert not replayer.latency_eligible and not replayer.cost_eligible
    assert replayer.reason == "retrieval replayed from a shared capture"


def test_a_cohere_reservation_refused_inside_its_gather_still_stops_the_run(home, monkeypatch):
    real = live.item_budget

    def budget(*a, **kw):
        b = real(*a, **kw)
        return dataclasses.replace(b, cohere=Decimal("10000"))  # the item check passes; a call cannot

    monkeypatch.setattr(live, "item_budget", budget)
    with pytest.raises(BudgetExhausted, match="Stopped at the cap"):
        _, ports = run(make_plan(1), home)
    rd = RunDir.open("live-test", home)
    (a,) = _latest(rd)
    assert a.completion == "abandoned" and a.reason == "budget_exhausted" and a.reserved_usd == 0
    stages = {sp.stage for sp in rd.iter(ProviderSpan)}
    assert "cohere" not in stages and "listwise" not in stages


def test_a_crash_outside_the_pipeline_records_the_spend_and_stays_resumable(home):
    async def broken(document_ids):
        raise RuntimeError("documents lookup down")

    plan = make_plan(1)
    with fake_ports(script()), pytest.raises(RuntimeError, match="lookup down"):
        run_live(plan, cap_usd="500", authorized_by=AUTHORIZER, run_id="live-test", home=home,
                      access=broken, providers=no_clients)
    rd = RunDir.open("live-test", home)
    (a,) = _latest(rd)
    assert a.completion == "failed" and a.reserved_usd == 0 and a.reason.startswith("RuntimeError")
    assert a.spend_usd and a.spend_usd == sum(sp.cost_usd or 0 for sp in rd.iter(ProviderSpan))
    rd, _ = run(plan, home)  # not blocked: the resume retries it, as a new attempt
    latest = {(x.case_id, x.arm_id): x for x in _latest(rd)}
    assert len(latest) == len(plan.items) and all(x.completion == "completed" for x in latest.values())
    retry = next(x for x in _latest(rd) if x.parent_attempt_id == a.attempt_id)
    assert retry.completion == "completed"


def test_a_cache_failure_does_not_abort_a_paid_search(home, monkeypatch):
    from theoeval.suites.cache import CacheError

    def refuse(self, stage, inputs, value):
        raise CacheError("entries never change")

    monkeypatch.setattr(StageCache, "put", refuse)
    plan = make_plan(1)
    rd, ports = run(plan, home)
    assert all(a.completion == "completed" for a in _latest(rd))
    assert ports.count("embed") == len(plan.items)  # nothing cached, so nothing shared


def test_a_plan_whose_inputs_do_not_rebuild_their_keys_is_refused(home):
    plan = make_plan(1)
    key = plan.items[0].capture_key
    bad = {**plan.capture_inputs, key: {**plan.capture_inputs[key], "draw": 99}}
    with pytest.raises(PolicyRefused, match="do not match"):
        run(dataclasses.replace(plan, capture_inputs=bad), home)


# --- the run's own text store (judging.md: "A live capture must write it") ---------------


def _texts(rd):
    from theoeval.calibration.sources import JsonlTextStore

    return JsonlTextStore(rd.path / live.TEXTS)  # hash-checks every line


def test_every_recorded_passage_has_its_text_beside_the_records(home):
    rd, _ = run(make_plan(1), home)
    store = _texts(rd)
    passages = list(rd.iter(Passage))
    assert passages and all(store.get(p.content_sha256) is not None for p in passages)
    lines = (rd.path / live.TEXTS).read_text("ascii").split("\n")
    assert lines[-1] == "" and len(lines) - 1 == len(store.texts)  # each hash once, ASCII


def test_a_resumed_run_adds_its_new_texts_and_repeats_none(home, monkeypatch):
    plan = make_plan()
    real = live.item_budget
    calls = {"n": 0}

    def stop_second(*a, **kw):
        calls["n"] += 1
        b = real(*a, **kw)
        return b if calls["n"] != 2 else dataclasses.replace(b, total=Decimal("1000000"))

    s = script()
    s.passages["summa-3"] = dataclasses.replace(s.passages["summa-3"], text="late\u2028line\x85end")
    monkeypatch.setattr(live, "item_budget", stop_second)
    with pytest.raises(BudgetExhausted):
        run(plan, home, ports_script=s)
    rd = RunDir.open("live-test", home)
    # A crash left half a line, and the run resumes past it.
    with (rd.path / live.TEXTS).open("ab") as f:
        f.write(b'{"content_sha256": "abc", "cont')
    monkeypatch.setattr(live, "item_budget", real)
    rd, _ = run(plan, home, ports_script=s)
    store = _texts(rd)
    hashes = [json.loads(x)["content_sha256"]
              for x in (rd.path / live.TEXTS).read_text("ascii").split("\n") if x]
    assert len(hashes) == len(set(hashes)) == len(store.texts)
    assert all(store.get(p.content_sha256) is not None for p in rd.iter(Passage))
    assert any("\u2028" in t for t in store.texts.values())


def test_the_text_store_reader_skips_a_torn_tail_and_odd_line_breaks(tmp_path):
    from theoeval.calibration.sources import JsonlTextStore
    from theoeval.hashing import sha256

    text = "a\u2028b\x85c\u2029d"
    path = tmp_path / "texts.jsonl"
    body = json.dumps({"content_sha256": sha256(text), "content": text}, ensure_ascii=False)
    path.write_text(body + "\n" + '{"content_sha256": "x", "con', "utf-8")
    assert JsonlTextStore(path).get(sha256(text)) == text


# --- a cap below the whole plan's worst case (trial kit) ----------------------------------------


def test_a_cap_covering_one_search_starts_and_says_what_it_covers():
    plan = make_plan()
    sheet = live.approval(plan, cap_usd="500")
    needs = Decimal(sheet["start_needs_usd"])
    assert Decimal(sheet["plan_worst_usd"]) < Decimal(sheet["worst_case_usd"])
    small = live.approval(plan, cap_usd=str(needs))
    assert small["can_start"] and "stops cleanly at the cap" in small["cap_covers"]
    assert "whole plan" in sheet["cap_covers"]
    below = live.approval(plan, cap_usd=str(needs - Decimal("0.000001")))
    assert not below["can_start"]


def test_a_small_cap_stops_cleanly_after_what_it_covers_and_never_passes_it(home):
    plan = make_plan()
    needs = Decimal(live.approval(plan, cap_usd="500")["start_needs_usd"])
    cap = needs + Decimal("0.001")  # one search at its worst, with a little left over
    with pytest.raises(BudgetExhausted, match=r"Stopped at the cap after \d+ of \d+ searches") as stop:
        run(plan, home, cap=str(cap))
    assert "new --run-id with a higher cap" in str(stop.value)
    rd = RunDir.open("live-test", home)
    attempts = _latest(rd)
    done = [a for a in attempts if a.completion == "completed"]
    assert 1 <= len(done) < len(plan.items) and len(done) == len(attempts)
    assert f"after {len(done)} of {len(plan.items)} searches" in str(stop.value)
    spent = sum((a.spend_usd or Decimal(0)) for a in attempts)
    assert 0 < spent <= cap
    assert sum((s.cost_usd or Decimal(0)) for s in rd.iter(ProviderSpan)) <= cap
    assert (rd.path / "tables").exists()  # what it bought is exported for the dashboard


def test_the_forecast_says_where_each_worst_case_comes_from():
    from theoeval.forecast import forecast

    f = forecast(make_plan()).to_json()
    notes = {s["stage"]: s["note"] for s in f["stages"]}
    assert "SDK tries" in notes["cohere"] and "6,000 tokens" in notes["listwise"]
    assert f["item_worst_max_usd"] and f["item_worst_max_usd"] < f["worst_case_usd"]


def test_a_cap_stop_comes_where_the_next_search_no_longer_fits(home, monkeypatch):
    """Every call settles at its whole reservation (as if each cost its worst case): the run
    finishes exactly the searches the cap covers, never spends past it, and stops where the
    next search's worst case no longer fits."""
    monkeypatch.setattr(live._Meter, "retried", True)  # usage unknown: settle at the reservation
    plan = make_plan()
    needs = Decimal(live.approval(plan, cap_usd="500")["start_needs_usd"])
    cap = needs + Decimal("0.0001")
    with pytest.raises(BudgetExhausted, match="Stopped at the cap"):
        run(plan, home, cap=str(cap))
    rd = RunDir.open("live-test", home)
    done = [a for a in _latest(rd) if a.completion == "completed"]
    spent = sum((s.cost_usd or Decimal(0)) for s in rd.iter(ProviderSpan))
    assert done and spent <= cap
    nxt = plan.items[len(done)]
    cached = StageCache(home).keys("retrieval")
    assert cap - spent < live._ITEM_BUDGET(plan, nxt, cached_keys=cached).total


# --- requests an SDK sends inside one call --------------------------------------------------


def _session(cap: str) -> live.PaidSession:
    s = live.PaidSession(SpendPolicy(mode="paid", cap_usd=Decimal(cap), authorized_by=AUTHORIZER))
    s.begin("a-1", live.CallBudget(embed=Decimal("0.01"), requests={"embed": 4, "cohere": 3}))
    return s


def _call(session, stage, reservation, send):
    import asyncio

    async def go():
        with live._metered_transport():
            return await session.call(stage, Decimal(reservation), None, send, lambda e: False)

    return asyncio.run(go())


def test_every_paid_sdk_client_sends_through_the_meter():
    """Each provider's client, built as production builds it, sends through a class the
    meter patches: an SDK that moves to another HTTP library fails here, not on a bill."""
    import anthropic
    import cohere
    import openai

    clients = [openai.AsyncOpenAI(api_key="test")._client, anthropic.AsyncAnthropic(api_key="test")._client,
               cohere.AsyncClientV2(api_key="test")._client_wrapper.httpx_client.httpx_client,
               # A synchronous port (the citation proposer's) runs its SDK's sync client in a thread.
               openai.OpenAI(api_key="test")._client, anthropic.Anthropic(api_key="test")._client]
    with live._metered_transport():
        for c in clients:
            assert getattr(type(c).send, "theoeval_metered", False), type(c).__mro__


def test_an_sdk_retry_settles_the_call_at_its_whole_reservation():
    """OpenAI retries a 500 inside the call, on its own default HTTP client; only the final
    response reports usage, so the meter alone makes the call charge its whole reservation."""
    import httpx2
    import openai

    def reply(status):
        if status != 200:
            return httpx2.Response(status, json={"error": {"message": "x"}})
        return httpx2.Response(200, json={"object": "list", "model": "m", "data": [
            {"object": "embedding", "index": 0, "embedding": [0.1]}],
            "usage": {"prompt_tokens": 1, "total_tokens": 1}})

    def run_with(statuses):
        replies, sent = iter(statuses), []

        def handler(request):
            sent.append(request)
            return reply(next(replies))

        client = openai.AsyncOpenAI(api_key="test", base_url="http://fake.invalid/v1", max_retries=2)
        client._client = type(client._client)(transport=httpx2.MockTransport(handler))

        async def send(tracker):
            r = await client.embeddings.create(input="x", model="text-embedding-3-large")
            tracker.record("embed", "text-embedding-3-large", r.usage.prompt_tokens, 0)
            return r

        session = _session("1")
        _call(session, "embed", "0.01", send)
        return session, sent

    clean, sent = run_with([200])  # the control: priced usage, no retry, settled at its usage
    assert len(sent) == 1 and clean.spans[0].usage_known and clean.spans[0].cost_usd < Decimal("0.01")
    retried, sent = run_with([500, 200])
    assert len(sent) == 2
    (span,) = retried.spans
    assert span.cost_usd == Decimal("0.01") and not span.usage_known
    assert retried.policy.spent == Decimal("0.01") and retried.policy.reserved == 0


def test_requests_beyond_those_priced_are_reserved_first_or_never_sent():
    """A loop around the SDK (Cohere's 429 loop, say) sends more requests than the call's
    reservation was priced for: each extra one reserves the call's worst case again, and
    the one the cap cannot cover is never sent."""
    import httpx

    sent = []
    client = httpx.AsyncClient(transport=httpx.MockTransport(lambda r: sent.append(r) or httpx.Response(429)))

    async def storm(tracker):
        for _ in range(10):
            await client.get("http://fake.invalid/rerank")

    session = _session("0.05")  # the call's 0.01 plus four more at most
    with pytest.raises(BudgetExhausted):
        _call(session, "cohere", "0.01", storm)
    assert len(sent) == 3 + 4  # three priced, four reserved again, the eighth refused unsent
    assert session.policy.spent <= Decimal("0.05") and session.policy.reserved == 0
    assert session.exhausted is not None  # the attempt buys nothing more


# --- shared work counted once (gap O5) ------------------------------------------------------


def test_shared_retrieval_is_paid_once_and_carried_by_every_attempt_that_reused_it(home):
    plan = make_plan()
    rd, _ = run(plan, home)
    spans = list(rd.iter(ProviderSpan))
    paid = {s.span_id: s for s in spans if not s.cache_hit}
    shared = [s for s in spans if s.cache_hit]
    assert all(s.standalone_cost_usd == s.cost_usd for s in paid.values())  # live calls price themselves
    assert shared, "f110 replays f111's capture"
    for s in shared:
        bought = paid[s.parent_span_id]
        assert bought.attempt_id != s.attempt_id and bought.stage == s.stage
        assert s.standalone_cost_usd == bought.standalone_cost_usd and s.cost_usd == 0
        assert s.start_ns == s.end_ns  # no time of its own
    # Money: each attempt's spend is its own paid calls; the total counts shared work once.
    attempts = _latest(rd)
    assert sum(a.spend_usd or 0 for a in attempts) == sum(s.cost_usd or 0 for s in paid.values())
    reusers = {s.attempt_id for s in shared}
    replayed = {a.attempt_id for a in attempts if a.reason == "retrieval replayed from a shared capture"}
    assert reusers == replayed


def test_the_cost_view_counts_shared_work_once_and_each_setup_standalone(home):
    from theoeval.export import export_run
    from theoeval.readapi import RunReader
    from theoeval.views import Views

    plan = make_plan()
    rd, _ = run(plan, home)
    export_run(rd)
    cost = Views(RunReader(rd.path)).cost()
    spans = list(rd.iter(ProviderSpan))
    paid = [s for s in spans if not s.cache_hit]
    shared = [s for s in spans if s.cache_hit]
    assert sum(row["calls"] for row in cost["by_stage"].values()) == len(paid)
    assert sum(row["reused"] for row in cost["by_stage"].values()) == len(shared)
    assert sum(row["estimate"] for row in cost["by_stage"].values()) == pytest.approx(
        float(sum(s.standalone_cost_usd or 0 for s in paid)))
    by_arm = {a["arm_id"]: a for a in cost["arms_data"]}
    # Each setup's estimate carries the retrieval it reused, as if it ran alone.
    arms = {a.arm_id for a in plan.arms}
    assert sum(by_arm[a]["shared"]["value"] for a in arms) == pytest.approx(
        float(sum(s.standalone_cost_usd or 0 for s in shared))) and shared
    assert sum(by_arm[a]["estimate"]["value"] for a in arms) == pytest.approx(
        float(sum(s.standalone_cost_usd or 0 for s in spans)))
    total_spend = sum(by_arm[a]["spend"]["value"] for a in arms)
    assert total_spend == pytest.approx(float(sum(s.cost_usd or 0 for s in paid)))


def _cost(rd, cohort=None):
    from theoeval.export import export_run
    from theoeval.readapi import RunReader
    from theoeval.views import Views

    export_run(rd)
    return Views(RunReader(rd.path), cohort=cohort)


def test_a_second_run_counts_the_retrieval_it_reused_once_with_a_parent_naming_the_first_run(home):
    plan = make_plan()
    run(plan, home, run_id="first")
    rd, _ = run(plan, home, run_id="second")
    shared = [s for s in rd.iter(ProviderSpan) if s.cache_hit]
    own = {s.span_id for s in rd.iter(ProviderSpan) if not s.cache_hit}
    assert shared and all(s.parent_span_id.startswith("first/") for s in shared)
    assert not {s.parent_span_id for s in shared} & own  # never a link to an unrelated call
    by_stage = _cost(rd).cost()["by_stage"]
    first_paid = {s.span_id: s for s in RunDir.open("first", home).iter(ProviderSpan) if not s.cache_hit}
    bought = {p.split("/", 1)[1] for p in {s.parent_span_id for s in shared}}
    for stage in ("embed", "hyde"):
        assert by_stage[stage]["calls"] == sum(1 for b in bought if first_paid[b].stage == stage)
        assert by_stage[stage]["calls"] + by_stage[stage]["reused"] == sum(1 for s in shared if s.stage == stage)


def test_a_cohort_without_the_buyer_still_counts_the_retrieval_once(home):
    plan = make_plan()
    rd, _ = run(plan, home)
    shared = [s for s in rd.iter(ProviderSpan) if s.cache_hit]
    reuser_arms = {a.arm_id for a in _latest(rd) if a.attempt_id in {s.attempt_id for s in shared}}
    arm = sorted(reuser_arms)[0]
    attempts = {a.attempt_id for a in _latest(rd) if a.arm_id == arm}
    mine = [s for s in shared if s.attempt_id in attempts]
    stages = _cost(rd, cohort=[arm]).cost()["by_stage"]
    for stage in {s.stage for s in mine}:
        parents = {s.parent_span_id for s in mine if s.stage == stage}
        paid_here = sum(1 for s in rd.iter(ProviderSpan)
                        if not s.cache_hit and s.attempt_id in attempts and s.stage == stage)
        assert stages[stage]["calls"] == paid_here + len(parents)


def _tamper_cache(home, change):
    """Rewrite every cached retrieval entry's value in place (the key checks only inputs)."""
    import json

    files = list((home / "cache").rglob("*.json"))
    assert files
    for f in files:
        entry = json.loads(f.read_text("utf-8"))
        if entry.get("stage") == "retrieval":
            change(entry["value"])
            f.write_text(json.dumps(entry, sort_keys=True) + "\n", "utf-8")


@pytest.mark.parametrize("damage", ["old_cache", "bad_span"])
def test_an_old_cache_or_a_bad_cached_span_never_stops_the_run(home, damage):
    plan = make_plan()
    run(plan, home, run_id="first")

    def change(value):
        if damage == "old_cache":
            value.pop(live.BOUGHT_SPANS, None)
            value.pop(live.BOUGHT_RUN, None)
        else:
            value[live.BOUGHT_SPANS] = [{"stage": "no-such-stage"}]

    _tamper_cache(home, change)
    rd, ports = run(plan, home, run_id="second")
    assert all(a.completion == "completed" for a in _latest(rd))
    assert ports.count("embed") == 0  # the captures were replayed, not rebought
    assert not [s for s in rd.iter(ProviderSpan) if s.cache_hit]  # nothing to copy, nothing stopped


def test_a_replay_that_fails_later_still_carries_the_retrieval_it_used(home, monkeypatch):
    from app.rag.steps import rerank

    plan = make_plan()
    run(plan, home, run_id="first")

    async def broken(*a, **kw):
        raise RuntimeError("rerank down")

    monkeypatch.setattr(rerank, "run", broken)
    rd, _ = run(plan, home, run_id="second")
    failed = [a for a in rd.iter(Attempt) if a.completion == "failed"]
    copies = {s.attempt_id for s in rd.iter(ProviderSpan) if s.cache_hit}
    assert failed and {a.attempt_id for a in failed} <= copies


def test_shared_copies_take_no_place_in_any_timing(home):
    plan = make_plan()
    rd, _ = run(plan, home)
    views = _cost(rd)
    shared = [s for s in rd.iter(ProviderSpan) if s.cache_hit]
    aid = shared[0].attempt_id
    waterfall = views.latency(attempt_id=aid)["waterfall"]
    assert not {s.span_id for s in shared} & {sp["span_id"] for sp in waterfall["spans"]}
    path_ids, _ = views._paths[aid]
    assert not path_ids & {s.span_id for s in shared}


# --- the corpus's identity ------------------------------------------------------------------


def _answers(*identities):
    """A corpus reader that gives each identity in turn, then the last one for ever."""
    left = list(identities)

    async def read():
        return left.pop(0) if len(left) > 1 else left[0]
    return read


OTHER = CorpusIdentity("next-publication", "next-index", "test-embedding")


def test_a_plan_that_does_not_name_its_corpus_is_refused_and_never_cached(home):
    plan = build_plan(plan_suite(1), "fresh-visitor", _arms(), corpus=CorpusIdentity("unresolved", "i", "e"))
    assert "--resolve-corpus" in " ".join(live.approval(plan, cap_usd="500")["refusals"])
    with pytest.raises(PolicyRefused, match="publication"):
        run(plan, home)
    inputs = next(iter(plan.capture_inputs.values()))
    with pytest.raises(CacheError):
        StageCache(home).put("retrieval", inputs, {"candidates": []})
    assert StageCache(home).get("retrieval", inputs) is None


def test_a_run_refuses_a_plan_made_for_another_corpus_before_any_call(home):
    with fake_ports(script()) as ports, pytest.raises(PolicyRefused, match="plan again"):
        run_live(make_plan(), cap_usd="500", authorized_by=AUTHORIZER, run_id="live-test", home=home,
                 cache=StageCache(home), access=full_access, providers=no_clients,
                 corpus=(_answers(OTHER), _answers(CORPUS)))
    assert ports.calls == [] and not (home / "runs" / "live-test").exists()


def test_a_publish_during_the_run_sets_its_searches_aside_and_stops_it(home):
    plan = make_plan(2)
    with pytest.raises(live.CorpusChanged, match="next-publication"):
        run(plan, home, corpus=(_answers(CORPUS), _answers(CORPUS, OTHER)))
    ran = _latest(RunDir.open("live-test", home))
    assert len(ran) == 2 and all(a.spend_usd > 0 for a in ran)
    assert all(corpus_doubtful(a) and not (a.quality_eligible or a.latency_eligible) for a in ran)
    assert not StageCache(home).keys("retrieval")
    assert Source.load("live-test", home).attempts == []  # nor do they reach a judge's pool


@pytest.mark.parametrize("cap", ["500", "small"])
def test_a_repair_in_place_sets_the_whole_sessions_searches_aside(home, cap):
    plan = make_plan(1)
    if cap == "small":  # stops at the cap: the searches it did buy are still checked
        cap = str(live.item_budget(plan, plan.items[0], cached_keys=frozenset(),
                                   max_card_tokens=MAX_CARD_TOKENS).total)
    repaired = CorpusIdentity("test-publication+other", CORPUS.vector_index, CORPUS.embedding_version)
    with pytest.raises(live.CorpusChanged):
        run(plan, home, cap=cap, corpus=(_answers(CORPUS, repaired), _answers(CORPUS)))
    ran = _latest(RunDir.open("live-test", home))
    assert ran and not any(a.quality_eligible for a in ran)
    assert not StageCache(home).keys("retrieval")


def _interrupt_after(n: int):
    """A quick reader that raises Ctrl-C's exception once ``n`` searches are done."""
    left = [n]

    async def read():
        left[0] -= 1
        if left[0] <= 0:
            raise KeyboardInterrupt
        return CORPUS
    return read


def test_a_run_stopped_by_hand_keeps_nothing_unchecked_in_use_until_it_is_resumed(home):
    plan = make_plan(2)
    with pytest.raises(KeyboardInterrupt):
        run(plan, home, corpus=(same_corpus, _interrupt_after(2)))
    rd = RunDir.open("live-test", home)
    before = [a for a in _latest(rd) if a.completion == "completed"]
    assert before and all(corpus_doubtful(a) and not a.quality_eligible for a in before)
    # Another run does not reuse what this one never checked.
    _, ports = run(plan, home, run_id="other")
    assert ports.count("hyde") > 0
    run(plan, home)  # the same command again: checked, kept, finished
    after = _latest(rd)
    assert len(after) == len(plan.items) and all(a.quality_eligible for a in after)
    assert not (rd.path / live.UNCHECKED_MARK).exists()


def test_a_stopped_run_is_not_released_by_a_different_corpus(home):
    plan = make_plan(2)
    with pytest.raises(KeyboardInterrupt):
        run(plan, home, corpus=(same_corpus, _interrupt_after(2)))
    with pytest.raises(PolicyRefused, match="plan again"):
        run(plan, home, corpus=(_answers(OTHER), same_corpus))
    assert not any(a.quality_eligible for a in _latest(RunDir.open("live-test", home)) if a.completion == "completed")


def test_a_search_that_fails_after_its_retrieval_is_checked_too(home, monkeypatch):
    async def broken(*_a, **_k):
        raise RuntimeError("disk full")
    monkeypatch.setattr(live, "_record_result", broken)
    with pytest.raises(live.CorpusChanged):
        run(make_plan(1), home, corpus=(_answers(CORPUS, OTHER), same_corpus))
    assert not StageCache(home).keys("retrieval")


def test_a_check_that_cannot_be_made_loses_nothing(home, monkeypatch):
    monkeypatch.setattr(corpus_identity, "RETRY_WAITS_S", (0, 0))
    tries = []

    async def down():
        tries.append(1)
        raise corpus_identity.Unreadable("no connection")
    plan = make_plan(1)
    with pytest.raises(live.CorpusUnchecked, match="same command again"):
        run(plan, home, corpus=(same_corpus, down))
    assert len(tries) == 3
    rd, ports = run(plan, home)
    assert all(a.quality_eligible for a in _latest(rd)) and len(_latest(rd)) == len(plan.items)


def test_a_rollback_does_not_bring_back_searches_set_aside(home):
    plan = make_plan(2)
    with pytest.raises(live.CorpusChanged):
        run(plan, home, corpus=(_answers(CORPUS), _answers(CORPUS, OTHER)))
    aside = {a.attempt_id for a in _latest(RunDir.open("live-test", home))}
    run(plan, home)  # the first corpus is live again
    after = _latest(RunDir.open("live-test", home))
    assert aside and not any(a.quality_eligible for a in after if a.attempt_id in aside)


def test_a_run_at_its_cap_is_still_checked_when_run_again(home, monkeypatch):
    monkeypatch.setattr(corpus_identity, "RETRY_WAITS_S", (0, 0))
    plan = make_plan(1)
    cap = str(live.item_budget(plan, plan.items[0], cached_keys=frozenset(), max_card_tokens=MAX_CARD_TOKENS).total)
    answers = [CORPUS]

    async def then_down():
        if answers:
            return answers.pop()
        raise corpus_identity.Unreadable("no connection")
    with pytest.raises(live.CorpusUnchecked):
        run(plan, home, cap=cap, corpus=(then_down, same_corpus))
    rd = RunDir.open("live-test", home)
    assert not any(a.quality_eligible for a in _latest(rd))
    with pytest.raises((PolicyRefused, BudgetExhausted)):  # the cap covers no more...
        run(plan, home, cap=cap)
    assert any(a.quality_eligible for a in _latest(rd))  # ...but what it has now counts
    assert not (rd.path / live.UNCHECKED_MARK).exists()


def test_a_crash_while_recording_never_leaves_a_search_nobody_can_release(home, monkeypatch):
    real = RunDir.append

    def dies(self, record):
        if isinstance(record, Attempt) and corpus_doubtful(record):
            raise KeyboardInterrupt
        real(self, record)
    monkeypatch.setattr(RunDir, "append", dies)
    with pytest.raises(KeyboardInterrupt):
        run(make_plan(1), home)
    (a,) = _latest(RunDir.open("live-test", home))
    assert a.completion == "running" and a.reserved_usd > 0


PUBLISH = {"id": "batch-15", "qdrant_collection": "chunks-b15", "embed_model": "m", "embed_dimensions": 3}
FACTS = {"alias": "chunks_live", "collection": "chunks-b15", "points": 10, "dims": 3, "index_settings": [1],
         "model": "m", "model_dims": 3, "digest": "d" * 32}


def test_the_identity_names_the_publish_its_content_and_the_index():
    one = corpus_identity.identity(PUBLISH, **FACTS)
    assert one.publication == "batch-15+" + "d" * 12 and one.vector_index.startswith("chunks-b15@10:")
    assert one.embedding_version == "m@3" and not one.unresolved
    assert corpus_identity.identity(PUBLISH, **{**FACTS, "digest": "e" * 32}) != one
    assert corpus_identity.identity(PUBLISH, **{**FACTS, "index_settings": [2]}) != one
    quick = corpus_identity.identity(PUBLISH, **{**FACTS, "digest": None})
    assert corpus_identity.same_quick(one, quick)
    assert not corpus_identity.same_quick(one, corpus_identity.identity(PUBLISH, **{**FACTS, "points": 11}))


@pytest.mark.parametrize("publish,change", [
    (None, {}), (PUBLISH, {"collection": "chunks"}), (PUBLISH, {"model": "other"}), (PUBLISH, {"model_dims": 4}),
    (PUBLISH, {"dims": 4}), (PUBLISH, {"points": 0})])
def test_an_identity_whose_parts_disagree_is_refused(publish, change):
    with pytest.raises(corpus_identity.IdentityError):
        corpus_identity.identity(publish, **{**FACTS, **change})


def test_judging_reads_a_live_run_whose_merge_cut_passages(home):
    """The merge's cuts have events but no saved record; they are left out, not a crash."""
    from theoeval.judge.pools import candidates_from_run

    s = script()
    many = [f"bible-x{n}" for n in range(150)]
    for n, pid in enumerate(many):
        s.passages[pid] = FakePassage(pid, "bible", "doc-bible", "Work bible", f"text {pid}", position=100 + n,
                                      chapter_key=f"bible.{pid}")
    s = dataclasses.replace(s, vector={**s.vector, ("bible", "query"): many[:50], ("bible", "hyde"): many[50:100]},
                            fts={**s.fts, "bible": many[100:]})
    rd, _ = run(make_plan(1), home, ports_script=s)
    recorded_ids = {p.passage_id for p in rd.iter(Passage)}
    cut = {e.passage_id for e in rd.iter(StageEvent)} - recorded_ids
    assert cut
    attempts = _latest(rd)
    pool = candidates_from_run("live-test", {a.attempt_id: a.case_id for a in attempts},
                               {a.attempt_id: a.arm_id for a in attempts}, rd.iter(StageEvent),
                               {p.passage_id: p for p in rd.iter(Passage)})
    assert {c.passage.passage_id for c in pool} == recorded_ids
    source = Source.load("live-test", home)
    assert set(source.sightings(attempts[0].case_id)) and not cut & {
        s.passage.passage_id for s in source.sightings(attempts[0].case_id).values()}
