"""The exhaustive mode: the search is untouched, its early discards are kept apart, and a
sample of every stage's cuts can be judged and scaled up. Fakes only, network blocked."""
from __future__ import annotations

import dataclasses
import json
import random
from datetime import UTC, datetime

import pytest

from tests.test_theoeval_live import (  # noqa: F401 - the fixtures
    CORPUS, _arms, _latest, no_fsync, offline, plan_suite, run, script,
)
from theoeval.artifacts import RunDir
from theoeval.cli_ops import frozen_pool_for
from theoeval.discards import DepthProbe, DiscardedPassage
from theoeval.judge.jobs import JudgeJob
from theoeval.judge.losses import LossError, loss_report, prepare_loss_sample, render
from theoeval.ports import FakePassage
from theoeval.records import Attempt, Case, Judgment, Passage, StageEvent
from theoeval.suites.cache import StageCache
from theoeval.suites.plan import build_plan

DEEP = 400


@pytest.fixture()
def home(tmp_path):
    return tmp_path / "home"


def plan(exhaustive=3, arms=("f111",), n_cases=1):
    return build_plan(plan_suite(n_cases), "fresh-visitor", [a for a in _arms() if a.arm_id in arms], corpus=CORPUS,
                      exhaustive=exhaustive)


def deep_script():
    """The Bible's paths hold far more than the search asks for; two deep ones are hidden or gone."""
    s = script()
    ids = {path: [f"bible-{path}{n}" for n in range(DEEP)] for path in ("query", "hyde", "fts")}
    for path, many in ids.items():
        for n, pid in enumerate(many):
            s.passages[pid] = FakePassage(pid, "bible", "doc-bible", "Work bible", f"text {pid}", position=n,
                                          chapter_key=f"bible.{pid}", hidden=pid == "bible-query120",
                                          orphan=pid == "bible-query121")
    return dataclasses.replace(
        s, vector={**s.vector, ("bible", "query"): ids["query"], ("bible", "hyde"): ids["hyde"]},
        fts={**s.fts, "bible": ids["fts"]},
        cohere={**s.cohere, "bible": {pid: 0.9 - 0.002 * n for many in ids.values() for n, pid in enumerate(many)}},
        listwise={**s.listwise, **{pid: 0.8 for many in ids.values() for pid in many}})


def test_the_search_and_its_records_are_the_same_with_the_mode_on_or_off(home, tmp_path):
    random.seed(7)  # the final rerank shuffles its cards
    off, ports_off = run(plan(0), home, ports_script=deep_script())
    random.seed(7)
    on, ports_on = run(plan(3), tmp_path / "other", ports_script=deep_script())

    def strip(rows, *drop):
        return [r.model_dump(exclude=set(drop)) for r in rows]
    for kind in (StageEvent, Passage):
        assert strip(on.iter(kind)) == strip(off.iter(kind))
    times = ("started_at", "finished_at")
    assert strip(_latest(on), *times) == strip(_latest(off), *times)
    assert not list(off.iter(DepthProbe)) and not list(off.iter(DiscardedPassage))
    # The extra reads come after the whole search, and buy nothing.
    assert ports_on.calls[:len(ports_off.calls)] == ports_off.calls
    assert {c[0] for c in ports_on.calls[len(ports_off.calls):]} == {"vector", "fts", "positions"}
    assert on.manifest().scope["exhaustive"] == 3 and "exhaustive" not in off.manifest().scope


