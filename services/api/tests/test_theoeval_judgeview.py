"""Judging in the read API (the Reliability view): the judge queue, pools and the
calibration report, read from local artifacts only."""

from __future__ import annotations

import json
import socket

import pytest
from fastapi.testclient import TestClient

from theoeval.judgeview import judging
from theoeval.judging_sample import run_judging_sample
from theoeval.readapi import RunReader, make_app
from theoeval.sample import run_sample


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    def refuse(*_a, **_k):
        raise AssertionError("judging views must not touch the network")

    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket, "getaddrinfo", refuse)


@pytest.fixture(scope="module")
def home(tmp_path_factory):
    return tmp_path_factory.mktemp("judgeview-home")


@pytest.fixture(scope="module")
def run(home):
    return run_judging_sample(home, run_id="jv-sample")


@pytest.fixture(scope="module")
def client(home, run):
    return TestClient(make_app(home))


def _snapshot(root):
    return {p.relative_to(root): p.stat().st_mtime_ns for p in root.rglob("*") if p.is_file()}


def test_the_queue_state_is_rebuilt_from_jobs_and_events(run, home):
    q = judging(run.path, home)["queue"]
    assert q["n_jobs"] == 5 and q["groups"] == {"done": 2, "left": 3, "in_flight": 0, "exhausted": 0, "unjudgeable": 0}
    assert q["failed_tries"] == {"invalid": 1, "error": 1}
    assert q["figures"]["done"]["numerator"] == 2 and q["figures"]["done"]["denominator"] == 5
    assert len(q["limits"]["subscription"]) == 1 and q["limits"]["session_stop"] == "subscription_limit"
    assert q["retry_cap"] == {"value": 3, "known": True, "note": "retry cap 3 from judge_queue.json"}
    left = [j for j in q["jobs"] if j["group"] == "left"]
    assert q["left_tokens"] == sum(j["est_tokens"] for j in left)


def test_without_the_session_report_the_retry_cap_is_an_estimate(run, home, tmp_path):
    import shutil

    copy = tmp_path / "runs" / "jv-copy"
    shutil.copytree(run.path, copy)
    (copy / "judge_queue.json").unlink()
    q = judging(copy, home)["queue"]
    assert q["retry_cap"]["known"] is False and "estimated" in q["retry_cap"]["note"]
    assert q["limits"]["session_stop"] is None


def test_pools_show_each_version_what_it_added_and_its_coverage(run, home):
    pools = judging(run.path, home)["pools"]["pools"]
    (pool,) = pools
    v1, v2 = pool["versions"]
    assert (v1["version"], v1["parent_version"], v2["parent_version"]) == (1, None, 1)
    assert v2["entries"] == v1["entries"] + 1 and v2["added"] == 1 and v1["used_by_run"] and not v2["used_by_run"]
    cov = v1["coverage"]
    assert cov["value"] == pytest.approx(cov["numerator"] / cov["denominator"])
    assert v2["unknown"]["unjudged"] == v1["unknown"]["unjudged"] + 1  # the later find is unknown, never 0


def test_only_completed_tries_count_toward_coverage(run, home):
    # The invalid first try wrote judgments with no grade; the second, valid try counts.
    v1 = judging(run.path, home)["pools"]["pools"][0]["versions"][0]
    assert v1["coverage"]["numerator"] >= 1 and "unjudged" in v1["unknown"]


def test_the_calibration_report_is_read_in_the_agreed_shape(run, home):
    c = judging(run.path, home)["calibration"]
    assert c["version"] == "agreement-v1" and c["unknown_keys"] == []
    assert c["report"]["passage_repeat"]["b1"]["kappa"] == pytest.approx(0.82)
    assert c["forecast"].startswith("# Calibration forecast")


def test_a_report_without_reversal_rate_gets_it_from_its_counts(run, home, tmp_path):
    import shutil

    copy = tmp_path / "runs" / "jv-copy2"
    shutil.copytree(run.path, copy)
    p = copy / "derived" / "calibration_agreement.json"
    data = json.loads(p.read_text())
    del data["reversal_rate"], data["version"]
    data["new_metric"] = 1
    p.write_text(json.dumps(data))
    c = judging(copy, home)["calibration"]
    assert c["report"]["reversal_rate"] == pytest.approx(0.1) and c["version"] is None
    assert c["unknown_keys"] == ["new_metric"]


def test_damaged_files_are_reported_not_raised(run, home, tmp_path):
    import shutil

    copy = tmp_path / "runs" / "jv-copy3"
    shutil.copytree(run.path, copy)
    (copy / "derived" / "calibration_agreement.json").write_text("{not json")
    (copy / "judge_preflight.json").write_text("[]")
    with open(copy / "judge_events.jsonl", "a") as f:
        f.write("\n")
    out = judging(copy, home)
    assert "could not be read" in out["calibration"]["error"]
    assert "not a JSON object" in out["preflight"]["error"]
    assert out["queue"] is None and "could not be read" in out["error"]


def test_a_run_with_no_judging_says_so(home):
    rd = run_sample("prayer", home=home, run_id="jv-plain")
    out = judging(rd.path, home)
    assert out["available"] is False and out["queue"] is None and out["calibration"] is None
    assert out["preflight"] is None


def test_the_sample_leaves_the_runs_scores_unchanged(run, home):
    plain = run_sample("prayer", home=home, run_id="jv-plain-2")
    a, b = RunReader(run.path), RunReader(plain.path)
    try:
        qa = {(x["arm_id"], x["case_id"]): x["value"] for x in a.rows("SELECT arm_id, case_id, value FROM scores")}
        qb = {(x["arm_id"], x["case_id"]): x["value"] for x in b.rows("SELECT arm_id, case_id, value FROM scores")}
        ga = {k: v[0] for k, v in a.grades.items()}
        gb = {k: v[0] for k, v in b.grades.items()}
    finally:
        a.close()
        b.close()
    assert qa == qb and ga == gb


def test_the_reliability_view_carries_judging_and_reads_nothing_it_writes(client, run, home):
    before = _snapshot(home)
    rel = client.get("/api/runs/jv-sample/views/reliability").json()
    assert rel["judging"]["available"] and rel["judging"]["queue"]["n_jobs"] == 5
    assert rel["quota_pauses"] and "1 subscription limit" in rel["quota_note"]
    assert rel["indicators"]["fixture"]
    assert _snapshot(home) == before  # read-only: no file under the home changed or appeared
