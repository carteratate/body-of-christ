"""Step 1 of the evaluation platform (#688): the offline vertical slice.

The prayer fixture's two arms run through the contracts into a run directory, are scored,
exported to Parquet and read back through the read API. Every figure the dashboard shows
is checked against the records it came from. The network is blocked throughout.
"""

from __future__ import annotations

import json
import socket
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from theoeval.artifacts import RunDir, latest_attempts, read_jsonl
from theoeval.export import TABLES, export_run
from theoeval.fixture import load_fixture
from theoeval.readapi import RunReader, RunStore, make_app, profile_from
from theoeval.records import (
    Attempt,
    Judgment,
    Manifest,
    Passage,
    ProviderSpan,
    Score,
    StageEvent,
)
from theoeval.sample import SampleError, run_sample
from theoeval.scoring import ORIGINAL, POSITION, Profile, score_open
from theoeval.scoring_run import score_attempts


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    for key in ("ANTHROPIC_API_KEY", "OPENAI_API_KEY", "COHERE_API_KEY", "QDRANT_API_KEY", "QDRANT_URL",
                "DATABASE_URL", "SUPABASE_URL", "SUPABASE_SERVICE_ROLE_KEY"):
        monkeypatch.delenv(key, raising=False)

    def refuse(*_a, **_k):
        raise AssertionError("the vertical slice must not touch the network")

    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket, "getaddrinfo", refuse)
    monkeypatch.setattr(socket, "create_connection", refuse)


@pytest.fixture(scope="module")
def fx():
    return load_fixture("prayer")


@pytest.fixture(scope="module")
def home(tmp_path_factory) -> Path:
    return tmp_path_factory.mktemp("theoeval-home")


@pytest.fixture(scope="module")
def run(home) -> RunDir:
    return run_sample("prayer", home=home, run_id="slice-test")


@pytest.fixture()
def reader(run):
    r = RunReader(run.path)
    yield r
    r.close()


@pytest.fixture(scope="module")
def client(home, run):
    return TestClient(make_app(home))


def _snapshot(path: Path) -> dict[str, tuple[int, int]]:
    return {str(p.relative_to(path)): (p.stat().st_size, p.stat().st_mtime_ns) for p in path.rglob("*") if p.is_file()}


# --- The run --------------------------------------------------------------------------


def test_both_arms_complete_through_the_contracts_with_fake_billing_only(run):
    m = run.manifest()
    assert m.mode == "offline" and [a.arm_id for a in m.arms] == ["a111", "a110"]
    attempts = list(run.iter(Attempt))
    # Each attempt is appended running, then completed; readers see the last record.
    assert [a.completion for a in attempts if a.arm_id == "a111"] == ["running", "completed"]
    assert {a.completion for a in latest_attempts(attempts)} == {"completed"}
    assert all(a.source == "fixture" for a in attempts)
    assert {s.billing for s in run.iter(ProviderSpan)} == {"fake"}
    assert {j.backend for j in run.iter(Judgment)} == {"synthetic"}


def test_a_stage_an_arm_disables_is_never_called(run):
    stages = {}
    for s in run.iter(ProviderSpan):
        if s.attempt_id:
            stages.setdefault(s.attempt_id.split(":")[1], set()).add(s.stage)
    assert "listwise" in stages["a111"]
    assert "listwise" not in stages["a110"]


def test_the_run_reproduces_the_committed_fixture_trace(run, fx):
    """Driving the fakes gives exactly the decisions the spec builds, under a new run id."""
    def strip(e: StageEvent):
        d = e.model_dump()
        d["attempt_id"] = d["attempt_id"].split(":", 1)[1]
        d["stage_id"] = d["stage_id"].split(":", 1)[1]
        d["parent_stage_ids"] = tuple(p.split(":", 1)[1] for p in d["parent_stage_ids"])
        return d
    assert [strip(e) for e in run.iter(StageEvent)] == [strip(e) for e in fx.stage_events]


def test_a_sample_refuses_anything_but_an_offline_manifest(home, fx, monkeypatch):
    import theoeval.sample as sample

    real = sample.load_fixture

    def paid(name):
        f = real(name)
        m = Manifest.model_validate({**f.manifest.model_dump(), "mode": "subscription"})
        return type(f)(**{**f.__dict__, "manifest": m})

    monkeypatch.setattr(sample, "load_fixture", paid)
    with pytest.raises(SampleError):
        run_sample("prayer", home=home, run_id="slice-not-offline")
    assert not (home / "runs" / "slice-not-offline").exists()


# --- Scores ---------------------------------------------------------------------------


