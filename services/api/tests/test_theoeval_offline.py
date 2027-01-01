"""Step 3 of the evaluation platform (#693): the operator commands, the budget forecast, and
CI's proof that nothing in ``theoeval`` makes a live call.

The proof is in two parts. Every offline command except ``serve`` and ``dashboard`` (which
start servers) is run here, in process, with every provider credential and service URL
removed from the environment and every way out of the process refused:
- Python socket connects and DNS, which the default asyncio loop, urllib and requests use;
- httpx, which the Anthropic, OpenAI and Cohere SDKs send through;
- gRPC channels, qdrant_client's other transport, whose C core opens its own sockets;
- subprocesses other than local git (npm, curl).
Any attempt fails the test, and uvloop (which connects in C) must not be loaded. And no
``theoeval`` module imports a provider SDK or a database client directly; the API's step
modules it imports for their constants are imported, never called.
"""

from __future__ import annotations

import ast
import contextlib
import io
import json
import os
import socket
import subprocess
import sys
from pathlib import Path

import httpx
import pytest

from theoeval.__main__ import main
from theoeval.forecast import forecast
from theoeval.policy import BudgetExhausted, PolicyRefused
from theoeval.records import ArmConfig
from theoeval.suites.__main__ import EIGHT_ARMS
from theoeval.suites.plan import CorpusIdentity, build_plan
from theoeval.suites.suite import load_suite

API = Path(__file__).resolve().parents[1]
THEOEVAL = API / "theoeval"
SECRET_ENV = ("_API_KEY", "_SECRET", "_TOKEN", "DATABASE_URL", "SUPABASE", "QDRANT_URL", "COHERE", "OPENAI", "ANTHROPIC")
PRODUCTION = "hyde_cohere_luna_seats10t80_ftsminmatch"


@pytest.fixture
def no_network(monkeypatch, tmp_path):
    for key in list(os.environ):
        if any(marker in key for marker in SECRET_ENV):
            monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("THEOEVAL_HOME", str(tmp_path / "home"))
    attempts: list[str] = []

    def refuse(what):
        def _refuse(*args, **_kwargs):
            attempts.append(f"{what} {args[1:2]}")
            raise AssertionError(f"theoeval tried to reach the network: {what}")
        return _refuse

    monkeypatch.setattr(socket.socket, "connect", refuse("socket.connect"))
    monkeypatch.setattr(socket.socket, "connect_ex", refuse("socket.connect_ex"))
    monkeypatch.setattr(socket, "getaddrinfo", refuse("getaddrinfo"))
    monkeypatch.setattr(socket, "create_connection", refuse("create_connection"))
    monkeypatch.setattr(httpx.Client, "send", refuse("httpx.Client.send"))
    monkeypatch.setattr(httpx.AsyncClient, "send", refuse("httpx.AsyncClient.send"))
    real_popen = subprocess.Popen

    def popen(cmd, *args, **kwargs):
        if isinstance(cmd, (list, tuple)) and cmd and cmd[0] == "git" and "fetch" not in cmd and "push" not in cmd:
            return real_popen(cmd, *args, **kwargs)  # local git (the manifest's SHA)
        return refuse("subprocess.Popen")(None, cmd)

    monkeypatch.setattr(subprocess, "Popen", popen)
    import grpc
    import grpc.aio

    for name in ("insecure_channel", "secure_channel"):
        monkeypatch.setattr(grpc, name, refuse(f"grpc.{name}"))
        monkeypatch.setattr(grpc.aio, name, refuse(f"grpc.aio.{name}"))
    yield attempts
    assert "uvloop" not in sys.modules
    assert attempts == [], f"live calls attempted: {attempts}"


def run(*argv: str) -> tuple[int, str]:
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = main(list(argv))
    return code, out.getvalue() + err.getvalue()


# --- No live calls --------------------------------------------------------------------


