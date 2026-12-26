"""Experiment 006: one rule at a time, the same cards for both prompts, no answer or grade
lost or invented, and money that cannot run past its cap. All offline, on the rehearsal's
invented passages."""

from __future__ import annotations

import asyncio
import dataclasses
import json
from collections import Counter
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from app.rag.steps.llm_rerank.base import ScoreResult

from theoeval.artifacts import ArtifactError, RunDir
from theoeval.final_selection import analysis, arms, build, freeze, judging, live_steps, prompts, responses, stability
from theoeval.final_selection.oracle import best_points, oracle
from theoeval.final_selection.rehearsal import StandInModel, frozen_question, judge_with_stand_in, rehearse
from theoeval.final_selection.select import SelectionError, select, trim
from theoeval.hashing import sha256
from theoeval.policy import PolicyRefused
from theoeval.records import Judgment
from theoeval.scoring_run import set_grades
from theoeval.suites.partitions import HoldoutRefused, holdout_ids
from theoeval.suites.suite import load_suite

CASE = "legacy-007"
CASES = ["legacy-007", "legacy-019", "new-019"]


@pytest.fixture(scope="module")
def done(tmp_path_factory):
    """One rehearsal, judged and analysed: (home, report)."""
    home = tmp_path_factory.mktemp("exp006")
    return home, asyncio.run(rehearse(home, CASES, repeats=True))


@pytest.fixture(scope="module")
def frozen():
    return frozen_question(CASE)


def question(home, case_id=CASE):
    path = home / "runs" / "exp006-rehearsal" / "derived" / "final_selection" / f"{case_id}.json"
    return json.loads(path.read_text("utf-8"))


def arm(arm_id):
    return arms.BY_ID[arm_id]


def ids(chunks):
    return [c.chunk_id for c in chunks]


# --- the cut to a matched count ---------------------------------------------------------------


def cards(spec):
    return [SimpleNamespace(chunk_id=f"{c}{i}", collection=c) for i, c in enumerate(spec)]


def test_trim_keeps_the_top_and_never_pads():
    x = cards("aabbc")
    assert trim(x, 3, keep_collections=False) == x[:3]
    assert trim(x, 9, keep_collections=False) == x and trim(x, None, keep_collections=True) == x


def test_trim_spares_a_collections_last_passage_while_another_can_go():
    x = cards("aabbc")
    assert ids(trim(x, 4, keep_collections=True)) == ["a0", "a1", "b2", "c4"]
    assert ids(trim(x, 3, keep_collections=True)) == ["a0", "b2", "c4"]
    assert ids(trim(x, 2, keep_collections=True)) == ["a0", "b2"]  # more collections than places


# --- the setups -------------------------------------------------------------------------------


def test_each_setup_drops_only_the_rule_it_names():
    assert arm(arms.B).policy == arms.ALL and arm(arms.A).policy == arms.ALL and arm(arms.F).policy == arms.ALL
    assert {a: arm(a).policy.dropped for a in (arms.C1, arms.C2, arms.C3)} == {
        arms.C1: ("source_cap",), arms.C2: ("guarantee",), arms.C3: ("quota",)}
    assert arm(arms.C4).policy == arm(arms.E).policy == arms.NONE
    assert {a.arm_id for a in arms.ARMS if a.ranking == prompts.HOLISTIC == "holistic-v2"} == {arms.E, arms.F}
    assert {arm(a).ranking for a in (arms.B, arms.C1, arms.C2, arms.C3, arms.C4)} == {prompts.PRODUCTION}


async def test_a_dropped_rule_makes_no_decision_and_the_others_still_hold(frozen):
    ranked = build.cohere_ranking(frozen)
    rule_stage = {"source_cap": "source_cap", "guarantee": "collection_guarantee", "quota": "quota_cap"}
    for arm_id in (arms.B, arms.C1, arms.C2, arms.C3, arms.C4):
        a = dataclasses.replace(arm(arm_id), ranking=arms.COHERE)
        s = await select(frozen, a, ranked, budget=None)
        acted = {t.stage for t in s.trace.stages for d in t.decisions if d.decision in ("dropped", "added")}
        for rule in a.policy.dropped:
            assert rule_stage[rule] not in acted
        works, cols = Counter((c.collection, c.document_id) for c in s.shown), Counter(c.collection for c in s.shown)
        if a.policy.source_cap:
            assert max(works.values()) <= 2
        if a.policy.quota:
            assert max(cols.values()) <= 3
        # kept in every setup: nothing below the ranking's floor, no near-identical neighbour
        assert all(c.include for c in s.shown)
        assert not any({f"{CASE}-{col}-1", f"{CASE}-{col}-2"} <= set(ids(s.shown)) for col in cols)


