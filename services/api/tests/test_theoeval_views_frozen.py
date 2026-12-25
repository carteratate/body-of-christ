"""Carter's review item 2, part B: after `theoeval score` rescores a run against a frozen pool,
the dashboard's views (and /explore, the exclusions and the case page) score against that same
pool version, so they and `theoeval compare` rank setups on the same graded passages. A pool
that cannot be read, or whose grades changed since, scores nothing and says why. Offline."""
from __future__ import annotations

import json
import shutil

import pytest

from theoeval.artifacts import read_jsonl
from theoeval.cli_ops import FROZEN_CHOICE, score_against_pool
from theoeval.judge.jobs import JobItem, JudgeJob
from theoeval.readapi import RunReader
from theoeval.records import Judgment, Score
from theoeval.scoring import PROFILES
from theoeval.views import Views

from tests.test_theoeval_scoring import _pooled_sample


def _views(rd) -> Views:
    return Views(RunReader(rd.path))


def _split(tmp_path):
    """A capture run that holds only its set judgments, and a judging run that holds the passage
    judgments and a job naming the pool: frozen scores differ from the capture's own grades."""
    rd = _pooled_sample(tmp_path, "capture", "split-pool")
    judgments = list(rd.iter(Judgment))
    passage = [j for j in judgments if j.task == "passage"]
    (rd.path / "judgments.jsonl").write_text(
        "".join(j.model_dump_json() + "\n" for j in judgments if j.task != "passage"), "utf-8")
    judge = _pooled_sample(tmp_path, "judging", "unused-pool")
    (judge.path / "judgments.jsonl").write_text("".join(j.model_dump_json() + "\n" for j in passage), "utf-8")
    first = passage[0]
    judge.append(JudgeJob(
        job_id="judging:p0", run_id="judging", case_id=first.case_id, task="passage", rubric_version="synthetic-0",
        model="m", context_variant="raw",
        items=(JobItem(anon_id="A", passage_id=first.passage_id or "p", content_sha256="0" * 64,
                       subject_hash=first.subject_hash, request_hash="r" * 64),),
        pool_name="split-pool", pool_version=1, est_tokens=1))
    from theoeval.export import export_run

    export_run(rd)
    return rd, judge, passage


def test_before_a_frozen_rescore_the_views_say_they_use_the_runs_own_grades(tmp_path):
    rd = _pooled_sample(tmp_path, "own", "own-pool")
    v = _views(rd)
    head = v.overview()["pool"]
    assert head["frozen"] is False and "this run's own grades" in head["note"]
    assert all(s.pool_version.startswith("unfrozen:") for s in v.scores)


def test_grades_from_a_judging_run_reach_the_views_once_the_run_is_rescored(tmp_path):
    rd, _, _ = _split(tmp_path)
    before = _views(rd)
    assert all(a["Q"]["value"] is None for a in before.overview()["arms_data"])  # its own grades: none
    label, _ = score_against_pool("capture", tmp_path)
    choice = json.loads((rd.path / "derived" / FROZEN_CHOICE).read_text())
    assert choice == {"pool": "split-pool", "version": 1, "rubric": "synthetic-0", "label": label}
    v = _views(rd)
    head = v.overview()["pool"]
    assert head["frozen"] is True and head["label"] == label and "'split-pool' (version 1)" in head["note"]
    stored = {(s.arm_id, s.case_id): s for s in
              read_jsonl(rd.path / "derived" / "scores-original-v1.jsonl", Score).records}
    live = {(s.arm_id, s.case_id): s for s in v.scores}
    assert set(live) == set(stored) and any(s.value is not None for s in live.values())
    for k, s in live.items():  # the same pool and the same values as `compare` reads
        assert s.pool_version == stored[k].pool_version == label and s.value == stored[k].value
    # The per-passage displays grade from the same pool: every displayed card has a grade.
    a = next(a for a in v.latest if a.completion == "completed")
    assert all(v.grade(a.case_id, p) is not None for p in v.shown(a))
    # /explore and the exclusions use it too.
    reader = RunReader(rd.path)
    explored = {(x["arm_id"], x["case_id"]): x["value"] for x in reader.explore(PROFILES["original-v1"])["cases"]}
    assert explored == {k: s.value for k, s in stored.items() if k[1] is not None}
    assert not any("not graded" in (x["reason"] or "") for x in reader.exclusions())


def test_grades_changed_since_the_rescore_score_nothing_and_say_so(tmp_path):
    rd, judge, passage = _split(tmp_path)
    score_against_pool("capture", tmp_path)
    extra = passage[0].model_copy(update={"judgment_id": "late-draw", "grade": (passage[0].grade + 1) % 5})
    judge.append(extra)
    v = _views(rd)
    head = v.overview()["pool"]
    assert "have changed since" in head["note"] and "run theoeval score" in head["note"]
    assert v.scores == [] and all(a["Q"]["value"] is None and a["rank"] is None and a["unranked"] and not a["frontier"] for a in v.overview()["arms_data"])