def test_every_offline_command_runs_without_the_network(no_network):
    assert run("validate")[0] == 0
    code, out = run("run", "--fixture", "prayer", "--run-id", "offline-1")
    assert code == 0 and "offline-1" in out
    assert run("sample", "--run-id", "offline-2")[0] == 0
    assert run("export", "offline-1")[0] == 0
    for scenario in ("fresh-visitor", "focused", "scoped-genre", "quota-5"):
        code, out = run("plan", "--suite", "legacy-80", "--scenario", scenario, "--pipelines", PRODUCTION, "--json")
        assert code == 0 and json.loads(out)["forecast"]["bounded"]
    assert run("plan", "--suite", "smoke-10", "--repetitions", "2", "--use-cache")[0] == 0
    code, out = run("compare", "--runs", "offline-1", "--baseline", "a111", "--candidate", "a110", "--json")
    result = json.loads(out)
    assert code == 0 and result["cases_paired"] == 1
    boot = result["bootstrap"]  # one case: the interval needs two families, so no verdict either way
    assert boot["n_cases"] == 1 and boot["verdict"] == "inconclusive" and boot["interval"] is None
    assert run("compare", "--runs", "offline-1", "offline-2", "--baseline", "a111", "--candidate", "a111")[0] == 0
    code, out = run("losses", "--run", "offline-1", "--stage", "collection_trim", "--json")
    assert code == 0 and {r["stage"] for r in json.loads(out)} == {"collection_trim"}
    # The CLI and the dashboard's read API name the same stage for every lost passage.
    from theoeval.readapi import RunStore

    reader = RunStore(None).reader("offline-1")
    code, out = run("losses", "--run", "offline-1", "--json")
    cli = {(r["case"], r["arm"], r["passage"]): r["stage"] for r in json.loads(out)}
    api = {}
    from theoeval.artifacts import RunDir, latest_attempts
    from theoeval.records import Attempt

    for att in [a.model_dump() for a in latest_attempts(RunDir.open("offline-1", None).iter(Attempt))]:
        for lost in reader.losses(att["attempt_id"], att["case_id"], reader_passages(reader)):
            api[(att["case_id"], att["arm_id"], lost["passage_id"])] = lost["cut"]["stage"]
    assert cli and cli == api


def test_live_work_is_refused_not_attempted(no_network, monkeypatch):
    monkeypatch.setattr("theoeval.corpus_identity.resolve_now", lambda: CORPUS)
    code, out = run("run", "--suite", "smoke-10")
    assert code == 3 and "--authorized-by" in out
    paid = ("run", "--suite", "smoke-10", "--paid", "--run-id", "p-1")
    assert run(*paid, "--cap", "5")[0] == 3  # no approver
    assert run(*paid, "--authorized-by", "x")[0] == 3  # no cap
    assert run("run", "--suite", "smoke-10", "--paid", "--cap", "500", "--authorized-by", "x")[0] == 3  # no run id
    assert run(*paid, "--cap", "500", "--authorized-by", "x", "--max-card-tokens", "10")[0] == 3
    assert run("run", "--fixture", "prayer", "--paid", "--cap", "5", "--authorized-by", "x")[0] == 3
    # A cap below the next search's worst case is refused before any call.
    code, out = run(*paid, "--cap", "0.01", "--authorized-by", "x")
    assert code == 3 and "below the next search's worst case" in out
    assert run("run", "--fixture", "prayer", "--fastlane", "--run-id", "fl-1")[0] == 0
    code, out = run("judge", "command")  # the judge queue (#691): prints, starts nothing
    assert code == 0 and "claude -p" in out
    assert run("judge", "pilot", "--run", "jd-1", "--dry-run")[0] == 0
    code, out = run("judge", "--help")
    assert code == 0 and "preflight" in out


FORBIDDEN = {"anthropic", "openai", "cohere", "qdrant_client", "asyncpg", "httpx", "requests", "aiohttp", "supabase"}
FORBIDDEN_APP = {"app.db", "app.rag.qdrant_client", "app.rag.api_keys"}
# The paid live runner (#695, eval2b) is the one module whose job is to reach the real
# providers, behind `run --paid`, its cap and Carter's approval; every other module may not.
# The model comparison's provider adapters are the same kind: they are built only by its `ask --paid`
# (cap and approval) and by `check`, which looks models up for free.
# Experiment 012's rerankers are too: `score --paid` calls the providers, `lists` reads vectors and
# access live, and the rehearsal builds httpx's fake transport.
LIVE_MODULES = {"live.py", "corpus_identity.py", "final_selection/freeze_live.py", "model_comparison/providers.py",
                "rerankers/__main__.py", "rerankers/lists.py", "rerankers/providers.py", "rerankers/rehearsal.py",
                # Experiment 013 runs the live site's runner: its paid `buy`, and reads of the library.
                "rerank_ab/__main__.py", "rerank_ab/old_side.py", "landmarks/__main__.py", "no_floor/__main__.py",
                # Experiment 017 looks named passages up in the live library, in read-only transactions.
                "more_ways/library.py",
                # Experiment 018 copies the library in a read-only transaction, and buys embeddings under its own cap.
                "never_find/library.py", "never_find/embedders.py"}