@pytest.mark.parametrize("profile", [ORIGINAL, POSITION], ids=lambda p: p.name)
def test_each_stored_score_reconciles_by_hand_with_the_fixture(run, fx, profile):
    scores = {(s.arm_id, s.case_id): s
              for s in read_jsonl(run.path / "derived" / f"scores-{profile.name}.jsonl", Score).records}
    pool = [fx.passage_grade(p) for p in fx.passages]
    for arm in ("a111", "a110"):
        att = fx.attempt_for(arm)
        cards = [(p.passage_id, fx.passage_grade(p.passage_id)) for p in fx.displayed(att.attempt_id)]
        sg = fx.spec["set_grades"][arm]
        expected = score_open(cards, pool, profile, sg["complementarity"], sg["holistic"])
        case = scores[(arm, "fixture-prayer")]
        overall = scores[(arm, None)]
        assert case.value == pytest.approx(expected.q(profile))
        assert overall.value == pytest.approx(expected.q(profile))
        assert case.components["R"] == pytest.approx(expected.R)
        assert case.components["P"] == pytest.approx(expected.P)
        assert case.eligible == 1 and case.missing == 0
        # Every contributing record exists in the run.
        ids = {j.judgment_id for j in run.iter(Judgment)} | {a.attempt_id for a in run.iter(Attempt)}
        assert set(case.contributing) <= ids


def test_the_position_profile_changes_only_the_signal_component(run):
    o = {s.score_id.split(":", 2)[2]: s for s in read_jsonl(run.path / "derived/scores-original-v1.jsonl", Score).records}
    p = {s.score_id.split(":", 2)[2]: s for s in read_jsonl(run.path / "derived/scores-position-v1.jsonl", Score).records}
    for key in o:
        for comp in ("R", "Y", "C", "H"):
            assert o[key].components[comp] == p[key].components[comp]
    # a110 shows grade-2 cards late, so the position-weighted P forgives them.
    assert p["a110:fixture-prayer"].components["P"] > o["a110:fixture-prayer"].components["P"]


def test_an_unjudged_displayed_card_excludes_the_attempt_instead_of_scoring_it(run):
    attempts = latest_attempts(run.iter(Attempt))
    events = list(run.iter(StageEvent))
    a110 = next(a for a in attempts if a.arm_id == "a110")
    shown = [e.passage_id for e in events if e.attempt_id == a110.attempt_id and e.stage == "display"]
    judgments = [j for j in run.iter(Judgment) if j.passage_id != shown[-1]]
    out = {s.attempt.arm_id: s for s in score_attempts(attempts, events, judgments, ORIGINAL)}
    assert out["a110"].components is None and "unjudged" in (out["a110"].excluded or "")
    assert out["a111"].components is not None  # a111 did not show that passage
    assert out["a111"].unjudged_in_pool == 1  # but it was in the pool, and is not counted as a zero


# --- Export ---------------------------------------------------------------------------


def test_every_table_reads_back_as_the_records_it_was_exported_from(run, reader):
    assert reader.records("attempts", Attempt) == latest_attempts(run.iter(Attempt))
    assert reader.records("stage_events", StageEvent) == list(run.iter(StageEvent))
    assert reader.records("passages", Passage) == list(run.iter(Passage))
    assert reader.records("provider_spans", ProviderSpan) == list(run.iter(ProviderSpan))
    assert reader.records("judgments", Judgment) == list(run.iter(Judgment))
    assert reader.records("manifest", Manifest) == [run.manifest()]
    meta = json.loads((run.path / "tables" / "export.json").read_text())
    assert set(meta["rows"]) == set(TABLES) and meta["rows"]["scores"] == 8


def test_re_exporting_replaces_the_tables_whole(home, fx):
    rd = run_sample("prayer", home=home, run_id="slice-reexport")
    before = json.loads((rd.path / "tables/export.json").read_text())["exported_at"]
    export_run(rd)
    assert json.loads((rd.path / "tables/export.json").read_text())["exported_at"] != before
    assert not [p for p in rd.path.iterdir() if p.name.startswith(".tables")]


# --- The read API ---------------------------------------------------------------------


def test_the_losses_the_api_reports_are_the_fixtures_losses(reader, fx):
    view = reader.case("fixture-prayer")
    for arm in view["arms"]:
        att = fx.attempt_for(arm["arm_id"])
        expected = {loss.passage.passage_id: (loss.event.stage, loss.event.decision, loss.event.reason)
                    for loss in fx.losses(att.attempt_id)}
        got = {lost["passage_id"]: (lost["cut"]["stage"], lost["cut"]["decision"], lost["cut"]["reason"])
               for lost in arm["lost"]}
        assert got == expected
        assert [c["passage_id"] for c in arm["displayed"]] == [p.passage_id for p in fx.displayed(att.attempt_id)]


