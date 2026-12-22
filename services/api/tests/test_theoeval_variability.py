"""The variability study's arithmetic and design: known spreads are recovered, copies share one
retrieval, and each step's share is read from the right pairs. Fakes only."""
from __future__ import annotations

import dataclasses
import random
from statistics import mean

import pytest

from tests.test_theoeval_live import CORPUS, _latest, no_fsync, offline, plan_suite, run, script  # noqa: F401
from theoeval.cli_ops import _arms
from theoeval.judge.captured import prepare_captured_run
from theoeval.judge.jobs import JudgeJob
from theoeval.records import Judgment
from theoeval.suites.plan import build_plan
from theoeval.variability import analyse, base_arm, nested, render, replica_id, shared, shown_quality, smallest_visible


@pytest.fixture()
def home(tmp_path):
    return tmp_path / "home"


def test_known_spreads_are_recovered():
    rng = random.Random(1)
    parts = [nested({d: [centre + rng.gauss(0, 2) for _ in range(3)] for d in range(3)
                     for centre in [rng.gauss(50, 5)]}) for _ in range(4000)]
    assert mean(p[0] for p in parts) == pytest.approx(4, rel=0.05)
    assert mean(p[1] for p in parts) == pytest.approx(25, rel=0.05)
    assert nested({0: [1.0, 2.0]}) is None and nested({0: [1.0], 1: [2.0]}) is None
    assert nested({0: [1.0, 3.0], 1: [1.0, 3.0]}) == (2.0, -1.0)  # unbiased, so not floored yet


def test_a_noisy_judge_is_not_mistaken_for_a_moving_search():
    """Every passage truly deserves a 3; each rerank shows others; the judge errs by one half the time."""
    rng = random.Random(3)

    def one_question(n_gradings):
        grades = [[3 + rng.choice((-1, 0, 0, 1)) for _ in range(60)] for _ in range(n_gradings)]
        shown = {d: [rng.sample(range(60), 27) for _ in range(3)] for d in range(3)}
        return [{d: [shown_quality([g[p] for p in s]) for s in lists] for d, lists in shown.items()} for g in grades]
    once = mean(shared(one_question(1))[0] for _ in range(400))
    twice = [shared(one_question(2)) for _ in range(400)]
    assert once > 10  # one grading: the judge's noise passes for the rerankers'
    assert abs(mean(p[0] for p in twice)) < 1.5 and abs(mean(p[1] for p in twice)) < 1.5


def test_real_movement_is_kept_when_gradings_are_compared():
    rng = random.Random(4)
    parts = []
    for _ in range(3000):
        true = {d: [centre + rng.gauss(0, 2) for _ in range(3)] for d in range(3) for centre in [rng.gauss(50, 5)]}
        parts.append(shared([{d: [x + rng.gauss(0, 6) for x in v] for d, v in true.items()} for _ in range(3)]))
    assert mean(p[0] for p in parts) == pytest.approx(4, abs=0.8)
    assert mean(p[1] for p in parts) == pytest.approx(25, rel=0.08)


def test_shown_quality_runs_from_0_to_100_and_weighs_the_top():
    assert shown_quality([4, 4, 4]) == pytest.approx(100) and shown_quality([0, 0]) == 0
    assert shown_quality([4, 0, 0]) > shown_quality([0, 0, 4])
    assert smallest_visible(10, 100, 4) == pytest.approx(smallest_visible(10, 100) / 2)


def test_copies_are_named_apart_and_come_back_together():
    arms = _arms(None, ["paths_101"], 3)
    assert [a.arm_id for a in arms] == ["paths_101", "paths_101~2", "paths_101~3"]
    assert {base_arm(a.arm_id) for a in arms} == {"paths_101"} and replica_id("x", 1) == "x"


def study(home, replicas=2, repetitions=2):
    arms = _arms(None, ["hyde_cohere_luna_seats10t80_ftsminmatch", "paths_101"], replicas)
    plan = build_plan(plan_suite(2), "fresh-visitor", arms, corpus=CORPUS, repetitions=repetitions)
    s = script()
    return plan, *run(plan, home, ports_script=dataclasses.replace(s, listwise={
        p: 0.5 + 0.001 * n for n, p in enumerate(s.passages)}))


def test_the_design_repeats_only_what_it_should_and_every_part_is_reported(home):
    plan, rd, ports = study(home)
    assert len(_latest(rd)) == 2 * 2 * 2 * 2
    assert ports.count("hyde") == 2 * 2  # once per question and draw: copies share it
    assert ports.count("listwise") == len(plan.items)  # every copy reranks for itself
    before = analyse("live-test", home, without_hyde="paths_101")
    prod = before["setups"]["hyde_cohere_luna_seats10t80_ftsminmatch"]
    assert prod["overlap"]["display"] == {"what": "shown", "same_retrieval": 1.0, "whole_search": 1.0}
    assert prod["rerankers"] is None and "not judged yet" in render(before)

    done = prepare_captured_run("live-test", run_id="judged", home=home, model="m", effort=None, repetitions=2,
                                suite_cases={c.case_id: c for c in plan_suite(2).cases}, scope="displayed", sets=False)
    jobs = list(done.run.iter(JudgeJob))
    assert {j.task for j in jobs} == {"passage"}
    n = 0
    for job in jobs:
        for item in job.items:  # the second judge is one grade harsher
            done.run.append(Judgment(
                judgment_id=f"j{n}", request_hash="r", case_id=job.case_id, task="passage", subject_hash=item.subject_hash,
                passage_id=item.passage_id, context_variant="raw", rubric_version="passage-v1", backend="synthetic",
                grade=3 - job.repetition, repetition=job.repetition))
            n += 1
    after = analyse("live-test", home, judged="judged", without_hyde="paths_101")
    prod = after["setups"]["hyde_cohere_luna_seats10t80_ftsminmatch"]
    assert prod["ungraded_searches"] == 0 and prod["rerankers"]["sd"] == prod["retrieval"]["sd"] == 0
    assert prod["judge"]["variance"] == pytest.approx((shown_quality([3]) - shown_quality([2])) ** 2 / 2, abs=0.01)
    assert after["hyde"]["hyde_cohere_luna_seats10t80_ftsminmatch"]["sd"] == 0
    assert "of which HyDE" in render(after)
    with pytest.raises(ValueError, match="not in the run"):
        analyse("live-test", home, without_hyde="nope")
