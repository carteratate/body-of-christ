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
from theoeval.scoring_run import lost_at, score_attempts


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


def run_passages(run: RunDir) -> dict[str, Passage]:
    return {p.passage_id: p for p in run.iter(Passage)}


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
    out = {s.attempt.arm_id: s for s in score_attempts(attempts, events, judgments, ORIGINAL, run_passages(run))}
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
        expected = {pid: (event.stage, event.decision, event.reason)
                    for pid, event in lost_at(fx.stage_events, att.attempt_id).items()}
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


# --- Review round 1: edge cases a multi-case, failing run hits ---------------------------


def _clone_case(fx, case_id: str, run_id: str, *, set_for: tuple[str, ...] = ("a111", "a110"), grade=None):
    """The prayer case's records again under another case id, as one more question."""
    from theoeval.hashing import passage_subject_hash, set_hash

    attempts, events, judgments = [], [], []
    for a in latest_attempts(fx.attempts):
        att = f"{run_id}:{case_id}:{a.arm_id}"
        shown = [p.passage_id for p in fx.displayed(a.attempt_id)]
        h = set_hash(case_id, [passage_subject_hash(fx.passages[p]) for p in shown])
        attempts.append(a.model_copy(update={"attempt_id": att, "case_id": case_id, "run_id": run_id,
                                             "displayed_set_hash": h}))
        events += [e.model_copy(update={"attempt_id": att}) for e in fx.events(a.attempt_id)]
        if a.arm_id in set_for:
            judgments.append(Judgment(judgment_id=f"{case_id}:set:{a.arm_id}", request_hash="x", case_id=case_id,
                                      task="set", subject_hash=h, rubric_version="t", backend="synthetic",
                                      complementarity=2, holistic=2))
    for j in fx.judgments:
        if j.task == "passage":
            judgments.append(j.model_copy(update={"case_id": case_id, "judgment_id": f"{case_id}:{j.judgment_id}",
                                                  **({"grade": grade} if grade is not None else {})}))
    return attempts, events, judgments


def _base(fx, run_id: str):
    attempts = [a.model_copy(update={"run_id": run_id}) for a in latest_attempts(fx.attempts)]
    return attempts, list(fx.stage_events), list(fx.judgments)


def test_arms_are_averaged_only_over_the_questions_every_arm_scored(fx):
    from theoeval.scoring_run import score_run

    a0, e0, j0 = _base(fx, fx.manifest.run_id)
    a1, e1, j1 = _clone_case(fx, "second", fx.manifest.run_id, set_for=("a110",))  # a111 has no set judgment
    scores = score_run(fx.manifest, a0 + a1, e0 + e1, j0 + j1, ORIGINAL, fx.passages)
    by = {(s.arm_id, s.case_id): s for s in scores}
    assert by[("a111", "second")].value is None and by[("a110", "second")].value is not None
    for arm in ("a111", "a110"):
        overall = by[(arm, None)]
        assert overall.eligible == 1 and overall.missing == 1
        assert overall.value == pytest.approx(by[(arm, "fixture-prayer")].value)


def test_a_pool_with_nothing_relevant_is_flagged_for_gap_analysis(fx):
    a1, e1, j1 = _clone_case(fx, "gap", fx.manifest.run_id, grade=0)
    out = score_attempts(a1, e1, j1, ORIGINAL, fx.passages)
    assert all(s.components is not None and s.components.R is None for s in out)
    assert all("gap analysis" in (s.excluded or "") for s in out)


def test_the_pool_leaves_out_ineligible_events_retired_passages_and_failed_attempts(fx):
    from theoeval.scoring_run import case_pools

    attempts, events, _ = _base(fx, fx.manifest.run_id)
    full = case_pools(attempts, events, fx.passages)["fixture-prayer"]
    lost = next(iter(lost_at(fx.stage_events, fx.attempt_for("a110").attempt_id)))
    retired = {**fx.passages, lost: fx.passages[lost].model_copy(update={"lifecycle": "retired"})}
    assert lost not in case_pools(attempts, events, retired)["fixture-prayer"]
    ineligible = [e.model_copy(update={"eligible": False}) if e.passage_id == lost else e for e in events]
    assert lost not in case_pools(attempts, ineligible, fx.passages)["fixture-prayer"]
    failed = [a.model_copy(update={"completion": "failed"}) for a in attempts]
    assert case_pools(failed, events, fx.passages) == {}
    assert len(full) == 12


def _write_run(home: Path, fx, run_id: str, attempts, events, judgments, spans=()) -> RunDir:
    m = Manifest.model_validate({**fx.manifest.model_dump(), "run_id": run_id})
    rd = RunDir.create(m, home)
    for p in fx.passages.values():
        rd.append(p)
    for r in (*attempts, *events, *judgments, *spans):
        rd.append(r)
    from theoeval.scoring_run import score_run

    rd.write_derived("scores-original-v1", score_run(m, attempts, events, judgments, ORIGINAL, fx.passages))
    export_run(rd)
    return rd