async def test_a_ranking_over_other_candidates_is_refused(frozen):
    ranked = build.cohere_ranking(frozen)
    with pytest.raises(SelectionError, match="not over the frozen pool"):
        await select(frozen, arm(arms.A), ranked[1:], budget=None)


# --- frozen inputs ----------------------------------------------------------------------------


def test_a_frozen_input_is_written_once_and_a_changed_file_is_refused(tmp_path, frozen):
    path = freeze.write(frozen, tmp_path)
    assert freeze.write(frozen, tmp_path) == path and freeze.read(CASE, tmp_path).digest == frozen.digest
    with pytest.raises(ArtifactError, match="never change"):
        freeze.write(dataclasses.replace(frozen, quota=4), tmp_path)
    path.write_text(path.read_text("utf-8").replace('"quota":3', '"quota":5'), "utf-8")
    with pytest.raises(ArtifactError, match="changed after"):
        freeze.read(CASE, tmp_path)


async def test_both_prompts_read_the_same_cards_in_the_same_order(frozen):
    a, b = [await responses.request_for(frozen, p) for p in prompts.PROMPTS]
    assert a.user == b.user and a.system != b.system
    assert dataclasses.replace(a, system="") == dataclasses.replace(b, system="")


def test_the_write_up_holds_both_prompts_as_they_are_sent():
    """A changed prompt is a new version, never an edit: Carter approves the text in the write-up."""
    doc = (Path(__file__).resolve().parents[3] / "docs" / "eval" / "experiment-006.md").read_text("utf-8")
    for p in prompts.versions().values():
        assert p["text"] in doc and p["sha256"][:12] in doc


def test_a_prompt_already_read_is_never_edited():
    """v1 stays as Carter read it, though no setup uses it."""
    v1 = prompts.system_for(prompts.HOLISTIC_V1, [])
    assert sha256(v1).startswith("446556d4d4e7")
    assert prompts.HOLISTIC_V1 not in {a.ranking for a in arms.ARMS} | set(prompts.PROMPTS)


# --- the model's answers ----------------------------------------------------------------------


def wants(*names):
    return [responses.Want(CASE, p) for p in names or prompts.PROMPTS]


async def bought(home, frozen, send, *, cap="5", names=()):
    return await responses.buy(wants(*names), {CASE: frozen}, cap_usd=Decimal(cap), authorized_by="test", send=send, home=home)


async def test_a_saved_answer_gives_the_ranking_again_and_is_never_bought_twice(tmp_path, frozen):
    model = StandInModel()
    assert (await bought(tmp_path, frozen, model))["still_missing"] == 0
    asked = sum(model.asked.values())
    answer = responses.chosen(CASE, prompts.PRODUCTION, home=tmp_path)
    first = await responses.ranking(frozen, answer)
    assert ids(first) == ids(await responses.ranking(frozen, answer))
    assert sorted(ids(first)) == sorted(frozen.pool)
    assert (await bought(tmp_path, frozen, model))["asked"] == 0 and sum(model.asked.values()) == asked


async def test_an_answer_to_other_cards_or_another_prompt_is_refused(tmp_path, frozen):
    await bought(tmp_path, frozen, StandInModel())
    a = responses.chosen(CASE, prompts.PRODUCTION, home=tmp_path)
    for change in ({"frozen": "x"}, {"system_sha256": "x"}, {"user_sha256": "x"}, {"model": "x"}):
        with pytest.raises(ArtifactError, match="different inputs"):
            await responses.ranking(frozen, dataclasses.replace(a, **change))


