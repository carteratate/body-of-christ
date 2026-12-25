"""The plan's scoring acceptance fixtures (#686, "Scoring acceptance fixtures").

Synthetic, disjoint passage identities per side; the ideal pool is the union of both
sides. Digits are grades in display order. The expected first-three-component points are
the plan's own figures, to two decimals.
"""

from __future__ import annotations

import random
import shutil

import pytest

from theoeval.scoring import ORIGINAL, POSITION, IncompleteJudgments, score_open
from theoeval.sensitivity import LAYOUT, SetGrades, perturbations, winner_sensitivity


def _cards(side: str, digits: str):
    return [(f"{side}{i}", int(d)) for i, d in enumerate(digits)]


def _pair(left: str, right: str, profile=ORIGINAL, cl=None, hl=None, cr=None, hr=None):
    pool = [int(d) for d in left + right]
    lc = score_open(_cards("L", left), pool, profile, cl, hl)
    rc = score_open(_cards("R", right), pool, profile, cr, hr)
    return lc, rc


@pytest.mark.parametrize("name, left, right, expected", [
    ("A", "44", "333333", (47.86, 51.88)),
    ("B", "444433332200000", "444333", (57.03, 57.26)),
    ("B reordered", "440004433332200", "444333", (52.70, 57.26)),
    ("C", "44444", "444", (60.21, 49.36)),
    ("D", "4444333", "44433333", (61.77, 61.45)),
])
def test_the_first_three_components_match_the_plan(name, left, right, expected):
    lc, rc = _pair(left, right)
    assert (round(lc.base(ORIGINAL), 2), round(rc.base(ORIGINAL), 2)) == expected, name


def test_position_sensitive_signal_lets_trailing_noise_cost_less_than_interrupting_noise():
    trailing, _ = _pair("444433332200000", "444333", POSITION)
    interrupted, _ = _pair("440004433332200", "444333", POSITION)
    assert round(trailing.base(POSITION), 2) == 59.53
    assert round(interrupted.base(POSITION), 2) == 53.57


def test_set_grades_decide_case_c_for_the_three_distinct_arguments():
    # Mock set grades test arithmetic only: C 1 vs 4, H 3 vs 4.
    lc, rc = _pair("44444", "444", cl=1, hl=3, cr=4, hr=4)
    assert rc.q(ORIGINAL) > lc.q(ORIGINAL)
    # The plan: the set component must supply over 10.85 points to overcome the base lead.
    assert round(lc.base(ORIGINAL) - rc.base(ORIGINAL), 2) == 10.85


def test_case_d_goes_right_on_complementarity_at_equal_holistic_grades():
    lc, rc = _pair("4444333", "44433333", cl=3, hl=3, cr=4, hr=3)
    assert rc.q(ORIGINAL) > lc.q(ORIGINAL)


def test_an_exact_duplicate_card_earns_nothing_more():
    pool = [4, 3]
    once = score_open([("a", 4), ("b", 3)], pool, ORIGINAL)
    twice = score_open([("a", 4), ("a", 4), ("b", 3)], pool, ORIGINAL)
    assert twice.Y == once.Y and twice.R < once.R


def test_a_missing_grade_is_not_scored_as_zero():
    with pytest.raises(IncompleteJudgments):
        score_open([("a", 4), ("b", None)], [4], ORIGINAL)


def test_a_pool_with_nothing_relevant_leaves_ranked_quality_undefined():
    c = score_open([("a", 0)], [0, 0], ORIGINAL, 2, 2)
    assert c.R is None and c.q(ORIGINAL) is None


def test_an_empty_display_with_relevant_evidence_available_scores_zero():
    c = score_open([], [4, 3], ORIGINAL, 0, 0)
    assert (c.R, c.Y, c.P, c.q(ORIGINAL)) == (0.0, 0.0, 0.0, 0.0)


# --- Gap audit (G1): scoring against a frozen pool version ---------------------------------


