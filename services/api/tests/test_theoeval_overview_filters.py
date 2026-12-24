"""G14 (#686 gap audit): filter by correctness, budget and comparable cohort before the
Pareto frontier."""

from __future__ import annotations

import socket

import pytest
from fastapi.testclient import TestClient

from theoeval.readapi import make_app
from theoeval.synthetic import run_synthetic


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    def refuse(*_a, **_k):
        raise AssertionError("no network")

    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket, "getaddrinfo", refuse)


@pytest.fixture(scope="module")
def client(tmp_path_factory):
    home = tmp_path_factory.mktemp("filters-home")
    run_synthetic(home=home, run_id="flt", n_cases=10, seed=0)
    return TestClient(make_app(home))


def _ov(client, **params):
    r = client.get("/api/runs/flt/views/overview", params=params)
    assert r.status_code == 200, r.text
    return r.json(), {a["arm_id"]: a for a in r.json()["arms_data"]}


def _dominates(x, y):
    vx = (x["Q"]["value"], -x["latency_median"]["value"], -x["cost_per_attempt"]["value"])
    vy = (y["Q"]["value"], -y["latency_median"]["value"], -y["cost_per_attempt"]["value"])
    return all(a >= b for a, b in zip(vx, vy)) and any(a > b for a, b in zip(vx, vy))


def test_no_filter_changes_nothing(client):
    ov, arms = _ov(client)
    assert ov["filters"] == {"exclude_blocked": False, "cost_cap": None, "latency_cap": None}
    assert all(a["filtered_out"] == [] for a in arms.values())
    assert ov["cohort"] == [a["arm_id"] for a in ov["arms"]] and ov["cohort_limited"] is False


def test_a_cost_cap_sets_arms_aside_before_the_frontier(client):
    _, base = _ov(client)
    costs = sorted(a["cost_per_attempt"]["value"] for a in base.values())
    cap = costs[len(costs) // 2]
    _, arms = _ov(client, cost_cap=cap)
    over = {k for k, a in arms.items() if a["cost_per_attempt"]["value"] > cap}
    assert over and all(arms[k]["filtered_out"] and not arms[k]["frontier"] for k in over)
    kept = [a for k, a in arms.items() if k not in over]
    for a in kept:  # the frontier is recomputed among the arms that pass, and only they dominate
        assert set(a["dominated_by"]) <= {b["arm_id"] for b in kept}
        assert a["frontier"] == (not any(_dominates(b, a) for b in kept if b is not a))


def test_blocked_arms_and_a_latency_cap(client):
    _, base = _ov(client)
    blocked = {k for k, a in base.items() if a["blocks"]["value"]}
    _, arms = _ov(client, blocked="exclude", latency_cap=1500)
    for k, a in arms.items():
        reasons = " ".join(a["filtered_out"])
        assert ("rule it out" in reasons) == (k in blocked)
        assert ("above 1500 ms" in reasons) == (a["latency_median"]["value"] > 1500)


def test_a_cohort_repairs_questions_over_its_own_arms(client):
    all_ov, _ = _ov(client)
    # a100's degraded attempt drops its question for every arm; without a100 it comes back.
    ov, arms = _ov(client, arms="a000,a111")
    assert ov["cohort"] == ["a000", "a111"] and ov["cohort_limited"] is True
    assert set(arms) == {"a000", "a111"} and ov["baseline"] == "a111"
    assert len(ov["paired_cases"]) > len(all_ov["paired_cases"])


def test_bad_filters_are_refused(client):
    for params in ({"cost_cap": "x"}, {"cost_cap": "-1"}, {"latency_cap": "nan"}, {"arms": "a000,zzz"},
                   {"arms": "a000", "baseline": "a111"}):
        assert client.get("/api/runs/flt/views/overview", params=params).status_code == 422, params


def test_a_port_left_in_time_wait_is_free_but_a_listener_is_not():
    import socket as so

    from theoeval.__main__ import _port_free

    srv = so.socket()
    srv.setsockopt(so.SOL_SOCKET, so.SO_REUSEADDR, 1)
    srv.bind(("127.0.0.1", 0))
    port = srv.getsockname()[1]
    srv.listen()
    assert not _port_free("127.0.0.1", port)
    srv.close()
    assert _port_free("127.0.0.1", port)


def test_the_dashboard_waits_for_a_run_list_slower_than_a_second(monkeypatch):
    import contextlib

    from theoeval import __main__ as cli

    def slow(url, timeout):
        if timeout < 1.3:
            raise TimeoutError
        return contextlib.nullcontext()

    monkeypatch.setattr(cli.urllib.request, "urlopen", slow)
    assert cli._wait("http://127.0.0.1:1/api/runs", 5)