async def test_an_answer_that_breaks_the_contract_is_kept_marked_and_asked_again(tmp_path, frozen):
    async def always_short(r):
        return ScoreResult('{"results": []}', 100, 10)

    said = await bought(tmp_path, frozen, always_short, names=[prompts.PRODUCTION])
    tries = responses.saved(CASE, tmp_path)
    assert said["valid"] == 0 and said["still_missing"] == 0  # out of tries, not still to buy
    assert [a.try_no for a in tries] == [1, 2, 3] and not any(a.valid for a in tries)
    assert responses.chosen(CASE, prompts.PRODUCTION, home=tmp_path) is None
    with pytest.raises(responses.AnswerInvalid):
        await responses.ranking(frozen, tries[0])


async def test_buying_stops_before_the_cap(tmp_path, frozen):
    r = await responses.request_for(frozen, prompts.PRODUCTION)
    cap = responses.worst_case(r) / 2
    model = StandInModel()
    said = await bought(tmp_path, frozen, model, cap=str(cap))
    assert said["stopped"] and said["asked"] == 0 and not model.asked and responses.spent(tmp_path) == 0


async def test_a_failed_request_and_a_crash_count_at_their_worst_case(tmp_path, frozen):
    async def fails(r):
        raise TimeoutError

    worst = responses.worst_case(await responses.request_for(frozen, prompts.PRODUCTION))
    await bought(tmp_path, frozen, fails, names=[prompts.PRODUCTION])
    assert responses.spent(tmp_path) == worst
    responses._log(tmp_path, id="crashed", state="reserved", usd="0.05")  # reserved, never settled
    assert responses.spent(tmp_path) == worst + Decimal("0.05")


def _paid_search(home, run_id, *attempts, cap="1"):
    path = home / "runs" / run_id
    path.mkdir(parents=True)
    (path / "manifest.json").write_text(json.dumps({"mode": "paid", "cap_usd": cap}))
    rows = [{"attempt_id": i, "spend_usd": s, "reserved_usd": r} for i, s, r in attempts]
    (path / "attempts.jsonl").write_text("".join(json.dumps(x) + "\n" for x in rows))


async def test_one_cap_covers_the_searches_and_the_answers(tmp_path, frozen):
    _paid_search(tmp_path, "exp006-search", ("a", None, "0.12"), ("a", "0.03", "0"), ("b", None, "0.12"))
    _paid_search(tmp_path, "other-search", ("a", "9", "0"))
    assert responses.search_spent(tmp_path) == Decimal("0.15")  # settled, plus what never settled
    worst = responses.worst_case(await responses.request_for(frozen, prompts.PRODUCTION))
    model = StandInModel()
    said = await bought(tmp_path, frozen, model, cap=str(Decimal("0.15") + worst / 2))
    assert said["stopped"] and not model.asked
    responses._log(tmp_path, id="x", state="reserved", usd="0.05")
    assert live_steps.search_cap("exp006-next", Decimal("1"), tmp_path) == Decimal("0.80")
    with pytest.raises(PolicyRefused, match="has spent"):
        live_steps.search_cap("exp006-next", Decimal("0.2"), tmp_path)
    with pytest.raises(PolicyRefused, match="name the run"):
        live_steps.search_cap("search-30", Decimal("1"), tmp_path)


async def test_two_paid_commands_never_run_at_once(tmp_path, frozen):
    with responses.spending(tmp_path), pytest.raises(PolicyRefused, match="another paid command"):
        await bought(tmp_path, frozen, StandInModel())


def test_a_search_of_another_corpus_is_refused_before_it_costs_anything(tmp_path, frozen):
    freeze.write(frozen, tmp_path)
    live_steps.check_corpus(dict(frozen.corpus), tmp_path)
    with pytest.raises(PolicyRefused, match="nothing was bought"):
        live_steps.check_corpus({**frozen.corpus, "publication": "batch-16"}, tmp_path)
    # A set of its own starts empty: another corpus, its own cap, and nothing in Experiment 006's folder changes.
    other = "exp010-searches"
    live_steps.check_corpus({**frozen.corpus, "publication": "batch-16"}, tmp_path, experiment=other)
    freeze.write(frozen, tmp_path, experiment=other)
    assert freeze.frozen_ids(tmp_path, experiment=other) == [frozen.case_id]
    with pytest.raises(PolicyRefused):
        live_steps.check_corpus({**frozen.corpus, "publication": "batch-16"}, tmp_path, experiment=other)
    with pytest.raises(PolicyRefused, match="name the run exp010-searches"):
        live_steps.search_cap("exp006-next", Decimal("1"), tmp_path, experiment=other)