def _pooled_sample(home, run_id, pool_name, drop_displayed=False):
    from datetime import datetime, timezone

    from theoeval.judge.pools import PoolStore, build_pool, candidates_from_run
    from theoeval.records import Attempt, Passage, StageEvent
    from theoeval.sample import run_sample

    rd = run_sample("prayer", home=home, run_id=run_id)
    atts, evs = list(rd.iter(Attempt)), list(rd.iter(StageEvent))
    ps = {p.passage_id: p for p in rd.iter(Passage)}
    shown = {e.passage_id for e in evs if e.stage == "display"}
    if drop_displayed:
        gone = sorted(shown)[0]
        evs_for_pool = [e for e in evs if e.passage_id != gone]
    else:
        evs_for_pool = evs
    cands = candidates_from_run(run_id, {a.attempt_id: a.case_id for a in atts},
                                {a.attempt_id: a.arm_id for a in atts}, evs_for_pool, ps)
    pool = build_pool(pool_name, cands, created_at=datetime(2026, 12, 20, tzinfo=timezone.utc))
    PoolStore(home).write(pool)
    return rd


def _split(tmp_path):
    """A capture run that holds only its set judgments, and a judging run that holds the passage
    judgments and a job naming the pool: frozen scores differ from the capture's own grades."""
    from theoeval.export import export_run
    from theoeval.judge.jobs import JobItem, JudgeJob
    from theoeval.records import Judgment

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
    export_run(rd)
    return rd, judge, passage


def test_a_run_rescored_against_its_own_frozen_pool_keeps_its_scores_and_names_the_version(tmp_path):
    from theoeval.artifacts import read_jsonl
    from theoeval.cli_ops import score_against_pool
    from theoeval.records import Score

    rd = _pooled_sample(tmp_path, "pooled", "prayer-frozen")
    path = rd.path / "derived" / "scores-position-v1.jsonl"
    before = {s.score_id: s for s in read_jsonl(path, Score).records}
    assert all(s.pool_version.startswith("unfrozen:") for s in before.values())
    label, counts = score_against_pool("pooled", tmp_path, pool="prayer-frozen", version=1, rubric="synthetic-0")
    after = {s.score_id: s for s in read_jsonl(path, Score).records}
    assert label.startswith("prayer-frozen/v1+") and counts["position-v1"] == len(before)
    assert {k: s.value for k, s in after.items()} == {k: s.value for k, s in before.items()}
    assert {s.pool_version for s in after.values()} == {label}
    # G5: each arm's aggregate stores its paired interval against the last arm, as the views do.
    arms = [arm.arm_id for arm in rd.manifest().arms]
    aggs = {s.arm_id: s for s in after.values() if s.case_id is None}
    assert len(arms) == 2 and aggs[arms[-1]].interval is None
    assert aggs[arms[0]].baseline_arm_id == arms[-1]


def test_a_displayed_passage_outside_the_frozen_version_excludes_the_attempt(tmp_path):
    from theoeval.judge.pools import PoolGrades, PoolStore
    from theoeval.records import Attempt, Judgment, Passage, StageEvent
    from theoeval.scoring import PROFILES
    from theoeval.scoring_run import FrozenPool, score_attempts

    rd = _pooled_sample(tmp_path, "stale", "prayer-stale", drop_displayed=True)
    pool = PoolStore(tmp_path).read("prayer-stale", 1)
    judgments = list(rd.iter(Judgment))
    frozen = FrozenPool(pool, PoolGrades(pool, judgments, rubric_version="synthetic-0"))
    scored = score_attempts(list(rd.iter(Attempt)), list(rd.iter(StageEvent)), judgments, PROFILES["position-v1"],
                            {p.passage_id: p for p in rd.iter(Passage)}, frozen=frozen)
    stale = [s for s in scored if s.excluded and "not in pool prayer-stale/v1" in s.excluded]
    assert stale and all(s.components is None for s in stale)


def test_score_without_a_named_or_used_pool_says_so(tmp_path):
    from theoeval.cli_ops import score_against_pool
    from theoeval.sample import run_sample

    run_sample("prayer", home=tmp_path, run_id="nopool")
    with pytest.raises(SystemExit, match="name one with --pool"):  # nothing under this home judged a pool
        score_against_pool("nopool", tmp_path)


