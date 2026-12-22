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
    assert q["limits"]["subscription"][0]["still_pending"] is True
    assert q["limits"]["backend_errors_stopped"] is False and q["limits"]["trailing_backend_errors"] == 0
    assert q["retry_cap"] == {"value": 3, "known": True, "note": "each job gets at most 3 tries (from judge_queue.json, the grading queue's own report)"}
    left = [j for j in q["jobs"] if j["group"] == "left"]
    assert q["left_tokens"] == sum(j["est_tokens"] for j in left)


def test_without_the_session_report_the_retry_cap_is_an_estimate(run, home, tmp_path):
    import shutil

    copy = tmp_path / "runs" / "jv-copy"
    shutil.copytree(run.path, copy)
    (copy / "judge_queue.json").unlink()
    q = judging(copy, home)["queue"]
    assert q["retry_cap"]["known"] is False and "was not recorded" in q["retry_cap"]["note"]
    assert q["limits"]["session_stop"] is None


def test_pools_show_each_version_what_it_added_and_its_coverage(run, home):
    pools = judging(run.path, home)["pools"]["pools"]
    (pool,) = pools
    assert pool["name"] == "synthetic-prayer-pool" and pool["synthetic"] is True
    v1, v2 = pool["versions"]
    assert (v1["version"], v1["parent_version"], v2["parent_version"]) == (1, None, 1)
    assert v2["entries"] == v1["entries"] + 1 and v2["added"] == 1 and v1["used_by_run"] and not v2["used_by_run"]
    cov = v1["coverage"]
    assert cov["value"] == pytest.approx(cov["numerator"] / cov["denominator"])
    assert "coverage" not in v2  # the run never judged v2: no coverage that would read as a measurement
    assert v2["added_contexts"] >= 0 and v1["added_contexts"] == v1["contexts"]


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
    assert c["report"]["tie_mismatches"] == 1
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
    assert rel["quota_pauses"] and "paused 1 time(s)" in rel["quota_note"]
    assert rel["indicators"]["fixture"]
    assert _snapshot(home) == before  # read-only: no file under the home changed or appeared


def test_the_sample_never_adds_to_the_real_pilots_pool(home, run):
    from theoeval.judge.pilot import prepare_fixture_run
    from theoeval.judge.pools import PoolStore

    assert PoolStore(home).versions("prayer-pool") == []
    real = prepare_fixture_run("prayer", run_id="jv-real-pilot", home=home, model="claude-opus-5-6", effort="high")
    assert real.pool.name == "prayer-pool" and real.pool.version == 1
    assert all(j.jobable for j in real.jobs)  # the synthetic later find is not in the real pool


def test_wrong_shaped_side_files_are_reported_and_the_view_still_answers(run, home, tmp_path, client):
    import shutil

    copy = tmp_path / "runs" / "jv-shapes"
    shutil.copytree(run.path, copy)
    (copy / "judge_queue.json").write_text(json.dumps({"limits": [1], "stopped": 5, "resets_at": "14:00"}))
    (copy / "judge_preflight.json").write_text(json.dumps({"ok": "yes", "at": 5, "model": {"x": 1}, "checks": "no"}))
    p = copy / "derived" / "calibration_agreement.json"
    data = json.loads(p.read_text())
    data.update({"side_pairs": "20", "side_reversals": None, "version": {"v": 1}})
    p.write_text(json.dumps(data))
    out = judging(copy, home)
    q = out["queue"]
    assert q["session_error"] and q["limits"]["session_stop"] is None and q["limits"]["resets_at"] is None
    assert q["retry_cap"]["known"] is False
    assert out["preflight"] == {"ok": None, "at": None, "model": None, "effort": None, "subscription_type": None,
                                "cli_version": None, "extra_usage_off_confirmed": None, "checks": []}
    c = out["calibration"]
    assert c["version"] is None and set(c["bad_fields"]) == {"side_pairs", "side_reversals"}
    assert "reversal_rate" in c["report"]  # the file's own rate stands; the bad counts are shown as absent


def test_a_junk_pool_directory_is_reported_not_raised(run, home, tmp_path):
    import shutil

    h = tmp_path / "home"
    shutil.copytree(home / "pools", h / "pools")
    (h / "pools" / "junk" / "v3.json").mkdir(parents=True)
    (h / "pools" / "Bad Name").mkdir()
    pools = judging(run.path, h)["pools"]
    assert any("junk v3" in e for e in pools["errors"]) and any("Bad Name" in e for e in pools["errors"])


def test_the_queue_says_backend_errors_stopped_it_only_when_its_report_does(run, home, tmp_path):
    import shutil
    from datetime import UTC, datetime

    from theoeval.judge.jobs import JobEvent

    copy = tmp_path / "runs" / "jv-errors"
    shutil.copytree(run.path, copy)
    job = json.loads((copy / "judge_jobs.jsonl").read_text().splitlines()[-1])["job_id"]
    with open(copy / "judge_events.jsonl", "a") as f:
        for n in range(3):
            ev = JobEvent(job_id=job, run_id="jv-sample", try_no=10 + n, state="error",
                          at=datetime(2026, 12, 20, 9, tzinfo=UTC), detail="x")
            f.write(ev.model_dump_json() + "\n")
    q = judging(copy, home)["queue"]
    assert q["limits"]["trailing_backend_errors"] == 3 and q["limits"]["backend_errors_stopped"] is False


def test_the_view_knows_every_field_the_merged_agreement_report_writes():
    import dataclasses

    from theoeval.calibration.agreement import AgreementReport
    from theoeval.judgeview import AGREEMENT_KEYS

    assert {f.name for f in dataclasses.fields(AgreementReport)} <= set(AGREEMENT_KEYS)


def test_the_judging_sample_keeps_the_plain_samples_indicators(run, home):
    plain = run_sample("prayer", home=home, run_id="jv-plain-3")
    a, b = RunReader(run.path), RunReader(plain.path)
    try:
        assert a.indicators() == b.indicators()
        assert any("no money was spent" in n for n in a.indicators()["notes"])
    finally:
        a.close()
        b.close()