async def test_a_set_never_takes_a_search_of_another_corpus(tmp_path, frozen):
    from types import SimpleNamespace

    from theoeval.final_selection.freeze_live import freeze_all

    freeze.write(frozen, tmp_path)
    later = SimpleNamespace(manifest=SimpleNamespace(
        corpus_publication="batch-16", vector_index=frozen.corpus["vector_index"],
        embedding_version=frozen.corpus["embedding_version"]))
    with pytest.raises(PolicyRefused, match="batch-16"):
        await freeze_all([(later, "frozen")], tmp_path)
    assert freeze.frozen_ids(tmp_path) == [frozen.case_id]


async def test_the_holdout_questions_are_refused(tmp_path):
    held = sorted(holdout_ids())[0]
    with pytest.raises(HoldoutRefused):
        await live_steps.ask([held], prompts.PROMPTS, cap_usd=Decimal(1), authorized_by="test", home=tmp_path)
    with pytest.raises(HoldoutRefused):
        await build.build_run("x", "holdout-25", [dataclasses.replace(frozen_question(CASE), case_id=held)], home=tmp_path)


# --- the whole experiment, rehearsed ----------------------------------------------------------


def test_every_setup_reads_the_same_pool_and_is_held_to_productions_count(done):
    home, report = done
    assert report["coverage"]["graded"] == report["coverage"]["passages"]
    for case_id in CASES:
        q = question(home, case_id)
        assert len(q["setups"][arms.B]["shown"]) == q["matched_count"]
        for a, s in q["setups"].items():
            assert len(s["shown"]) + s["short_by"] == q["matched_count"], a
            assert set(s["shown"]) <= {c["passage_id"] for c in q["candidates"]}


def test_every_candidate_is_shown_or_has_a_reason_in_every_setup(done):
    q = question(done[0])
    for c in q["candidates"]:
        for a, p in c["setups"].items():
            assert ("shown" in p) == (c["passage_id"] in q["setups"][a]["shown"])
            if "shown" not in p:
                assert p["fate"] in analysis.FATES and p["fate"] != "other"
                if p["fate"] in ("source_cap", "quota_cap", "near_duplicate"):
                    assert p["held_by"]


def test_the_scores_are_the_platforms_own(done):
    """The study's overall score is the one the run's score table holds."""
    import duckdb

    home, _ = done
    q = question(home)
    got = dict(duckdb.sql(f"""SELECT arm_id, value FROM '{home}/runs/exp006-rehearsal/tables/scores.parquet'
                              WHERE case_id = '{CASE}' AND profile = 'original-v1'""").fetchall())
    assert set(got) == set(q["setups"])
    for a, s in q["setups"].items():
        assert s["measures"]["Q"] == pytest.approx(got[a])


def test_missed_passages_name_only_weaker_cards(done):
    q = question(done[0])
    grade = {c["passage_id"]: c["grade"] for c in q["candidates"]}
    for a, rows in q["missed"].items():
        shown = q["setups"][a]["shown"]
        assert {m["passage_id"] for m in rows} == {i for i, g in grade.items() if g >= 3 and i not in shown}
        for m in rows:
            assert m["beats"] == [i for i in shown if grade[i] < m["grade"]]


async def test_the_judges_pick_shows_nothing_weak_and_no_list_beats_the_best_possible(done, frozen):
    q = question(done[0])
    grades = {c["passage_id"]: c["grade"] for c in q["candidates"]}
    s = await oracle(frozen, grades, q["matched_count"])
    assert all(grades[c.chunk_id] >= 2 for c in s.shown) and len(s.shown) <= q["matched_count"]
    best, _ = best_points(sorted(grades.values(), reverse=True), list(grades.values()), q["matched_count"])
    top = q["reference"]["measures"]["base"]
    assert top <= best + 1e-9 and all(x["measures"]["base"] <= top + 1e-9 for x in q["setups"].values())
    with pytest.raises(ValueError, match="have no grade"):
        await oracle(frozen, dict(list(grades.items())[1:]), 5)


