"""The question page's funnel (theoeval/funnel.py): every passage found is accounted for at
every part, per collection, and nothing is given a reason the run did not record."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from theoeval import corpus_counts, funnel
from theoeval.citation_synthetic import run_citation_synthetic
from theoeval.fastlane import run_fastlane
from theoeval.readapi import make_app
from theoeval.records import StageEvent
from theoeval.sample import run_sample
from theoeval.synthetic import run_synthetic


def ev(pid: str, stage: str, seq: int, decision: str = "kept", **kw) -> StageEvent:
    if decision in ("kept", "added"):
        kw.setdefault("output_rank", 1)
    if decision == "added":
        kw.setdefault("reason", "guaranteed")
    if decision == "dropped":
        kw.setdefault("reason", "beyond_seats")
    return StageEvent(attempt_id="a", stage=stage, stage_seq=seq, stage_id=f"{stage}#{seq}", passage_id=pid,
                      decision=decision, **kw)


def path(pid: str, label: str, rank: int = 1) -> StageEvent:
    fam = label.split("_")[0]
    return ev(pid, f"retrieve:{fam}", 0, path=fam, path_label=label, output_rank=rank)


@pytest.fixture(scope="module")
def client(tmp_path_factory):
    home = tmp_path_factory.mktemp("funnel")
    run_sample(home=home, run_id="prayer")
    run_synthetic(home=home, run_id="syn", n_cases=5, seed=0)
    run_fastlane("prayer", home=home, run_id="fast")
    run_citation_synthetic(home=home, run_id="cites", n_cases=4, seed=0)
    return TestClient(make_app(home))


def _cases(client: TestClient, run: str):
    for c in client.get(f"/api/runs/{run}/overview").json()["cases"]:
        yield client.get(f"/api/runs/{run}/cases/{c['case_id']}").json()


def test_the_paths_merge_and_the_ai_pick_owns_its_refusals():
    events = [path("p", "query"), path("p", "fts"), path("q", "hyde"), path("r", "hyde", 2),
              *(ev(x, "fuse", 1) for x in "pqr"), *(ev(x, "cohere", 2) for x in "pqr"),
              ev("p", "seat_trim", 3), ev("q", "seat_trim", 3), ev("r", "seat_trim", 3, "dropped", input_rank=3),
              ev("p", "listwise", 4), ev("q", "listwise", 4),
              ev("p", "dedup", 5), ev("q", "dedup", 5, "dropped", reason="below_include_floor"),
              ev("p", "display", 6)]
    f = funnel.build(events)
    assert [p.key for p in f.paths] == ["path:query", "path:fts", "path:hyde"]
    assert f.found_by["p"] == ["path:query", "path:fts"]
    assert [(p.key, p.came_in, len(p.out)) for p in f.parts] == [
        ("merge", 3, 3), ("cohere", 3, 2), ("ai", 2, 1), ("shown", 1, 1)]
    assert funnel.reasons(f.parts[1]) == [
        {"stage": "seat_trim", "decision": "dropped", "reason": "beyond_seats", "count": 1}]
    assert funnel.reasons(f.parts[2])[0]["reason"] == "below_include_floor"


def test_a_cut_passage_a_later_stage_adds_back_is_counted_as_added():
    events = [path("p", "query"), ev("p", "fuse", 1), ev("p", "cohere", 2),
              ev("p", "seat_trim", 3, "dropped"), ev("p", "collection_guarantee", 4, "added"), ev("p", "display", 5)]
    f = funnel.build(events)
    limits = next(p for p in f.parts if p.key == "limits")
    assert (limits.came_in, limits.rows[0].status, limits.rows[0].reason) == (0, "added", "guaranteed")
    assert len(f.parts[-1].out) == 1


def test_a_passage_that_vanishes_is_unrecorded_not_explained():
    f = funnel.build([path("p", "query"), path("q", "query", 2), ev("p", "fuse", 1), ev("q", "fuse", 1),
                      ev("p", "display", 2)])
    assert funnel.reasons(f.parts[-1]) == [
        {"stage": None, "decision": "unrecorded", "reason": None, "count": 1}]


def test_a_setup_without_cohere_names_the_cut_for_what_it_is():
    f = funnel.build([path("p", "query"), ev("p", "fuse", 1), ev("p", "seat_trim", 2), ev("p", "listwise", 3)])
    assert [p.key for p in f.parts] == ["merge", "seats", "ai"]


@pytest.mark.parametrize("run", ["prayer", "syn", "fast", "cites"])
def test_every_funnel_adds_up_and_ends_at_the_cards_shown(client, run):
    seen = 0
    for case in _cases(client, run):
        for arm in case["arms"]:
            whole, per = arm["funnel"]["all"], arm["funnel"]["collections"]
            if not whole["parts"]:
                continue
            seen += 1
            for f in [whole, *per]:
                previous = None
                for p in f["parts"]:
                    assert p["came_in"] + p["added"] - p["cut"] == p["out"]
                    assert sum(p["out_grades"].values()) == p["out"]
                    assert sum(r["count"] for r in p["reasons"]) == p["cut"]
                    assert previous is None or p["came_in"] == previous
                    previous = p["out"]
            # The collections add up to the whole, part by part and path by path.
            for kind in ("parts", "paths"):
                for i, p in enumerate(whole[kind]):
                    assert sum(c[kind][i]["out"] for c in per) == p["out"]
            if whole["parts"][-1]["key"] == "shown":
                assert whole["parts"][-1]["out"] == len(arm["displayed"])
            assert not any(r["decision"] == "unrecorded" for p in whole["parts"] for r in p["reasons"]), arm["arm_id"]
    assert seen


def test_a_parts_passages_match_its_counts_and_say_what_became_of_them(client):
    case = next(_cases(client, "prayer"))
    arm = next(a for a in case["arms"] if a["arm_id"] == "a111")
    base = f"/api/runs/prayer/attempts/{arm['attempt_id']}/funnel"
    fathers = next(c for c in arm["funnel"]["collections"] if c["collection"] == "church-fathers")
    for p in [*fathers["paths"], *fathers["parts"]]:
        d = client.get(f"{base}/{p['key']}", params={"collection": "church-fathers"}).json()
        assert (d["came_in"], d["out"], d["cut"], d["reasons"]) == (p["came_in"], p["out"], p["cut"], p["reasons"])
        assert {r["collection"] for r in d["passages"]} == {"church-fathers"}
    short = client.get(f"{base}/shortlist", params={"collection": "church-fathers"}).json()
    lost = next(r for r in short["passages"] if r["grade"] == 4 and r["status"] == "cut")
    assert "Sermon on the Mount" in lost["reference"]
    assert (lost["lost_at"], lost["shown_as"]) == ("collection_trim", None)
    assert lost["found_by"] and lost["reason"]
    assert any(c["stage"] == "cohere" for c in client.get(f"{base}/cohere").json()["calls"])
    assert client.get(f"{base}/nothing").status_code == 404


def test_the_corpus_count_covers_what_a_fresh_visitor_searches():
    import json

    counts = corpus_counts.load()
    fresh = json.loads((corpus_counts.PATH.parent / "fresh_visitor.json").read_text())
    assert set(fresh["collections"]) <= set(counts["counts"])
    assert all(n > 0 for n in counts["counts"].values())
