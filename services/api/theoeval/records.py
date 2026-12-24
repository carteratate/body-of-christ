"""The evaluation platform's record types, one versioned schema each.

Every record carries ``v``, its schema version. A record written under another version is
refused on load (:class:`SchemaVersionError` from ``artifacts.check_version``, which every
stored read goes through; a direct ``model_validate`` reports it inside a ValidationError) rather than read as if nothing changed: old
results stay immutable and a schema change ships with an explicit migration or a new
reader. Bump a ``VERSION`` whenever a field is added, removed or changes meaning.

Records hold identities, hashes and decisions, not passage text. Text lives in a separate
store keyed by ``content_sha256`` (a fixture's ``texts.jsonl``), so a judge request resolves
the exact allowed text locally and a changed passage shows up as a hash mismatch instead of
being silently substituted.

Identity mappings (which arm, which pipeline, which rank) live only in these records, held
by the runner. Nothing here is a judge request: 2C builds those from a whitelist of fields.
"""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Any, ClassVar, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationInfo, field_validator, model_validator


class SchemaVersionError(ValueError):
    """A stored record was written under a schema version this code does not read."""


class Record(BaseModel):
    """Base for every stored record: frozen, no unknown fields, versioned.

    Constructing a record stamps the current version. Reading one from disk passes
    ``context={"stored": True}`` (``artifacts.read_jsonl``), where a missing ``v`` is refused
    rather than read as current.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    KIND: ClassVar[str] = ""
    VERSION: ClassVar[int] = 1

    v: int = 0

    @model_validator(mode="before")
    @classmethod
    def _stamp_version(cls, data: Any, info: ValidationInfo) -> Any:
        if isinstance(data, dict):
            v = data.get("v")
            if v is None:
                if (info.context or {}).get("stored"):
                    raise SchemaVersionError(f"stored {cls.KIND} record has no schema version")
                return {**data, "v": cls.VERSION}
            if v != cls.VERSION:
                raise SchemaVersionError(
                    f"{cls.KIND} record has schema version {v}; this code reads {cls.VERSION}"
                )
        return data


# --- Shared vocabulary ----------------------------------------------------------------

RunMode = Literal["offline", "subscription", "paid"]
ScoringProfile = Literal["open", "exact_lookup", "gap"]
Split = Literal["fixture", "development", "holdout"]
AttemptSource = Literal["live", "replay", "fixture"]
Completion = Literal["running", "completed", "degraded", "failed", "abandoned"]
Access = Literal["full", "excerpt"]
Lifecycle = Literal["live", "retired", "moved", "removed", "held"]
RetrievalPathName = Literal["fts", "query", "hyde"]
Decision = Literal["kept", "added", "dropped", "merged", "not_selected", "attached"]
Billing = Literal["fake", "subscription", "paid"]
JudgeTask = Literal["passage", "set", "preference"]
JudgeBackend = Literal["synthetic", "claude-subscription"]
JudgmentStatus = Literal["valid", "invalid", "uncertain", "unjudgeable", "abstained"]
ContextVariant = Literal["raw", "displayed"]
Contribution = Literal["distinct", "corroboration", "elaboration", "repetition", "none"]


# Stage names shared by StageEvent and ProviderSpan, in pipeline order. A span and the
# events of the stage it served use the same name, so cost and latency join the trace.
# Adding a name is how 2B registers a stage it traces.
STAGES: tuple[str, ...] = (
    "hyde", "hyde_genre", "embed", "retrieve:fts", "retrieve:query", "retrieve:hyde", "fuse", "fetch_positions",
    "eligibility", "collection_trim", "cohere", "seat_trim", "quota_cap", "listwise", "dedup",
    "source_cap", "collection_guarantee", "min_floor", "fetch_context", "attach_context", "display",
    "explain", "judge",
    # #728, evaluation only: the citations a search admitted, and what injecting them did.
    "citations", "citation_inject",
    # Experiment 006, evaluation only: a list held to the question's matched length.
    "display_budget",
)


def _known_stage(stage: str) -> str:
    if stage not in STAGES:
        raise ValueError(f"unknown stage {stage!r}; add it to records.STAGES")
    return stage


class Assertion(BaseModel):
    """An objective check on a case: an exact citation, requested scope, attribution, or a
    work the results must include (``includes_each_work``: each named work appears among the
    displayed cards; other sources are not penalized)."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    kind: Literal["cites_reference", "within_scope", "attributed_to", "not_retired", "abstains",
                  "includes_each_work"]
    value: str


# --- Case -----------------------------------------------------------------------------