def test_an_ungraded_candidate_leaves_the_question_out_instead_of_counting_as_bad(done, monkeypatch):
    home, _ = done
    real = analysis._Evidence

    class OneMissing(real):
        def __init__(self, *a):
            super().__init__(*a)
            self.grades[CASE].pop(self.side[CASE]["pool"][0])

    monkeypatch.setattr(analysis, "_Evidence", OneMissing)
    report, questions = asyncio.run(analysis.analyse("exp006-rehearsal", home))
    assert not questions[CASE]["complete"] and all(s["measures"] is None for s in questions[CASE]["setups"].values())
    assert [x["case_id"] for x in report["coverage"]["left_out"]] == [CASE] and report["coverage"]["scored"] == 1


def test_special_questions_stay_out_of_every_average(done):
    _, report = done
    assert report["coverage"]["special"] == ["new-019"] and report["coverage"]["scored"] == 2
    assert all(set(c["measures"]["Q"]["per_question"]) <= {"legacy-007", "legacy-019"} for c in report["comparisons"])


def test_identical_lists_are_judged_once(done):
    home, report = done
    book = [j for j in RunDir.open("exp006-rehearsal-judge", home).iter(Judgment) if j.task == "set"]
    assert len(book) == len({(j.case_id, j.subject_hash) for j in book}) == report["unique_lists"]
    assert set_grades(book)


def test_a_second_run_reuses_every_grade_it_can(done):
    """The next stage includes this one's questions: nothing already graded is asked again."""
    home, _ = done
    asyncio.run(build.build_run("exp006-next", "smoke-5", [freeze.read(c, home) for c in CASES], home=home))
    judging.reuse("exp006-next", home)
    assert judging.summary(judging.plan("exp006-next", home)) == {}
    report, _ = asyncio.run(analysis.analyse("exp006-next", home))
    assert report["coverage"]["graded"] == report["coverage"]["passages"]


def test_a_list_graded_for_an_earlier_run_counts_in_a_later_one(done):
    """Its request is never sent again, so its grade has to come along."""
    home, _ = done
    asyncio.run(build.build_run("exp006-third", "smoke-5", [freeze.read(CASE, home)], home=home))
    first = judging.reuse("exp006-third", home)[1]
    assert judging.reuse("exp006-third", home)[1] == first  # interrupted before the plan: run again
    assert judging.summary(judging.plan("exp006-third", home)) == {}
    _, questions = asyncio.run(analysis.analyse("exp006-third", home))
    want = {a: s["measures"]["Q"] for a, s in question(home)["setups"].items()}
    assert {a: s["measures"]["Q"] for a, s in questions[CASE]["setups"].items()} == want
    assert None not in want.values()


def test_lists_graded_where_no_passage_was_left_to_grade_carry_over_too(done, frozen):
    """That run holds no passage grade, only whole-list ones: they must still be found."""
    from theoeval.cli_ops import score_against_pool

    home, _ = done

    async def backwards(f):
        rows = list(reversed(build.cohere_ranking(f)))
        n = len(rows)
        rows = [dataclasses.replace(c, reranker_score=0.9 - 0.5 * i / n, include=True) for i, c in enumerate(rows)]
        return {name: rows for name in (arms.COHERE, *prompts.PROMPTS)}, {}

    scores = []
    for name in ("exp006-lists-a", "exp006-lists-b"):
        asyncio.run(build.build_run(name, "smoke-5", [frozen], home=home, rankings=backwards))
        judging.reuse(name, home)
        prepared = judging.plan(name, home)
        assert "passage" not in judging.summary(prepared)
        if name.endswith("a"):
            assert "set" in judging.summary(prepared)
            judge_with_stand_in(prepared.run, home)
        else:
            assert judging.summary(prepared) == {}
        assert sum(score_against_pool(name, home, pool=judging.POOL, version=judging.pool_version(name, home))[1].values())
        _, questions = asyncio.run(analysis.analyse(name, home))
        scores.append({a: s["measures"]["Q"] for a, s in questions[CASE]["setups"].items()})
    assert scores[0] == scores[1] and None not in scores[0].values()


def test_a_flip_with_the_order_is_no_preference(done):
    # The stand-in judge always picks the list it reads first.
    q = question(done[0])
    assert {p["result"] for p in q["preferences"].values()} <= {"depends_on_order", "same_list"}


# --- the repeated answers ---------------------------------------------------------------------


