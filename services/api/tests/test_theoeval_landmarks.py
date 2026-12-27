"""Experiment 014's counting, on made-up scores."""

import pytest

from app.config import settings
from app.rag.steps import rerank
from app.rag.steps.types import RankedChunk
from theoeval.landmarks import study


def _q(n: int) -> list[dict]:
    return [{"question": f"q{i}", "expected": [{"wanted": "A 1:1", "why": "", "passages": [{"id": "a"}, {"id": "a2"}]}]} for i in range(n)]


def _s(q: str, today: dict, pro: dict) -> dict:
    return {"question": q, "scores": {"today": today, "pro": pro}}


def test_the_draft_is_thirty_questions_with_every_passage_in_the_library():
    qs = study.questions()
    assert len(qs) == 30 and sum(len(q["expected"]) for q in qs) == 85
    assert all(e["passages"] for q in qs for e in q["expected"])


@pytest.mark.parametrize("scores", [{"a": .9, "b": .02, "c": .0199}, {"a": .01, "b": .005}, {f"p{i}": 1 - i / 100 for i in range(40)}])
def test_what_is_passed_on_is_the_sites_own_rule(scores, monkeypatch):
    from app.rag.pipeline import _PRODUCTION_PIPELINE
    from app.rag.pipelines.registry import PIPELINES

    chunks = [RankedChunk(chunk_id=i, content="", reference="", collection="bible", document_id="d", document_title="", author=None, reranker_score=x, include=True,
                          anchor=None, chapter_key=None, position=0) for i, x in sorted(scores.items(), key=lambda t: -t[1])]
    for cut in study.CUTS.values():  # the site has used both; which one is live does not matter here
        monkeypatch.setattr(settings, "cohere_keep_score_floor", cut)
        site = rerank._llm_pool_from({"bible": chunks}, 5, None, PIPELINES[_PRODUCTION_PIPELINE].rerank)
        assert study.passed_on(scores, cut, 25) == [c.chunk_id for c in site]


def test_either_half_counts_and_a_passage_never_found_is_told_apart():
    got = study.compare(_q(2), [_s("q0", {"a2": .5, "b": .9}, {"a2": .01, "b": .9}), _s("q1", {"b": .9}, {"b": .9})])
    assert got["found"] == 1 and got["10 places"]["today"] == 1 and got["10 places"]["pro"] == 0
    assert got["verdict"] == "keep Rerank 5 Pro"  # one question proves nothing


def test_the_rule_needs_a_lead_luck_would_rarely_give():
    win = [_s(f"q{i}", {"a": .5, "b": .9}, {"a": .01, "b": .9}) for i in range(6)]
    assert study.compare(_q(6), win)["verdict"] == "Rerank 4 Pro for the Bible"
    lose = [_s(f"q{i}", {"a": .1, "b": .9}, {"a": .5, "b": .9}) for i in range(6)]
    assert study.compare(_q(6), lose)["verdict"] == "keep Rerank 5 Pro"