def test_judgments_from_the_judging_run_grade_the_capture_run(tmp_path):
    """Judging runs in its own run: the capture run is graded by that run's judgments, and the
    label changes with the judgments counted, so compare never pairs different grade sets."""
    from theoeval.cli_ops import score_against_pool

    capture, _, _ = _split(tmp_path)
    alone = tmp_path / "alone"
    _pooled_sample(alone, "capture", "split-pool")
    shutil.copyfile(capture.path / "judgments.jsonl", alone / "runs" / "capture" / "judgments.jsonl")
    with pytest.raises(SystemExit, match="nothing in run capture"):
        score_against_pool("capture", alone, pool="split-pool", version=1, rubric="synthetic-0")
    label, counts = score_against_pool("capture", tmp_path)
    assert label.startswith("split-pool/v1+") and counts["position-v1"] > 0


def test_an_exact_duplicate_under_another_id_is_one_pool_entry(tmp_path):
    from theoeval.judge.pools import PoolGrades, PoolStore
    from theoeval.records import Attempt, Judgment, Passage, StageEvent
    from theoeval.scoring import PROFILES
    from theoeval.scoring_run import FrozenPool, score_attempts

    rd = _pooled_sample(tmp_path, "dupe", "dupe-pool")
    pool = PoolStore(tmp_path).read("dupe-pool", 1)
    judgments = list(rd.iter(Judgment))
    passages = {p.passage_id: p for p in rd.iter(Passage)}
    events = list(rd.iter(StageEvent))
    # Show one displayed passage under a second id with the same text and facts.
    shown = next(e for e in events if e.stage == "display")
    passages["copy"] = passages[shown.passage_id].model_copy(update={"passage_id": "copy"})
    events = [e.model_copy(update={"passage_id": "copy"}) if e is shown else e for e in events]
    frozen = FrozenPool(pool, PoolGrades(pool, judgments, rubric_version="synthetic-0"))
    scored = score_attempts(list(rd.iter(Attempt)), events, judgments, PROFILES["position-v1"], passages,
                            frozen=frozen)
    target = next(s for s in scored if s.attempt.attempt_id == shown.attempt_id)
    assert target.excluded is None or "not in pool" not in target.excluded


def test_a_passage_retired_in_this_run_leaves_the_frozen_pool(tmp_path):
    from theoeval.judge.pools import PoolGrades, PoolStore
    from theoeval.records import Judgment, Passage, StageEvent
    from theoeval.scoring_run import FrozenPool

    rd = _pooled_sample(tmp_path, "retired", "retired-pool")
    pool = PoolStore(tmp_path).read("retired-pool", 1)
    passages = {p.passage_id: p for p in rd.iter(Passage)}
    frozen = FrozenPool(pool, PoolGrades(pool, list(rd.iter(Judgment)), rubric_version="synthetic-0"))
    case = pool.entries[0].case_id
    before, _ = frozen.inputs(passages, list(rd.iter(StageEvent)))
    pid = next(iter(passages))
    passages[pid] = passages[pid].model_copy(update={"lifecycle": "retired"})
    after, _ = frozen.inputs(passages, list(rd.iter(StageEvent)))
    assert len(after[case]) == len(before[case]) - 1


# --- G4: the plan's intended preferences, and winner sensitivity ----------------------------

_EQUAL = SetGrades(3, 3, 3, 3)
# The plan's table and its mock set grades: equal for A and both B rows, C 1 vs 4 and H 3 vs 4
# for C, C 3 vs 4 at equal H for D.
_INTENDED = {
    "A": ("44", "333333", _EQUAL, "right"),
    "B": ("444433332200000", "444333", _EQUAL, "left"),
    "B reordered": ("440004433332200", "444333", _EQUAL, "right"),
    "C": ("44444", "444", SetGrades(1, 3, 4, 4), "right"),
    "D": ("4444333", "44433333", SetGrades(3, 3, 4, 3), "right"),
}


@pytest.mark.parametrize("case", sorted(_INTENDED))
def test_position_v1_gives_every_intended_preference(case):
    left, right, grades, intended = _INTENDED[case]
    assert winner_sensitivity(left, right, POSITION, grades).winner == intended