def test_the_ten_repeated_questions_follow_from_their_rule():
    cases = {c.case_id: c for c in load_suite("development-30").cases if c.profile == "open"}
    picked = []
    for level, n in (("easy", 1), ("medium", 6), ("hard", 3)):
        rows = [c for c in cases if cases[c].difficulty == level]
        picked += sorted(rows, key=lambda c: sha256(f"exp006-stability:{c}"))[:n]
    assert sorted(picked) == sorted(load_suite(stability.SUITE).case_ids)


def _saved(home, run="exp006-rehearsal"):
    return json.loads((home / "runs" / run / "derived" / "final_selection" / "stability.json").read_text("utf-8"))


def test_a_repeat_changes_only_the_answers_and_buys_no_passage_grade(done):
    home, report = done
    first = build.sidecars(RunDir.open("exp006-rehearsal", home))["legacy-019"]
    for d in stability.REPEATS:
        name = stability.run_of("exp006-rehearsal", d)
        again = build.sidecars(RunDir.open(name, home))["legacy-019"]
        assert (again["pool"], again["frozen"], again["rankings"]["cohere"]) == (first["pool"], first["frozen"], first["rankings"]["cohere"])
        assert {a["draw"] for a in again["answers"].values()} == {d}
        assert {j.task for j in RunDir.open(f"{name}-judge", home).iter(Judgment)} == {"set"}
    # Its questions never join the experiment's own averages.
    assert report["coverage"]["scored"] == 2
    s = _saved(home)
    assert [q["case_id"] for q in s["questions"]] == ["legacy-019"] and s["answers"] == 3
    assert s["winners"]["questions"] == 1


def _answer(shown, q, count=3):
    """One question as analysed after one answer: passage ``pN`` has grade N // 10."""
    names = {f"p{g}{i}": g for g in range(5) for i in range(4)}
    places = [i for i, x in enumerate(shown, 1) if names[x] >= 3]
    m = {"Q": q, "first_strong": places[0] if places else None}
    return {"question": "?", "matched_count": count, "candidates": [{"passage_id": k, "grade": g} for k, g in names.items()],
            "setups": {arms.B: {"shown": shown, "measures": m}, arms.C4: {"shown": ["p40"], "measures": {"Q": 50.0}}}}


def test_other_passages_of_the_same_worth_are_told_from_a_change_in_quality():
    same_worth = stability.compare([{"q": _answer(["p40", "p30", "p20"], 60)}, {"q": _answer(["p41", "p30", "p20"], 60)}], planned=73)
    worse = stability.compare([{"q": _answer(["p40", "p30", "p20"], 60)}, {"q": _answer(["p10", "p30", "p20"], 40)}], planned=73)
    a, b = same_worth["setups"][arms.B], worse["setups"][arms.B]
    assert a["swapped"] == b["swapped"] == 1 and a["overlap"]["all"] == b["overlap"]["all"] == pytest.approx(200 / 3)
    assert (a["regraded"], a["spread"]["Q"]) == (0, 0) and b["regraded"] == 1
    assert b["spread"]["Q"] == pytest.approx(200 ** 0.5)
    assert a["overlap"]["exceptional_kept"] == 0 and a["overlap"]["strong_kept"] == 50
    assert b["moves"]["first_strong"] == {"mean": 1, "questions": 1, "sometimes": 0}
    gone = stability.compare([{"q": _answer(["p30"], 60)}, {"q": _answer(["p10"], 40)}], planned=73)
    assert gone["setups"][arms.B]["moves"]["first_strong"] == {"mean": None, "questions": 0, "sometimes": 1}
    # The better setup switched in the second pair only, and no repeat counted as a question.
    pick = [next(c for c in x["comparisons"] if c["second"] == arms.C4) for x in (same_worth, worse)]
    assert [(c["flipped"], c["questions"]) for c in pick] == [(0, 1), (1, 1)]
    assert [x["winners"]["same_question_winner"] for x in (same_worth, worse)] == [1, 0]
    assert pick[1]["noise_in_average"] == pytest.approx(1.96 * 200 ** 0.5 / 73 ** 0.5)


# --- what the judge did not see, and the scores themselves --------------------------------------


