"""Dry-run budget forecast: what a plan would cost in production dollars, and a bound.

It reads only the plan (no provider is called) and prices every live request the plan
implies, stage by stage, at the pinned rates in ``app.rag.steps.cost_tracker``.

- **expected**: each request at a typical size (the ``EXPECTED`` assumptions below).
- **worst case**: each request at the largest size the code allows: output at its
  ``max_tokens``, the listwise pool at the arm's real rule (seats per collection, or the
  global cap with its floor), a Cohere call at the most search units its pool can bill.
  Every HTTP attempt each client can make is billed, and every capture not already
  cached is made. One input is not capped by the code: a listwise card carries the
  complete passage and its annotation, so the bound assumes ``MAX_CARD_TOKENS`` per card,
  printed with the forecast; check it against the corpus before a paid run. This bounds
  one pass over the plan under that assumption.
- **worst case with re-attempts**: the bound above times the most attempts recovery
  makes per item (``recovery.MAX_ATTEMPTS``), with each shared retrieval capture charged
  once per item rather than once. A paid run's cap should cover this, or the
  run must stop when the cap cannot cover the next request (``policy.SpendPolicy``).

A request whose model has no pinned price makes the forecast **unbounded**: it says
which, and a paid run must not start (the plan requires known prices).

Judging runs on the Claude Code subscription, never production dollars: the forecast
counts judge jobs and prices them at zero. Optional explanations are not part of an
evaluation run and are not forecast.
"""

from __future__ import annotations

import math
from collections import Counter
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from typing import Any

from theoeval.records import ArmConfig
from theoeval.suites.plan import ExecutionPlan, retrieval_models
from theoeval.suites.recovery import MAX_ATTEMPTS

# HTTP attempts per logical request, from each client's own retry settings. The worst
# case assumes every attempt bills (a timed-out request can still be processed and billed).
#   embeddings: embed.py's AsyncOpenAI(max_retries=3)
#   HyDE, genre selector, listwise: AsyncOpenAI(max_retries=2) / Anthropic's default 2
#   Cohere: the SDK's own 2 retries. rerank_cohere.py's 429 loop (cohere_max_retries_429)
#   is not counted: a 429 is refused before Cohere does any work, and it bills nothing.
EMBED_TRIES = 4
LLM_TRIES = 3
COHERE_SDK_TRIES = 3

# The code does not cap a listwise card: it sends the complete passage and its annotation
# (rerank_docs.llm_card). The worst case therefore assumes a largest card, which a paid run
# must check against the corpus it reads (docs/eval/runbook.md).
MAX_CARD_TOKENS = 6_000

# Typical sizes, in tokens, for the expected figure. Assumptions, printed with the forecast.
EXPECTED = {
    "hyde_input": 400, "hyde_output": 250, "genre_input": 600, "genre_output": 20,
    "embed_input": 300, "listwise_input": 18_000, "listwise_output": 3_000, "cohere_units": 1,
    "proposer_output": 200,
}
# Bounds the code does not set itself: a system prompt plus the question.
PROMPT_BOUND = 2_000
QUESTION_BOUND = 1_000  # SearchRequest.query max_length is 1000 characters, so at most ~1000 tokens


@dataclass
class StageForecast:
    stage: str
    model: str | None
    requests_max: int  # logical requests at most; the worst case adds each client's retries
    expected_usd: float | None
    worst_usd: float | None
    note: str = ""


@dataclass
class Forecast:
    stages: list[StageForecast]
    judge_jobs_upper_bound: dict[str, int]
    pricing_date: str
    unpriced: list[str] = field(default_factory=list)
    assumptions: dict[str, Any] = field(default_factory=dict)

    @property
    def bounded(self) -> bool:
        return not self.unpriced

    @property
    def expected_usd(self) -> float | None:
        return None if not self.bounded else round(sum(s.expected_usd or 0.0 for s in self.stages), 4)

    @property
    def worst_usd(self) -> float | None:
        return None if not self.bounded else round(sum(s.worst_usd or 0.0 for s in self.stages), 4)

    # The retrieval-capture cost counted once per plan item rather than once per capture
    # key: a failed item can leave its shared capture uncached, so every arm sharing it
    # may pay for it again on each of its own re-attempts.
    capture_worst_per_item_usd: float = 0.0
    capture_worst_shared_usd: float = 0.0
    # The worst case of the plan's dearest single item, its capture bought (never shared).
    # live.approval counts the searches a cap covers with it; a run starts when the cap
    # covers the next item's own worst case (`start_needs_usd`), which can be smaller.
    item_worst_max_usd: float | None = None

    @property
    def worst_with_reattempts_usd(self) -> float | None:
        worst = self.worst_usd
        if worst is None:
            return None
        unshared = worst - self.capture_worst_shared_usd + self.capture_worst_per_item_usd
        return round(unshared * MAX_ATTEMPTS, 4)

    def to_json(self) -> dict[str, Any]:
        return {
            "pricing_date": self.pricing_date,
            "bounded": self.bounded,
            "unpriced_models": self.unpriced,
            "expected_usd": self.expected_usd,
            "worst_case_usd": self.worst_usd,
            "worst_case_with_reattempts_usd": self.worst_with_reattempts_usd,
            "capture_worst_shared_usd": round(self.capture_worst_shared_usd, 4),
            "capture_worst_per_item_usd": round(self.capture_worst_per_item_usd, 4),
            "item_worst_max_usd": None if self.item_worst_max_usd is None else round(self.item_worst_max_usd, 4),
            "stages": [s.__dict__ for s in self.stages],
            "judge": {"billing": "claude-subscription, $0 production dollars", **self.judge_jobs_upper_bound},
            "assumptions": self.assumptions,
        }


