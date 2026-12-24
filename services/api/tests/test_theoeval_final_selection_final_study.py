"""The last study: setups that keep the reader's limit per collection, compared uncut.
Offline, on the rehearsal's invented passages."""

from __future__ import annotations

import asyncio
import dataclasses
import json
from collections import Counter

import pytest
from fastapi.testclient import TestClient

from app.rag.dedup import chapter_grain_collections, source_key
from theoeval.artifacts import ArtifactError, RunDir
from theoeval.final_selection import analysis, arms, build, final_study, freeze, judging
from theoeval.final_selection.rehearsal import frozen_question, judge_with_stand_in, rehearse
from theoeval.final_selection.select import SelectionError, select
from theoeval.readapi import make_app

CASES = ["legacy-007", "legacy-019", "new-019"]
UNCUT, CUT = "exp006-rehearsal-quota", "exp006-rehearsal-quota-matched"
SIX = [arms.B, arms.C1, arms.C2, arms.C6, arms.F, arms.G]


@pytest.fixture(scope="module")
def home(tmp_path_factory):
    home = tmp_path_factory.mktemp("exp006-final")
    asyncio.run(rehearse(home, CASES))

    async def one(run, setups, uncut):
        await build.build_run(run, "smoke-5", [freeze.read(c, home) for c in CASES], home=home, arms=setups, uncut=uncut)
        judging.reuse(run, home)
        prepared = judging.plan(run, home)
        jobs = list(prepared.run.iter(judging.JudgeJob))
        judge_with_stand_in(prepared.run, home)
        from theoeval.cli_ops import score_against_pool

        score_against_pool(run, home, pool=judging.POOL, version=judging.pool_version(run, home))
        return jobs, await analysis.write(run, home)

    async def both():
        a, b = await one(UNCUT, arms.SHIPPABLE, True), await one(CUT, arms.EVERY, False)
        return a, b, await final_study.write(UNCUT, home, matched=CUT)

    before = {p: p.read_bytes() for p in (home / "runs" / "exp006-rehearsal").rglob("*") if p.is_file()}
    uncut, cut, study = asyncio.run(both())
    return home, uncut, cut, study, before


def test_the_two_new_setups_keep_the_readers_limit_and_drop_the_sites_own_rules():
    c6, g = arms.BY_ID[arms.C6], arms.BY_ID[arms.G]
    assert c6.policy == g.policy == arms.QUOTA_ONLY and c6.policy.dropped == ("source_cap", "guarantee")
    assert c6.ranking == arms.BY_ID[arms.B].ranking and g.ranking == arms.BY_ID[arms.F].ranking
    assert [a.arm_id for a in arms.SHIPPABLE] == SIX
    assert len(arms.ARMS) == 8 and len(arms.COMPARISONS) == 9  # the declared experiment is as it was


@pytest.mark.parametrize("quota", [3, 4, 5])
async def test_every_shippable_setup_holds_the_quota_the_reader_chose(quota):
    f = dataclasses.replace(frozen_question(CASES[0]), quota=quota)
    ranked = build.cohere_ranking(f)
    full = {}
    for a in arms.SHIPPABLE:
        s = await select(f, dataclasses.replace(a, ranking=arms.COHERE), ranked, budget=None)
        full[a.arm_id] = max(Counter(c.collection for c in s.shown).values())
        assert full[a.arm_id] <= quota
        assert s.shown == s.natural  # uncut
    assert full[arms.C6] == quota  # the limit is what stops it, not a lack of passages
    free = await select(f, dataclasses.replace(arms.BY_ID[arms.C4], ranking=arms.COHERE), ranked, budget=None)
    assert max(Counter(c.collection for c in free.shown).values()) > quota


@pytest.mark.parametrize("arm_id", SIX)
async def test_ten_is_the_focused_search_of_one_collection(arm_id):
    base = frozen_question(CASES[0])
    ranked = build.cohere_ranking(base)
    biggest = Counter(c.collection for c in ranked if c.include).most_common(1)[0][0]
    f = dataclasses.replace(base, quota=10, collections=(biggest,), pool=[c.chunk_id for c in ranked if c.collection == biggest],
                            order=[i for i in base.order if i in {c.chunk_id for c in ranked if c.collection == biggest}])
    a = dataclasses.replace(arms.BY_ID[arm_id], ranking=arms.COHERE)
    s = await select(f, a, build.cohere_ranking(f), budget=None)
    assert 0 < len(s.shown) <= 10
    if a.policy.source_cap:  # production's focused search allows 4 from one work, not 2
        grain = chapter_grain_collections(s.ranked, focused=True)
        assert max(Counter(source_key(c, grain) for c in s.shown).values()) <= 4
    with pytest.raises(SelectionError, match="exactly one collection"):
        await select(dataclasses.replace(base, quota=10), a, ranked, budget=None)


