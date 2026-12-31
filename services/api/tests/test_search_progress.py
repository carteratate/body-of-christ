"""Progress reports (`app/rag/progress.py`): what a search tells the animation, and that a
search never depends on it."""
from types import SimpleNamespace

from app.rag import progress
from app.rag.steps.types import RetrievalPath
from tests.test_named_passages import _names, _search
from tests.test_pipeline_persistence import _events, _runner


def _path(family, *ids):
    return RetrievalPath(family, [{"id": i} for i in ids])


def _read(*ids):
    return [SimpleNamespace(chunk_id=i) for i in ids]


def test_each_passage_is_credited_once_so_the_parts_add_up():
    # As retrieval orders them: the sample passages' searches, then the question's.
    paths = [_path("hyde", "a", "b", "c"), _path("hyde", "c", "b", "x"), _path("query", "b", "a")]
    assert progress.found_by(paths, [{"id": "k"}, {"id": "a"}], _read("a", "b", "c", "k")) == [
        {"kind": "question", "count": 1},  # b, first
        {"kind": "imagined", "count": 1},  # a, first
        {"kind": "imagined", "count": 1},  # c, first here and third above; x is not read
        {"kind": "keyword", "count": 1},  # k; a meaning search found a
    ]


def test_a_tie_goes_to_the_question_then_to_the_earlier_sample():
    paths = [_path("hyde", "a", "b"), _path("hyde", "c", "b"), _path("query", "a")]
    assert [x["count"] for x in progress.found_by(paths, [], _read("a", "b"))] == [1, 1, 0, 0]


def test_a_report_that_goes_wrong_is_dropped_and_one_nobody_hears_is_not_worked_out():
    heard = []

    def broken():
        raise KeyError("bible")

    progress.report("found", broken)
    with progress.reporting(heard.append):
        progress.report("found", broken)
        progress.report("named")
    progress.report("named")
    assert heard == [{"kind": "named"}]


async def test_a_search_reports_every_step_and_finds_the_same_passages():
    unheard, _ = await _search(_names(("Romans", "8:1")))
    heard = []
    with progress.reporting(heard.append):
        result, seen = await _search(_names(("Romans", "8:1")))
    assert [c.chunk_id for c in result.chunks] == [c.chunk_id for c in unheard.chunks]

    said = {}
    for one in heard:
        said.setdefault(one["kind"], []).append(one)
    assert set(said) >= {"planned", "keyword", "found", "scored", "named", "pooled", "rated"}
    assert all(len(said[kind]) == 1 for kind in said if kind != "written")
    order = [one["kind"] for one in heard if one["kind"] in ("planned", "found", "scored", "pooled", "rated")]
    assert order == ["planned", "found", "scored", "pooled", "rated"]

    assert said["planned"][0]["samples"] == {"bible": 4, "church-fathers": 1, "summa": 1}
    sent, pooled = said["scored"][0]["sent"], said["pooled"][0]
    for collection, count in sent.items():
        assert count <= sum(x["count"] for x in said["found"][0]["collections"][collection])
    assert pooled["joined"] == len(seen.rated) == 1
    assert pooled["total"] == sum(sent.values()) + pooled["joined"]
    assert len(result.chunks) <= said["rated"][0]["kept"] <= pooled["total"]


async def test_reports_reach_the_page_inside_status_events_which_open_pages_accept():
    async def search(**kwargs):
        progress.report("named")
        progress.report("rated", lambda: {"kept": 3})
        return await _runner(0, outcome="no_candidates", collection_outcomes={})()

    events = await _events(search, user_id=None)
    assert [e for e in events if "progress" in e] == [
        {"type": "status", "phase": "ranking", "progress": {"kind": "named"}},
        {"type": "status", "phase": "ranking", "progress": {"kind": "rated", "kept": 3}},
    ]
    assert {e["type"] for e in events} <= {"status", "done"}
    assert events[-1]["type"] == "done"