def test_every_early_discard_is_kept_with_its_text_and_where_it_was_lost(home):
    rd, _ = run(plan(), home, ports_script=deep_script())
    (probe,), found = list(rd.iter(DepthProbe)), list(rd.iter(DiscardedPassage))
    assert probe.collected and probe.reason is None and probe.depth == 3 * probe.k
    by_id = {d.passage.passage_id: d for d in found}
    merged = {e.passage_id for e in rd.iter(StageEvent) if e.stage == "fuse" and e.decision == "kept"}
    cut = {e.passage_id for e in rd.iter(StageEvent) if e.stage == "fuse" and e.decision == "dropped"}
    assert cut and {i for i, d in by_id.items() if d.stage == "fuse"} == cut and not merged & set(by_id)
    deep = {i: d for i, d in by_id.items() if d.stage == "beyond_depth"}
    assert deep[f"bible-hyde{probe.k}"].ranks == {"hyde": probe.k + 1}
    assert f"bible-hyde{probe.depth}" not in by_id  # deeper than the probe looks
    # What Postgres hides or no longer has is never kept.
    assert not {"bible-query120", "bible-query121"} & set(by_id) and probe.not_searchable == 2
    texts = {json.loads(line)["content_sha256"] for line in (rd.path / "texts.jsonl").read_text().splitlines()}
    assert {d.passage.content_sha256 for d in found} <= texts
    lists = {(x.collection, x.path): x for x in probe.lists}
    assert not lists[("bible", "query")].ended and lists[("summa", "query")].ended


def test_a_replayed_capture_brings_its_discards_and_a_normal_one_is_not_reused(home):
    run(plan(0), home, ports_script=deep_script(), run_id="normal")
    first, ports = run(plan(), home, ports_script=deep_script(), run_id="first")
    assert ports.count("hyde") == 1  # the normal run's capture has no discards, so it is not used
    again, ports = run(plan(), home, ports_script=deep_script(), run_id="again")
    assert ports.count("hyde") == ports.count("vector") == 0
    assert list(again.iter(DiscardedPassage)) == list(first.iter(DiscardedPassage)) != []


def test_an_index_miss_is_marked(home):
    from unittest import mock

    from theoeval.ports import FakePorts

    real = FakePorts.search_vector

    async def approximate(self, scope, vec, limit, label, params=None, scores=None):
        if limit >= 100:
            return await real(self, scope, vec, limit, label, params, scores)
        rows = await real(self, scope, vec, limit + 1, label, params, scores)  # missed when shallow, the list still full
        return [r for r in rows if r["id"] != "bible-query5"][:limit]
    with mock.patch.object(FakePorts, "search_vector", approximate):
        rd, _ = run(plan(), home, ports_script=deep_script())
    assert {d.passage.passage_id for d in rd.iter(DiscardedPassage) if d.index_miss} == {"bible-query5"}


def by_stage(rd, stage):
    return {d.passage.passage_id for d in rd.iter(DiscardedPassage) if d.stage == stage}


def test_a_floor_below_the_searchs_depth_costs_nothing(home):
    from unittest import mock

    from app.rag.steps import retrieve_vector
    from theoeval.ports import FakePorts

    real = FakePorts.search_vector

    async def floored(self, scope, vec, limit, label, params=None, scores=None):
        rows = await real(self, scope, vec, limit, label, params, scores)
        return rows[:60] if retrieve_vector._QDRANT_SCORE_THRESHOLD > 0 else rows
    with mock.patch.object(FakePorts, "search_vector", floored):
        rd, _ = run(plan(), home, ports_script=deep_script())
    assert not by_stage(rd, "below_threshold") and "bible-query70" in by_stage(rd, "beyond_depth")


def test_each_hyde_list_is_read_by_its_own_floor(home):
    from unittest import mock

    from app.rag.steps import retrieve_vector
    from theoeval.ports import FakePorts

    s = deep_script()
    s = dataclasses.replace(s, hyde={**s.hyde, "bible": 2},
                            vector={**s.vector, ("bible", "hyde_1"): s.fts["bible"]})
    real = FakePorts.search_vector

    async def floored(self, scope, vec, limit, label, params=None, scores=None):
        rows = await real(self, scope, vec, limit, label, params, scores)
        far = scope.collection == "bible" and label == "hyde" and retrieve_vector._QDRANT_SCORE_THRESHOLD > 0
        return rows[:20] if far else rows
    with mock.patch.object(FakePorts, "search_vector", floored):
        rd, _ = run(plan(), home, ports_script=s)
    assert by_stage(rd, "below_threshold") == {f"bible-hyde{n}" for n in range(20, 50)}


