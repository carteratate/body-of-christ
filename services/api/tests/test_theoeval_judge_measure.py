"""The judging run's measurement report (Carter, 20 Dec, item 5): records only, offline."""
from __future__ import annotations

import contextlib
import io
import json
from datetime import UTC, datetime, timedelta

import pytest

from theoeval.judge.jobs import JobEvent, JudgeJob
from theoeval.judge.measure import OUT, UsageReading, account_of, measure, readings_from_log, render, write
from theoeval.judge.pilot import prepare_fixture_run
from theoeval.records import ProviderSpan

T0 = datetime(2026, 12, 21, 9, 0, tzinfo=UTC)


@pytest.fixture()
def run(tmp_path, monkeypatch):
    monkeypatch.setenv("THEOEVAL_HOME", str(tmp_path / "home"))
    prep = prepare_fixture_run("prayer", run_id="measure-test", home=None, model="claude-opus-5-6", effort="high",
                               created_at=T0)
    return prep.run


def _jobs(run):
    jobs = list(run.iter(JudgeJob))
    return (next(j for j in jobs if j.task == "passage"), next(j for j in jobs if j.task == "set"),
            next(j for j in jobs if j.task == "preference"))


def _send(run, job, n, at_s):
    run.append(JobEvent(job_id=job.job_id, run_id=run.path.name, try_no=n, state="dispatched",
                        at=T0 + timedelta(seconds=at_s)))


def _end(run, job, n, outcome, at_s, usage=None, known=True, span=True):
    sid = f"{job.job_id}#{n}"
    if span:
        run.append(ProviderSpan(span_id=sid, stage="judge", provider="claude-subscription", model="claude-opus-5-6",
                                billing="subscription", start_ns=0, end_ns=int(4e9), batch_id=sid,
                                usage=usage or {}, usage_known=known))
    run.append(JobEvent(job_id=job.job_id, run_id=run.path.name, try_no=n, state=outcome,
                        at=T0 + timedelta(seconds=at_s), span_id=sid if span else None))


def _try(run, job, n, outcome, at_s, usage=None, known=True):
    _send(run, job, n, at_s)
    _end(run, job, n, outcome, at_s + 10, usage, known)


def _judge(run):
    passage, set_job, pref = _jobs(run)
    _try(run, passage, 1, "invalid", 0, {"input_tokens": 1000, "output_tokens": 200, "cache_read_input_tokens": 500})
    _try(run, passage, 2, "valid", 20, {"input_tokens": 1000, "output_tokens": 300, "cache_creation_input_tokens": 100})
    _try(run, set_job, 1, "limit", 40, {"input_tokens": 50, "output_tokens": 0})
    _try(run, set_job, 2, "valid", 50, known=False)
    # Another judge span in the folder that is not one of this run's tries is not counted.
    run.append(ProviderSpan(span_id="elsewhere#1", stage="judge", provider="claude-subscription", model="m",
                            billing="subscription", start_ns=0, end_ns=1, usage={"input_tokens": 99999.0}))
    return passage, set_job, pref


def test_the_report_counts_time_tokens_requests_retries_and_batching(run):
    passage, set_job, _ = _judge(run)
    r = measure(run)
    assert (r["time"]["active_s"], r["time"]["sessions"], r["time"]["waiting_s"]) == (60.0, 1, 0.0)
    assert r["time"]["request_time_s"] == 16.0
    assert r["tokens"] == {"input": 2050, "output": 500, "prompt-cache writes": 100, "prompt-cache reads": 500,
                           "requests_without_usage": 1}
    q = r["requests"]
    # One retry: the passage job's second try followed invalid output. The set job was sent
    # again after a subscription limit, which is waiting, not a retry.
    assert (q["sent"], q["jobs_sent"], q["retries"], q["limits"], q["failed_tries"]) == (4, 2, 1, 1, 1)
    assert r["batching"]["groups"]["passage"]["passages_per_request"] == len(passage.items)
    assert r["batching"]["groups"]["set"]["passages_per_request"] == len(set_job.items)
    assert not (run.path / OUT).exists()  # measuring writes nothing; write() does
    text = render(r)
    for words in ("60 s judging", "2,050 in, 500 out", "Retries after a failed try: 1",
                  "sent again later: 1 (waiting, not a retry)",
                  "1 invalid output, 1 stopped at a subscription limit, 2 graded"):
        assert words in text, text