class Case(Record):
    """One benchmark question, how it is searched, and how its results are scored.

    ``profile`` picks the scoring (open question, exact lookup, known gap); ``focused`` is
    the retrieval shape, which follows from quota 10 exactly as ``resolve_search_plan`` does.

    ``collections``, ``quota`` and ``scopes`` left as None mean "the production default a
    fresh visitor gets", resolved per run into the Manifest, never frozen here.
    """

    KIND: ClassVar[str] = "case"

    case_id: str
    question: str
    legacy_index: int | None = None
    category: str | None = None
    rationale: str | None = None
    intent: str
    tags: tuple[str, ...] = ()
    difficulty: Literal["easy", "medium", "hard"] | None = None
    profile: ScoringProfile = "open"
    collections: tuple[str, ...] | None = None
    scopes: dict[str, dict[str, tuple[str, ...]]] | None = None
    quota: int | None = None
    assertions: tuple[Assertion, ...] = ()
    split: Split
    family_id: str

    @field_validator("quota")
    @classmethod
    def _quota(cls, q: int | None) -> int | None:
        if q is not None and q not in (3, 4, 5, 10):
            raise ValueError("quota must be one of 3, 4, 5, 10 (CLAUDE.md section 18)")
        return q

    @model_validator(mode="after")
    def _focused(self) -> Case:
        if self.quota == 10 and (self.collections is None or len(self.collections) != 1):
            raise ValueError("quota 10 is focused search: exactly one collection (CLAUDE.md section 18)")
        return self

    @property
    def focused(self) -> bool:
        """Retrieval shape, derived as the API derives it; separate from the scoring profile."""
        return self.quota == 10


# --- Arm and Manifest -----------------------------------------------------------------


class ArmConfig(BaseModel):
    """One configuration under test.

    The three toggles are the plan's eight architecture arms (HyDE, dedicated reranking,
    listwise reranking; 000-111). ``pipeline`` names a registry entry when the arm is an
    existing pipeline, e.g. production pinned as its own control.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    arm_id: str
    label: str
    hyde: bool
    dedicated_rerank: bool
    listwise_rerank: bool
    pipeline: str | None = None
    settings: dict[str, Any] = Field(default_factory=dict)

    @property
    def code(self) -> str:
        return "".join("1" if b else "0" for b in (self.hyde, self.dedicated_rerank, self.listwise_rerank))


class ModelSnapshot(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    provider: str
    model: str
    settings: dict[str, Any] = Field(default_factory=dict)


class Manifest(Record):
    """Everything needed to say what a run measured and whether two runs are comparable."""

    KIND: ClassVar[str] = "manifest"

    run_id: str
    parent_run_id: str | None = None
    created_at: datetime
    mode: RunMode
    cap_usd: Decimal | None = None
    authorized_by: str | None = None
    git_sha: str
    dirty_digest: str | None = None
    suite: str
    dataset_hash: str
    subset_hash: str
    corpus_publication: str
    vector_index: str
    embedding_version: str
    collection_order: tuple[str, ...]
    scope: dict[str, Any] = Field(default_factory=dict)
    arms: tuple[ArmConfig, ...]
    models: dict[str, ModelSnapshot] = Field(default_factory=dict)
    prompt_hashes: dict[str, str] = Field(default_factory=dict)
    code_hashes: dict[str, str] = Field(default_factory=dict)
    seeds: dict[str, int] = Field(default_factory=dict)
    concurrency: int = 1
    pricing_date: str | None = None
    judge_version: str | None = None
    metric_version: str | None = None

    @model_validator(mode="after")
    def _unique_arms(self) -> Manifest:
        ids = [a.arm_id for a in self.arms]
        if len(ids) != len(set(ids)):
            raise ValueError("arm ids must be unique within a manifest")
        if (self.mode == "paid") != (self.cap_usd is not None and self.cap_usd > 0 and bool(self.authorized_by)):
            raise ValueError("a paid run records its cap and who authorized it; no other run has a cap")
        return self


# --- Attempt --------------------------------------------------------------------------


class Attempt(Record):
    """One execution of one case under one arm. Retries are new attempts with a parent."""

    KIND: ClassVar[str] = "attempt"

    attempt_id: str
    run_id: str
    case_id: str
    arm_id: str
    repetition: int = 0
    parent_attempt_id: str | None = None
    source: AttemptSource
    started_at: datetime
    finished_at: datetime | None = None
    completion: Completion
    degradations: tuple[str, ...] = ()
    fallback: str | None = None
    reason: str | None = None
    # The runner's own terminal facts (app/rag/steps/types.py PipelineResult), kept apart:
    # an empty healthy search, a degraded one and a failure score differently.
    outcome: Literal["success", "degraded_success", "no_candidates"] | None = None
    collection_outcomes: dict[str, str] = Field(default_factory=dict)
    delivery_outcome: Literal["complete", "underfilled", "minimum_floor"] | None = None
    used_minimum_floor: bool = False
    quality_eligible: bool = True
    latency_eligible: bool = True
    cost_eligible: bool = True
    # hashing.set_hash of the cards displayed, in order: how set judgments join back.
    displayed_set_hash: str | None = None
    # What the attempt actually ran with, after resolving the case's defaults: an
    # underfilled search is judged against its own quota.
    quota: int | None = None
    collections: tuple[str, ...] | None = None
    spend_usd: Decimal | None = None
    # The sum of the attempt's open per-request reservations (policy.reserve). A paid
    # attempt is appended "running" with its reservation before dispatch and again when
    # settled; readers take the last record per attempt_id (artifacts.latest_attempts).
    reserved_usd: Decimal = Decimal("0")


# In an attempt's ``reason``: why a live search cannot be trusted to have read the corpus its
# run names. ``live`` records every search as unchecked until the run's whole check passes.
CORPUS_UNCHECKED = "corpus not checked since this search: resume the run to check it"
CORPUS_CHANGED = "corpus changed during the run"


def corpus_doubtful(a: Attempt) -> bool:
    """Whether the attempt is out of every pool, sample and score for either reason above."""
    return a.reason is not None and (CORPUS_UNCHECKED in a.reason or CORPUS_CHANGED in a.reason)


# --- Passage --------------------------------------------------------------------------


class Passage(Record):
    """A passage's identity and facts at the corpus version the run read. No text."""

    KIND: ClassVar[str] = "passage"

    passage_id: str
    document_id: str
    work_id: str | None = None
    corpus_version: str
    anchor: str | None = None
    chapter_key: str | None = None
    span: tuple[int, int] | None = None
    reference: str | None = None
    content_sha256: str
    context_sha256: str | None = None
    collection: str
    document_title: str
    author: str | None = None
    speaker: str | None = None
    role: str | None = None
    voice: str | None = None
    date: str | None = None
    genre: str | None = None
    issuer: str | None = None
    access: Access
    lifecycle: Lifecycle = "live"