def test_passages_shown_with_more_text_are_counted_and_bounded(done):
    home, report = done
    q = question(home, "legacy-019")
    attached = build.sidecars(RunDir.open("exp006-rehearsal", home))["legacy-019"]["attached"]
    assert attached and all(i.split("-")[2] == "summa" for i in attached)
    for s in q["setups"].values():
        assert s["attached"] == [i for i in s["shown"] if i in attached]
    assert report["context"]["setups"][arms.B]["cards"] == sum(question(home, c)["matched_count"] for c in ("legacy-007", "legacy-019"))
    now = {(c["first"], c["second"]): c["measures"]["Q"]["mean"] for c in report["comparisons"]}
    for c in report["context"]["comparisons"]:
        assert c["range"]["lowest"] - 1e-9 <= now[c["first"], c["second"]] <= c["range"]["highest"] + 1e-9

def test_the_worst_case_of_a_misgraded_passage_is_tried_not_only_a_shared_one():
    """Shared errors cancel in a comparison; the damage is one setup too low and the other too high."""
    grades = {"a": 3, "b": 3, "c": 2, "d": 1}
    q = {"candidates": [{"passage_id": i, "grade": g} for i, g in grades.items()], "matched_count": 2, "attached": ["a", "b"],
         "setups": {x: {"shown": [i, "c"], "attached": [i], "whole_list": {"variety": 3, "usefulness": 3}} for x, i in (("X", "a"), ("Y", "b"))}}
    got = analysis.context_range([q], "X", "Y")
    assert got["lowest"] < -1 and got["highest"] > 1 and got["lowest"] == pytest.approx(-got["highest"])
    assert analysis.context_range([{**q, "attached": [], "setups": {x: {**s, "attached": []} for x, s in q["setups"].items()}}], "X", "Y") == {
        "lowest": 0, "highest": 0}


def test_a_passage_both_setups_show_in_different_places_counts_too():
    """Raising it helps the setup that ranks it higher."""
    grades = {"a": 3, "c": 2, "d": 1}
    q = {"candidates": [{"passage_id": i, "grade": g} for i, g in grades.items()], "matched_count": 3, "attached": ["a", "c"],
         "setups": {x: {"shown": ids, "attached": ["a", "c"], "whole_list": {"variety": 3, "usefulness": 3}}
                    for x, ids in (("X", ["a", "c", "d"]), ("Y", ["c", "a", "d"]))}}
    now = analysis._regraded(q, "Y", [], []) - analysis._regraded(q, "X", [], [])
    got = analysis.context_range([q], "X", "Y")
    assert got["lowest"] < now < 0 < got["highest"]


def test_a_later_stage_reads_the_repeats_of_an_earlier_one(done):
    home, _ = done
    asyncio.run(build.build_run("exp006-later", "smoke-5", [freeze.read("legacy-019", home)], home=home))
    judging.reuse("exp006-later", home)
    judging.plan("exp006-later", home)
    got = asyncio.run(stability.write("exp006-later", home, ["legacy-019"], repeats_of="exp006-rehearsal"))
    assert got["setups"] == _saved(home)["setups"]


def test_the_checks_on_the_scores_read_every_open_graded_question(done):
    m = done[1]["methods"]
    assert m["questions"] == 2
    # A better card never lowers the passage points.
    assert all(x["mean"] is None or x["mean"] >= 0 for x in m["upgrade"].values())
    assert set(m["correlation"]) == {"RY", "RP", "RC", "RH", "YP", "YC", "YH", "PC", "PH", "CH"}


# --- the read API -----------------------------------------------------------------------------


def test_the_read_api_serves_the_study_and_its_texts(done):
    from theoeval.readapi import make_app

    client = TestClient(make_app(done[0]))
    base = "/api/runs/exp006-rehearsal/selection"
    whole = client.get(base).json()
    assert whole["stability"]["answers"] == 3
    assert whole["indicators"]["final_selection"] and whole["report"]["coverage"]["scored"] == 2
    one = client.get(f"{base}/{CASE}").json()
    assert set(one["cards"]) == {c["passage_id"] for c in one["question"]["candidates"]}
    assert all(c["text"].startswith("Invented passage") for c in one["cards"].values())
    assert client.get(f"{base}/report").status_code == 404
    assert client.get(f"{base}/legacy-000").status_code == 404
    assert client.get("/api/runs/exp006-rehearsal-judge/selection").status_code == 404