def test_a_deleted_pool_scores_nothing_and_says_why(tmp_path):
    rd = _pooled_sample(tmp_path, "gone", "gone-pool")
    score_against_pool("gone", tmp_path, pool="gone-pool", version=1, rubric="synthetic-0")
    shutil.rmtree(tmp_path / "pools" / "gone-pool")
    v = _views(rd)
    head = v.overview()["pool"]
    assert head["frozen"] is True and "cannot be read" in head["note"] and "nothing is scored" in head["note"]
    assert v.scores == [] and all(a["Q"]["value"] is None and a["rank"] is None and a["unranked"] and not a["frontier"] for a in v.overview()["arms_data"])


def test_a_corrupt_choice_record_scores_nothing_instead_of_failing(tmp_path):
    rd = _pooled_sample(tmp_path, "bad", "bad-pool")
    score_against_pool("bad", tmp_path, pool="bad-pool", version=1, rubric="synthetic-0")
    (rd.path / "derived" / FROZEN_CHOICE).write_text("{not json")
    v = _views(rd)
    assert "cannot be read" in v.overview()["pool"]["note"] and v.scores == []


def test_reliability_reads_only_this_runs_questions_from_a_judging_run(tmp_path):
    """A judging run can also have judged other runs' questions: those say nothing about this run."""
    rd, judge, passage = _split(tmp_path)
    score_against_pool("capture", tmp_path)
    before = _views(rd).reliability()["judge"]["statuses"]
    judge.append(passage[0].model_copy(update={"judgment_id": "elsewhere", "case_id": "another-question"}))
    v = _views(rd)
    assert all(j.case_id != "another-question" for j in v.judgments)
    # The extra draw changes the pool's label (grades changed), so nothing is scored, but the
    # judge counts still describe this run's questions only.
    assert v.reliability()["judge"]["statuses"] == before


def test_a_pool_entry_only_another_run_found_still_counts_in_the_diagnostics(tmp_path, monkeypatch):
    rd = _pooled_sample(tmp_path, "diag", "diag-pool")
    reader = RunReader(rd.path)
    case = next(iter(reader.pools))
    known = reader.pools[case]
    fake = type("F", (), {
        "key": staticmethod(lambda p: "sub:" + p.passage_id),
        "inputs": lambda self, passages, events: (
            {case: ["sub:" + p for p in known] + ["sub:elsewhere"]},
            {**{(case, "sub:" + p): (3, ["j"]) for p in known}, (case, "sub:elsewhere"): (4, ["j2"])}),
    })()
    monkeypatch.setattr(RunReader, "scoring_basis", property(lambda self: (fake, [], {"frozen": True})))
    grades, pools = reader.basis_grades
    assert "sub:elsewhere" in pools[case] and grades[(case, "sub:elsewhere")][0] == 4
    v = Views(reader)
    assert v.pool_grades(case)["sub:elsewhere"] == 4  # the ideal the diagnostics measure against keeps it
    assert reader.case(case)["pool"]  # the case page lists it without a passage record


def test_made_up_grades_never_count_beside_real_ones(tmp_path):
    # Trial 1: a run whose own set grades are stand-ins, rescored against passage grades a judge
    # made in a judging run. The stand-ins no longer count, so until the judge has graded the
    # sets too there is nothing whole to score, and the scores are left as they were.
    rd, judge, passage = _split(tmp_path)
    (judge.path / "judgments.jsonl").write_text(
        "".join(j.model_copy(update={"backend": "claude-subscription"}).model_dump_json() + "\n" for j in passage),
        "utf-8")
    with pytest.raises(SystemExit, match="left as they were"):
        score_against_pool("capture", tmp_path)
    own = list(rd.iter(Judgment))
    assert own and all(j.task == "set" and j.backend == "synthetic" for j in own)
    # Once the set grades are real too, it scores, with no made-up label.
    (rd.path / "judgments.jsonl").write_text(
        "".join(j.model_copy(update={"backend": "claude-subscription"}).model_dump_json() + "\n" for j in own), "utf-8")
    from theoeval import readapi

    readapi._BASIS_CACHE.clear()
    score_against_pool("capture", tmp_path)
    ind = RunReader(rd.path).indicators()
    assert ind["judge_backends"] == ["claude-subscription"] and ind["synthetic_judgments"] is False
    assert not any(n.startswith("Made-up grades") for n in ind["notes"])


def test_the_run_list_reads_a_big_set_of_grades_once_and_few_stay_in_memory(tmp_path, monkeypatch):
    from theoeval import cli_ops, readapi

    rd, _, _ = _split(tmp_path)
    score_against_pool("capture", tmp_path)
    readapi._BASIS_CACHE.clear()
    readapi._GRADERS_CACHE.clear()
    reads, real = [], cli_ops.frozen_pool_for
    monkeypatch.setattr(cli_ops, "frozen_pool_for", lambda *a, **kw: reads.append(a) or real(*a, **kw))
    first = RunReader(rd.path).indicators()
    for n in range(readapi._BASES_KEPT):  # other runs push it out
        readapi._BASIS_CACHE.pop(next(iter(readapi._BASIS_CACHE)))
        readapi._BASIS_CACHE[(n,)] = (None, [], {})
    assert RunReader(rd.path).indicators() == first and len(reads) == 1
    assert RunReader(rd.path).scoring_basis[0] and len(reads) == 2
    assert len(readapi._BASIS_CACHE) <= readapi._BASES_KEPT
