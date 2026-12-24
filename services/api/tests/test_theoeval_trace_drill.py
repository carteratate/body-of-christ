"""G11 and G15 (#686 gap audit): one trace transition drilled into question by question, and
an uncertainty field on every figure (a seeded family bootstrap for means over questions)."""

from __future__ import annotations

import socket

import pytest
from fastapi.testclient import TestClient

from theoeval.bootstrap import mean_interval
from theoeval.readapi import RunReader, make_app
from theoeval.synthetic import run_synthetic
from theoeval.transitions import transitions
from theoeval.views import NOT_ESTIMATED, Views


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    def refuse(*_a, **_k):
        raise AssertionError("no network")

    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket, "getaddrinfo", refuse)


@pytest.fixture(scope="module")
def home(tmp_path_factory):
    return tmp_path_factory.mktemp("drill-home")


@pytest.fixture(scope="module")
def run(home):
    return run_synthetic(home=home, run_id="drill", n_cases=10, seed=0)


@pytest.fixture(scope="module")
def reader(run):
    r = RunReader(run.path)
    yield r
    r.close()


@pytest.fixture(scope="module")
def client(home, run):
    return TestClient(make_app(home))


def _cut_stage(v: Views, arm: str) -> str:
    """A stage that cut a strong passage in this arm (so it has substitutes to show)."""
    for a in v.latest:
        if a.arm_id == arm:
            for t in transitions(a.attempt_id, v.by_attempt_events[a.attempt_id], v.pool_grades(a.case_id)):
                if t.lost_strong:
                    return t.stage
    raise AssertionError("the synthetic run cut no strong passage")


def test_a_transition_lists_every_passage_with_ranks_decision_and_grade(reader):
    v = Views(reader)
    arm = v.arm_ids[-1]
    stage = _cut_stage(v, arm)
    out = v.transition(arm, stage)
    assert out["view"] == "transition" and stage in out["stages"] and out["questions"]
    for q in out["questions"]:
        a = next(x for x in v.latest if x.attempt_id == q["attempt_id"])
        grades = v.pool_grades(a.case_id)
        evs = [e for e in v.by_attempt_events[a.attempt_id] if e.stage == stage and e.decision != "attached"]
        rows = [p for i in q["instances"] for p in i["passages"]]
        assert len(rows) == len(evs)  # every event, none invented
        for p in rows:
            assert p["grade"] == grades.get(p["passage_id"])
            assert (p["output_rank"] is not None) == (p["decision"] in ("kept", "added"))
        for i in q["instances"]:
            ranks = [p["input_rank"] for p in i["passages"] if p["input_rank"] is not None]
            assert ranks == sorted(ranks)


def test_ceiling_figures_and_substitutes_match_the_trace_computation(reader):
    v = Views(reader)
    arm = v.arm_ids[-1]
    stage = _cut_stage(v, arm)
    out = v.transition(arm, stage)
    found_sub = False
    for q in out["questions"]:
        a = next(x for x in v.latest if x.attempt_id == q["attempt_id"])
        ts = {t.stage_id: t for t in transitions(a.attempt_id, v.by_attempt_events[a.attempt_id],
                                                 v.pool_grades(a.case_id)) if t.stage == stage}
        for i in q["instances"]:
            t = ts[i["stage_id"]]
            assert i["figures"]["cap_cost"] == t.cap_cost and i["figures"]["efficiency"] == t.efficiency
            assert i["in_grades"] == t.in_grades
            lost = {s.lost: s for s in t.lost_strong}
            for p in i["passages"]:
                if p["passage_id"] in lost:
                    found_sub = True
                    assert p["decision"] not in ("kept", "added") and p["grade"] >= 3
                    assert p["substitute"]["passage_id"] == lost[p["passage_id"]].kept
                else:
                    assert p["substitute"] is None
    assert found_sub


def test_one_question_and_bad_requests(reader, client):
    v = Views(reader)
    arm = v.arm_ids[-1]
    stage = _cut_stage(v, arm)
    case = v.transition(arm, stage)["questions"][0]["case_id"]
    one = v.transition(arm, stage, case)
    assert [q["case_id"] for q in one["questions"]] == [case]
    r = client.get("/api/runs/drill/views/transition", params={"arm": arm, "stage": stage, "case": case})
    assert r.status_code == 200 and r.json()["questions"][0]["case_id"] == case
    for params in ({"arm": arm}, {"arm": arm, "stage": "no-such-stage"}, {"arm": "zzz", "stage": stage},
                   {"arm": arm, "stage": stage, "case": "no-such-case"}):
        assert client.get("/api/runs/drill/views/transition", params=params).status_code == 422, params


