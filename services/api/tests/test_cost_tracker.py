import pytest
from app.rag.steps.cost_tracker import CostTracker, pricing_snapshot


def test_record_anthropic_accumulates_cost():
    t = CostTracker()
    # claude-haiku-4-5: $1.00/MTok in, $5.00/MTok out
    t.record("rerank", "claude-haiku-4-5", input_tokens=1000, output_tokens=500)
    breakdown = t.breakdown()
    assert "rerank" in breakdown
    assert abs(breakdown["rerank"] - (1000 * 1.00 / 1_000_000 + 500 * 5.00 / 1_000_000)) < 1e-9


def test_record_cohere_accumulates_cost():
    t = CostTracker()
    # Cohere Rerank v4.0 Pro: $2.50/1K searches = $0.0025 per API call
    t.record_cohere("rerank_cohere")
    breakdown = t.breakdown()
    assert abs(breakdown["rerank_cohere"] - 0.0025) < 1e-9


def test_total_cost_sums_breakdown():
    t = CostTracker()
    t.record("hyde", "claude-haiku-4-5", input_tokens=500, output_tokens=300)
    t.record_cohere("rerank")
    assert abs(t.total_cost() - sum(t.breakdown().values())) < 1e-9


def test_multiple_records_same_step_accumulate():
    t = CostTracker()
    t.record("hyde", "claude-haiku-4-5", input_tokens=100, output_tokens=100)
    t.record("hyde", "claude-haiku-4-5", input_tokens=100, output_tokens=100)
    assert len(t.breakdown()) == 1  # same step key
    assert t.breakdown()["hyde"] > 0


def test_record_cohere_scales_with_billed_search_units():
    """10 per-collection calls must not report the same cost as one global call."""
    t = CostTracker()
    for _ in range(10):
        t.record_cohere("rerank_cohere", 1)
    assert t.breakdown()["rerank_cohere"] == pytest.approx(10 * 0.0025)


def test_record_cohere_multi_unit_call_bills_per_unit():
    t = CostTracker()
    t.record_cohere("rerank_cohere", 3)
    assert t.breakdown()["rerank_cohere"] == pytest.approx(3 * 0.0025)


def test_record_cohere_defaults_to_one_unit_for_legacy_callers():
    t = CostTracker()
    t.record_cohere("rerank_cohere")
    assert t.breakdown()["rerank_cohere"] == pytest.approx(0.0025)


def test_unknown_model_warns_rather_than_silently_costing_zero(caplog):
    t = CostTracker()
    with caplog.at_level("WARNING"):
        t.record("step", "gpt-nonexistent-9", input_tokens=1000, output_tokens=100)
    assert t.total_cost() == 0.0
    assert t.cost_eligible is False
    assert "no pricing for model" in caplog.text


@pytest.mark.parametrize("model, input_rate, output_rate", [
    ("gpt-6-luna", 0.10, 0.50),       # explanations and the gpt-6 evaluation arms
    ("gpt-5.6-luna", 0.20, 1.20),     # production
    # gpt-5.4-mini carried gpt-4o-mini's (0.15, 0.60) until 2026-09-23, which
    # under-reported every explanation ~5.3x.
    ("gpt-5.4-mini", 0.75, 4.50),
    ("claude-opus-5-5", 4.00, 20.00),  # the judge
])
def test_a_model_is_priced_at_its_published_rate(model, input_rate, output_rate):
    t = CostTracker()
    t.record("step", model, input_tokens=1_000_000, output_tokens=1_000_000)
    assert t.breakdown()["step"] == pytest.approx(input_rate + output_rate)
    assert t.cost_eligible is True


def test_default_luna_models_are_priced():
    from app.config import settings
    from app.rag.steps.cost_tracker import _OPENAI_PRICING
    assert settings.hyde_luna_model in _OPENAI_PRICING
    assert settings.rerank_luna_model in _OPENAI_PRICING


def test_pricing_snapshot_records_effective_luna_rates():
    snapshot = pricing_snapshot()
    assert snapshot["effective_date"] == "2026-09-23"
    assert snapshot["token_rates_per_million"]["gpt-6-luna"] == {
        "input": 0.10,
        "output": 0.50,
    }


def test_judge_model_is_priced():
    from app.rag.compare.judge import _JUDGE_MODEL
    from app.rag.steps.cost_tracker import _ANTHROPIC_PRICING
    assert _JUDGE_MODEL in _ANTHROPIC_PRICING


def test_default_explanation_model_is_priced():
    from app.config import settings
    from app.rag.steps.cost_tracker import _OPENAI_PRICING
    assert settings.explain_openai_model in _OPENAI_PRICING
    assert settings.hyde_genre_luna_model in _OPENAI_PRICING


def test_cached_and_cache_write_tokens_bill_at_their_own_rates():
    t = CostTracker()
    t.record("arrange", "gpt-6.1-terra", input_tokens=1000, output_tokens=0,
             cached_tokens=200, cache_write_tokens=700)
    assert t.total_cost() == pytest.approx((100 * 1.00 + 200 * 0.05 + 700 * 1.25) / 1e6)


def test_every_model_with_cache_rates_has_ordinary_ones():
    from app.rag.steps.cost_tracker import _OPENAI_CACHE_PRICING, _OPENAI_PRICING
    assert set(_OPENAI_CACHE_PRICING) <= set(_OPENAI_PRICING)