def test_a_comparison_counts_both_result_lists(run):
    _, _, pref = _jobs(run)
    _try(run, pref, 1, "valid", 0, {"input_tokens": 1, "output_tokens": 1})
    g = measure(run)["batching"]["groups"]["preference"]
    assert g["passages_per_request"] == len(pref.items) + len(pref.items_b) and pref.items_b
    assert "comparisons (two result lists side by side): 1 request," in render(measure(run))


def test_a_calibration_run_is_batched_by_condition(run):
    from theoeval.calibration.plan import PLAN_FILE

    passage, set_job, _ = _jobs(run)
    (run.path / PLAN_FILE).write_text(json.dumps({"conditions": {passage.job_id: "passage:b25",
                                                                 set_job.job_id: "set"}}))
    _try(run, passage, 1, "valid", 0, {"input_tokens": 1, "output_tokens": 1})
    r = measure(run)
    assert r["batching"]["by"] == "calibration condition" and "passage:b25" in r["batching"]["groups"]
    assert r["reuse"]["reused"] is None and "built its own pool" in r["reuse"]["why"]


def test_an_interrupted_try_counts_as_a_request_without_usage(run):
    passage, _, _ = _jobs(run)
    _send(run, passage, 1, 0)
    _end(run, passage, 1, "interrupted", 600, span=False)  # died mid-call: no span
    _try(run, passage, 2, "valid", 610, {"input_tokens": 10, "output_tokens": 5})
    r = measure(run)
    assert r["tokens"]["requests_without_usage"] == 1 and r["requests"]["interrupted"] == 1
    assert r["requests"]["retries"] == 1


def test_a_stop_and_resume_is_two_sessions_not_hours_of_judging(run):
    passage, set_job, _ = _jobs(run)
    _try(run, passage, 1, "limit", 0, {"input_tokens": 1, "output_tokens": 1})
    _try(run, passage, 2, "valid", 5 * 3600, {"input_tokens": 1, "output_tokens": 1})  # resumed five hours later
    # A planning-time record (try 0) long after the judging does not stretch it.
    run.append(JobEvent(job_id=set_job.job_id, run_id=run.path.name, try_no=0, state="unjudgeable",
                        at=T0 + timedelta(days=2)))
    t = measure(run)["time"]
    assert (t["active_s"], t["sessions"], t["waiting_s"]) == (20.0, 2, 5 * 3600 - 10.0)
    assert "2 sessions" in render(measure(run))


def test_an_empty_run_says_nothing_was_sent(run):
    text = render(measure(run))
    assert "Nothing has been sent yet" in text and "None" not in text


def test_reuse_is_what_planning_left_to_another_judging_run_of_the_pool(run):
    from theoeval.judge.captured import REUSE

    passage, _, _ = _jobs(run)
    (run.path / REUSE).write_text(json.dumps({"pool": "p", "version": 2, "needed": 40, "reused": 16}))
    _try(run, passage, 1, "valid", 0, {"input_tokens": 1, "output_tokens": 1})
    re = measure(run)["reuse"]
    assert (re["reused"], re["seen"], re["judged_here"]) == (16, 40, len(passage.items))
    assert "16 of the 40 passages this run's searches saw were already graded, or planned" in render(measure(run))


def test_judged_here_counts_only_finished_tries(run):
    passage, _, _ = _jobs(run)
    _send(run, passage, 1, 0)  # sent, no outcome yet
    assert measure(run)["reuse"]["judged_here"] == 0


