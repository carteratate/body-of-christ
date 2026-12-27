"""Experiment 012 (theoeval/rerankers): the requests, the two ways of choosing, both rules, and the buying."""

from __future__ import annotations

import asyncio
import dataclasses
import json
from decimal import Decimal
from unittest import mock

import httpx
import pytest

from app.rag.pipeline import _PRODUCTION_PIPELINE
from app.rag.pipelines.registry import PIPELINES
from theoeval.final_selection.freeze import write
from theoeval.final_selection.rehearsal import frozen_question
from theoeval.model_comparison.answers import Store
from theoeval.policy import PolicyRefused
from theoeval.rerankers import EXPERIMENT, lists, rehearsal, study
from theoeval.rerankers.providers import ALL, FAST, NEW, PRO, TODAY, VOYAGE, Call, body, cost, read, worst_case
from theoeval.suites.partitions import holdout_ids
from theoeval.suites.suite import load_suite

pytestmark = pytest.mark.usefixtures("offline", "no_fsync")
IDS = sorted(load_suite("fresh-30").case_ids)


# --- requests and answers ---------------------------------------------------------------------


def test_today_is_asked_exactly_as_production_asks():
    from app.config import settings
    from app.rag.steps.rerank_cohere import COHERE_RERANK_MODEL

    assert body(TODAY, "q", ["a", "b"]) == {"model": COHERE_RERANK_MODEL, "query": "q", "documents": ["a", "b"], "top_n": 2,
                                            "max_tokens_per_doc": settings.cohere_max_tokens_per_doc}
    assert "relevant_spans" not in body(PRO, "q", ["a"])  # Context Focus stays off
    assert body(FAST, "q", ["a"])["max_tokens_per_doc"] == 4096


def test_voyage_is_refused_a_passage_it_would_not_cut_where_cohere_does():
    assert body(VOYAGE, "q", ["a" * 5_000])["model"] == "rerank-3"
    with pytest.raises(PolicyRefused, match="4096"):
        body(VOYAGE, "q", ["a" * 13_000])


def test_scores_come_back_in_the_order_the_passages_were_sent():
    cohere = {"results": [{"index": 1, "relevance_score": 0.9}, {"index": 0, "relevance_score": 0.2}], "meta": {"billed_units": {"search_units": 1}}}
    assert read(TODAY, cohere, 2)[:3] == ([0.2, 0.9], 1, None)
    voyage = {"data": [{"index": 1, "relevance_score": 0.9}, {"index": 0, "relevance_score": 0.2}], "usage": {"total_tokens": 7}}
    assert read(VOYAGE, voyage, 2)[:3] == ([0.2, 0.9], None, 7)
    with pytest.raises(ValueError, match="1 of 3"):
        read(TODAY, {"results": [{"index": 0, "relevance_score": 1}]}, 3)


def test_cost_is_the_providers_own_count_and_never_guessed():
    assert cost(TODAY, Call("bible", units=2)) == Decimal("0.0050")
    assert cost(PRO, Call("bible", tokens=1_000_000)) == Decimal("0.05")
    assert cost(FAST, Call("bible", units=1)) is None  # billed by the token: a unit count says nothing
    assert worst_case(PRO, "q", {"bible": ["é" * 1000]}) > Decimal(2000 * 0.05) / 1_000_000


# --- choosing ---------------------------------------------------------------------------------

SCORES = {"bible": [("b1", 0.9), ("b2", 0.8), ("b3", 0.7)], "summa": [("s1", 0.85), ("s2", 0.1)], "church-law": [("c1", 0.05)]}


def test_by_collection_keeps_todays_places():
    assert study.by_collection(SCORES, {"bible": 1, "summa": 2, "church-law": 1}) == ["b1", "s1", "s2", "c1"]


def test_best_overall_always_passes_on_each_collections_best():
    assert study.best_overall(SCORES, 5) == ["b1", "s1", "b2", "b3", "c1"]
    assert set(study.best_overall(SCORES, 3)) == {"b1", "s1", "c1"}


def test_part_2_passes_on_by_a_rule_the_site_could_ship():
    assert lists.SEATS == PIPELINES[_PRODUCTION_PIPELINE].rerank.terminal_seats
    many = {c: [(f"{c}{n}", 1 - n / 100) for n in range(40)] for c in "abcdefghi"}
    assert len(lists.passed_on(many, 9, study.OVERALL)) == 83 and len(lists.passed_on(many, 9, study.BY_COLLECTION)) == 90
    assert len(lists.passed_on({"a": many["a"]}, 1, study.OVERALL)) == 22 and len(lists.passed_on({"a": many["a"]}, 1, study.BY_COLLECTION)) == 25


# --- the rule for going on --------------------------------------------------------------------