def test_every_figure_carries_an_uncertainty_field(client):
    def figs(x):
        if isinstance(x, dict):
            if {"value", "key", "scope", "version"} <= set(x):
                yield x
            for v in x.values():
                yield from figs(v)
        elif isinstance(x, list):
            for v in x:
                yield from figs(v)

    for name in ("overview", "quality", "trace", "latency", "cost", "reliability"):
        body = client.get(f"/api/runs/drill/views/{name}").json()
        fs = list(figs(body))
        assert fs, name
        for f in fs:
            u = f["uncertainty"]
            assert u["kind"] in ("bootstrap", "none") and u["note"], (name, f["key"])


def test_q_carries_a_seeded_family_bootstrap_interval(reader):
    v = Views(reader)
    arm = v.arm_ids[0]
    q = next(a for a in v.quality()["arms_data"] if a["arm_id"] == arm)["Q"]
    u = q["uncertainty"]
    assert u["kind"] == "bootstrap" and u["level"] == 0.95
    lo, hi = u["interval"]
    assert lo <= q["value"] <= hi
    again = Views(reader).interval(arm, "Q")
    assert again["interval"] == [lo, hi]  # seeded: the same run gives the same interval


def test_mean_interval_resamples_families_whole(monkeypatch):
    # Family a: three questions at 0; family b: one at 1. Drawing whole families gives means of
    # 0 (a, a), 0.25 (a, b) or 1 (b, b) only; drawing questions one by one would also give 0.5
    # and 0.75. Every resampled mean must be one of the three.
    from theoeval import bootstrap

    seen: list[list[float]] = []
    real = bootstrap._percentile
    monkeypatch.setattr(bootstrap, "_percentile", lambda stats, q: (seen.append(list(stats)), real(stats, q))[1])
    vals = {"a1": 0.0, "a2": 0.0, "a3": 0.0, "b1": 1.0}
    fam = {"a1": "a", "a2": "a", "a3": "a", "b1": "b"}
    lo, hi = mean_interval(vals, families=fam, iterations=500)
    assert set(seen[0]) <= {0.0, 0.25, 1.0} and len(set(seen[0])) == 3
    assert lo == 0.0 and hi == 1.0
    assert mean_interval({"a1": 1.0, "a2": 2.0}, families={"a1": "a", "a2": "a"}) is None
    assert mean_interval({}, families={}) is None


def test_figures_without_an_interval_say_so():
    assert NOT_ESTIMATED["kind"] == "none" and NOT_ESTIMATED["interval"] is None


def test_every_component_gets_its_own_interval_and_an_undefined_one_says_why(reader, monkeypatch):
    v = Views(reader)
    arm = v.arm_ids[0]
    row = next(a for a in v.quality()["arms_data"] if a["arm_id"] == arm)
    comps = row["components"]
    assert set(comps) >= {"R", "Y", "P", "C", "H"}
    assert all(f["uncertainty"]["kind"] == "bootstrap" and f["key"] == k for k, f in comps.items()
               if f["value"] is not None)
    some = next(iter(v.paired_cases))
    broken = {a: dict(cases) for a, cases in v.case_components.items()}
    broken[arm][some] = {**broken[arm].get(some, {}), "R": None}
    monkeypatch.setattr(Views, "case_components", property(lambda self: broken))
    u = Views(reader).interval(arm, "R")
    assert u["interval"] is None and "no value on some of the questions" in u["note"]


def test_a_question_searched_twice_shows_each_try_with_its_number(reader, monkeypatch):
    # The synthetic run searches each question once: add a second try of one question (same
    # events, repetition 1) and check the step lists both, numbered 0 and 1.
    v = Views(reader)
    first = next(a for a in v.latest if a.arm_id == "a111")
    again = first.model_copy(update={"repetition": 1})
    monkeypatch.setattr(Views, "latest", property(lambda self: [*reader.attempts, again]))
    t = Views(reader).transition("a111", "display", first.case_id)
    assert sorted(q["repetition"] for q in t["questions"]) == [0, 1]