def test_uncut_lists_are_what_the_rules_leave_and_earlier_lists_repeat(home):
    root, _, _, _, before = home
    assert all(p.read_bytes() == b for p, b in before.items())
    old, uncut, cut = (build.sidecars(RunDir.open(r, root)) for r in ("exp006-rehearsal", UNCUT, CUT))
    for c in CASES:
        assert all(cut[c]["shown"][a] == ids for a, ids in old[c]["shown"].items())
        assert uncut[c]["shown"] == uncut[c]["natural"] == {a: cut[c]["natural"][a] for a in SIX}
        assert uncut[c]["matched_count"] == len(uncut[c]["shown"][arms.B])
        # a setup without the guarantee is cut from the end, whoever loses its last card
        n = cut[c]["matched_count"]
        assert all(cut[c]["shown"][a] == cut[c]["natural"][a][:n] for a in (arms.C6, arms.G))


def test_no_passage_is_graded_again_and_the_new_pairs_are_judged_once(home):
    _, (uncut_jobs, _), (cut_jobs, _), _, _ = home
    assert not [j for j in (*uncut_jobs, *cut_jobs) if j.task == "passage"]
    every = [a.arm_id for a in arms.EVERY]
    assert judging.pairs_for(SIX, uncut=True) == [*arms.FINAL_HEAD_TO_HEAD]
    assert judging.pairs_for(every, uncut=False) == [*arms.HEAD_TO_HEAD, *arms.FOLLOW_UP_HEAD_TO_HEAD]
    lists = [(j.case_id, frozenset(i.subject_hash for i in j.items)) for j in (*uncut_jobs, *cut_jobs) if j.task == "set"]
    assert lists and len(lists) == len(set(lists))


def test_the_reports_say_which_length_they_compare(home):
    root, (_, uncut), (_, cut), _, _ = home
    assert (uncut["length"], cut["length"]) == ("natural", "matched")
    assert all(c["exploratory"] for c in uncut["comparisons"])
    assert [c["exploratory"] for c in cut["comparisons"]] == [False] * 9 + [True] * 8
    q = RunDir.open(UNCUT, root).path / "derived" / "final_selection" / "legacy-007.json"
    for s in json.loads(q.read_text("utf-8"))["setups"].values():
        assert s["short_by"] == 0 and s["measures"]["length"] == len(s["shown"])
        assert (s["measures"]["exceptional_retention"] or 0) <= 100


def test_a_factorial_adds_up():
    cells = ("n", "x", "y", "z")
    rows = [{"case_id": str(i), "family": str(i), "setups": {c: {"measures": {"Q": v + i}} for c, v in zip(cells, (1, 3, 6, 20), strict=True)}}
            for i in range(4)]
    f = final_study.factorial(rows, cells, "Q")
    assert (f["first_alone"]["mean"], f["second_alone"]["mean"], f["both"]["mean"]) == (2, 5, 19)
    assert f["interaction"]["mean"] == 19 - 2 - 5


def test_the_study_accounts_for_every_card_that_moves(home):
    root, _, _, study, _ = home
    side = build.sidecars(RunDir.open(UNCUT, root))
    scored = [c for c in CASES if c != "new-019"]
    for c in study["comparisons"]:
        a, b = (Counter(i for case in scored for i in side[case]["shown"][x]) for x in (c["first"], c["second"]))
        assert (c["gained"]["cards"], c["lost"]["cards"]) == ((b - a).total(), (a - b).total())
        # a collection may go only where the second setup has no place for it
        if arms.BY_ID[c["second"]].policy.guarantee and c["first"] == arms.B:
            assert not c["collections_lost"] or arms.BY_ID[c["second"]].ranking != arms.BY_ID[c["first"]].ranking
    assert {c["asks"] for c in study["matched"]["comparisons"]} == {c["asks"] for c in study["comparisons"]}
    assert {a["arm_id"] for a in study["arms"] if a["shippable"]} == set(SIX)


def test_the_study_refuses_a_run_cut_to_length(home):
    with pytest.raises(ArtifactError, match="--final"):
        asyncio.run(final_study.write(CUT, home[0]))


def test_the_page_gets_the_study_and_the_card_titles(home):
    api = TestClient(make_app(home[0]))
    got = api.get(f"/api/runs/{UNCUT}/selection/final-study")
    assert got.status_code == 200 and got.json()["study"]["questions"] == 2
    assert api.get(f"/api/runs/{UNCUT}/selection").json()["final_study"] is True
    assert api.get(f"/api/runs/{CUT}/selection").json()["final_study"] is False
    missing = api.get("/api/runs/exp006-rehearsal/selection/final-study")
    assert missing.status_code == 404 and "final-study --run" in missing.text