def _row(exceptional, low, low_good, usd=0.014, seconds=1.0):
    return {"exceptional": exceptional, "range": [low, low + 1], "range_good": [low_good, low_good + 2], "usd": usd, "seconds": seconds}


def test_the_best_goes_on_or_a_cheaper_one_close_to_it():
    rows = {"pro, best overall": _row(9.0, 0.2, 0), "fast, best overall": _row(8.75, 0.1, 0, usd=0.006), "voyage, by collection": _row(8.9, -0.1, 0)}
    assert study.choose_setup(rows, 0.0225, 1.0)["setup"] == "fast, best overall"
    rows["fast, best overall"] = _row(8.6, 0.1, 0, usd=0.006)
    assert study.choose_setup(rows, 0.0225, 1.0)["setup"] == "pro, best overall"


def test_one_price_goes_to_the_way_that_passes_on_more():
    rows = {"pro, best overall": _row(8.8, 0.2, 0), "pro, by collection": _row(9.0, 0.2, 0)}
    assert study.choose_setup(rows, 0.0225, 1.0)["setup"] == "pro, by collection"


def test_with_none_better_the_cheapest_level_one_goes_on_if_it_saves_something():
    rows = {"pro, best overall": _row(8.2, -0.5, -1.5), "fast, best overall": _row(8.0, -0.51, 0, usd=0.006)}
    got = study.choose_setup(rows, 0.0225, 1.0)
    assert (got["why"], got["setup"]) == ("level", "pro, best overall")
    rows["pro, best overall"] |= {"usd": 0.03}
    assert not study.choose_setup(rows, 0.0225, 1.0)["go_on"]
    rows["pro, best overall"] |= {"seconds": 0.5}
    assert study.choose_setup(rows, 0.0225, 1.0)["go_on"]
    assert not study.choose_setup({"pro, best overall": _row(8.2, -0.4, -1.6)}, 0.0225, 1.0)["go_on"]


# --- the rule for switching -------------------------------------------------------------------

FAMILY = {c: c for c in IDS}


def _decide(wide, narrow, points=0.0, cheaper=True):
    results = {**dict(zip(IDS, wide, strict=False)), **{f"{c}.narrow": r for c, r in zip(IDS, narrow, strict=False)}}
    return lists.decide(results, {c: points + (n % 3 - 1) / 10 for n, c in enumerate(IDS)}, cheaper, False, FAMILY)["verdict"]


def test_a_clear_win_switches_for_quality():
    assert _decide(["new"] * 20 + ["today"] * 4, ["new", "today"]) == "switch for quality"
    assert _decide(["new"] * 20 + ["today"] * 4, ["today", "today", "new"]) == "keep Rerank 4 Pro"
    assert _decide(["new"] * 20 + ["today"] * 4, ["new"], points=-1.0) == "keep Rerank 4 Pro"


def test_level_lists_are_carters_decision_only_if_something_is_saved():
    level = ["new"] * 6 + ["today"] * 5 + ["tie"] * 9
    assert _decide(level, ["depends_on_order"]) == "Carter's decision, for cost or speed"
    assert _decide(level, ["same_list"], cheaper=False) == "keep Rerank 4 Pro"
    assert _decide(["today"] * 6 + ["new"] * 5, ["tie"]) == "keep Rerank 4 Pro"


# --- buying -----------------------------------------------------------------------------------


@pytest.fixture
def two(tmp_path):
    for c in IDS[:2]:
        write(frozen_question(c), tmp_path, experiment=study.CANDIDATES)
    with mock.patch.object(study, "stored_retrieval", rehearsal.before_the_cut):
        yield tmp_path, [study.load(c, tmp_path) for c in IDS[:2]]


def _buy(home, wanted, web, cap="5", **kw):
    return asyncio.run(study.buy(wanted, web, cap_usd=Decimal(cap), authorized_by="test", home=home, sleep=kw.pop("sleep", rehearsal.no_wait), **kw))


def test_a_rate_limit_leaves_voyage_for_later_and_everything_else_goes_on(two):
    home, searches = two
    got = _buy(home, [(s, r) for s in searches for r in (VOYAGE, PRO)], rehearsal.client(rehearsal.Providers(voyage_limited=True)))
    assert got.limited == {"voyage"} and got.searches == 2 and got.stopped is None
    assert all(study.saved(s, VOYAGE, home) is None and study.saved(s, PRO, home) for s in searches)
    assert study.rerankers_scored(home, IDS[:2]) == [PRO]
    assert _buy(home, [(s, VOYAGE) for s in searches], rehearsal.client(rehearsal.Providers())).searches == 2