def test_usage_comes_from_the_hourly_log_around_the_run(tmp_path):
    log = tmp_path / "log.csv"
    log.write_text("time,acct,session_pct,week_pct\n"
                   "2026-12-21T03:30:00-05:00,a,10,30\n"
                   "2026-12-21T03:30:00-05:00,b,50,60\n"
                   "2026-12-21T03:59:00-05:00,a,12,31\n"
                   "2026-12-21T04:10:00-05:00,a,?,?\n"
                   "2026-12-22T04:30:00,a,19,33\n"  # no zone: read as local (after the run in any zone), never a crash
                   "2026-12-21T05:30:00-05:00,a,25,35\n")
    before, after = readings_from_log(log, "a", T0, T0 + timedelta(minutes=5))
    assert (before.session_pct, before.week_pct) == (12, 31) and after is not None


def test_a_reset_between_readings_is_said_in_words(run):
    passage, _, _ = _jobs(run)
    _try(run, passage, 1, "valid", 0, {"input_tokens": 1, "output_tokens": 1})
    text = render(measure(run, before=UsageReading(95, 40), after=UsageReading(3, 41)))
    assert "-92 points" in text and "reset between the readings" in text and "+-" not in text


def test_the_cli_reports_pasted_usage_and_keeps_it_when_measuring_again(run):
    from theoeval.judge.__main__ import main

    _judge(run)
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        assert main(["measure", "--run", "measure-test", "--account", "a", "--before", "12/30",
                     "--after", "19%/31%"]) == 0
    assert "on account a" in out.getvalue() and "+7 points" in out.getvalue() and "account-wide" in out.getvalue()
    with contextlib.redirect_stdout(io.StringIO()):
        assert main(["measure", "--run", "measure-test"]) == 0  # looking again, no readings given
    kept = json.loads((run.path / OUT).read_text())["usage"]
    assert kept["before"]["session_pct"] == 12 and kept["after"]["session_pct"] == 19


def test_the_cli_takes_readings_from_the_hourly_log_around_the_run(run, tmp_path):
    from theoeval.judge.__main__ import main

    _judge(run)
    log = tmp_path / "log.csv"
    log.write_text("time,acct,session_pct,week_pct\n"
                   "2026-12-21T03:58:00-05:00,a,10,30\n"
                   "2026-12-21T03:58:00-05:00,b,90,90\n"
                   "2026-12-21T04:10:00-05:00,a,14,31\n")
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        assert main(["measure", "--run", "measure-test", "--account", "a", "--usage-log", str(log)]) == 0
    assert "10% -> 14% (+4 points), the week 30% -> 31% (+1 points)" in out.getvalue()
    err = io.StringIO()
    with contextlib.redirect_stderr(err):
        assert main(["measure", "--run", "measure-test", "--usage-log", str(log)]) == 2  # whose account?
    assert "--account" in err.getvalue()


def test_the_account_comes_from_the_preflight_report_when_it_names_one(run):
    assert account_of(run) is None
    (run.path / "judge_preflight.json").write_text(json.dumps({"config_dir": "/home/c/.claude-b"}))
    assert account_of(run) == "b"


def test_a_bad_reading_is_refused_in_plain_words():
    with pytest.raises(ValueError, match="SESSION/WEEK"):
        UsageReading.parse("twelve")


def test_write_is_recomputable_under_derived(run):
    path = write(run, measure(run))
    assert path == run.path / OUT and json.loads(path.read_text())["run"] == "measure-test"


def test_calibration_conditions_read_in_plain_words():
    from theoeval.judge.measure import _group_words

    assert _group_words("passage:b25", "passage") == "passages judged in batches of 25"
    assert _group_words("preference:ba", "preference").endswith("sides swapped)")
    assert _group_words("passage", "passage") == "passages"


def test_a_job_closed_as_unjudgeable_at_dispatch_sent_nothing(run):
    passage, _, _ = _jobs(run)
    _send(run, passage, 1, 0)
    _end(run, passage, 1, "unjudgeable", 1, span=False)
    assert measure(run)["tokens"]["requests_without_usage"] == 0