# --- StageEvent -----------------------------------------------------------------------


class StageEvent(Record):
    """What one stage did to one passage in one attempt.

    A stage emits one event per passage it received (or produced, for retrieval).

    - ``kept``: carries ``output_rank``.
    - ``added``: a passage the stage put in that was not in its input (the collection
      guarantee, the minimum floor); carries ``output_rank`` and a ``reason``.
    - ``dropped``: carries a verifiable ``reason``.
    - ``merged``: names the representative it folded into (``merged_into``).
    - ``not_selected``: an opaque model omission, where inventing a reason would be a lie.
    - ``attached``: context shown with a card but not a result itself (an objection or its
      reply, ``stitch.py``); names the card (``attached_to``) and the ``relation``.

    ``stage_id`` names this stage instance within the attempt; ``parent_stage_ids`` the
    instances whose output it read (fusion has several). ``path`` is the retrieval family
    and ``path_label`` the exact list within it (``hyde``, ``hyde_1``: one per HyDE vector).
    """

    KIND: ClassVar[str] = "stage_event"

    attempt_id: str
    stage: str
    stage_seq: int
    stage_id: str
    parent_stage_ids: tuple[str, ...] = ()
    path: RetrievalPathName | None = None
    path_label: str | None = None
    collection: str | None = None
    passage_id: str
    input_rank: int | None = None
    output_rank: int | None = None
    raw_score: float | None = None
    # Where raw_score came from, in the runner's vocabulary (RankedChunk.score_source):
    # "rrf_fallback" is an ordering stand-in, never a measured relevance.
    score_source: str | None = None
    eligible: bool = True
    decision: Decision
    reason: str | None = None
    merged_into: str | None = None
    attached_to: str | None = None
    relation: str | None = None
    source_cap: int | None = None
    cutoff: int | None = None

    _stage = field_validator("stage")(classmethod(lambda cls, v: _known_stage(v)))

    @model_validator(mode="after")
    def _decision_shape(self) -> StageEvent:
        ranked = self.decision in ("kept", "added")
        if ranked and self.output_rank is None:
            raise ValueError(f"a {self.decision} passage needs output_rank")
        if not ranked and self.output_rank is not None:
            raise ValueError("only a kept or added passage has output_rank")
        if self.decision in ("dropped", "added") and not self.reason:
            raise ValueError(f"a {self.decision} passage needs a reason")
        if self.decision == "merged" and not self.merged_into:
            raise ValueError("a merged passage names merged_into")
        if self.decision == "attached" and not (self.attached_to and self.relation):
            raise ValueError("an attached passage names attached_to and relation")
        return self


# --- ProviderSpan ---------------------------------------------------------------------


