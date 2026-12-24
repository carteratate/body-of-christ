"""Monitoring and targeted repeats (gap J5): who is chosen, how many draws, and the two
agreement figures kept apart. Offline: the fake judge from the calibration tests."""

from __future__ import annotations

import pytest

from tests.test_theoeval_calibration import MODEL, FakeJudge, _no_fsync, make_source, offline  # noqa: F401
from tests.test_theoeval_judge_captured import _queue
from theoeval.calibration.sources import TEXTS, JsonlTextStore
from theoeval.judge.captured import plan_groups, prepare_captured_run
from theoeval.judge.pools import Graded, PoolGrades
from theoeval.judge.queue import JobBook
from theoeval.judge.repeats import MONITOR, TARGETED, plan_repeats, repeat_report, write_repeat_report
from theoeval.records import Case, Judgment
from theoeval.suites.suite import load_cases


@pytest.fixture
def judged():
    cases = {c.case_id: c for c in load_cases("cases")[:2]}
    make_source("rep-src", list(cases), n_passages=20)
    prep = prepare_captured_run("rep-src", run_id="rep-judge", home=None, model=MODEL, effort="high",
                                suite_cases=cases, preferences=[])
    assert _queue(prep.run, FakeJudge()).complete
    return prep


def _plan(prep, **kw):
    run = prep.run
    return plan_repeats(run, cases={c.case_id: c for c in run.iter(Case)}, texts=JsonlTextStore(run.path / TEXTS), **kw)


def _draws(prep):
    book = JobBook.load(prep.run)
    g = PoolGrades(prep.pool, list(prep.run.iter(Judgment)), rubric_version=next(
        j.rubric_version for j in book.jobs.values() if j.task == "passage"), batches=book.complete_batches())
    return {(e.case_id, e.subject_hash): g.grade(e.case_id, e.passage) for e in prep.pool.entries}


def test_monitor_sample_and_influential_cards_are_brought_to_three_draws(judged):
    rp = _plan(judged, sample_rate=0.3, seed=1)
    assert rp.chosen[MONITOR] and rp.chosen[TARGETED]
    assert all(why == "influential: displayed" for _, _, why in rp.chosen[TARGETED])  # one draw each: none disagree yet
    groups = plan_groups(judged.run)
    assert {groups[j.job_id] for j in rp.jobs} == {MONITOR, TARGETED}
    assert {j.repetition for j in rp.jobs} == {1, 2}  # fresh draws after the first
    assert _queue(judged.run, FakeJudge(noisy_every=3)).complete
    draws = _draws(judged)
    for case, subj, _ in rp.chosen[MONITOR] + rp.chosen[TARGETED]:
        g = draws[(case, subj)]
        assert isinstance(g, Graded) and len(g.draws) == 3
    # Nothing more to do at three draws.
    assert _plan(judged, sample_rate=0.3, seed=1).added == 0


def test_the_monitor_sample_does_not_depend_on_grades(judged):
    from theoeval.hashing import sha256

    chosen = {s for _, s, _ in _plan(judged, sample_rate=0.3, seed=1, borderline=False, influential=False).chosen[MONITOR]}
    expected = {e.subject_hash for e in judged.pool.entries
                if int(sha256(f"1:{e.case_id}:{e.subject_hash}")[:8], 16) / 0xFFFFFFFF < 0.3}
    assert chosen and chosen == expected  # a function of seed, case and subject only


def test_report_keeps_monitor_and_targeted_apart(judged):
    _plan(judged, sample_rate=0.3, seed=1)
    _queue(judged.run, FakeJudge(noisy_every=2))
    r = write_repeat_report(judged.run)
    assert r.monitor.n > 0 and r.targeted.n > 0
    assert r.subjects[MONITOR] > 0 and r.subjects[TARGETED] > 0
    assert (judged.run.path / "derived" / "repeat_agreement.md").exists()
    assert repeat_report(judged.run).monitor == r.monitor


def test_borderline_entries_are_targeted_to_five_draws(judged):
    _plan(judged, sample_rate=0.0, influential=True)
    _queue(judged.run, FakeJudge(noisy_every=2))
    rp = _plan(judged, sample_rate=0.0, influential=False, draws=5)
    assert rp.chosen[TARGETED] and all("borderline" in why for _, _, why in rp.chosen[TARGETED])
    assert {j.repetition for j in rp.jobs} == {3, 4}


def test_even_draws_are_refused(judged):
    with pytest.raises(ValueError, match="odd"):
        _plan(judged, draws=4)


# --- Review round 1 regressions ---------------------------------------------------------------


def test_every_displayed_card_is_influential_whatever_its_grade(judged):
    rp = _plan(judged, sample_rate=0.0)
    draws = _draws(judged)
    grades = {draws[(c, s)].grade for c, s, _ in rp.chosen[TARGETED]}
    assert any(g < 3 for g in grades) and any(g >= 3 for g in grades)


def test_a_second_repeat_before_judging_adds_nothing(judged):
    assert _plan(judged, sample_rate=0.3, seed=1).added > 0
    assert _plan(judged, sample_rate=0.3, seed=1).added == 0


def test_a_new_seed_samples_earlier_targeted_entries_as_monitor(judged):
    from theoeval.hashing import sha256

    first = _plan(judged, sample_rate=0.0)
    _queue(judged.run, FakeJudge())
    targeted = {(c, s) for c, s, _ in first.chosen[TARGETED]}
    _plan(judged, sample_rate=0.5, seed=2, borderline=False, influential=False)
    r = repeat_report(judged.run)
    sampled = {(e.case_id, e.subject_hash) for e in judged.pool.entries
               if int(sha256(f"2:{e.case_id}:{e.subject_hash}")[:8], 16) / 0xFFFFFFFF < 0.5}
    assert targeted & sampled
    from theoeval.judge.repeats import _members

    members = _members(judged.run)
    assert all(members[f"{c}\t{s}"] == MONITOR for c, s in targeted & sampled)
    assert r.subjects[MONITOR] >= len(targeted & sampled)


def test_a_borderline_only_round_leaves_earlier_monitor_entries_alone(judged):
    assert _plan(judged, sample_rate=0.3, seed=1, influential=False).chosen[MONITOR]
    _queue(judged.run, FakeJudge(noisy_every=2))
    rp = _plan(judged, sample_rate=0.0, influential=False, draws=5)
    assert rp.chosen[MONITOR] == []
    monitor = {s for _, s, _ in _plan(judged, sample_rate=0.3, seed=1, influential=False, draws=5).chosen[MONITOR]}
    assert monitor and not monitor & {s for _, s, _ in rp.chosen[TARGETED]}