def _hyde_generations(collection: str, focused: bool) -> tuple[int, int, int]:
    """(expected generations, worst generations, max output tokens) for one collection."""
    from app.rag.steps import hyde_s25

    if collection == "bible":
        # A focused Bible search uses every prompt ("free" and each genre); a standard one
        # a selection, but the bound takes every prompt.
        worst = 1 + len(hyde_s25._GENRE_HYDE_PROMPTS)
        expected = worst if focused else hyde_s25._BIBLE_SELECTED_GENRE_COUNT
        return expected, worst, hyde_s25._COLLECTION_MAX_TOKENS.get("bible", hyde_s25._DEFAULT_MAX_TOKENS)
    if collection == "papal":
        kinds = hyde_s25._PAPAL_KINDS
        return len(kinds), len(kinds), max(k.max_tokens for k in kinds.values())
    return 1, 1, hyde_s25._COLLECTION_MAX_TOKENS.get(collection, hyde_s25._DEFAULT_MAX_TOKENS)


def _max_hyde_output() -> int:
    from app.rag.steps import hyde_s25

    return max(hyde_s25._DEFAULT_MAX_TOKENS, *hyde_s25._COLLECTION_MAX_TOKENS.values(),
               *(k.max_tokens for k in hyde_s25._PAPAL_KINDS.values()))


def _arm_config(arm: ArmConfig):
    """The pipeline an arm runs: the registry entry it pins, else the Fastlane arm of its
    code (registry.fastlane_arm, #690)."""
    from app.rag.pipelines.registry import fastlane_arm
    from theoeval.suites.plan import registry_pipeline

    if arm.pipeline is None:
        return fastlane_arm(arm.code)
    config = registry_pipeline(arm.pipeline)
    if config is None:
        raise ValueError(f"no pipeline {arm.pipeline!r}")
    return config


def _arm_models(arm: ArmConfig, defaults: Mapping[str, Any]) -> dict[str, Any]:
    """The HyDE and genre-selector models an arm calls: its pipeline's pins, else settings."""
    from app.config import settings

    models = dict(defaults)
    retrieval = _arm_config(arm).retrieval
    # A pin names a Luna model, so it applies only where the provider is Luna.
    if retrieval.hyde_luna_model and settings.hyde_passage_provider == "luna":
        models["hyde"] = retrieval.hyde_luna_model
    if retrieval.hyde_genre_luna_model and settings.hyde_genre_provider == "luna":
        models["hyde_genre_selector"] = retrieval.hyde_genre_luna_model
    return models


def _listwise_pool(arm: ArmConfig, n_collections: int, quota: int, focused: bool) -> int:
    """The most candidates the listwise call can receive (rerank._llm_pool_from)."""
    from app.config import settings
    from app.rag.search_plan import FOCUSED_TERMINAL_CANDIDATE_BUDGET

    if focused:
        return FOCUSED_TERMINAL_CANDIDATE_BUDGET

    def standard(rerank) -> int:
        if rerank.terminal_seats is not None:
            # Seats x the collections that returned candidates (the cap never trims). That
            # product is not monotone in the count, so take the most any count up to n seats.
            seats = rerank.terminal_seats
            return max(seats.per_collection(a) * a for a in range(1, n_collections + 1))
        keep = quota + settings.cohere_keep_extra
        # The global cap, except that every collection keeps its floor.
        return min(keep * n_collections,
                   max(settings.llm_pool_global_cap, settings.llm_pool_floor_per_col * n_collections))

    return standard(_arm_config(arm).rerank)


def _listwise_model(rerank) -> str:
    from app.config import settings

    if rerank.llm_model:
        return rerank.llm_model
    if rerank.llm_provider == "haiku":
        return settings.rerank_model
    return settings.rerank_luna_model


