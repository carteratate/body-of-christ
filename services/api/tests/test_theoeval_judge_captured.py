"""Judging a captured run (gap G23): plan order, scope, resume, a judged-then-scored round
trip and the subscription session's refusals. Offline: a fake judge and a fake CLI port."""

from __future__ import annotations

import json
from decimal import Decimal

import pytest

from tests.test_theoeval_calibration import MODEL, FakeJudge, _no_fsync, _report, make_source, offline  # noqa: F401
from theoeval.artifacts import RunDir
from theoeval.calibration.sources import TEXTS, JsonlTextStore
from theoeval.judge.backend import CallResult, CliResult
from theoeval.judge.captured import plan_groups, prepare_captured_run
from theoeval.judge.jobs import TERMINAL
from theoeval.judge.pools import PoolStore, candidates_from_run
from theoeval.judge.queue import JobBook, JudgeQueue, Limits
from theoeval.judge.session import judge_session
from theoeval.records import Case, Passage, StageEvent
from theoeval.suites.suite import load_cases

GROUP_ORDER = {"displayed": 0, "set": 1, "preference": 2, "rest": 3}


@pytest.fixture
def cases():
    return {c.case_id: c for c in load_cases("cases")[:2]}


@pytest.fixture
def source(cases):
    return make_source("cap-src", list(cases), n_passages=20)


def _prepare(cases, run_id="cap-judge", **kw):
    kw.setdefault("preferences", [("a111", "a110")])
    return prepare_captured_run("cap-src", run_id=run_id, home=None, model=MODEL, effort="high", suite_cases=cases, **kw)


def _queue(run, backend, **kw):
    return JudgeQueue(run=run, backend=backend, cases={c.case_id: c for c in run.iter(Case)},
                      passages={p.passage_id: p for p in run.iter(Passage)}, texts=JsonlTextStore(run.path / TEXTS),
                      preflight=_report(), **kw).run_queue()


def test_displayed_cards_then_sets_then_preferences_then_the_rest(source, cases):
    prep = _prepare(cases)
    book = JobBook.load(prep.run)
    order = [GROUP_ORDER[prep.groups[jid]] for jid in book.jobs]
    assert order == sorted(order) and set(order) == {0, 1, 2, 3}
    tasks = {g: {book.jobs[j].task for j in book.jobs if prep.groups[j] == g} for g in GROUP_ORDER}
    assert tasks == {"displayed": {"passage"}, "set": {"set"}, "preference": {"preference"}, "rest": {"passage"}}
    # The judging run carries its cases, passages and texts; the pool is written.
    assert {c.case_id for c in prep.run.iter(Case)} == set(cases)
    assert PoolStore(None).read(prep.pool.name, prep.pool.version) == prep.pool
    texts = JsonlTextStore(prep.run.path / TEXTS)
    assert all(texts.get(p.content_sha256) for p in prep.run.iter(Passage))
    assert plan_groups(prep.run) == prep.groups


def test_displayed_scope_first_then_all_adds_only_the_rest(source, cases):
    first = _prepare(cases, scope="displayed")
    assert set(first.groups.values()) == {"displayed", "set", "preference"}
    again = _prepare(cases, scope="displayed")
    assert again.added == 0
    second = _prepare(cases, scope="all")
    assert second.pool.version == first.pool.version
    assert second.added == sum(1 for g in second.groups.values() if g == "rest") > 0
    book = JobBook.load(second.run)
    assert len(book.jobs) == len(second.groups)


def test_a_limit_leaves_the_intermediate_passages_unjudged(source, cases):
    prep = _prepare(cases)
    n_first = sum(1 for g in prep.groups.values() if g != "rest")
    _queue(prep.run, FakeJudge(limit_after=n_first))
    book = JobBook.load(prep.run)
    done = {jid for jid in book.jobs if book.state(jid) in TERMINAL}
    assert done == {jid for jid, g in prep.groups.items() if g != "rest"}


def test_judge_then_score_the_captured_run(source, cases):
    from theoeval.cli_ops import score_against_pool

    prep = _prepare(cases)
    assert _queue(prep.run, FakeJudge()).complete
    label, counts = score_against_pool("cap-src", None)
    assert label.startswith(f"{prep.pool.name}/v{prep.pool.version}")
    assert all(n > 0 for n in counts.values())


def test_another_source_run_is_refused(source, cases):
    _prepare(cases)
    make_source("cap-src-2", list(cases), n_passages=6)
    with pytest.raises(Exception, match="judges cap-src"):
        prepare_captured_run("cap-src-2", run_id="cap-judge", home=None, model=MODEL, effort="high", suite_cases=cases)