@pytest.mark.parametrize("failures", [1, 9])
def test_a_deeper_list_that_fails_is_tried_again_then_nothing_is_claimed(home, failures):
    from unittest import mock

    from theoeval.ports import FakePorts

    real, left = FakePorts.search_vector, [failures]

    async def flaky(self, scope, vec, limit, label, params=None, scores=None):
        if limit > 50 and label == "query" and scope.collection == "bible" and left[0]:
            left[0] -= 1
            raise TimeoutError
        return await real(self, scope, vec, limit, label, params, scores)
    with mock.patch.object(FakePorts, "search_vector", flaky):
        rd, _ = run(plan(arms=("f111", "f110")), home, ports_script=deep_script())
    first, second = rd.iter(DepthProbe)
    if failures == 1:
        assert first.collected and second.same_as == first.attempt_id
        assert {d.attempt_id for d in rd.iter(DiscardedPassage)} == {first.attempt_id}
    else:
        assert not first.collected and "retrieve_vector bible/query" in first.reason
        assert not list(rd.iter(DiscardedPassage)) and not StageCache(home).keys("discards")


def test_a_probe_that_failed_once_is_made_for_the_next_setup(home, monkeypatch):
    from theoeval import discards

    real, left = discards.Probe._collect, [2]

    async def flaky(self, merged):
        if left[0]:
            left[0] -= 1
            raise TimeoutError
        return await real(self, merged)
    monkeypatch.setattr(discards.Probe, "_collect", flaky)
    rd, ports = run(plan(arms=("f111", "f110")), home, ports_script=deep_script())
    assert [p.collected for p in rd.iter(DepthProbe)] == [False, True]
    assert ports.count("hyde") == 1  # the retrieval is still shared


def test_a_capture_left_without_its_discards_is_bought_again(home):
    run(plan(), home, ports_script=deep_script(), run_id="first")
    for f in (home / "cache" / "discards").rglob("*.json"):
        f.unlink()
    rd, ports = run(plan(), home, ports_script=deep_script(), run_id="second")
    assert ports.count("hyde") == 1 and all(p.collected for p in rd.iter(DepthProbe))


def test_what_was_never_looked_at_is_not_reported_as_nothing_cut(home):
    run(plan(exhaustive=2), home, ports_script=deep_script())
    prepare_loss_sample("live-test", run_id="losses", home=home, model="m", effort=None, suite_cases=cases())
    stages = {r["stage"] for r in loss_report(RunDir.open("losses", home))["stages"]}
    assert "beyond_depth_near" in stages and "beyond_depth_far" not in stages


def test_what_the_similarity_floor_held_back_is_its_own_stage(home):
    from unittest import mock

    from app.rag.steps import retrieve_vector
    from theoeval.ports import FakePorts

    real = FakePorts.search_vector

    async def floored(self, scope, vec, limit, label, params=None, scores=None):
        rows = await real(self, scope, vec, limit, label, params, scores)
        far = scope.collection == "bible" and label == "query" and retrieve_vector._QDRANT_SCORE_THRESHOLD > 0
        return rows[:30] if far else rows
    with mock.patch.object(FakePorts, "search_vector", floored):
        rd, _ = run(plan(), home, ports_script=deep_script())
    (probe,) = rd.iter(DepthProbe)
    below = {d.passage.passage_id for d in rd.iter(DiscardedPassage) if d.stage == "below_threshold"}
    # Only what ranked within the search's depth: the rest would have been out of reach anyway.
    assert below == {f"bible-query{n}" for n in range(30, probe.k)}
    assert by_stage(rd, "beyond_depth") >= {f"bible-query{probe.k}", f"bible-query{probe.depth - 1}"}
    assert not any(d.index_miss for d in rd.iter(DiscardedPassage))


