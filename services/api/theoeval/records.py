"""The evaluation platform's record types, one versioned schema each.

Every record carries ``v``, its schema version. A record written under another version is
refused on load (:class:`SchemaVersionError`) rather than read as if nothing changed: old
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
from typing import Any, ClassVar, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class SchemaVersionError(ValueError):
    """A stored record was written under a schema version this code does not read."""


class Record(BaseModel):
    """Base for every stored record: frozen, no unknown fields, versioned."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    KIND: ClassVar[str] = ""
    VERSION: ClassVar[int] = 1

    v: int = 0

    @model_validator(mode="before")
    @classmethod
    def _stamp_version(cls, data: Any) -> Any:
        if isinstance(data, dict):
            v = data.get("v")
            if v is None:
                return {**data, "v": cls.VERSION}
            if v != cls.VERSION:
                raise SchemaVersionError(
                    f"{cls.KIND} record has schema version {v}; this code reads {cls.VERSION}"
                )
        return data


# --- Shared vocabulary ----------------------------------------------------------------

SearchMode = Literal["standard", "focused", "exact_lookup", "gap"]
Split = Literal["fixture", "development", "holdout"]
AttemptSource = Literal["live", "replay", "fixture"]
Completion = Literal["completed", "degraded", "failed", "abandoned"]
Access = Literal["full", "excerpt"]
Lifecycle = Literal["live", "retired", "moved", "held"]
RetrievalPathName = Literal["fts", "query", "hyde"]
Decision = Literal["kept", "dropped", "merged", "not_selected"]
Billing = Literal["fake", "subscription", "paid"]
JudgeTask = Literal["passage", "set", "preference"]
JudgeBackend = Literal["synthetic", "claude-subscription"]


class Assertion(BaseModel):
    """An objective check on a case: an exact citation, requested scope, attribution."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    kind: Literal["cites_reference", "within_scope", "attributed_to", "not_retired", "abstains"]
    value: str


# --- Case -----------------------------------------------------------------------------


class Case(Record):
    """One benchmark question and how it is searched.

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
    search_mode: SearchMode = "standard"
    collections: tuple[str, ...] | None = None
    scopes: dict[str, dict[str, tuple[str, ...]]] = Field(default_factory=dict)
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
    mode: Billing | Literal["offline"]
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
    spend_usd: float | None = None
    reserved_usd: float = 0.0


# --- Passage --------------------------------------------------------------------------


class Passage(Record):
    """A passage's identity and facts at the corpus version the run read. No text."""

    KIND: ClassVar[str] = "passage"

    passage_id: str
    document_id: str
    work_id: str | None = None
    corpus_version: str
    anchor: str | None = None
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

    A stage emits one event per passage it received (or produced, for retrieval). ``kept``
    passages carry ``output_rank``; ``dropped`` ones a verifiable ``reason``; ``merged``
    ones the representative they folded into (``merged_into``); ``not_selected`` is for an
    opaque model omission, where inventing a reason would be a lie.
    """

    KIND: ClassVar[str] = "stage_event"

    attempt_id: str
    stage: str
    stage_seq: int
    parent_stage: str | None = None
    path: RetrievalPathName | None = None
    collection: str | None = None
    passage_id: str
    input_rank: int | None = None
    output_rank: int | None = None
    raw_score: float | None = None
    eligible: bool = True
    decision: Decision
    reason: str | None = None
    merged_into: str | None = None
    source_cap: int | None = None
    cutoff: int | None = None

    @model_validator(mode="after")
    def _decision_shape(self) -> StageEvent:
        if self.decision == "kept" and self.output_rank is None:
            raise ValueError("a kept passage needs output_rank")
        if self.decision != "kept" and self.output_rank is not None:
            raise ValueError("only a kept passage has output_rank")
        if self.decision == "dropped" and not self.reason:
            raise ValueError("a dropped passage needs a reason")
        if self.decision == "merged" and not self.merged_into:
            raise ValueError("a merged passage names merged_into")
        return self


# --- ProviderSpan ---------------------------------------------------------------------


class ProviderSpan(Record):
    """One provider call. Times are monotonic nanoseconds; costs are incremental dollars."""

    KIND: ClassVar[str] = "provider_span"

    span_id: str
    parent_span_id: str | None = None
    attempt_id: str | None = None
    stage: str
    provider: str
    model: str | None = None
    billing: Billing
    start_ns: int
    end_ns: int
    queue_ns: int = 0
    throttle_ns: int = 0
    retries: int = 0
    usage: dict[str, float] = Field(default_factory=dict)
    cache_hit: bool = False
    cost_usd: float | None = None
    standalone_cost_usd: float | None = None

    @model_validator(mode="after")
    def _times(self) -> ProviderSpan:
        if self.end_ns < self.start_ns:
            raise ValueError("span ends before it starts")
        if self.billing != "paid" and self.cost_usd not in (None, 0.0):
            raise ValueError("only a paid span carries production dollars")
        return self


# --- Judgment -------------------------------------------------------------------------


class Judgment(Record):
    """One judge output. ``synthetic`` marks a fixture grade no model produced."""

    KIND: ClassVar[str] = "judgment"

    judgment_id: str
    request_hash: str
    case_id: str
    task: JudgeTask
    subject_hash: str
    passage_id: str | None = None
    rubric_version: str
    backend: JudgeBackend
    model: str | None = None
    effort: str | None = None
    batch_id: str | None = None
    batch_position: int | None = None
    repetition: int = 0
    grade: int | None = Field(default=None, ge=0, le=4)
    complementarity: int | None = Field(default=None, ge=0, le=4)
    holistic: int | None = Field(default=None, ge=0, le=4)
    preference: Literal["A", "B", "tie"] | None = None
    justification: str | None = None
    evidence: str | None = None
    flags: tuple[str, ...] = ()
    valid: bool = True
    abstained: bool = False

    @model_validator(mode="after")
    def _task_shape(self) -> Judgment:
        if not self.valid or self.abstained:
            return self
        if self.task == "passage" and (self.grade is None or self.passage_id is None):
            raise ValueError("a passage judgment needs grade and passage_id")
        if self.task == "set" and (self.complementarity is None or self.holistic is None):
            raise ValueError("a set judgment needs complementarity and holistic grades")
        if self.task == "preference" and self.preference is None:
            raise ValueError("a preference judgment needs A, B or tie")
        return self


# --- Score ----------------------------------------------------------------------------


class Score(Record):
    """A derived score. Recomputable from judgments; never the source of truth."""

    KIND: ClassVar[str] = "score"

    score_id: str
    run_id: str
    arm_id: str
    case_id: str | None = None
    pool_version: str
    profile: str
    eligible: int
    missing: int = 0
    components: dict[str, float | None] = Field(default_factory=dict)
    value: float | None = None
    interval: tuple[float, float] | None = None
    contributing: tuple[str, ...] = ()


RECORD_TYPES: dict[str, type[Record]] = {
    t.KIND: t for t in (Case, Manifest, Attempt, Passage, StageEvent, ProviderSpan, Judgment, Score)
}
