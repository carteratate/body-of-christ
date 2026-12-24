"""The offline acceptance run (#693): eight Fastlane arms and the production control,
through the real runner on the prayer fixture, written as a run the read API serves.

Exit test: every arm completes, a disabled stage makes zero calls, and 111 decides what
the pinned production control decides. The network is blocked throughout.
"""
from __future__ import annotations

import dataclasses
import json
import socket
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from theoeval import fastlane
from theoeval.artifacts import RunDir, latest_attempts
from theoeval.fixture import load_fixture
from theoeval.readapi import make_app
from theoeval.records import Attempt, Judgment, ProviderSpan, StageEvent

RUN_ID = "fastlane-test"


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    def refuse(*_a, **_k):
        raise AssertionError("the acceptance run must not touch the network")

    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket, "getaddrinfo", refuse)
    monkeypatch.setattr(socket, "create_connection", refuse)


@pytest.fixture(scope="module")
def fx():
    return load_fixture("prayer")


@pytest.fixture(scope="module")
def runs(fx):
    return fastlane.run_arms(fx, fastlane.search_quota(fx))


@pytest.fixture(scope="module")
def home(tmp_path_factory) -> Path:
    return tmp_path_factory.mktemp("theoeval-home")


@pytest.fixture(scope="module")
def run(home) -> RunDir:
    return fastlane.run_fastlane("prayer", home=home, run_id=RUN_ID)


@pytest.fixture(scope="module")
def client(home, run):
    return TestClient(make_app(home))


def _attempts(run: RunDir) -> dict[str, Attempt]:
    return {a.arm_id: a for a in latest_attempts(run.iter(Attempt))}


# --- the exit test -------------------------------------------------------------------------


def test_the_run_holds_eight_arms_and_the_control(run):
    attempts = _attempts(run)
    assert set(attempts) == {f"f{c}" for c in fastlane.ARM_CODES} | {"control"}
    arms = {a.arm_id: a for a in fastlane.arms()}
    assert arms["control"].pipeline == "hyde_cohere_luna_seats10t80_ftsminmatch"
    assert [arms[f"f{c}"].code for c in fastlane.ARM_CODES] == list(fastlane.ARM_CODES)
    manifest = json.loads((run.path / "manifest.json").read_text())
    assert [a["arm_id"] for a in manifest["arms"]] == list(arms)
    assert manifest["mode"] == "offline" and manifest["seeds"] == {"listwise_shuffle": 1234}


def test_every_arm_completes_healthy_and_displays_something(run):
    for arm_id, a in _attempts(run).items():
        assert a.completion == "completed", (arm_id, a.reason)
        assert a.outcome == "success" and not a.degradations, arm_id
        assert a.displayed_set_hash, arm_id


def test_a_disabled_stage_makes_no_call(run):
    attempts = _attempts(run)
    by_attempt: dict[str, set[str]] = {}
    for s in run.iter(ProviderSpan):
        by_attempt.setdefault(s.attempt_id or "", set()).add(s.stage)
    for code in fastlane.ARM_CODES:
        called = by_attempt[attempts[f"f{code}"].attempt_id]
        hyde, cohere, listwise = (b == "1" for b in code)
        assert ("hyde" in called) is hyde, code
        assert ("retrieve:hyde" in called) is hyde, code
        assert ("cohere" in called) is cohere, code
        assert ("listwise" in called) is listwise, code
        assert {"embed", "retrieve:query", "retrieve:fts"} <= called, code
    assert {s.billing for s in run.iter(ProviderSpan)} == {"fake"}


def test_111_decides_what_the_control_decides(run):
    attempts = _attempts(run)
    events: dict[str, list[tuple]] = {}
    for e in run.iter(StageEvent):
        events.setdefault(e.attempt_id, []).append(
            (e.stage, e.stage_id, e.passage_id, e.decision, e.reason, e.input_rank,
             e.output_rank, e.raw_score, e.merged_into))
    a111, control = attempts["f111"], attempts["control"]
    assert events[a111.attempt_id] == events[control.attempt_id]
    assert a111.displayed_set_hash == control.displayed_set_hash


def test_the_arms_differ_where_their_stages_differ(run):
    hashes = {arm: a.displayed_set_hash for arm, a in _attempts(run).items()}
    # Fusion alone shows something no reranked arm shows.
    assert hashes["f100"] not in {hashes[x] for x in ("f110", "f111", "f101")}
    assert len(set(hashes.values())) >= 5


# --- the checks themselves -------------------------------------------------------------------


def test_the_checks_pass_on_the_real_runs(runs):
    assert fastlane.check_acceptance(runs) == []


def test_the_checks_catch_a_disabled_stage_that_was_called(runs):
    f000 = next(r for r in runs if r.arm.arm_id == "f000")
    bad = dataclasses.replace(f000, calls=[*f000.calls, ("cohere", "summa", ("x",))])
    problems = fastlane.check_acceptance([bad if r is f000 else r for r in runs])
    assert problems == ["f000: cohere called while disabled"]


def test_the_checks_catch_111_drifting_from_the_control(runs):
    f111 = next(r for r in runs if r.arm.arm_id == "f111")
    result = dataclasses.replace(f111.result, chunks=list(reversed(f111.result.chunks)))
    drifted = dataclasses.replace(f111, result=result)
    problems = fastlane.check_acceptance([drifted if r is f111 else r for r in runs])
    assert problems == ["f111 decided differently from the production control"]


def test_the_checks_catch_a_failed_arm(runs):
    f011 = next(r for r in runs if r.arm.arm_id == "f011")
    failed = dataclasses.replace(f011, result=None, error="pipeline stage failed: rerank")
    problems = fastlane.check_acceptance([failed if r is f011 else r for r in runs])
    assert problems == ["f011: pipeline stage failed: rerank"]