def test_a_probe_that_fails_says_so_and_leaves_the_search_alone(home, monkeypatch):
    from theoeval import discards

    async def broken(self, merged):
        raise RuntimeError("no connection")
    monkeypatch.setattr(discards.Probe, "_collect", broken)
    rd, _ = run(plan(), home, ports_script=deep_script())
    (probe,) = rd.iter(DepthProbe)
    assert not probe.collected and "RuntimeError" in probe.reason
    assert [a.completion for a in _latest(rd)] == ["completed"]
    assert not StageCache(home).keys("discards")
    done = prepare_loss_sample("live-test", run_id="losses", home=home, model="m", effort=None, suite_cases=cases())
    assert "deeper look failed" in done.skipped[0]
    assert not any(r["stage"].startswith("beyond") for r in loss_report(RunDir.open("losses", home))["stages"])


def cases() -> dict[str, Case]:
    return {c.case_id: c for c in plan_suite(3).cases}


def grade(rd: RunDir, strong) -> None:
    n = 0
    for job in rd.iter(JudgeJob):
        for item in job.items:
            rd.append(Judgment(judgment_id=f"j{n}", request_hash="r", case_id=job.case_id, task="passage",
                               subject_hash=item.subject_hash, passage_id=item.passage_id, context_variant="raw",
                               rubric_version="passage-v1", backend="synthetic", grade=4 if strong(item.passage_id) else 1))
            n += 1


def test_a_sample_of_every_stage_is_judged_blind_and_scaled_up(home):
    source, _ = run(plan(n_cases=3), home, ports_script=deep_script())
    done = prepare_loss_sample("live-test", run_id="losses", home=home, model="m", effort=None, suite_cases=cases(),
                               per_stage=5, created_at=datetime.now(UTC))
    assert done.questions == 3 and not done.skipped
    rd = RunDir.open("losses", home)
    sample = json.loads((rd.path / "loss_sample.json").read_text())
    q = next(iter(sample["questions"].values()))
    assert {"beyond_depth_far", "beyond_depth_near", "fuse", "displayed"} < set(q)
    assert all(len(s["sampled"]) == min(5, s["cut"]) for s in q.values())
    # Nothing a judge is sent names the stage a passage came from.
    for job in rd.iter(JudgeJob):
        assert not any(name in job.model_dump_json() for name in ("beyond_depth", '"fuse"', "displayed\""))
    assert "nothing judged" in render(loss_report(rd))
    grade(rd, lambda pid: pid.startswith("bible-hyde"))
    rows = {r["stage"]: r for r in loss_report(rd)["stages"]}
    far = rows["beyond_depth_far"]
    expected = [q["beyond_depth_far"]["cut"] * sum(p.startswith("bible-hyde") for p in q["beyond_depth_far"]["sampled"])
                / len(q["beyond_depth_far"]["sampled"]) for q in sample["questions"].values()]
    assert far["strong_per_question"] == pytest.approx(sum(expected) / 3, abs=0.01)
    assert far["judged"] == 15 and "beyond_depth_far" in render(loss_report(rd))
    # The sample's grades never reach a score of the source.
    with pytest.raises(Exception, match="name a pool"):
        frozen_pool_for("live-test", home)
    assert {a.arm_id for a in source.iter(Attempt)} == {"f111"}


def test_finding_none_is_reported_as_a_bound_not_as_zero_loss(home):
    run(plan(), home, ports_script=deep_script())
    prepare_loss_sample("live-test", run_id="losses", home=home, model="m", effort=None, suite_cases=cases())
    rd = RunDir.open("losses", home)
    grade(rd, lambda pid: False)
    row = next(r for r in loss_report(rd)["stages"] if r["stage"] == "fuse")
    assert row["strong_per_question"] == 0 and 0.3 < row["at_most_share"] < 0.32 and "share < 31%" in render(loss_report(rd))


def test_a_run_with_several_setups_needs_one_named(home):
    run(plan(arms=("f111", "f110")), home, ports_script=deep_script())
    with pytest.raises(LossError, match="--arm"):
        prepare_loss_sample("live-test", run_id="losses", home=home, model="m", effort=None, suite_cases=cases())