def test_a_failed_attempt_with_no_provider_call_is_shown_and_disclosed_not_a_500(home, fx):
    attempts, events, judgments = _base(fx, "slice-failed")
    attempts = [a.model_copy(update={"attempt_id": a.attempt_id.replace(fx.manifest.run_id, "slice-failed")})
                for a in attempts]
    events = [e.model_copy(update={"attempt_id": e.attempt_id.replace(fx.manifest.run_id, "slice-failed")})
              for e in events]
    failed = attempts[1].model_copy(update={"attempt_id": "slice-failed:a110:1", "repetition": 1,
                                            "completion": "failed", "reason": "timeout", "displayed_set_hash": None})
    _write_run(home, fx, "slice-failed", [*attempts, failed], events, judgments)
    c = TestClient(make_app(home))
    o = c.get("/api/runs/slice-failed/overview")
    assert o.status_code == 200
    a110 = next(a for a in o.json()["arms"] if a["arm_id"] == "a110")
    assert a110["reliability"]["failed"] == 1 and a110["billing"] == []
    assert {"attempt_id": "slice-failed:a110:1", "arm_id": "a110", "case_id": "fixture-prayer",
            "reason": "attempt failed"} in o.json()["exclusions"]
    case = c.get("/api/runs/slice-failed/cases/fixture-prayer").json()
    assert next(a for a in case["arms"] if a["attempt_id"] == "slice-failed:a110:1")["excluded"] == "attempt failed"


def test_a_passage_dropped_on_one_path_but_kept_on_another_is_lost_where_it_finally_went(home, fx):
    attempts, events, judgments = _base(fx, "slice-paths")
    rid = fx.manifest.run_id
    attempts = [a.model_copy(update={"attempt_id": a.attempt_id.replace(rid, "slice-paths")}) for a in attempts]
    events = [e.model_copy(update={"attempt_id": e.attempt_id.replace(rid, "slice-paths")}) for e in events]
    a111 = "slice-paths:a111:0"
    lost = next(e for e in events if e.attempt_id == a111 and e.stage == "listwise" and e.decision == "not_selected")
    early = StageEvent(attempt_id=a111, stage="retrieve:fts", stage_seq=1, stage_id="x", path="fts", path_label="fts",
                       passage_id=lost.passage_id, decision="dropped", reason="below the keyword threshold")
    _write_run(home, fx, "slice-paths", attempts, [early, *events], judgments)
    r = RunReader(home / "runs" / "slice-paths")
    try:
        arm = next(a for a in r.case("fixture-prayer")["arms"] if a["arm_id"] == "a111")
    finally:
        r.close()
    got = next(lost_ for lost_ in arm["lost"] if lost_["passage_id"] == lost.passage_id)
    assert got["cut"]["stage"] == "listwise"


def test_dollars_survive_the_export_to_the_last_digit(tmp_path):
    from decimal import Decimal

    from theoeval.export import _write_table, connect

    span = ProviderSpan(span_id="s", stage="cohere", provider="cohere", billing="paid", start_ns=0, end_ns=1,
                        cost_usd=Decimal("0.0000031"), standalone_cost_usd=Decimal("0.000000456789"))
    con = connect()
    try:
        _write_table(con, "provider_spans", ProviderSpan, [span], tmp_path, tmp_path)
        got = con.execute(f"SELECT cost_usd, standalone_cost_usd FROM '{tmp_path / 'provider_spans.parquet'}'").fetchone()
    finally:
        con.close()
    assert got == (Decimal("0.0000031"), Decimal("0.000000456789"))


def test_a_failed_swap_puts_the_previous_export_back(tmp_path, monkeypatch):
    from theoeval.export import _swap, _sweep

    final, staging = tmp_path / "tables", tmp_path / ".tables.new.x"
    final.mkdir()
    (final / "export.json").write_text("old")
    staging.mkdir()
    real = Path.rename

    def fail_staging(self, target):
        if self == staging:
            raise OSError("disk full")
        return real(self, target)

    monkeypatch.setattr(Path, "rename", fail_staging)
    with pytest.raises(OSError):
        _swap(staging, final)
    assert (final / "export.json").read_text() == "old" and not staging.exists()
    monkeypatch.setattr(Path, "rename", real)
    # A swap killed between its renames: the next export's sweep restores tables/.
    final.rename(tmp_path / ".tables.old.1")
    (tmp_path / ".tables.new.y").mkdir()
    _sweep(tmp_path)
    assert (final / "export.json").read_text() == "old"
    assert sorted(p.name for p in tmp_path.iterdir()) == ["tables"]


def test_one_damaged_run_does_not_hide_the_others(home, run):
    bad = home / "runs" / "slice-damaged" / "tables"
    bad.mkdir(parents=True)
    (bad / "export.json").write_text("{not json")
    runs = {r["run_id"]: r for r in RunStore(home).runs()}
    assert "error" in runs["slice-damaged"] and "indicators" in runs["slice-test"]
    # Only the kind of failure is reported, never the exception's text.
    assert runs["slice-damaged"]["error"] == "cannot be read (JSONDecodeError)"