def test_a_failing_acceptance_writes_nothing(home, monkeypatch):
    monkeypatch.setattr(fastlane, "check_acceptance", lambda runs: ["f000: broken"])
    with pytest.raises(fastlane.AcceptanceError, match="f000: broken"):
        fastlane.run_fastlane("prayer", home=home, run_id="fastlane-refused")
    assert not (home / "runs" / "fastlane-refused").exists()


# --- the fixture as ports ----------------------------------------------------------------------


def test_the_port_script_keeps_the_fixtures_order_per_collection(fx):
    script = fastlane.port_script(fx)
    alias = fx.spec["aliases"]
    for path in ("query", "hyde"):
        flat = [alias[a] for a in fx.spec["retrieval"]["paths"][path]]
        for col in fx.case.collections or ():
            want = [p for p in flat if fx.passages[p].collection == col]
            assert script.vector[(col, path)] == want
    scored = {alias[a] for a in fx.spec["cohere"]["scores"]}
    for col, scores in script.cohere.items():
        assert isinstance(scores, dict)
        assert all(s == 0.0 for p, s in scores.items() if p not in scored), col
    chosen = [alias[a] for a in fx.spec["listwise"]["selected"]]
    assert isinstance(script.listwise, dict)
    ranked = sorted(script.listwise, key=script.listwise.__getitem__, reverse=True)
    assert ranked[:len(chosen)] == chosen


def test_judgments_are_the_fixtures_synthetic_passage_grades(run, fx):
    judgments = list(run.iter(Judgment))
    assert judgments and {j.backend for j in judgments} == {"synthetic"}
    assert {j.task for j in judgments} == {"passage"}
    assert {j.judgment_id for j in judgments} <= {j.judgment_id for j in fx.judgments}


# --- what the dashboard reads ------------------------------------------------------------------


def test_the_read_api_lists_and_serves_the_run(client, run):
    listed = {r["run_id"] for r in client.get("/api/runs").json()["runs"]}
    assert RUN_ID in listed
    overview = client.get(f"/api/runs/{RUN_ID}/overview").json()
    assert {a["arm_id"] for a in overview["arms"]} == set(_attempts(run))
    case = client.get(f"/api/runs/{RUN_ID}/cases/fixture-prayer").json()
    shown = {}
    for e in run.iter(StageEvent):
        if e.stage == "display" and e.decision == "kept":
            shown.setdefault(e.attempt_id, []).append((e.output_rank, e.passage_id))
    for arm in case["arms"]:
        want = [p for _, p in sorted(shown[arm["attempt_id"]])]
        assert [d["passage_id"] for d in arm["displayed"]] == want, arm["arm_id"]
        for lost in arm["lost"]:
            assert lost["cut"]["stage"] and lost["cut"]["decision"] in (
                "dropped", "merged", "not_selected"), lost
        if arm["displayed"]:
            pid = arm["displayed"][0]["passage_id"]
            trace = client.get(f"/api/runs/{RUN_ID}/attempts/{arm['attempt_id']}/passages/{pid}").json()
            assert trace["events"] and trace["events"][-1]["stage"] == "display"


# --- review round 1 ------------------------------------------------------------------------------


def test_the_checks_refuse_a_degraded_arm(runs):
    f111 = next(r for r in runs if r.arm.arm_id == "f111")
    result = dataclasses.replace(f111.result, degradations=["rerank_cohere:summa:RuntimeError"],
                                 outcome="degraded_success")
    problems = fastlane.check_acceptance([dataclasses.replace(f111, result=result) if r is f111 else r
                                          for r in runs])
    assert "f111: degraded (degraded_success): ['rerank_cohere:summa:RuntimeError']" in problems


def test_a_real_cohere_failure_fails_acceptance(fx, home, monkeypatch):
    real = fastlane.port_script

    def failing(fixture):
        script = real(fixture)
        script.cohere = {c: RuntimeError("cohere 500") for c in script.cohere}
        return script

    monkeypatch.setattr(fastlane, "port_script", failing)
    with pytest.raises(fastlane.AcceptanceError, match="degraded"):
        fastlane.run_fastlane("prayer", home=home, run_id="fastlane-degraded")
    assert not (home / "runs" / "fastlane-degraded").exists()


def test_the_checks_refuse_a_disabled_stage_in_the_trace(runs):
    from app.rag.pipelines.trace import StageTrace

    f000 = next(r for r in runs if r.arm.arm_id == "f000")
    trace = StageTrace()
    trace.stages = [*f000.trace.stages]
    trace.open("listwise")
    problems = fastlane.check_acceptance([dataclasses.replace(f000, trace=trace) if r is f000 else r
                                          for r in runs])
    assert problems == ["f000: traced ['listwise'] while disabled"]


def test_111_and_the_control_agree_on_every_traced_decision(runs):
    by_id = {r.arm.arm_id: r for r in runs}
    assert fastlane._decided(by_id["f111"])["trace"] == fastlane._decided(by_id["control"])["trace"]
    assert fastlane._decided(by_id["f111"]) == fastlane._decided(by_id["control"])


def test_the_listwise_seed_leaves_the_process_random_alone(fx):
    import random

    random.seed(99)
    expected = random.random()
    random.seed(99)
    fastlane.run_arms(fx, fastlane.search_quota(fx))
    assert random.random() == expected


def test_the_run_claims_no_latency_and_no_scores(run, client):
    assert not any(a.latency_eligible for a in _attempts(run).values())
    overview = client.get(f"/api/runs/{RUN_ID}/overview").json()
    for arm in overview["arms"]:
        for score in arm["scores"].values():
            assert score["value"] is None, arm["arm_id"]
