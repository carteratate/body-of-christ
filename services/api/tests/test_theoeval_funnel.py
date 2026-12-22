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
    assert (lost["lost"]["part"], lost["shown_as"]) == ("shortlist", None)
    assert lost["found_by"] and lost["reason"]
    assert any(c["stage"] == "cohere" for c in client.get(f"{base}/cohere").json()["calls"])
    assert client.get(f"{base}/nothing").status_code == 404


def test_the_corpus_count_covers_what_a_fresh_visitor_searches():
    import json

    counts = corpus_counts.load()
    fresh = json.loads((corpus_counts.PATH.parent / "fresh_visitor.json").read_text())
    assert set(fresh["collections"]) <= set(counts["counts"])
    assert all(n > 0 for n in counts["counts"].values())


# --- what the real runner records ---------------------------------------------------------------


@pytest.mark.parametrize("arm", ["cite_rrf", "cite_cohere_expand", "cite_cohere_sub", "cite_seats_expand",
                                 "cite_seats_sub", "cite_alone_both", "cite_alone_none"])
async def test_a_citation_arm_adds_up_through_the_real_runner(arm):
    from app.rag.pipelines.registry import citation_arm
    from tests.test_theoeval_citation_arms import run
    from theoeval.trace_adapter import stage_events

    result, _, trace, _ = await run(citation_arm(arm))
    f = funnel.build(stage_events(trace, "a"), degradations=result.degradations)
    assert not any(r["decision"] == "unrecorded" for p in f.parts for r in funnel.reasons(p))
    before = None
    for p in f.parts:
        assert before is None or p.came_in == before
        before = len(p.out)
    assert sorted(f.parts[-1].out) == sorted(c.chunk_id for c in result.chunks)


def test_a_failed_search_keeps_its_lane_and_harmless_notes_are_not_failures():
    d = ["retrieve_vector:summa/query:TimeoutError", "retrieve_fts:bible:pool_unavailable",
         "rerank_cohere:summa:billing_metadata_missing", "rerank_listwise:provider_call_failed"]
    assert funnel.problems(d) == [{"part": "path:query", "collections": ["summa"]},
                                  {"part": "path:fts", "collections": ["bible"]},
                                  {"part": "ai", "collections": None}]
    f = funnel.build([path("p", "hyde"), ev("p", "fuse", 1)], degradations=d)
    assert [(p.key, len(p.out)) for p in f.paths] == [("path:query", 0), ("path:fts", 0), ("path:hyde", 1)]


@pytest.mark.parametrize("stages,degraded,reason", [
    (["listwise"], [], "below_include_floor"), ([], [], "below_score_floor"),
    (["listwise"], ["rerank_listwise:provider_call_failed"], "below_score_floor")])
def test_a_score_floor_is_never_called_the_ais_choice(stages, degraded, reason):
    events = [path("p", "query"), ev("p", "fuse", 1), *(ev("p", s, 2) for s in stages),
              ev("p", "dedup", 3, "dropped", reason="below_include_floor")]
    f = funnel.build(events, degradations=degraded)
    part, row = funnel.fates(f)["p"]
    assert (part, row.reason) == ("ai" if stages else "limits", reason)


def test_passages_the_merge_cut_in_a_live_run_are_shown_without_a_record(tmp_path):
    """A live run saves the passages the merge passed on; the rest are only named by events."""
    import dataclasses

    from tests.test_theoeval_live import make_plan, run, script
    from theoeval.ports import FakePassage

    s = script()
    for n in range(150):
        p = FakePassage(f"bible-x{n}", "bible", "doc-bible", "Work bible", f"text x{n}", position=100 + n,
                        chapter_key=f"bible.x{n}")
        s.passages[p.chunk_id] = p
    many = [f"bible-x{n}" for n in range(150)]
    s = dataclasses.replace(s, vector={**s.vector, ("bible", "query"): many[:50], ("bible", "hyde"): many[50:100]},
                            fts={**s.fts, "bible": many[100:]})
    home = tmp_path / "home"
    run(make_plan(1), home, ports_script=s)
    c = TestClient(make_app(home))
    case = next(_cases(c, "live-test"))
    arm = next(a for a in case["arms"] if a["arm_id"] == "f111")  # three searches: more finds than the merge keeps
    merge = next(p for p in arm["funnel"]["all"]["parts"] if p["key"] == "merge")
    assert merge["cut"] > 0
    base = f"/api/runs/live-test/attempts/{arm['attempt_id']}"
    rows = c.get(f"{base}/funnel/merge", params={"collection": "bible"}).json()["passages"]
    cut = next(r for r in rows if r["status"] == "cut" and not r["recorded"])
    assert (cut["recorded"], cut["collection"], cut["lost"]["part"]) == (False, "bible", "merge")
    trace = c.get(f"{base}/passages/{cut['passage_id']}").json()
    assert trace["events"] and trace["passage"]["text"] is None and "saved no title" in trace["passage"]["text_withheld"]
    assert any(x["passage_id"] == cut["passage_id"] and x["reference"] is None for x in arm["lost"])
    assert c.get(f"{base}/passages/nobody").status_code == 404