def test_no_theoeval_module_imports_a_provider_or_database_client():
    offenders = []
    for path in sorted(THEOEVAL.rglob("*.py")):
        if path.relative_to(THEOEVAL).as_posix() in LIVE_MODULES:
            continue
        tree = ast.parse(path.read_text("utf-8"))
        for node in ast.walk(tree):
            names = []
            if isinstance(node, ast.Import):
                names = [a.name for a in node.names]
            elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
                names = [node.module]
            for name in names:
                if name.split(".")[0] in FORBIDDEN or any(name == m or name.startswith(m + ".") for m in FORBIDDEN_APP):
                    offenders.append(f"{path.relative_to(API)}: {name}")
    assert offenders == []


# --- The forecast ---------------------------------------------------------------------

CORPUS = CorpusIdentity("pub", "idx", "emb")


def _prod_arm() -> ArmConfig:
    return ArmConfig(arm_id="prod", label="production", hyde=True, dedicated_rerank=True, listwise_rerank=True,
                     pipeline=PRODUCTION)


def _forecast(suite="smoke-10", scenario="fresh-visitor", arms=None, **kw):
    plan = build_plan(load_suite(suite), scenario, arms or [_prod_arm()], corpus=CORPUS, **kw)
    return plan, forecast(plan)


def test_the_worst_case_bounds_the_expected_cost_stage_by_stage():
    _, f = _forecast()
    assert f.bounded and f.expected_usd > 0
    assert f.worst_usd >= f.expected_usd and f.worst_with_reattempts_usd >= f.worst_usd
    # The cap is held against the dearest single search, a part of the run's worst case.
    j = f.to_json()
    assert 0 < j["item_worst_max_usd"] < j["worst_case_usd"]
    for stage in f.stages:
        assert stage.worst_usd >= stage.expected_usd
    priced = {s.stage for s in f.stages if s.worst_usd}
    assert {"hyde", "embed", "cohere", "listwise"} <= priced
    assert all(s.worst_usd == 0 for s in f.stages if s.stage.startswith("retrieve:"))
    assert f.to_json()["judge"]["billing"].startswith("claude-subscription")


def test_the_forecast_scales_with_the_plan():
    _, one = _forecast()
    _, two = _forecast(repetitions=2)
    assert two.expected_usd == pytest.approx(2 * one.expected_usd, rel=1e-3)
    _, f = _forecast(arms=list(EIGHT_ARMS))
    stages = {s.stage: s for s in f.stages}
    assert stages["cohere"].requests_max == 4 * 10 * 9  # four arms rerank, ten cases, nine collections
    assert stages["listwise"].requests_max == 4 * 10


def test_cached_captures_cost_nothing_to_retrieve_but_still_rerank():
    plan, full = _forecast()
    cached = frozenset(i.capture_key for i in plan.items)
    warm = forecast(plan, cached_keys=cached)
    stages = {s.stage: s for s in warm.stages}
    assert "hyde" not in stages and "embed" not in stages
    assert stages["cohere"].worst_usd == {s.stage: s for s in full.stages}["cohere"].worst_usd


def test_an_unpriced_model_makes_the_forecast_unbounded():
    plan, _ = _forecast()
    f = forecast(plan, rates={"text-embedding-3-large": (0.13, 0.0)})
    assert not f.bounded and f.expected_usd is None and f.worst_usd is None
    assert "gpt-5.6-luna" in f.unpriced