@pytest.mark.parametrize("case", sorted(_INTENDED))
def test_original_v1_misses_only_b(case):
    """The plan: "The original P makes B narrowly lose at equal C and H", which is why
    position-v1 is the challenger. Every other case goes the intended way under both."""
    left, right, grades, intended = _INTENDED[case]
    got = winner_sensitivity(left, right, ORIGINAL, grades)
    if case == "B":
        assert got.winner == "right" and -1 < got.margin < 0
    else:
        assert got.winner == intended


def test_identical_displays_tie_whatever_their_passages():
    got = winner_sensitivity("4320", "4320", POSITION, _EQUAL)
    assert got.winner == "tie" and got.margin == 0


def test_a_single_exact_citation_beats_volume_of_weaker_cards():
    pool = [4, 1, 1, 1]
    one = score_open([("cite", 4)], pool, POSITION, 3, 3)
    volume = score_open([("t1", 1), ("t2", 1), ("t3", 1)], pool, POSITION, 3, 3)
    assert one.R > volume.R and one.Y > volume.Y and one.P > volume.P  # type: ignore[operator]
    assert winner_sensitivity("4", "111", POSITION, _EQUAL).winner == "left"


def test_late_relevant_text_counts_but_less_than_early():
    early = winner_sensitivity("4000", "0004", POSITION, _EQUAL)
    assert early.winner == "left"
    assert winner_sensitivity("0004", "000", POSITION, _EQUAL).winner == "left"  # late still beats none


def test_independent_testimony_earns_yield_a_repeat_does_not():
    """Scoring's half of "repeated vs independent historical testimony": two distinct
    passages of the same grade both earn yield; the same passage shown twice earns once.
    Whether two witnesses are really independent is the set judge's call (C)."""
    pool = [3, 3]
    independent = score_open([("a", 3), ("b", 3)], pool, POSITION, 3, 3)
    repeated = score_open([("a", 3), ("a", 3)], pool, POSITION, 3, 3)
    once = score_open([("a", 3)], pool, POSITION, 3, 3)
    assert repeated.Y == once.Y  # the repeat earns nothing more
    assert independent.Y > repeated.Y and independent.q(POSITION) > repeated.q(POSITION)


def test_perturbations_are_one_step_each():
    for kind, digits in perturbations("4302"):
        assert kind in {"swap", "junk", "drop", "grade"}
        assert abs(len(digits) - 4) <= 1


def test_winner_sensitivity_report():
    """The report the plan asks for, pinned as a regression detector, not a target: any
    change to a profile or to the perturbation set must rewrite this table on purpose.

    What it shows: B under original-v1 and C under both profiles are the fragile cases,
    each flipped by half of all layout changes. position-v1 makes B robust to layout. C is
    a finding, not a pass: the plan calls it a "decisive right", but with its mock set
    grades the margin is 2.9 points and an added or dropped card flips it. The plan's next
    step for that is to test discounting redundant yield before altering weights."""
    report = {(case, p.name): winner_sensitivity(left, right, p, g).to_json()
              for case, (left, right, g, _) in _INTENDED.items() for p in (ORIGINAL, POSITION)}
    fragile = {k for k, v in report.items() if v["layout_flip_rate"] >= 0.5}
    assert fragile == {("B", "original-v1"), ("C", "original-v1"), ("C", "position-v1")}
    assert {k: (v["winner"], v["margin"], v["flip_rate"]) for k, v in report.items()} == {
        ("A", "original-v1"): ("right", -4.02, 0.222), ("A", "position-v1"): ("right", -4.02, 0.167),
        ("B", "original-v1"): ("right", -0.23, 0.421), ("B", "position-v1"): ("left", 2.27, 0.132),
        ("B reordered", "original-v1"): ("right", -4.56, 0.025),
        ("B reordered", "position-v1"): ("right", -3.69, 0.025),
        ("C", "original-v1"): ("right", -2.9, 0.417), ("C", "position-v1"): ("right", -2.9, 0.417),
        ("D", "original-v1"): ("right", -3.43, 0.034), ("D", "position-v1"): ("right", -3.43, 0.034),
    }
    assert LAYOUT == ("swap", "junk", "drop")