def forecast(
    plan: ExecutionPlan,
    *,
    cached_keys: frozenset[str] = frozenset(),
    max_card_tokens: int = MAX_CARD_TOKENS,
    rates: Mapping[str, tuple[float, float]] | None = None,
    cohere_per_unit: float | None = None,
    citation_tokens: Callable[[str, tuple[str, ...]], tuple[int, int]] | None = None,
) -> Forecast:
    """Price ``plan``. ``rates`` (model -> $ per million input, output tokens) and
    ``cohere_per_unit`` default to the pinned production rates.

    ``citation_tokens(level, collections)`` bounds one citation-proposer call (#728) as
    (input, output) tokens (``CitationSetup.worst_tokens``, whose input budgets a question of
    ``proposer.QUESTION_MAX_TOKENS``). Without it a citation arm's proposer is unpriced (its
    catalogue's size is unknown here), so the forecast is unbounded and a paid run refuses."""
    from app.config import settings
    from app.rag.steps import cost_tracker as ct

    pinned = ct.pricing_snapshot()
    if rates is None:
        rates = {m: (r["input"], r["output"]) for m, r in pinned["token_rates_per_million"].items()}
    per_unit: float = pinned["cohere_rerank_per_search_unit"] if cohere_per_unit is None else cohere_per_unit
    models = retrieval_models()
    unpriced: set[str] = set()
    cohere_tries = COHERE_SDK_TRIES  # a 429 is refused unprocessed and unbilled (see above)

    def tokens(model: str, n_in: float, n_out: float) -> float | None:
        if model not in rates:
            unpriced.add(model)
            return None
        r_in, r_out = rates[model]
        return (n_in * r_in + n_out * r_out) / 1_000_000

    expected_usd: dict[str, float] = {}
    worst_usd: dict[str, float] = {}
    unpriced_stages: set[str] = set()
    counts: Counter[str] = Counter()
    stage_model: dict[str, str | None] = {}

    def add(stage: str, model: str | None, n: int, expected: float | None, worst: float | None) -> None:
        counts[stage] += n
        if stage_model.setdefault(stage, model) != model:
            stage_model[stage] = "several"
        if expected is None or worst is None:
            unpriced_stages.add(stage)
            return
        expected_usd[stage] = expected_usd.get(stage, 0.0) + expected
        worst_usd[stage] = worst_usd.get(stage, 0.0) + worst

    arms = {a.arm_id: a for a in plan.arms}
    seen: set[str] = set()
    capture_shared = capture_items = 0.0
    item_worst: list[float] = []
    for item in plan.items:
        before = sum(worst_usd.values())
        this_capture = 0.0
        arm = arms[item.arm_id]
        cols = item.search.collections
        arm_models = _arm_models(arm, models)
        if item.capture_key not in cached_keys:
            capture: list[tuple[str, str, int, float | None, float | None]] = []
            # The question's embedding, then one per HyDE passage.
            embeds_e, embeds_w = 1, 1
            if arm.hyde:
                for col in cols:
                    exp_n, worst_n, max_out = _hyde_generations(col, item.search.focused)
                    e = tokens(arm_models["hyde"], exp_n * EXPECTED["hyde_input"], exp_n * EXPECTED["hyde_output"])
                    w = tokens(arm_models["hyde"], worst_n * (PROMPT_BOUND + QUESTION_BOUND) * LLM_TRIES,
                               worst_n * max_out * LLM_TRIES)
                    capture.append(("hyde", arm_models["hyde"], worst_n, e, w))
                    embeds_e += exp_n
                    embeds_w += worst_n
                if "bible" in cols and not item.search.focused:
                    genre = arm_models["hyde_genre_selector"]
                    e = tokens(genre, EXPECTED["genre_input"], EXPECTED["genre_output"])
                    w = tokens(genre, (PROMPT_BOUND + QUESTION_BOUND) * LLM_TRIES, 100 * LLM_TRIES)
                    capture.append(("hyde_genre", genre, 1, e, w))
            max_hyde_out = _max_hyde_output()
            e = tokens(models["embedding"], embeds_e * EXPECTED["embed_input"], 0)
            w = tokens(models["embedding"], embeds_w * max(QUESTION_BOUND, max_hyde_out) * EMBED_TRIES, 0)
            capture.append(("embed", models["embedding"], embeds_w, e, w))
            # A shared capture is made once; the re-attempt bound counts it per item.
            first = item.capture_key not in seen
            seen.add(item.capture_key)
            for stage, model, n, e, w in capture:
                if first:
                    add(stage, model, n, e, w)
                    capture_shared += w or 0.0
                capture_items += w or 0.0
                this_capture += 0.0 if first else (w or 0.0)  # a shared capture, charged here too
            if first:
                counts["retrieve:fts"] += len(cols)
                counts["retrieve:query"] += len(cols)
                if arm.hyde:
                    counts["retrieve:hyde"] += len(cols)
        if arm.dedicated_rerank:
            # One call per collection. A call bills one unit per query plus 100 document
            # chunks of up to 500 tokens: at most cohere_max_pool documents, each cut to
            # cohere_max_tokens_per_doc, with the question in every chunk.
            chunks = math.ceil((settings.cohere_max_tokens_per_doc + QUESTION_BOUND) / 500)
            worst_units = math.ceil(settings.cohere_max_pool * chunks / 100)
            n = len(cols)
            add("cohere", "cohere-rerank", n, n * EXPECTED["cohere_units"] * per_unit,
                n * worst_units * cohere_tries * per_unit)
        if arm.listwise_rerank:
            model = _listwise_model(_arm_config(arm).rerank)
            pool = _listwise_pool(arm, len(cols), item.search.quota, item.search.focused)
            e = tokens(model, EXPECTED["listwise_input"], EXPECTED["listwise_output"])
            w = tokens(model, (PROMPT_BOUND + QUESTION_BOUND + pool * max_card_tokens) * LLM_TRIES,
                       settings.llm_rerank_max_tokens * LLM_TRIES)
            add("listwise", model, 1, e, w)
        citation = getattr(_arm_config(arm), "citation", None) if arm.pipeline is not None else None
        if citation is not None:
            from theoeval.proposer import QUESTION_MAX_TOKENS, model_id

            model = model_id(citation.proposer_model)
            if citation_tokens is None:
                unpriced.add(f"{model} (citation proposer: no catalogue to bound its prompt)")
                add("citations", model, 1, None, None)
            else:
                n_in, n_out = citation_tokens(citation.level, tuple(sorted(set(cols))))
                # The longest question the API accepts, past the proposer's own budget for one.
                n_in += max(QUESTION_BOUND - QUESTION_MAX_TOKENS, 0)
                # Counted per search: a proposal shared across arms is bought once, so this is
                # an upper bound, like a shared capture's per-item re-attempt bound.
                add("citations", model, 1, tokens(model, n_in, EXPECTED["proposer_output"]),
                    tokens(model, n_in * LLM_TRIES, n_out * LLM_TRIES))
        item_worst.append(sum(worst_usd.values()) - before + this_capture)

    # Where the worst case comes from, stage by stage: why it sits above the expected figure.
    chunks = math.ceil((settings.cohere_max_tokens_per_doc + QUESTION_BOUND) / 500)
    gap_notes = {
        "cohere": (f"expected 1 search unit per call (the packer fills one); worst "
                   f"{math.ceil(settings.cohere_max_pool * chunks / 100)} units (every document at "
                   f"{settings.cohere_max_tokens_per_doc} tokens) x {cohere_tries} SDK tries"),
        "listwise": (f"expected {EXPECTED['listwise_input']:,} input tokens; worst every card at "
                     f"{max_card_tokens:,} tokens and the longest output, x {LLM_TRIES} tries"),
        "hyde": f"expected typical prompt and passage sizes; worst the longest allowed, x {LLM_TRIES} tries",
        "hyde_genre": f"expected a short prompt; worst the longest allowed, x {LLM_TRIES} tries",
        "citations": (f"expected the whole catalogue prompt once and {EXPECTED['proposer_output']} output "
                      f"tokens; worst the longest question and the output cap, x {LLM_TRIES} tries"),
        "embed": f"expected {EXPECTED['embed_input']} tokens per text; worst the longest allowed, x {EMBED_TRIES} tries",
    }
    stages = []
    for s in sorted(counts):
        free = s.startswith("retrieve:")
        priced = not free and s not in unpriced_stages
        stages.append(StageForecast(
            s, stage_model.get(s), counts[s],
            round(expected_usd.get(s, 0.0), 4) if priced else (0.0 if free else None),
            round(worst_usd.get(s, 0.0), 4) if priced else (0.0 if free else None),
            "our own Postgres and Qdrant: no per-request price" if free else gap_notes.get(s, ""),
        ))
    dry = plan.dry_run(cached_keys)
    return Forecast(
        stages=stages,
        judge_jobs_upper_bound=dry["judge_upper_bound"],
        pricing_date=pinned["effective_date"],
        unpriced=sorted(unpriced),
        capture_worst_per_item_usd=capture_items,
        capture_worst_shared_usd=capture_shared,
        item_worst_max_usd=(max(item_worst) if item_worst else 0.0) if not unpriced_stages else None,
        assumptions={
            "expected_sizes_tokens": EXPECTED, "prompt_bound_tokens": PROMPT_BOUND,
            "question_bound_tokens": QUESTION_BOUND,
            "max_listwise_card_tokens": max_card_tokens,
            "http_attempts_per_request": {"embed": EMBED_TRIES, "llm": LLM_TRIES, "cohere": cohere_tries},
            "max_attempts_per_item": MAX_ATTEMPTS, "cached_captures": dry["cached_captures"],
            "models": models,
        },
    )