def test_focused_bible_bounds_every_hyde_prompt():
    from app.rag.steps import hyde_s25

    plan, f = _forecast(suite="legacy-80", scenario="focused")
    bible_cases = sum(1 for i in plan.items if i.search.collections == ("bible",))
    other = len(plan.items) - bible_cases
    hyde = {s.stage: s for s in f.stages}["hyde"]
    papal = sum(1 for i in plan.items if i.search.collections == ("papal",))
    assert hyde.requests_max == (bible_cases * (1 + len(hyde_s25._GENRE_HYDE_PROMPTS))
                                 + papal * len(hyde_s25._PAPAL_KINDS) + (other - papal))
    assert "hyde_genre" not in {s.stage for s in f.stages}  # focused Bible takes every genre, no selection


def test_the_listwise_pool_follows_the_arms_own_rule():
    from app.config import settings
    from theoeval.forecast import MAX_CARD_TOKENS, _listwise_pool

    prod = _prod_arm()
    # Production seats ten per collection over nine collections, and its cap never trims.
    assert _listwise_pool(prod, 9, 3, focused=False) == 90
    plain = ArmConfig(arm_id="p", label="p", hyde=True, dedicated_rerank=True, listwise_rerank=True,
                      pipeline="hyde_cohere_luna")
    assert _listwise_pool(plain, 9, 3, focused=False) == min(
        (3 + settings.cohere_keep_extra) * 9, max(settings.llm_pool_global_cap, settings.llm_pool_floor_per_col * 9))
    assert _listwise_pool(prod, 1, 10, focused=True) == 25
    _, f = _forecast()
    listwise = {s.stage: s for s in f.stages}["listwise"]
    per_call = listwise.worst_usd / listwise.requests_max
    in_rate = 0.20  # gpt-5.6-luna, $ per million input tokens
    assert per_call >= 90 * MAX_CARD_TOKENS * in_rate / 1_000_000


def test_a_pipeline_that_pins_its_hyde_model_is_priced_at_it():
    pinned = ArmConfig(arm_id="h6", label="h6", hyde=True, dedicated_rerank=True, listwise_rerank=True,
                       pipeline="hyde6_cohere_luna6")
    plan, f = _forecast(arms=[pinned])
    stages = {s.stage: s for s in f.stages}
    assert stages["hyde"].model == "gpt-6-luna" and stages["hyde_genre"].model == "gpt-6-luna"
    unpriced = forecast(plan, rates={"gpt-5.6-luna": (0.2, 1.2), "text-embedding-3-large": (0.13, 0.0)})
    assert "gpt-6-luna" in unpriced.unpriced and not unpriced.bounded


def test_a_code_arm_is_priced_as_its_fastlane_arm():
    from theoeval.forecast import _listwise_pool

    seated = ArmConfig(arm_id="a001", label="001", hyde=False, dedicated_rerank=False, listwise_rerank=True)
    assert _listwise_pool(seated, 9, 3, focused=False) == 90  # registry.FASTLANE_LLM_SEATS


def test_fastlane_pipeline_names_resolve():
    fl = ArmConfig(arm_id="f101", label="101", hyde=True, dedicated_rerank=False, listwise_rerank=True,
                   pipeline="fastlane_101")
    plan, f = _forecast(arms=[fl])
    assert not plan.invalid_arms and f.bounded
    wrong = ArmConfig(arm_id="w", label="w", hyde=False, dedicated_rerank=False, listwise_rerank=True,
                      pipeline="fastlane_101")
    assert _forecast(arms=[wrong, fl])[0].invalid_arms[0].arm_id == "w"


def test_reattempts_count_a_shared_capture_once_per_item():
    plan, f = _forecast(arms=list(EIGHT_ARMS))  # the HyDE arms share one capture key per case
    assert f.capture_worst_per_item_usd > f.capture_worst_shared_usd > 0
    assert f.worst_with_reattempts_usd is not None and f.worst_usd is not None
    assert f.worst_with_reattempts_usd > f.worst_usd * 6


def test_the_seated_pool_takes_the_most_any_active_count_seats():
    from theoeval.forecast import _listwise_pool

    # TerminalSeats(10, 80, 25): 7 collections seat 77, but 4 active of them seat 80.
    assert _listwise_pool(_prod_arm(), 7, 3, focused=False) == 80


