"""What a side runs with: every setting, prompt and source file of whichever ``app`` is on the path.

Imports only ``app``, so the same file reads today's code and the code before #882.
"""

from __future__ import annotations

import dataclasses
import hashlib
import inspect
from pathlib import Path
from typing import Any


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()[:16]


def secret(name: str) -> bool:
    return any(w in name for w in ("key", "secret", "url", "password")) or name.endswith("_token")


def overridden() -> dict[str, Any]:
    """Settings whose value here is not the code's own default. Credentials and addresses are named, never shown."""
    from app.config import Settings, settings

    out = {}
    for name, field in Settings.model_fields.items():
        if getattr(settings, name) != field.default:
            out[name] = "(credential or address)" if secret(name) else getattr(settings, name)
    return out


def sheet() -> dict[str, Any]:
    import app
    from app.config import settings
    from app.rag.pipeline import _PRODUCTION_PIPELINE
    from app.rag.pipelines.registry import PIPELINES
    from app.rag.steps import arrange, cost_tracker, rerank_cohere, rerank_docs, site_choice
    from app.rag.steps.llm_rerank import listwise

    config = PIPELINES[_PRODUCTION_PIPELINE]
    root = Path(app.__file__).parent
    assert config.two_calls is not None and config.rerank.terminal_seats is not None
    rater = config.two_calls.rater(config.rerank.provider())
    arranger = config.two_calls.arranger()
    return {
        "pipeline": _PRODUCTION_PIPELINE,
        "pipeline settings": dataclasses.asdict(config),
        "settings": {n: getattr(settings, n) for n in type(settings).model_fields if not secret(n)},
        "reranker": rerank_cohere.COHERE_RERANK_MODEL,
        "places": {n: config.rerank.terminal_seats.per_collection(n) for n in (1, 3, 9)},
        "document text": _sha(inspect.getsource(rerank_docs)),
        "first call": {"model": rater.model_id, "reasoning": rater.reasoning_effort, "prompt": _sha(arrange.rating_prompt([])), "cards": _sha(inspect.getsource(listwise))},
        "second call": {"model": arranger.model_id, "reasoning": arranger.reasoning_effort, "prompt": _sha(arrange.arrange_prompt([])), "shortlist": arrange.SHORTLIST, "tries": arrange.TRIES},
        "most passages shown": site_choice.MAX_PASSAGES,
        "prices": cost_tracker.pricing_snapshot(),
        "files": {str(p.relative_to(root)): _sha(p.read_text("utf-8")) for p in sorted(root.rglob("*.py"))},
    }


def differences(old: Any, new: Any, at: str = "") -> dict[str, tuple[Any, Any]]:
    """Every place two sheets differ."""
    if isinstance(old, dict) and isinstance(new, dict):
        out: dict[str, tuple[Any, Any]] = {}
        for k in sorted({*old, *new}, key=str):
            out |= differences(old.get(k, "(absent)"), new.get(k, "(absent)"), f"{at} > {k}" if at else str(k))
        return out
    return {} if old == new else {at: (old, new)}
