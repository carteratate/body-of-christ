"""Pin candidate sizing and the terminal reranker's scoring contract.

Every pipeline runs Cohere, alone or followed by one listwise LLM call; the
single-stage pointwise LLM mode was removed in October 2026.
"""
from __future__ import annotations

from unittest.mock import patch


from app.config import settings
from app.rag.pipelines.registry import PIPELINES


async def test_retrieve_vector_with_k_overrides_the_default_limit():
    from app.rag.steps import retrieve_vector

    limits: list[int] = []

    async def _spy(collection, vec, limit, label, *_):
        limits.append(limit)
        return []

    with patch.object(retrieve_vector, "_search_vector", new=_spy):
        await retrieve_vector.run([0.1] * 16, {}, ["bible"], 4, None, k=37)

    assert set(limits) == {37}


def test_hoisted_thresholds_default_to_their_previous_literals():
    """Hoisting these into settings must not have changed any value."""
    assert settings.guarantee_min_score == 0.25
    assert settings.cohere_include_floor == 0.25


def test_fts_ablation_holds_retrieval_depth_constant():
    """Removing FTS must not also deepen the remaining dense paths, or the ablation
    changes two variables and measures neither. retrieval_k scales UP as paths are
    removed (3 paths -> 50, 2 paths -> 60), so the ablation pins k to its control's."""
    from app.rag.pipelines.runner import _pool_sizes

    control_k, _ = _pool_sizes(PIPELINES["hyde_cohere_haiku"], quota=4)
    ablation_k, _ = _pool_sizes(PIPELINES["hyde_nolex_cohere_haiku"], quota=4)
    assert control_k == ablation_k, (
        f"FTS ablation confounded: control k={control_k}, ablation k={ablation_k}"
    )