def test_a_run_id_cannot_lead_out_of_the_home(home, run, tmp_path):
    """CodeQL py/path-injection on #698: the pattern refuses separators and a leading
    dot, and a run that is a symlink out of the home is refused too."""
    from theoeval.readapi import NotFound

    outside = tmp_path / "elsewhere"
    (outside / "tables").mkdir(parents=True)
    (outside / "tables" / "export.json").write_text("{}")
    (home / "runs" / "slice-link").symlink_to(outside, target_is_directory=True)
    store = RunStore(home)
    for bad in ("../elsewhere", "..", ".hidden", "a/b", "slice-link"):
        with pytest.raises(NotFound):
            store.reader(bad)
    store.reader("slice-test").close()


def test_the_dashboard_command_stops_every_process_it_started(tmp_path):
    import subprocess
    import time

    from theoeval.__main__ import _stop

    marker = tmp_path / "child.pid"
    # A parent that ignores INT (as npm's shell can) with a grandchild under it.
    script = f"trap '' INT; sleep 60 & echo $! > {marker}; wait"
    p = subprocess.Popen(["bash", "-c", script], start_new_session=True)
    for _ in range(50):
        if marker.exists() and marker.read_text().strip():
            break
        time.sleep(0.05)
    child = int(marker.read_text())
    _stop([p], waits=(0.3, 0.3, 0.3))
    assert p.poll() is not None

    def gone() -> bool:  # an orphan stays a zombie until init reaps it; a zombie has stopped
        try:
            state = Path(f"/proc/{child}/stat").read_text().rsplit(")", 1)[1].split()[0]
        except (FileNotFoundError, ProcessLookupError):
            return True
        return state in ("Z", "X")

    deadline = time.monotonic() + 3
    while not gone() and time.monotonic() < deadline:
        time.sleep(0.05)
    assert gone()


def test_a_retired_passage_on_display_earns_nothing_and_is_flagged(fx):
    attempts, events, judgments = _base(fx, fx.manifest.run_id)
    shown = fx.displayed(fx.attempt_for("a111").attempt_id)[0].passage_id  # graded 3
    retired = {**fx.passages, shown: fx.passages[shown].model_copy(update={"lifecycle": "retired"})}
    out = {s.attempt.arm_id: s for s in score_attempts(attempts, events, judgments, ORIGINAL, retired)}
    base = {s.attempt.arm_id: s for s in score_attempts(attempts, events, judgments, ORIGINAL, fx.passages)}
    for arm in ("a111", "a110"):
        assert out[arm].components.R <= 100 and out[arm].components.Y < base[arm].components.Y
        assert any("retired" in f for f in out[arm].flags)


def test_an_unjudged_retired_card_on_display_scores_zero_instead_of_crashing(fx):
    attempts, events, judgments = _base(fx, fx.manifest.run_id)
    shown = fx.displayed(fx.attempt_for("a111").attempt_id)[0].passage_id
    retired = {**fx.passages, shown: fx.passages[shown].model_copy(update={"lifecycle": "retired"})}
    unjudged = [j for j in judgments if j.passage_id != shown]
    out = {s.attempt.arm_id: s for s in score_attempts(attempts, events, unjudged, ORIGINAL, retired)}
    assert out["a111"].components is not None and out["a111"].flags


def test_a_card_marked_ineligible_on_its_own_display_scores_zero(fx):
    attempts, events, judgments = _base(fx, fx.manifest.run_id)
    a111 = fx.attempt_for("a111").attempt_id
    shown = fx.displayed(a111)[0].passage_id
    marked = [e.model_copy(update={"eligible": False}) if e.attempt_id == a111 and e.stage == "display"
              and e.passage_id == shown else e for e in events]
    out = {s.attempt.arm_id: s for s in score_attempts(attempts, marked, judgments, ORIGINAL, fx.passages)}
    base = {s.attempt.arm_id: s for s in score_attempts(attempts, events, judgments, ORIGINAL, fx.passages)}
    assert "ineligible" in out["a111"].flags[0] and out["a111"].components.Y < base["a111"].components.Y
    assert not out["a110"].flags


def test_a_card_outside_the_pool_can_never_push_ranked_quality_past_100():
    with pytest.raises(ValueError):
        score_open([("x", 4), ("y", 3)], [3], ORIGINAL)


def test_a_question_one_arm_could_not_score_is_disclosed(home, fx):
    a0, e0, j0 = _base(fx, "slice-unpaired")
    a1, e1, j1 = _clone_case(fx, "second", "slice-unpaired", set_for=("a110",))
    rid = fx.manifest.run_id
    a0 = [a.model_copy(update={"attempt_id": a.attempt_id.replace(rid, "slice-unpaired")}) for a in a0]
    e0 = [e.model_copy(update={"attempt_id": e.attempt_id.replace(rid, "slice-unpaired")}) for e in e0]
    _write_run(home, fx, "slice-unpaired", a0 + a1, e0 + e1, j0 + j1)
    ex = TestClient(make_app(home)).get("/api/runs/slice-unpaired/overview").json()["exclusions"]
    assert any(x["case_id"] == "second" and "left out for every setup" in x["reason"] for x in ex)
    assert any(x["arm_id"] == "a111" and x["case_id"] == "second" and "set judgment" in x["reason"] for x in ex)
