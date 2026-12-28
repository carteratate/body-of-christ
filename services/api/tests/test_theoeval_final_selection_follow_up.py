"""The study after the 30 were read: setup C5, other weights, and what the lists are made of.
Offline, on the rehearsal's invented passages."""

from __future__ import annotations

import asyncio
import json
from collections import Counter

import pytest
from fastapi.testclient import TestClient

from theoeval.bootstrap import BOOTSTRAP_ITERATIONS, paired_bootstrap
from theoeval.final_selection import analysis, arms, build, follow_up, freeze, judging, weights
from theoeval.final_selection.rehearsal import judge_and_score, rehearse
from theoeval.readapi import make_app

CASES = ["legacy-007", "legacy-019", "new-019"]
RUN = "exp006-rehearsal-c5"


@pytest.fixture(scope="module")
def home(tmp_path_factory):
    """A finished stage, then the same questions again with C5 beside the eight setups."""
    home = tmp_path_factory.mktemp("exp006-c5")
    asyncio.run(rehearse(home, CASES))

    async def again():
        rd = await build.build_run(RUN, "smoke-5", [freeze.read(c, home) for c in CASES], home=home, arms=arms.WITH_FOLLOW_UP)
        planned = Counter(j.task for j in judge_and_score(rd, home).run.iter(judging.JudgeJob))
        await analysis.write(RUN, home)
        return planned, await follow_up.write(RUN, home)

    before = {p: p.read_bytes() for p in (home / "runs" / "exp006-rehearsal").rglob("*") if p.is_file()}
    planned, study = asyncio.run(again())
    return home, planned, study, before


# --- weights -----------------------------------------------------------------------------------


def row(case, parts, preferences=None):
    return {"case_id": case, "question": case, "family": case, "parts": parts, "preferences": preferences or {}}


def flat(v, **other):
    return {p: other.get(p, v) for p in weights.PARTS}


def test_original_weights_give_back_the_official_report(home):
    root, _, study, _ = home
    report = json.loads((root / "runs" / RUN / "derived" / "final_selection" / "report.json").read_text("utf-8"))
    v = study["weights"]["profiles"]["original"]
    assert v["official"] and not v["winner_changes"]
    for s in v["setups"]:
        assert s["score"] == pytest.approx(report["averages"][s["arm_id"]]["Q"]["mean"])
        assert sum(s["points"].values()) == pytest.approx(s["score"])
    for mine, official in zip(v["comparisons"], report["comparisons"], strict=True):
        assert mine["mean"] == pytest.approx(official["measures"]["Q"]["mean"])
        assert mine["interval"] == pytest.approx(official["measures"]["Q"]["interval"])
        assert mine["strict_interval"] == pytest.approx(official["strict_interval"])


@pytest.mark.parametrize("families", [{}, {"a": "x", "b": "x"}])
def test_the_quick_range_is_the_official_one(families):
    diffs = {"a": 4.0, "b": -1.0, "c": 2.5, "d": 0.1, "e": 7.0}
    family = {c: families.get(c, c) for c in diffs}
    got = weights.paired(diffs, family, (0.95, 0.99))
    for level, r in zip((0.95, 0.99), got["ranges"], strict=True):
        want = paired_bootstrap(dict.fromkeys(diffs, 0.0), diffs, families=family, iterations=BOOTSTRAP_ITERATIONS, level=level)
        assert r == pytest.approx(want.interval) and (got["wins"], got["ties"], got["losses"]) == (want.wins, want.ties, want.losses)


def test_weights_are_scaled_to_the_whole_and_nonsense_is_refused():
    assert weights.normalised({"R": 30, "Y": 25, "P": 20, "C": 15, "H": 10}) == pytest.approx(weights.PRESETS["original"]["weights"])
    for bad in (dict.fromkeys(weights.PARTS, 0), {**dict.fromkeys(weights.PARTS, 1), "R": -1},
                {**dict.fromkeys(weights.PARTS, 1), "R": float("nan")}, {"R": 1}, dict.fromkeys(weights.PARTS, 1e308)):
        with pytest.raises(ValueError):
            weights.normalised(bad)


def test_a_range_follows_the_weights():
    data = [row(str(i), {arms.B: flat(50), arms.C4: flat(50, P=50 + i, H=50 - 25 * (i % 2))}) for i in range(12)]
    a, b = (weights.view(data, [arms.B, arms.C4], w)["comparisons"][0] for w in (flat(0, P=1), flat(0, H=1)))
    assert a["mean"] > 0 > b["mean"] and a["interval"] != b["interval"]


def test_a_question_lacking_one_setups_grades_leaves_every_average():
    data = [row("a", {arms.B: flat(40), arms.C4: flat(60)}), row("b", {arms.B: flat(90)})]
    v = weights.view(data, [arms.B, arms.C4], flat(1))
    assert v["questions"] == 1 and {s["arm_id"]: s["score"] for s in v["setups"]} == pytest.approx({arms.B: 40, arms.C4: 60})


def test_agreement_keeps_ties_and_order_apart():
    pair = f"{arms.B}>{arms.C4}"
    lists = {arms.B: flat(50), arms.C4: flat(60)}
    data = [row(str(i), lists, {pair: r}) for i, r in enumerate((arms.C4, arms.B, "tie", "depends_on_order"))]
    got = weights.agreement([*data, row("level", {arms.B: flat(50), arms.C4: flat(50.2)}, {pair: arms.C4})], flat(0.2))[pair]
    assert {k: v for k, v in got.items() if v} == {"same": 1, "opposite": 1, "judge_tie": 1, "depends_on_order": 1, "score_level": 1}


def test_the_page_can_ask_for_any_weights_and_changes_nothing(home):
    root = home[0]
    files = {p: p.read_bytes() for p in (root / "runs" / RUN).rglob("*") if p.is_file()}
    api = TestClient(make_app(root))
    url = f"/api/runs/{RUN}/selection/weights"
    official, other = api.get(url).json(), api.get(url, params={"R": 0, "Y": 0, "P": 0, "C": 0, "H": 5}).json()
    assert official["view"]["official"] and not other["view"]["official"] and other["view"]["weights"]["H"] == 1
    assert api.get(url, params={k: 0 for k in weights.PARTS}).status_code == 422
    assert api.get(url, params={"R": "much"}).status_code == 422
    assert api.get(f"/api/runs/{RUN}/selection/follow-up").json()["study"]["guarantee"]
    assert api.get(f"/api/runs/{RUN}/selection").json()["follow_up"] is True
    assert api.get("/api/runs/exp006-rehearsal/selection").json()["follow_up"] is False
    missing = api.get("/api/runs/exp006-rehearsal/selection/follow-up")
    assert missing.status_code == 404 and "follow-up --run" in missing.text
    assert all(p.read_bytes() == b for p, b in files.items())


# --- what the lists are made of ---------------------------------------------------------------


def test_a_named_work_is_traced_to_where_it_was_lost(home):
    rows = {(r["case_id"], r["asks"]): r for r in home[2]["fulfilment"]}
    missing = rows[("new-019", "C. S. Lewis's The Problem of Pain")]
    assert missing["stage"] == "not_found" and not any(missing["shown"].values())