def test_a_card_added_at_display_counts_as_displayed():
    e = StageEvent.model_construct(attempt_id="t", passage_id="p", stage="display", decision="added")
    p = Passage.model_construct(passage_id="p")
    (cand,) = candidates_from_run("r", {"t": "c"}, {"t": "a"}, [e], {"p": p})
    assert cand.provenance.displayed


class _FailingPort:
    """A CLI port whose every call fails: the preflight cannot pass."""

    def run(self, argv, *, env, cwd, stdin, timeout_s):
        return CliResult(127, "", "claude: not found")


def test_a_failed_preflight_leaves_every_job_pending(source, cases, tmp_path):
    prep = _prepare(cases, scope="displayed")
    lines: list[str] = []
    code = judge_session(prep.run, cases={c.case_id: c for c in prep.run.iter(Case)},
                         texts=JsonlTextStore(prep.run.path / TEXTS), extra_usage_off_confirmed=None,
                         port=_FailingPort(), workdir=tmp_path, out=lines.append)
    assert code == 3 and any(line.startswith("refused") for line in lines)
    # kept apart: a failed preflight never replaces the account that judged
    assert (prep.run.path / "judge_preflight_failed.json").exists()
    assert not (prep.run.path / "judge_preflight.json").exists()
    book = JobBook.load(prep.run)
    assert not any(book.state(j) in TERMINAL for j in book.jobs)


def test_jobs_planned_with_two_models_are_refused(source, cases):
    _prepare(cases, scope="displayed")
    run = _prepare(cases, scope="all", run_id="cap-judge").run
    other = prepare_captured_run("cap-src", run_id="cap-judge", home=None, model="claude-sonnet-5-5", effort="high",
                                 suite_cases=cases, scope="all", repetitions=2)
    assert other.added > 0
    lines: list[str] = []
    assert judge_session(run, cases={}, texts=JsonlTextStore(run.path / TEXTS), extra_usage_off_confirmed=None,
                         out=lines.append) == 3
    assert "model and effort pairs" in lines[0]


def test_forecast_names_the_groups(source, cases, capsys):
    from theoeval.judge.__main__ import main

    assert main(["prepare", "--source", "cap-src", "--run", "cap-cli", "--scope", "displayed",
                 "--prefer", "a111", "a110"]) == 0
    out = capsys.readouterr().out
    assert "Judging forecast: cap-cli" in out and "passage:displayed" in out and "preference:preference" in out
    assert "nothing sent" in out and (RunDir.open("cap-cli").path / "forecast.md").exists()
    assert main(["forecast", "--run", "cap-cli"]) == 0
    json.loads((RunDir.open("cap-cli").path / "judging_plan.json").read_text())


# --- Review round 1 regressions ---------------------------------------------------------------


def test_a_shared_pool_plans_only_this_runs_sightings(source, cases):
    first = _prepare(cases, pool_name="shared", scope="displayed")
    make_source("cap-src-b", list(cases), n_passages=6)
    second = prepare_captured_run("cap-src-b", run_id="cap-judge-b", home=None, model=MODEL, effort="high",
                                  suite_cases=cases, pool_name="shared")
    assert second.pool.version == first.pool.version + 1
    book = JobBook.load(second.run)
    assert not [j for j in book.jobs if book.state(j) == "unjudgeable"]
    planned = {it.passage_id for j in book.jobs.values() if j.task == "passage" for it in j.items}
    texts = JsonlTextStore(second.run.path / TEXTS)
    held = {p.passage_id: p for p in second.run.iter(Passage)}
    assert planned <= set(held) and all(texts.get(held[pid].content_sha256) for pid in planned)
    assert _queue(second.run, FakeJudge()).complete  # the queue has every passage it was planned with


class _FailsFirst(FakeJudge):
    def call(self, prompt):
        if self.calls == 0:
            self.calls += 1
            return CallResult("error", detail="transient")
        return super().call(prompt)


def test_a_retried_displayed_job_keeps_its_place_ahead_of_the_rest(source, cases):
    prep = _prepare(cases)
    n_first = sum(1 for g in prep.groups.values() if g != "rest")
    _queue(prep.run, _FailsFirst(), limits=Limits(max_jobs=n_first + 1))
    book = JobBook.load(prep.run)
    done = {jid for jid in book.jobs if book.state(jid) in TERMINAL}
    assert done == {jid for jid, g in prep.groups.items() if g != "rest"}