def test_on_unseen_pairs_a_wider_margin_is_a_steadier_winner():
    """Not fitted to the plan's five: 300 seeded random pairs. Layout flips fall as the
    margin widens, and a lead of six points or more almost never flips on layout."""
    rng = random.Random(686)
    bands: dict[int, list[float]] = {0: [], 1: [], 2: [], 3: []}
    for _ in range(300):
        left = "".join(rng.choice("0012334") for _ in range(rng.randint(1, 10)))
        right = "".join(rng.choice("0012334") for _ in range(rng.randint(1, 10)))
        try:
            got = winner_sensitivity(left, right, POSITION, _EQUAL)
        except ValueError:  # nothing relevant in the pool: no winner to perturb
            continue
        m = abs(got.margin)
        bands[0 if m < 1 else 1 if m < 3 else 2 if m < 6 else 3].append(got.rate(LAYOUT))
    means = [sum(b) / len(b) for b in bands.values()]
    assert all(bands.values()) and means == sorted(means, reverse=True)
    assert means[0] > 0.2 and means[3] < 0.02


# --- Raw and displayed-context grades (Carter's review, item 3) --------------------------------


def test_reader_grades_move_yield_and_signal_never_ranked_quality():
    cards = [("a", 3), ("b", 1)]
    pool = [4, 3, 1]
    raw = score_open(cards, pool, POSITION)
    shown = score_open(cards, pool, POSITION, reader=[4, 1])
    assert (shown.R, shown.ndcg3, shown.ndcg5) == (raw.R, raw.ndcg3, raw.ndcg5)
    assert shown.Y > raw.Y and shown.P >= raw.P
    assert score_open(cards, pool, POSITION, reader=[3, 1]) == raw  # same grades, same scores
    with pytest.raises(IncompleteJudgments):
        score_open(cards, pool, POSITION, reader=[4, None])


def _context_case(tmp_path, with_displayed: bool, frozen_pool: bool = False, attach_elsewhere: bool = False):
    from theoeval.hashing import passage_subject_hash
    from theoeval.records import Attempt, Judgment, Passage, StageEvent
    from theoeval.scoring import PROFILES
    from theoeval.scoring_run import displayed, score_attempts

    rd = _pooled_sample(tmp_path, "ctx", "ctx-pool")
    judgments = list(rd.iter(Judgment))
    passages = {p.passage_id: p for p in rd.iter(Passage)}
    events = list(rd.iter(StageEvent))
    attempts = list(rd.iter(Attempt))
    profile = PROFILES["position-v1"]
    before = {s.attempt.attempt_id: s for s in score_attempts(attempts, events, judgments, profile, passages)}
    a = next(s for s in before.values() if s.excluded is None and s.components is not None).attempt
    pid = displayed([e for e in events if e.attempt_id == a.attempt_id], a.attempt_id)[0]
    raw = next(j for j in judgments if j.task == "passage" and j.passage_id == pid and j.context_variant == "raw"
               and j.case_id == a.case_id)
    shown_with = passages[pid].model_copy(update={"context_sha256": "c" * 64})
    passages[pid] = shown_with
    extra = []
    if with_displayed:
        extra = [raw.model_copy(update={
            "judgment_id": "displayed-1", "context_variant": "displayed", "grade": 0 if (raw.grade or 0) > 0 else 4,
            "subject_hash": passage_subject_hash(shown_with, shown_with.context_sha256)})]
    frozen = None
    if frozen_pool:
        from theoeval.judge.pools import PoolGrades, PoolStore
        from theoeval.scoring_run import FrozenPool

        pool = PoolStore(tmp_path).read("ctx-pool", 1)
        frozen = FrozenPool(pool, PoolGrades(pool, judgments + extra, rubric_version="synthetic-0"))
        before = {s.attempt.attempt_id: s for s in score_attempts(
            attempts, events, judgments, profile, {**passages, pid: passages[pid].model_copy(
                update={"context_sha256": None})}, frozen=FrozenPool(pool, PoolGrades(
                    pool, judgments, rubric_version="synthetic-0")))}
    if attach_elsewhere:  # the attempt attached material to another card, and showed this one alone
        mine = [e for e in events if e.attempt_id == a.attempt_id]
        cards = displayed(mine, a.attempt_id)
        events = events + [StageEvent.model_construct(**{
            **mine[-1].model_dump(), "passage_id": next(p for p in passages if p not in cards), "stage": "display",
            "stage_seq": max(e.stage_seq for e in mine) + 1, "decision": "attached", "attached_to": cards[1],
            "relation": "objection", "output_rank": None})]
    after = {s.attempt.attempt_id: s for s in score_attempts(attempts, events, judgments + extra, profile, passages,
                                                              frozen=frozen)}
    _context_case.grades = (raw.grade, extra[0].grade if extra else None)  # type: ignore[attr-defined]
    return before[a.attempt_id], after[a.attempt_id]