def test_judge_reads_runs_under_the_home_it_is_given(tmp_path, monkeypatch):
    from theoeval.__main__ import main

    monkeypatch.setenv("THEOEVAL_HOME", str(tmp_path / "elsewhere"))
    home = tmp_path / "h"
    assert main(["--home", str(home), "judge", "pilot", "--run", "jh-1", "--dry-run"]) == 0
    assert (home / "runs" / "jh-1").is_dir()


# --- The paid path's wiring, against a stand-in for eval2b's theoeval.live (#695) ---------


class _FakeLive:
    def __init__(self, raises=None):
        self.calls, self.raises = [], raises

    def approval(self, plan, *, cached_keys, cap_usd=None):
        return {"plan_hash": plan.plan_hash, "cap_usd": str(cap_usd), "can_start": True, "refusals": [],
                "cap_covers": "at least 1 search(es) at their worst"}

    def run_live(self, plan, **kw):
        self.calls.append((plan, kw))
        if self.raises:
            raise self.raises
        rd = type("RD", (), {})()
        rd.path = Path(kw["home"] or ".") / "runs" / (kw["run_id"] or "live-1")
        return rd


@pytest.fixture
def fake_live(monkeypatch, tmp_path):
    monkeypatch.setenv("THEOEVAL_HOME", str(tmp_path))

    def install(raises=None):
        fake = _FakeLive(raises)
        mod = type(sys)("theoeval.live")
        for name in ("approval", "run_live"):
            setattr(mod, name, getattr(fake, name))
        mod.CorpusStop = type("CorpusStop", (RuntimeError,), {})
        monkeypatch.setitem(sys.modules, "theoeval.live", mod)
        return fake
    return install


PAID = ("run", "--suite", "smoke-10", "--pipelines", "hyde_cohere_luna_seats10t80_ftsminmatch",
        "--paid", "--cap", "500", "--authorized-by", " Carter ", "--run-id", "live-1")


@pytest.fixture
def live_corpus(monkeypatch):
    """The corpus a paid command names itself, without reaching one."""
    live = CorpusIdentity("batch-15+abc", "chunks-b15@10:ff", "m@3")
    monkeypatch.setattr("theoeval.corpus_identity.resolve_now", lambda: live)
    return live


def test_a_typed_corpus_only_checks_the_live_one(fake_live, live_corpus):
    fake = fake_live()
    assert run(*PAID, "--corpus", "batch-15+abc")[0] == 0
    assert fake.calls[0][0].corpus == live_corpus
    with pytest.raises(SystemExit) as stop:
        run(*PAID, "--vector-index", "chunks_live@1")
    assert stop.value.code == 3 and len(fake.calls) == 1


def test_a_corpus_that_cannot_be_named_refuses_the_paid_run(fake_live, monkeypatch):
    from theoeval import corpus_identity

    def broken():
        raise corpus_identity.IdentityError("set QDRANT_READ_COLLECTION=chunks_live")
    fake = fake_live()
    monkeypatch.setattr(corpus_identity, "resolve_now", broken)
    with pytest.raises(SystemExit) as stop:
        run(*PAID)
    assert stop.value.code == 3 and not fake.calls


def test_two_runs_on_different_or_unnamed_corpora_are_not_compared(tmp_path):
    from theoeval.cli_ops import _same_corpus
    from theoeval.sample import run_sample

    a, b, c = (run_sample("prayer", home=tmp_path, run_id=r) for r in ("a", "b", "c"))
    _same_corpus("a", "b", tmp_path)
    for rd, name in ((b, "batch-16"), (c, "unresolved")):
        path = rd.path / "manifest.json"
        path.write_text(path.read_text().replace(rd.manifest().corpus_publication, name))
    with pytest.raises(SystemExit, match="could be the corpus"):
        _same_corpus("a", "b", tmp_path)
    with pytest.raises(SystemExit, match="does not record its corpus|does not record its publication"):
        _same_corpus("a", "c", tmp_path)


