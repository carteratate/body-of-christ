"""Carter's review item 2, part B: after `theoeval score` rescores a run against a frozen pool,
the dashboard's views score against that same pool version, so they and `theoeval compare`
rank setups on the same graded passages. Offline: sample runs and a written pool."""
from __future__ import annotations

import json

from theoeval.artifacts import read_jsonl
from theoeval.cli_ops import FROZEN_CHOICE, score_against_pool
from theoeval.readapi import RunReader
from theoeval.records import Score
from theoeval.views import Views

from tests.test_theoeval_scoring import _pooled_sample


def _views(rd) -> Views:
    return Views(RunReader(rd.path))


def test_before_a_frozen_rescore_the_views_say_they_use_the_runs_own_grades(tmp_path):
    rd = _pooled_sample(tmp_path, "own", "own-pool")
    v = _views(rd)
    head = v.overview()["pool"]
    assert head["frozen"] is False and "this run's own grades" in head["note"]
    assert all(s.pool_version.startswith("unfrozen:") for s in v.scores)


def test_after_a_frozen_rescore_the_views_and_the_stored_scores_use_the_same_pool(tmp_path):
    rd = _pooled_sample(tmp_path, "pooled", "prayer-frozen")
    label, _ = score_against_pool("pooled", tmp_path, pool="prayer-frozen", version=1, rubric="synthetic-0")
    choice = json.loads((rd.path / "derived" / FROZEN_CHOICE).read_text())
    assert choice == {"pool": "prayer-frozen", "version": 1, "rubric": "synthetic-0", "label": label}
    v = _views(rd)
    head = v.overview()["pool"]
    assert head == {"frozen": True, "label": label, "note": head["note"]} and "prayer-frozen version 1" in head["note"]
    stored = {(s.arm_id, s.case_id): s for s in
              read_jsonl(rd.path / "derived" / "scores-original-v1.jsonl", Score).records}
    live = {(s.arm_id, s.case_id): s for s in v.scores}
    assert set(live) == set(stored)
    for k, s in live.items():  # the same pool label and the same values as `compare` reads
        assert s.pool_version == stored[k].pool_version == label
        assert s.value == stored[k].value


def test_an_unreadable_frozen_pool_scores_nothing_and_says_why(tmp_path):
    rd = _pooled_sample(tmp_path, "gone", "gone-pool")
    score_against_pool("gone", tmp_path, pool="gone-pool", version=1, rubric="synthetic-0")
    path = rd.path / "derived" / FROZEN_CHOICE
    path.write_text(json.dumps({**json.loads(path.read_text()), "version": 7}))  # a version never written
    v = _views(rd)
    head = v.overview()["pool"]
    assert head["frozen"] is True and "cannot be read" in head["note"] and "nothing is scored" in head["note"]
    assert v.scores == [] and all(a["rank"] is None if "rank" in a else True for a in v.overview()["arms_data"])
    assert all(a["Q"]["value"] is None for a in v.overview()["arms_data"])