def test_an_unknown_preference_arm_is_reported(source, cases):
    prep = _prepare(cases, preferences=[("a111", "a999")], scope="displayed")
    assert any("arm a999 has no completed displayed set" in s for s in prep.skipped)
    assert "preference" not in set(prep.groups.values())


def test_every_source_passage_is_held_for_the_set_jobs(source, cases):
    prep = _prepare(cases, scope="displayed")
    held = {p.passage_id for p in prep.run.iter(Passage)}
    named = {it.passage_id for j in JobBook.load(prep.run).jobs.values() for it in (*j.items, *j.items_b)}
    assert named <= held and {p.passage_id for p in source.passages.values()} <= held


# --- Fresh review (loop 2) regressions -----------------------------------------------------------


def test_a_paid_live_source_makes_a_subscription_judging_run(cases):
    src = make_source("cap-paid", list(cases), n_passages=6)
    run = RunDir.open("cap-paid")
    paid = src.manifest.model_copy(update={"mode": "paid", "cap_usd": Decimal("1"), "authorized_by": "Carter"})
    (run.path / "manifest.json").write_text(paid.model_dump_json(indent=2) + "\n")
    assert RunDir.open("cap-paid").manifest().mode == "paid"
    prep = prepare_captured_run("cap-paid", run_id="cap-paid-judge", home=None, model=MODEL, effort="high",
                                suite_cases=cases)
    m = prep.run.manifest()
    assert m.mode == "subscription" and m.cap_usd is None and m.authorized_by is None and prep.added > 0


def test_a_subject_another_judging_run_holds_is_not_planned_again(source, cases):
    first = _prepare(cases, pool_name="shared")
    second = _prepare(cases, run_id="cap-judge-2", pool_name="shared")
    assert first.added > 0
    assert not [j for j in second.jobs if j.task == "passage"]
    assert any("already judged or planned by another judging run" in s for s in second.skipped)
    # Sets are per run: the second run still judges its own displayed sets.
    assert any(j.task == "set" for j in second.jobs)


# --- Final fresh review (loop 3) regressions --------------------------------------------------


def test_a_released_hold_never_replans_what_this_run_holds(source, cases):
    import shutil

    make_source("cap-src-b", list(cases), n_passages=6)
    b = prepare_captured_run("cap-src-b", run_id="cap-judge-b", home=None, model=MODEL, effort="high",
                             suite_cases=cases, pool_name="shared")
    a = _prepare(cases, pool_name="shared", scope="displayed")
    shutil.rmtree(b.run.path)  # B's hold goes away
    _prepare(cases, pool_name="shared", scope="displayed")
    book = JobBook.load(a.run)
    seen: dict[tuple[str, str], int] = {}
    for j in book.jobs.values():
        if j.task == "passage":
            for it in j.items:
                seen[(j.case_id, it.subject_hash)] = seen.get((j.case_id, it.subject_hash), 0) + 1
    assert seen and max(seen.values()) == 1  # every subject in one job only


def test_a_judging_run_of_only_sets_still_scores(source, cases):
    from theoeval.cli_ops import score_against_pool

    a = _prepare(cases, pool_name="shared")
    assert _queue(a.run, FakeJudge()).complete
    make_source("cap-src-b", list(cases), n_passages=6)  # sees only passages A's run judged
    b = prepare_captured_run("cap-src-b", run_id="cap-judge-b", home=None, model=MODEL, effort="high",
                             suite_cases=cases, pool_name="shared", scope="displayed")
    assert {j.task for j in JobBook.load(b.run).jobs.values()} == {"set"}
    assert _queue(b.run, FakeJudge()).complete
    _, counts = score_against_pool("cap-src-b", None, pool="shared", version=b.pool.version)
    assert all(n > 0 for n in counts.values())


def test_more_repetitions_later_add_passage_draws(source, cases):
    _prepare(cases, scope="displayed")
    more = _prepare(cases, scope="displayed", repetitions=2)
    book = JobBook.load(more.run)
    assert {j.repetition for j in book.jobs.values() if j.task == "passage"} == {0, 1}
    assert {j.repetition for j in book.jobs.values() if j.task == "set"} == {0, 1}
    assert _prepare(cases, scope="displayed", repetitions=2).added == 0


def test_the_reuse_a_run_was_planned_with_is_recorded_for_its_measurement(source, cases):
    import json

    from theoeval.judge.captured import REUSE
    from theoeval.judge.measure import measure

    first = _prepare(cases, pool_name="shared")
    second = _prepare(cases, run_id="cap-judge-2", pool_name="shared")
    a = json.loads((first.run.path / REUSE).read_text())
    b = json.loads((second.run.path / REUSE).read_text())
    assert a["reused"] == 0 and a["needed"] > 0
    assert b["reused"] == b["needed"] == a["needed"]  # the same searches: every passage left to the first run
    assert measure(second.run)["reuse"]["reused"] == b["reused"]