def test_a_paid_run_hands_the_plan_and_cap_to_the_live_runner(fake_live, live_corpus):
    from decimal import Decimal

    fake = fake_live()
    code, out = run(*PAID)
    assert code == 0 and '"cap_usd": "500"' in out
    (plan, kw), = fake.calls
    assert kw["cap_usd"] == Decimal("500") and kw["authorized_by"] == "Carter" and kw["run_id"] == "live-1"
    assert kw["cache"] is not None and plan.capture_inputs


def test_a_paid_run_reports_a_refusal_and_a_stop_at_the_cap(fake_live, live_corpus):
    fake_live(raises=PolicyRefused("a different cap than the run's"))
    code, out = run(*PAID)
    assert code == 3 and "a different cap" in out
    fake_live(raises=BudgetExhausted("$500.00 spent"))
    code, out = run(*PAID)
    assert code == 4 and "stopped at the cap" in out and "$500.00 spent" in out


def test_plan_approval_prints_the_live_runners_approval(fake_live):
    fake_live()
    code, out = run("plan", "--suite", "smoke-10", "--approval", "--cap", "12.5", "--json")
    assert code == 0 and '"approval"' in out and '"cap_usd": "12.5"' in out
    with pytest.raises(SystemExit) as stop:
        run("plan", "--suite", "smoke-10", "--approval", "--cap", "-3")
    assert stop.value.code == 3
    assert run("plan", "--suite", "smoke-10", "--cap", "5")[0] == 3  # a cap only means something to --approval
    with pytest.raises(SystemExit):
        run("plan", "--suite", "smoke-10", "--max-card-tokens", "-100000")


def test_capture_inputs_rebuild_every_capture_key():
    from theoeval.suites.fingerprints import stage_fingerprint

    plan, _ = _forecast(arms=list(EIGHT_ARMS), repetitions=2)
    assert {i.capture_key for i in plan.items} == set(plan.capture_inputs)
    for key, inputs in plan.capture_inputs.items():
        assert stage_fingerprint("retrieval", inputs) == key
    again, _ = _forecast(arms=list(EIGHT_ARMS), repetitions=2)
    assert again.plan_hash == plan.plan_hash and again == plan


def reader_passages(reader):
    return {r["passage_id"]: r for r in reader.rows("SELECT * FROM passages")}


def test_a_passage_added_back_is_lost_at_its_later_cut():
    from theoeval.records import StageEvent
    from theoeval.scoring_run import lost_at

    def ev(stage, seq, decision, pid="x"):
        return StageEvent(attempt_id="a", stage=stage, stage_seq=seq, stage_id=f"s{seq}", passage_id=pid,
                          decision=decision, reason=None if decision == "kept" else "r", collection="c",
                          output_rank=1 if decision in ("kept", "added") else None)

    events = [ev("fuse", 1, "kept"), ev("seat_trim", 2, "dropped"), ev("collection_guarantee", 3, "added"),
              ev("quota_cap", 4, "dropped"), ev("fuse", 1, "kept", "y"), ev("display", 5, "kept", "y")]
    events.append(StageEvent(attempt_id="a", stage="dedup", stage_seq=4, stage_id="s4b", passage_id="z",
                             decision="dropped", reason="r", collection="c"))  # no input rank
    lost = lost_at(events, "a")
    assert {p: e.stage for p, e in lost.items()} == {"x": "quota_cap", "z": "dedup"}

    # The read API's query names the same stages for the same events.
    from theoeval.export import columns, connect
    from theoeval.readapi import RunReader

    con = connect()
    cols = columns(StageEvent)
    con.execute(f"CREATE TABLE stage_events ({', '.join(f'{k} {t}' for k, t in cols.items())})")
    for e in events:
        row = e.model_dump(mode="json")
        con.execute(f"INSERT INTO stage_events VALUES ({', '.join('?' * len(cols))})",
                    [json.dumps(row[k]) if cols[k] == "JSON" else row[k] for k in cols])
    reader = RunReader.__new__(RunReader)
    reader.con = con
    reader._card = lambda p, case_id, with_text: {"passage_id": p["passage_id"], "grade": None}
    api = reader.losses("a", "q", {p: {"passage_id": p} for p in ("x", "y", "z")})
    assert {r["passage_id"]: r["cut"]["stage"] for r in api} == {"x": "quota_cap", "z": "dedup"}
