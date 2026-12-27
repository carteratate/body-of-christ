"""Tests for the evaluate endpoint models and helpers."""
from datetime import timedelta
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi import HTTPException
from pydantic import ValidationError

from app.models.evaluate import EvaluateRequest


def test_evaluate_request_valid():
    req = EvaluateRequest(query="What is the Eucharist?")
    assert req.query == "What is the Eucharist?"


def test_evaluate_request_rejects_empty():
    with pytest.raises(ValidationError):
        EvaluateRequest(query="")


def test_evaluate_request_rejects_too_long():
    with pytest.raises(ValidationError):
        EvaluateRequest(query="x" * 501)


from app.routes.evaluate import _extract_scores


def test_extract_scores_from_clean_json():
    text = '[{"collection":"bible","score":0.9,"explanation":"test"}]'
    result = _extract_scores(text)
    assert len(result) == 1
    assert result[0].collection == "bible"


def test_extract_scores_from_markdown_fenced():
    text = '```json\n[{"collection":"bible","score":0.9,"explanation":"test"}]\n```'
    result = _extract_scores(text)
    assert len(result) == 1


def test_extract_scores_raises_on_no_array():
    with pytest.raises(ValueError, match="No JSON array"):
        _extract_scores("No valid JSON here")


@pytest.mark.parametrize("answer", [
    '[{"collection": "bible", "score": null}]',
    '["bible"]',
    '[{"collection": "bible", "score": NaN}]',
], ids=["null", "bare-string", "nan"])
async def test_a_malformed_score_is_a_failed_evaluation(monkeypatch, answer):
    from app.models.auth import AuthUser
    from app.routes import evaluate

    client = MagicMock()
    client.messages.create = AsyncMock(return_value=MagicMock(content=[MagicMock(text=answer)]))
    monkeypatch.setattr(evaluate._rerank_mod, "_client", client)
    monkeypatch.setattr(evaluate, "_check_evaluate_rate_limit", AsyncMock(return_value=1))

    with pytest.raises(HTTPException) as caught:
        await evaluate.evaluate_collections(EvaluateRequest(query="grace"), AuthUser(user_id="u"))
    assert caught.value.detail == "Evaluation failed. Please try again."


def test_the_prompt_names_the_song_of_songs_by_both_titles():
    """1.4a renames the book "Song of Songs" at the Phase 4 apply, after this deploys (C-24)."""
    from app.routes.evaluate import _EVALUATE_SYSTEM

    assert "Song of Songs (Song of Solomon)" in _EVALUATE_SYSTEM


def test_the_prompt_covers_what_the_corpus_added():
    from app.routes.evaluate import _EVALUATE_SYSTEM

    for title in ("Compendium", "Roman Catechism", "Traditionis Custodes", "Vos Estis Lux Mundi",
                  "Teresa of Avila", "John Chrysostom", "Redemptionis Sacramentum"):
        assert title in _EVALUATE_SYSTEM


async def test_explanations_stop_at_the_daily_limit(monkeypatch):
    from app.models.auth import AuthUser
    from app.models.evaluate import CollectionScore, ExplainRequest
    from app.routes import evaluate

    monkeypatch.setattr(evaluate._rerank_mod, "_client", object())
    monkeypatch.setattr(evaluate, "_explain_counts", {})
    monkeypatch.setattr(evaluate, "_explain_day", None)
    body = ExplainRequest(query="grace", scores=[CollectionScore(collection="bible", score=1)])
    user, other = AuthUser(user_id="u1"), AuthUser(user_id="u2")

    for _ in range(evaluate._DAILY_EVALUATE_LIMIT):
        await evaluate.explain_collections(body, user)
    with pytest.raises(HTTPException) as refused:
        await evaluate.explain_collections(body, user)
    assert refused.value.status_code == 429
    assert int(refused.value.headers["Retry-After"]) > 0

    await evaluate.explain_collections(body, other)  # counted per user
    evaluate._explain_day -= timedelta(days=1)
    await evaluate.explain_collections(body, user)  # and per day