def test_augustines_sermon_on_the_mount_is_lost_at_the_collection_trim_in_both_arms(client):
    view = client.get("/api/runs/slice-test/cases/fixture-prayer").json()
    for arm in view["arms"]:
        lost = next(lost for lost in arm["lost"] if (lost["reference"] or "").startswith("Our Lord"))
        assert lost["grade"] == 4 and lost["cut"]["stage"] == "collection_trim"
        trace = client.get(f"/api/runs/slice-test/attempts/{arm['attempt_id']}/passages/{lost['passage_id']}").json()
        assert trace["events"][-1]["decision"] == "dropped"
        assert trace["events"][-1]["reason"] == lost["cut"]["reason"]


def test_a_listwise_omission_shows_no_invented_reason(client):
    view = client.get("/api/runs/slice-test/cases/fixture-prayer").json()
    a111 = next(a for a in view["arms"] if a["arm_id"] == "a111")
    omitted = [lost for lost in a111["lost"] if lost["cut"]["stage"] == "listwise"]
    assert omitted and all(lost["cut"]["decision"] == "not_selected" and lost["cut"]["reason"] is None for lost in omitted)


def test_every_view_carries_the_fixture_indicators(client):
    att = "slice-test:a111:0"
    pid = client.get("/api/runs/slice-test/cases/fixture-prayer").json()["arms"][0]["displayed"][0]["passage_id"]
    for url in ("/api/runs/slice-test/overview", "/api/runs/slice-test/cases/fixture-prayer",
                f"/api/runs/slice-test/attempts/{att}/passages/{pid}"):
        ind = client.get(url).json()["indicators"]
        assert ind["fixture"] and ind["synthetic_judgments"] and ind["billing"] == ["fake"], url
    runs = client.get("/api/runs").json()["runs"]
    assert all(r["indicators"]["fixture"] for r in runs)


def test_the_overview_reconciles_with_the_records(client, run):
    o = client.get("/api/runs/slice-test/overview").json()
    arms = {a["arm_id"]: a for a in o["arms"]}
    for a in latest_attempts(run.iter(Attempt)):
        took = (a.finished_at - a.started_at).total_seconds() * 1000
        assert arms[a.arm_id]["latency_ms"]["median"] == pytest.approx(took)
        assert arms[a.arm_id]["spend_usd"] == 0
        assert arms[a.arm_id]["reliability"]["completed"] == 1
    assert arms["a111"]["scores"]["original-v1"]["value"] > arms["a110"]["scores"]["original-v1"]["value"]


def test_exploring_a_profile_recomputes_both_arms_and_writes_nothing(client, run):
    before = _snapshot(run.path)
    frozen = client.get("/api/runs/slice-test/overview").json()["arms"]
    same = client.get("/api/runs/slice-test/explore").json()
    assert same["exploratory"] is True
    for a in frozen:
        assert next(x for x in same["arms"] if x["arm_id"] == a["arm_id"])["value"] == pytest.approx(
            a["scores"]["original-v1"]["value"])
    moved = client.get("/api/runs/slice-test/explore", params={"R": 1, "Y": 0, "P": 0, "C": 0, "H": 0}).json()
    for a in moved["arms"]:
        assert a["value"] == pytest.approx(a["components"]["R"])
    pos = client.get("/api/runs/slice-test/explore", params={"signal": "position"}).json()
    a110 = next(a for a in pos["arms"] if a["arm_id"] == "a110")
    assert a110["value"] == pytest.approx(next(a for a in frozen if a["arm_id"] == "a110")["scores"]["position-v1"]["value"])
    assert _snapshot(run.path) == before


def test_the_api_reads_only_runs_and_only_by_get(client):
    assert client.get("/api/runs/..%2F..%2Fetc/overview").status_code == 404
    assert client.get("/api/runs/no-such-run/overview").status_code == 404
    assert client.get("/api/runs/slice-test/cases/no-such-case").status_code == 404
    assert client.get("/api/runs/slice-test/explore", params={"R": 7}).status_code == 422
    assert client.get("/api/runs/slice-test/explore", params={"signal": "loud"}).status_code == 422
    assert client.post("/api/runs/slice-test/explore").status_code == 405
    assert client.get("/docs").status_code == 404


def test_an_exploratory_profile_starts_from_the_named_base():
    p = profile_from({"base": "position-v1", "R": "0.5"})
    assert isinstance(p, Profile) and p.signal == "position" and p.weights["R"] == 0.5 and p.weights["Y"] == 0.25
    with pytest.raises(ValueError):
        profile_from({"yield_scale": "0"})


def test_the_store_lists_only_exported_runs(home, run):
    (home / "runs" / "half-written").mkdir(parents=True, exist_ok=True)
    ids = [r["run_id"] for r in RunStore(home).runs()]
    assert "slice-test" in ids and "half-written" not in ids