def test_waiting_between_voyages_searches_is_not_its_time(two):
    home, searches = two
    waits = []

    async def sleep(s):
        waits.append(s)

    _buy(home, [(s, VOYAGE) for s in searches], rehearsal.client(rehearsal.Providers()), sleep=sleep)
    assert waits and max(waits) > 9 and all(study.saved(s, VOYAGE, home).seconds < 5 for s in searches)


def test_nothing_is_asked_that_the_cap_could_not_cover(two):
    home, searches = two
    providers = rehearsal.Providers()
    got = _buy(home, [(searches[0], PRO)], rehearsal.client(providers), cap="0.0001")
    assert got.stopped and not providers.asked and Store(EXPERIMENT, home).spent() == 0
    with pytest.raises(PolicyRefused, match="may spend"):
        _buy(home, [], rehearsal.client(providers), cap="5.01")


def test_an_answer_that_hides_its_price_stops_the_buying_and_counts_at_its_worst(two):
    home, searches = two

    def silent(request):
        docs = json.loads(request.content)["documents"]
        return httpx.Response(200, json={"results": [{"index": i, "relevance_score": 0.5} for i in range(len(docs))], "meta": {}})

    got = _buy(home, [(s, PRO) for s in searches], rehearsal.client(silent))
    assert "did not say what it billed" in got.stopped and got.searches == 1
    assert Store(EXPERIMENT, home).spent() == worst_case(PRO, searches[0].question, searches[0].documents(PRO))


def test_today_reads_only_what_production_sends(two):
    _, (s, _) = two
    assert sum(map(len, s.documents(PRO).values())) == sum(map(len, s.documents(TODAY).values())) + 9 * rehearsal.UNREAD
    assert {i for v in s.ids(TODAY).values() for i in v} == s.sent_today


def test_the_seeds_and_the_order_of_asking():
    assert len(study.again()) == 10 and set(study.again()) <= set(IDS)
    asked = study.order(IDS, NEW, study.again())
    assert len(asked) == 100 and len(set((k, r.name) for k, r in asked)) == 100
    first = [r.name for n, (k, r) in enumerate(asked) if n == 0 or asked[n - 1][0] != k]
    assert set(first) == set(ALL)
    assert len(study.fewer(20)) == 20
    with pytest.raises(PolicyRefused):
        study.fewer(19)
    assert not set(IDS) & holdout_ids()


# --- the whole of it --------------------------------------------------------------------------


def test_both_parts_from_the_searches_to_the_rules(tmp_path):
    one = asyncio.run(rehearsal.rehearse(tmp_path, IDS[:4]))
    assert set(one["setups"]) == {study.setup(r, w) for r in NEW for w in study.WAYS} and one["limited"] == set()
    assert one["check"]["n"] == one["check"]["same"] == study.CHECKED  # the stand-in judge never changes its mind
    assert sum(c["places"] for c in one["collections"]["pro, best overall"].values()) == sum(c["places"] for c in one["collections"]["today"].values())
    assert one["took"]["today"]["units"] == 9 and one["took"]["pro"]["usd"] > one["took"]["fast"]["usd"] > 0
    two = asyncio.run(rehearsal.rehearse_part_2(tmp_path, PRO, study.OVERALL))
    assert len(two["searches"]) == 8 and two["rule"]["verdict"] and set(two["time"]) == {"1", "3", "9"}
    assert two["searches"]["legacy-028.narrow"]["passed_on"]["new"] == 7
    fell = [x["fell_back"]["new"] for x in two["searches"].values() if x["fell_back"]["new"]]
    assert fell == ["a passage is listed twice"]


def test_a_passage_keeps_one_version_when_the_library_changed_between_searches():

    from app.rag.steps.types import RankedChunk
    from theoeval.rerankers import lists

    def chunk(author, include):
        return RankedChunk("p", "words", "ref", "church-fathers", "d", "Letters", author, 1.0, include)

    @dataclasses.dataclass
    class F:
        case_id: str
        scored: list
        summa: list = dataclasses.field(default_factory=list)

    a, b = chunk("Theodoret", False), chunk("Athanasius", True)
    ready = {"a": ({"cohere": [a], "today": [a], "new": [a]}, {}), "b": ({"cohere": [b], "today": [b], "new": [b]}, {})}
    got = lists.one_version([F("a", [dataclasses.asdict(a)]), F("b", [dataclasses.asdict(b)])], ready)
    assert {f.scored[0]["author"] for f in got} == {"Athanasius"}  # the search that shows it
    assert {c.author for ranked, _ in ready.values() for cs in ranked.values() for c in cs} == {"Athanasius"}
    assert [ready[k][0]["new"][0].include for k in "ab"] == [False, True]  # lists untouched


def test_no_setup_is_named_with_words_a_passage_may_hold():
    from theoeval.judge.anonymity import assert_no_leaks
    from theoeval.rerankers import lists

    assert_no_leaks("The New Testament is new today.", lists.ARMS.values())