# --- The CLI entry points keep the subscription session's guards (judging-path review) ---------


@pytest.fixture
def subscription(monkeypatch, tmp_path):
    """Every entry point's real CLI port swapped for the fake one, in a shell on account a."""
    import os

    import theoeval.judge.__main__ as judge_main
    import theoeval.judge.session as session
    from tests.test_theoeval_judge import good_env

    for k in [k for k in os.environ if k.startswith(("ANTHROPIC_", "CLAUDE_"))]:
        monkeypatch.delenv(k)
    env = good_env(tmp_path)
    for k in ("HOME", "CLAUDE_CONFIG_DIR"):
        monkeypatch.setenv(k, env[k])
    (tmp_path / "operator" / ".claude-b").mkdir(exist_ok=True)
    holder: dict = {}
    monkeypatch.setattr(session, "SubprocessPort", lambda: holder["cli"])
    monkeypatch.setattr(judge_main, "SubprocessPort", lambda: holder["cli"])
    return holder


def _billing():
    from tests.test_theoeval_judge import stream

    return CliResult(0, stream("{}", limits=[{"status": "allowed", "isUsingOverage": True}]), "")


def _stop_named(out: str) -> str:
    return out.split("--refusal-checked ")[-1].split()[0]


def _refuses_past_a_billing_stop(main, argv, holder, capsys):
    from tests.test_theoeval_judge import FakeCli

    holder["cli"] = FakeCli(script={0: _billing()})
    assert main(argv) == 3
    holder["cli"] = cli = FakeCli()
    capsys.readouterr()
    assert main(argv) == 3 and cli.judge_calls == 0  # the same command again: refused
    out = capsys.readouterr().out
    assert "refused:" in out and "--refusal-checked" in out
    main([*argv, "--refusal-checked", _stop_named(out)])
    assert cli.judge_calls > 0  # named and checked: it resumes


def test_the_judge_cli_keeps_a_billing_stop(source, cases, subscription, capsys):
    from datetime import date

    from theoeval.judge.__main__ import main

    _prepare(cases, scope="displayed")
    _refuses_past_a_billing_stop(main, ["judge", "--run", "cap-judge", "--extra-usage-off-confirmed",
                                        date.today().isoformat()], subscription, capsys)


def test_the_pilot_cli_keeps_a_billing_stop(subscription, capsys):
    from datetime import date

    from theoeval.judge.__main__ import main

    _refuses_past_a_billing_stop(main, ["pilot", "--run", "pilot-guard", "--extra-usage-off-confirmed",
                                        date.today().isoformat()], subscription, capsys)


def test_the_calibration_cli_keeps_a_billing_stop(source, subscription, capsys):
    from datetime import date

    from theoeval.calibration.__main__ import main

    assert main(["select", "--name", "guard", "--sources", "cap-src", "--seed", "1"]) == 0
    assert main(["prepare", "--name", "guard", "--run", "guard-run"]) == 0
    _refuses_past_a_billing_stop(main, ["judge", "--run", "guard-run", "--extra-usage-off-confirmed",
                                        date.today().isoformat()], subscription, capsys)


def cli_calls(holder) -> int:
    return holder["cli"].judge_calls


def test_a_session_on_another_account_is_refused(source, cases, subscription, monkeypatch, tmp_path):
    from datetime import date

    from tests.test_theoeval_judge import FakeCli

    prep = _prepare(cases, scope="displayed")
    texts = JsonlTextStore(prep.run.path / TEXTS)
    run_cases = {c.case_id: c for c in prep.run.iter(Case)}
    subscription["cli"] = FakeCli()
    judge_session(prep.run, cases=run_cases, texts=texts, extra_usage_off_confirmed=date.today(),
                  limits=Limits(max_jobs=1), out=lambda _: None)
    assert (prep.run.path / "judge_preflight.json").exists() and cli_calls(subscription) == 1
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path / "operator" / ".claude-b"))
    subscription["cli"] = cli = FakeCli()
    lines: list[str] = []
    assert judge_session(prep.run, cases=run_cases, texts=texts, extra_usage_off_confirmed=date.today(),
                         out=lines.append) == 3
    assert cli.judge_calls == 0 and any("finish it there" in line for line in lines), lines