def test_a_card_shown_with_its_context_is_graded_as_shown_for_the_reader_only(tmp_path):
    import math

    before, after = _context_case(tmp_path, with_displayed=True)
    b, c = before.components, after.components
    assert (c.R, c.ndcg3, c.ndcg5) == (b.R, b.ndcg3, b.ndcg5)  # retrieval measures keep the raw grade
    assert (c.Y, c.P) != (b.Y, b.P)  # reader-facing measures take the displayed grade instead
    # Exactly the swap of one card's yield value, raw for displayed: never added, never averaged.
    yv = [0, 0, 0.2, 0.6, 1]
    raw_g, shown_g = _context_case.grades  # type: ignore[attr-defined]
    v_before = -4 * math.log(1 - b.Y / 100)
    assert c.Y == pytest.approx(100 * (1 - math.exp(-(v_before - yv[raw_g] + yv[shown_g]) / 4)))
    assert "displayed-1" in after.contributing and not after.flags


def test_a_card_this_attempt_showed_alone_keeps_its_raw_grade(tmp_path):
    # #752 review: whether a card was shown with context is the attempt's own record when it
    # has one, not the passage's: another arm's stitching never changes this arm's score.
    before, after = _context_case(tmp_path, with_displayed=True, attach_elsewhere=True)
    assert "displayed-1" not in after.contributing
    assert (after.components.Y, after.components.P) == (before.components.Y, before.components.P)


def test_a_missing_displayed_grade_falls_back_to_raw_and_says_so(tmp_path):
    before, after = _context_case(tmp_path, with_displayed=False)
    assert after.components == before.components
    assert any("no displayed-context grade" in f for f in after.flags)


def test_against_a_frozen_pool_the_displayed_grade_comes_from_the_pool(tmp_path):
    before, after = _context_case(tmp_path, with_displayed=True, frozen_pool=True)
    b, c = before.components, after.components
    assert (c.R, c.ndcg3, c.ndcg5) == (b.R, b.ndcg3, b.ndcg5)
    assert (c.Y, c.P) != (b.Y, b.P) and not after.flags
    assert any(":displayed:" in x for x in after.contributing)


def test_a_live_card_with_attached_material_but_no_context_hash_is_flagged(tmp_path):
    """Live runs record attached material as an event, with no context hash on the passage."""
    from theoeval.records import Attempt, Judgment, Passage, StageEvent
    from theoeval.scoring import PROFILES
    from theoeval.scoring_run import displayed, score_attempts

    rd = _pooled_sample(tmp_path, "live-ctx", "live-ctx-pool")
    judgments, events = list(rd.iter(Judgment)), list(rd.iter(StageEvent))
    passages = {p.passage_id: p for p in rd.iter(Passage)}
    attempts = list(rd.iter(Attempt))
    profile = PROFILES["position-v1"]
    before = {s.attempt.attempt_id: s for s in score_attempts(attempts, events, judgments, profile, passages)}
    a = next(s for s in before.values() if s.excluded is None and s.components is not None).attempt
    mine = [e for e in events if e.attempt_id == a.attempt_id]
    card = displayed(mine, a.attempt_id)[0]
    other = next(p for p in passages if p != card)
    seq = max(e.stage_seq for e in mine) + 1
    attached = StageEvent.model_construct(**{**mine[-1].model_dump(), "passage_id": other, "stage": "display",
                                             "stage_seq": seq, "decision": "attached", "attached_to": card,
                                             "relation": "objection", "output_rank": None})
    after = {s.attempt.attempt_id: s for s in score_attempts(attempts, events + [attached], judgments, profile,
                                                              passages)}
    s = after[a.attempt_id]
    assert s.components == before[a.attempt_id].components  # raw stands in
    assert any("no displayed-context grade" in f for f in s.flags)