class ProviderSpan(Record):
    """One provider call. Times are monotonic nanoseconds; costs are incremental dollars.

    ``stage`` uses the same names as StageEvent; ``stage_id`` joins the span to the stage
    instance it served, so cost and latency line up with trace transitions.
    """

    KIND: ClassVar[str] = "provider_span"

    span_id: str
    parent_span_id: str | None = None
    attempt_id: str | None = None
    stage: str
    stage_id: str | None = None
    provider: str
    model: str | None = None
    billing: Billing
    start_ns: int
    end_ns: int
    queue_ns: int = 0
    throttle_ns: int = 0
    retries: int = 0
    batch_id: str | None = None
    usage: dict[str, float] = Field(default_factory=dict)
    usage_known: bool = False
    cache_hit: bool = False
    cost_usd: Decimal | None = None
    standalone_cost_usd: Decimal | None = None

    _stage = field_validator("stage")(classmethod(lambda cls, v: _known_stage(v)))

    @model_validator(mode="after")
    def _times(self) -> ProviderSpan:
        if self.end_ns < self.start_ns:
            raise ValueError("span ends before it starts")
        if self.billing != "paid" and self.cost_usd not in (None, 0):
            raise ValueError("only a paid span carries production dollars")
        return self


# --- Judgment -------------------------------------------------------------------------


class CardContribution(BaseModel):
    """The set judge's call on one card, relative to the cards before it."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    passage_id: str
    label: Contribution
    reason: str
    insight: str | None = None


class Judgment(Record):
    """One judge output. ``synthetic`` marks a fixture grade no model produced.

    ``status`` keeps invalid, uncertain, unjudgeable (too large to judge intact; blocks
    complete scoring) and abstained outputs apart from valid ones; only a valid judgment
    carries grades. ``context_variant`` says whether the judge read the raw candidate or the
    displayed card with its attached context. A preference judgment names both sets
    (``subject_hash`` is A as shown, ``subject_hash_b`` B) and whether the sides were
    swapped from the runner's order, so reversals can be mapped back outside the judge.
    """

    KIND: ClassVar[str] = "judgment"

    judgment_id: str
    request_hash: str
    case_id: str
    task: JudgeTask
    subject_hash: str
    subject_hash_b: str | None = None
    swapped: bool | None = None
    passage_id: str | None = None
    context_variant: ContextVariant | None = None
    rubric_version: str
    backend: JudgeBackend
    model: str | None = None
    effort: str | None = None
    batch_id: str | None = None
    batch_position: int | None = None
    span_id: str | None = None
    repetition: int = 0
    grade: int | None = Field(default=None, ge=0, le=4)
    complementarity: int | None = Field(default=None, ge=0, le=4)
    holistic: int | None = Field(default=None, ge=0, le=4)
    preference: Literal["A", "B", "tie"] | None = None
    justification: str | None = None
    supporting_span: str | None = None
    relevant_span_location: str | None = None
    context_sufficient: bool | None = None
    historical_authority_fit: str | None = None
    voice_risk: bool | None = None
    misleading_attribution: bool | None = None
    contributions: tuple[CardContribution, ...] = ()
    decisive: tuple[str, ...] = ()
    flags: tuple[str, ...] = ()
    status: JudgmentStatus = "valid"

    @model_validator(mode="after")
    def _task_shape(self) -> Judgment:
        graded = (self.grade, self.complementarity, self.holistic, self.preference)
        if self.status != "valid":
            if any(g is not None for g in graded):
                raise ValueError(f"a {self.status} judgment carries no grades")
            return self
        if self.task == "passage" and (self.grade is None or self.passage_id is None or self.context_variant is None):
            raise ValueError("a passage judgment needs grade, passage_id and context_variant")
        if self.task == "set" and (self.complementarity is None or self.holistic is None):
            raise ValueError("a set judgment needs complementarity and holistic grades")
        if self.task == "preference" and (
            self.preference is None or self.subject_hash_b is None or self.swapped is None
        ):
            raise ValueError("a preference judgment needs A, B or tie, both set hashes and swapped")
        return self


# --- Score ----------------------------------------------------------------------------


class Score(Record):
    """A derived score. Recomputable from judgments; never the source of truth.

    ``interval`` is a paired interval against ``baseline_arm_id`` when that is set.
    """

    KIND: ClassVar[str] = "score"

    score_id: str
    run_id: str
    arm_id: str
    case_id: str | None = None
    baseline_arm_id: str | None = None
    pool_version: str
    profile: str
    eligible: int
    missing: int = 0
    components: dict[str, float | None] = Field(default_factory=dict)
    value: float | None = None
    interval: tuple[float, float] | None = None
    contributing: tuple[str, ...] = ()

    @model_validator(mode="after")
    def _paired(self) -> Score:
        if self.interval is not None and self.baseline_arm_id is None:
            raise ValueError("an interval is paired; name baseline_arm_id")
        return self


RECORD_TYPES: dict[str, type[Record]] = {
    t.KIND: t for t in (Case, Manifest, Attempt, Passage, StageEvent, ProviderSpan, Judgment, Score)
}