def _preflight(run, cfg="/home/op/.claude-b", email="carter.example@example.com"):
    (run.path / "judge_preflight.json").write_text(json.dumps({"config_dir": cfg, "account_email": email}))


def test_the_report_names_the_account_the_preflight_checked_with_the_email_masked(run):
    _preflight(run)
    r = measure(run)
    assert r["account"] == "b"
    assert r["account_named"]["email"] == "c***@example.com" and r["account_named"]["config_dir"] == "/home/op/.claude-b"
    text = render(r)
    assert "on account b (c***@example.com, /home/op/.claude-b, as the preflight checked it)" in text
    assert "carter.example" not in text and "carter.example" not in json.dumps(r)
    assert "Note:" not in text


def test_a_preflight_on_another_folder_is_named_but_has_no_letter(run):
    _preflight(run, cfg="/srv/claude-work")
    r = measure(run)
    assert r["account"] is None and "(c***@example.com, /srv/claude-work, as the preflight checked it)" in render(r)


def test_an_account_given_that_differs_from_the_preflight_is_said(run):
    _preflight(run)
    text = render(measure(run, account="a"))
    assert "on account a" in text and "--account a is not the account the preflight checked (b)" in text


def test_the_cli_takes_the_hourly_log_account_from_the_preflight(run, tmp_path):
    from theoeval.judge.__main__ import main

    _judge(run)
    _preflight(run)
    log = tmp_path / "log.csv"
    log.write_text("time,acct,session_pct,week_pct\n"
                   "2026-12-21T03:58:00-05:00,a,90,90\n"
                   "2026-12-21T03:58:00-05:00,b,10,30\n"
                   "2026-12-21T04:10:00-05:00,a,95,95\n"
                   "2026-12-21T04:10:00-05:00,b,14,31\n")
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        assert main(["measure", "--run", "measure-test", "--usage-log", str(log)]) == 0  # no --account
    assert "on account b (c***@example.com" in out.getvalue() and "10% -> 14%" in out.getvalue()
    assert json.loads((run.path / OUT).read_text())["account"] == "b"


@pytest.mark.parametrize("content", ["[not an object", "[1, 2]", '"a string"', "{}",
                                     '{"config_dir": null, "account_email": null}', '{"config_dir": 7}'])
def test_a_damaged_or_older_preflight_names_nothing(run, content):
    (run.path / "judge_preflight.json").write_text(content)
    r = measure(run)
    assert r["account"] is None and r["account_named"]["email"] is None and "Note:" not in render(r)


def test_a_preflight_that_recorded_no_folder_cannot_disagree_with_account(run):
    _preflight(run, cfg=None)
    text = render(measure(run, account="a"))
    assert "on account a (c***@example.com, as the preflight checked it)" in text and "Note:" not in text


def test_an_override_does_not_lend_its_letter_to_the_other_accounts_details(run):
    _preflight(run)
    assert "on account a (the preflight checked b: c***@example.com, /home/op/.claude-b)" in render(measure(run, account="a"))


def test_only_carters_two_folders_get_a_letter(run):
    _preflight(run, cfg="/home/op/.claude-work")
    assert account_of(run) is None


def test_the_cli_reads_the_log_of_the_account_it_was_given_over_the_preflights(run, tmp_path):
    from theoeval.judge.__main__ import main

    _judge(run)
    _preflight(run)  # b
    log = tmp_path / "log.csv"
    log.write_text("time,acct,session_pct,week_pct\n"
                   "2026-12-21T03:58:00-05:00,a,40,50\n2026-12-21T03:58:00-05:00,b,10,30\n"
                   "2026-12-21T04:10:00-05:00,a,45,51\n2026-12-21T04:10:00-05:00,b,14,31\n")
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        assert main(["measure", "--run", "measure-test", "--account", "a", "--usage-log", str(log)]) == 0
    assert "40% -> 45%" in out.getvalue() and "is not the account the preflight checked (b)" in out.getvalue()
