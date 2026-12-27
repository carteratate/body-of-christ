"""Stage-specific cache fingerprints (the plan's "Caching" paragraph).

Each cacheable stage has its own fingerprint, built from a fixed list of named inputs
(:data:`STAGE_INPUTS`). Leaving one out, or passing one the stage does not declare, is
refused: that is how two arms that differ in an unrecorded setting would silently share
a cached result (the same trap ``shared_runner.py``'s pool key guards against).

The stages chain. A downstream stage takes its parent's fingerprint as an input, so:

- a corpus republish (``corpus``) changes the retrieval fingerprint, and with it every
  rerank, listwise and post-processing result built on that capture;
- a changed scoring weight changes only the ``score`` fingerprint;
- a passage judgment is keyed on what the judge read (``hashing.request_hash``: text,
  attribution, context, rubric, model), not on how the passage was retrieved, so it is
  reused across arms and republishes exactly when the question, text, attribution,
  context and rubric are identical.

Stages that can vary between runs (retrieval, the listwise model, a judge) take ``draw``:
the repetition number. A fresh repetition is a new, independent end-to-end trial and
never reads the first one's cache, even for an arm without HyDE. ``batch`` keeps a judgment made alone apart from one made in a batch.

Bump :data:`FINGERPRINT_VERSION` when a recipe changes, so no old entry matches by accident.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping, Sequence
from decimal import Decimal
from pathlib import Path
from typing import Any

FINGERPRINT_VERSION = 1

STAGE_INPUTS: dict[str, frozenset[str]] = {
    # Candidates from keyword, direct-vector and HyDE-vector search, fused and fetched.
    "retrieval": frozenset({
        "question", "search", "corpus", "retrieval_shape", "settings", "models", "prompts", "implementation",
        "draw",
    }),
    # What the exhaustive mode kept of the same search's early cuts (theoeval.discards).
    "discards": frozenset({
        "question", "search", "corpus", "retrieval_shape", "settings", "models", "prompts", "implementation",
        "draw",
    }),
    # #728: one citation proposal, shared by every citation arm asking the same question
    # of the same proposer over the same catalogue (theoeval.live). collections sorted.
    "proposal": frozenset({"question", "model", "level", "collections", "catalogue", "prompt", "draw"}),
    # The dedicated reranker (Cohere) over a capture's candidates, in their order.
    "rerank": frozenset({"parent", "candidate_order", "model", "settings", "implementation"}),
    # The generative listwise reranker.
    "listwise": frozenset({
        "parent", "candidate_order", "model", "prompt", "sampling", "implementation", "draw",
    }),
    # Dedup, source caps, guarantees, quota, attached context: the displayed set.
    "postprocess": frozenset({"parent", "search", "settings", "implementation"}),
    # One judge output. request_hash is hashing.request_hash (subject, context, rubric,
    # model, effort); batch is "single" or "batch-of-<n>".
    "judgment": frozenset({"request_hash", "draw", "batch"}),
    # A derived score: the pinned pool, the profile's weights and the metric code.
    "score": frozenset({"pool_version", "profile", "metric_version", "implementation"}),
}

# The code each stage's result depends on, relative to services/api. A change to any of
# these files changes the stage's fingerprint (see code_hashes).
STAGE_CODE: dict[str, tuple[str, ...]] = {
    "retrieval": (
        "app/rag/compare/shared_runner.py", "app/rag/pipelines/runner.py", "app/rag/search_plan.py",
        "app/rag/collection_scope.py", "app/rag/constants.py", "app/rag/qdrant_client.py",
        "app/rag/steps/budget.py", "app/rag/steps/embed.py", "app/rag/steps/hyde_s25.py",
        "app/rag/steps/hyde_luna.py", "app/rag/steps/retrieve_fts.py", "app/rag/steps/retrieve_vector.py",
        "app/rag/steps/rrf.py", "app/rag/steps/fetch_positions.py",
    ),
    "rerank": ("app/rag/steps/rerank.py", "app/rag/steps/rerank_cohere.py"),
    "listwise": ("app/rag/steps/llm_rerank/listwise.py",),
    "postprocess": (
        "app/rag/pipelines/runner.py", "app/rag/dedup.py", "app/rag/steps/dedup.py",
        "app/rag/steps/quota_cap.py", "app/rag/steps/min_floor.py", "app/rag/steps/collection_guarantee.py",
        "app/rag/steps/fetch_context.py", "app/rag/steps/stitch.py",
    ),
}

API_ROOT = Path(__file__).resolve().parents[2]


class FingerprintError(ValueError):
    """A fingerprint asked for with missing or undeclared inputs."""


def _canonical(value: Any) -> Any:
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, Mapping):
        return {str(k): _canonical(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_canonical(v) for v in value]
    if isinstance(value, (set, frozenset)):
        raise FingerprintError("sets have no order; pass a sorted list")
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if hasattr(value, "to_json"):
        return _canonical(value.to_json())
    raise FingerprintError(f"cannot fingerprint a {type(value).__name__}")


def stage_fingerprint(stage: str, inputs: Mapping[str, Any]) -> str:
    """The fingerprint of one stage's result, from exactly the inputs it declares."""
    if stage not in STAGE_INPUTS:
        raise FingerprintError(f"unknown stage {stage!r}; known: {sorted(STAGE_INPUTS)}")
    declared = STAGE_INPUTS[stage]
    missing, extra = declared - set(inputs), set(inputs) - declared
    if missing or extra:
        raise FingerprintError(
            f"{stage} fingerprint: missing {sorted(missing)}, undeclared {sorted(extra)}"
        )
    if "draw" in declared and (not isinstance(inputs["draw"], int) or isinstance(inputs["draw"], bool)):
        raise FingerprintError(f"{stage} fingerprint: draw is the repetition number")
    body = json.dumps(
        [FINGERPRINT_VERSION, stage, _canonical(dict(inputs))],
        sort_keys=True, ensure_ascii=False, separators=(",", ":"),
    )
    return hashlib.sha256(body.encode("utf-8")).hexdigest()


def code_hashes(stage: str, root: Path = API_ROOT) -> dict[str, str]:
    """sha256 of each file the stage depends on, by relative path. A missing file is an
    error, not a silent skip: a renamed module must be renamed here too."""
    out: dict[str, str] = {}
    for rel in STAGE_CODE[stage]:
        path = root / rel
        if not path.exists():
            raise FingerprintError(f"{stage} depends on {rel}, which does not exist")
        out[rel] = hashlib.sha256(path.read_bytes()).hexdigest()
    return out


def candidate_order(passage_ids: Sequence[str]) -> str:
    """The order a downstream stage received its candidates in."""
    return hashlib.sha256(json.dumps(list(passage_ids)).encode("utf-8")).hexdigest()
