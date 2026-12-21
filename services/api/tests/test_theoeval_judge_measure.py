"""The judging run's measurement report (Carter, 20 Dec, item 5): records only, offline."""
from __future__ import annotations

import contextlib
import io
import json
from datetime import UTC, datetime, timedelta

import pytest

from theoeval.judge.jobs import JobEvent, JudgeJob
from theoeval.judge.measure import UsageReading, _pool_reuse, measure, readings_from_log, render
from theoeval.judge.pilot import prepare_fixture_run
from theoeval.records import ProviderSpan

T0 = datetime(2026, 12, 21, 9, 0, tzinfo=UTC)


@pytest.fixture()
def run(tmp_path, monkeypatch):
    monkeypatch.setenv("THEOEVAL_HOME", str(tmp_path / "home"))
    prep = prepare_fixture_run("prayer", run_id="measure-test", home=None, model="claude-opus-5-5", effort="high",
                               created_at=T0)
    return prep.run


def _jobs(run):
    jobs = list(run.iter(JudgeJob))
    return next(j for j in jobs if j.task == "passage"), next(j for j in jobs if j.task == "set")


def _try(run, job, n, outcome, at_s, usage, known=True):
    span = f"{job.job_id}#{n}"
    run.append(JobEvent(job_id=job.job_id, run_id=run.path.name, try_no=n, state="dispatched",
                        at=T0 + timedelta(seconds=at_s)))
    run.append(ProviderSpan(span_id=span, stage="judge", provider="claude-subscription", model="claude-opus-5-5",
                            billing="subscription", start_ns=0, end_ns=int(4e9), batch_id=span,
                            usage=usage, usage_known=known))
    run.append(JobEvent(job_id=job.job_id, run_id=run.path.name, try_no=n, state=outcome,
                        at=T0 + timedelta(seconds=at_s + 10), span_id=span))


def _judge(run):
    passage, set_job = _jobs(run)
    _try(run, passage, 1, "invalid", 0, {"input_tokens": 1000, "output_tokens": 200, "cache_read_input_tokens": 500})
    _try(run, passage, 2, "valid", 20, {"input_tokens": 1000, "output_tokens": 300,
                                       "cache_creation_input_tokens": 100})
    _try(run, set_job, 1, "limit", 40, {"input_tokens": 50, "output_tokens": 0})
    _try(run, set_job, 2, "valid", 50, {}, known=False)
    # Another judge span in the folder that is not one of this run's tries is not counted.
    run.append(ProviderSpan(span_id="elsewhere#1", stage="judge", provider="claude-subscription", model="m",
                            billing="subscription", start_ns=0, end_ns=1, usage={"input_tokens": 99999.0}))
    return passage, set_job


def test_the_report_counts_time_tokens_requests_retries_and_batching(run):
    passage, _ = _judge(run)
    r = measure(run)
    assert r["time"]["elapsed_s"] == 60.0 and r["time"]["request_time_s"] == 16.0
    assert r["tokens"] == {"input": 2050, "output": 500, "prompt-cache writes": 100, "prompt-cache reads": 500,
                           "requests_without_usage": 1}
    q = r["requests"]
    assert (q["sent"], q["jobs_sent"], q["retries"], q["jobs_retried"]) == (4, 2, 2, 2)
    assert q["outcomes"] == {"invalid": 1, "limit": 1, "valid": 2} and q["failed_tries"] == 1 and q["limits"] == 1
    assert r["batching"]["passages_per_request"] == len(passage.items)
    assert r["batching"]["by_task"]["set"]["requests"] == 2
    assert json.loads((run.path / "judge_measure.json").read_text())["requests"]["sent"] == 4
    text = render(r)
    for words in ("60.0 s from the first request", "2,050 in, 500 out", "2 were retries",
                  "1 hit a subscription limit and waited", "passages graded per passage request"):
        assert words in text


def test_reuse_counts_what_an_earlier_judging_run_of_the_pool_graded(run):
    jobs = list(run.iter(JudgeJob))
    full = _pool_reuse(run, jobs)
    assert full["reused"] == 0 and full["needed"] == full["judged_here"] > 1
    passage = next(j for j in jobs if j.task == "passage")
    trimmed = [j if j is not passage else j.model_copy(update={"items": j.items[:1]}) for j in jobs]
    part = _pool_reuse(run, trimmed)
    assert part["reused"] == len(passage.items) - 1 and part["needed"] == full["needed"]


def test_usage_comes_from_the_hourly_log_around_the_run(tmp_path):
    log = tmp_path / "log.csv"
    log.write_text("time,acct,session_pct,week_pct\n"
                   "2026-12-21T03:30:00-05:00,a,10,30\n"
                   "2026-12-21T03:30:00-05:00,b,50,60\n"
                   "2026-12-21T03:59:00-05:00,a,12,31\n"
                   "2026-12-21T04:10:00-05:00,a,?,?\n"
                   "2026-12-21T04:30:00-05:00,a,19,33\n"
                   "2026-12-21T05:30:00-05:00,a,25,35\n")
    before, after = readings_from_log(log, "a", T0, T0 + timedelta(minutes=5))
    assert (before.session_pct, before.week_pct) == (12, 31) and (after.session_pct, after.week_pct) == (19, 33)


def test_the_cli_reports_usage_pasted_by_the_operator(run, monkeypatch):
    from theoeval.judge.__main__ import main

    _judge(run)
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        assert main(["measure", "--run", "measure-test", "--account", "a", "--before", "12/30",
                     "--after", "19%/31%"]) == 0
    text = out.getvalue()
    assert "on account a" in text and "+7 points" in text and "+1 points" in text
    assert "account-wide" in text.lower()


def test_a_bad_reading_is_refused_in_plain_words():
    with pytest.raises(ValueError, match="SESSION/WEEK"):
        UsageReading.parse("twelve")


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
    assert "session 10% -> 14% (+4 points), week 30% -> 31% (+1 points)" in out.getvalue()
    err = io.StringIO()
    with contextlib.redirect_stderr(err):
        assert main(["measure", "--run", "measure-test", "--usage-log", str(log)]) == 2  # whose account?
    assert "--account" in err.getvalue()
