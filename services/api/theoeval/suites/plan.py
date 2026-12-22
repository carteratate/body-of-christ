"""The deterministic execution plan for one run, and its dry-run summary.

A plan is one suite under one scenario, crossed with the arms and repetitions: one
:class:`PlanItem` per (case, arm, repetition), which is exactly one Attempt's identity.
The same inputs always give the same items in the same order and the same
``plan_hash``; the run records that hash (``Manifest.scope["plan_hash"]``) and a resume
under a different plan is refused (``recovery.check_resume``).

Order: repetitions run in turn; within one, cases come in a seeded shuffle and each
case's arms in their own seeded shuffle, so arms are interleaved rather than run in
blocks (load and time-of-day bias fall evenly). Arms are sorted by id first, so the
order they are passed in changes nothing.

The dry run (:meth:`ExecutionPlan.dry_run`) is the default: it reports the resolved
search, the arms, combinations that cannot run and why, unique retrieval captures (arms
with one retrieval shape share a capture per case and repetition), cache hits, estimated
provider requests by stage and the judge workload's upper bound. It calls nothing.
"""

from __future__ import annotations

import dataclasses
import json
import random
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from theoeval.hashing import sha256
from theoeval.records import ArmConfig
from theoeval.suites.defaults import SearchSpec, fresh_visitor
from theoeval.suites.fingerprints import code_hashes, stage_fingerprint
from theoeval.suites.scenarios import NotApplicable, resolve, scenario
from theoeval.suites.suite import Suite

PLAN_VERSION = 1


@dataclass(frozen=True)
class CorpusIdentity:
    """Which corpus a capture read: the publication and the resolved vector index."""

    publication: str
    vector_index: str
    embedding_version: str

    def to_json(self) -> dict[str, str]:
        return dataclasses.asdict(self)

    @property
    def unresolved(self) -> list[str]:
        """The parts nobody named. A real run refuses them, and so does the capture cache."""
        return unresolved(self.to_json())


UNRESOLVED = "unresolved"


def unresolved(corpus: Mapping[str, Any]) -> list[str]:
    return [k for k in ("publication", "vector_index", "embedding_version")
            if str(corpus.get(k) or UNRESOLVED).strip().lower() in (UNRESOLVED, "unknown")]


@dataclass(frozen=True)
class PlanItem:
    seq: int
    case_id: str
    arm_id: str
    repetition: int
    search: SearchSpec
    capture_key: str

    @property
    def item_id(self) -> str:
        return f"{self.case_id}:{self.arm_id}:r{self.repetition}"

    def to_json(self) -> dict[str, Any]:
        return {
            "seq": self.seq, "case_id": self.case_id, "arm_id": self.arm_id,
            "repetition": self.repetition, "search": self.search.to_json(), "capture_key": self.capture_key,
        }


@dataclass(frozen=True)
class InvalidArm:
    arm_id: str
    reason: str


def retrieval_models() -> dict[str, Any]:
    """The models production retrieval calls, as configured: the same fields
    run_eval_suite.py's capture fingerprint records. A changed HyDE, genre-selector or
    embedding model changes every capture key. The HyDE prompts are code, covered by the
    retrieval implementation hashes."""
    from app.config import settings

    return {
        "hyde": settings.hyde_luna_model if settings.hyde_passage_provider == "luna" else settings.hyde_model,
        "hyde_passage_provider": settings.hyde_passage_provider,
        "hyde_genre_selector": (
            settings.hyde_genre_luna_model if settings.hyde_genre_provider == "luna" else settings.hyde_model
        ),
        "hyde_genre_provider": settings.hyde_genre_provider,
        "embedding": settings.embedding_model,
    }


def retrieval_settings() -> dict[str, Any]:
    """The settings-level retrieval defaults the runner reads at call time, which an arm
    that does not pin its own falls back to: the same thresholds run_eval_suite.py's
    capture fingerprint records."""
    from app.config import settings

    return {
        "candidate_multiplier": settings.candidate_multiplier,
        "hyde_luna_concurrency": settings.hyde_luna_concurrency,
        "cohere_max_pool": settings.cohere_max_pool,
        "retrieval_k_min": settings.retrieval_k_min,
        "retrieval_k_max": settings.retrieval_k_max,
        "rrf_k": settings.rrf_k,
        "qdrant_oversampling": settings.qdrant_oversampling,
        "qdrant_rescore": settings.qdrant_rescore,
    }


def registry_pipeline(name: str):
    """A pipeline by name: a registry entry, a Fastlane arm (``fastlane_<code>``), a
    path-subset arm (``paths_<bits>``) or a citation arm (``cite_...``, #728), the last
    three kept out of PIPELINES on purpose. None when there is no such pipeline."""
    from app.rag.pipelines.registry import FASTLANE_ARMS, PATH_ARMS, PIPELINES, citation_arm

    if name in PIPELINES:
        return PIPELINES[name]
    if name.startswith("cite_"):
        try:
            return citation_arm(name)
        except ValueError:
            return None
    for prefix, arms in (("fastlane_", FASTLANE_ARMS), ("paths_", PATH_ARMS)):
        if name.startswith(prefix):
            return arms.get(name.removeprefix(prefix))
    return None


def retrieval_shape(arm: ArmConfig) -> dict[str, Any] | InvalidArm:
    """What decides an arm's candidates. Arms with equal shapes share one capture.

    An arm that pins a registry pipeline takes that pipeline's RetrievalConfig whole, so
    every per-pipeline retrieval setting (RRF k, keyword mode, oversampling, the HyDE
    models and sample) is in the shape; otherwise the arm's ``settings["retrieval"]``."""
    if arm.pipeline is not None:
        config = registry_pipeline(arm.pipeline)
        if config is None:
            return InvalidArm(arm.arm_id, f"no registry pipeline {arm.pipeline!r}")
        actual = (config.retrieval.hyde, config.rerank.use_cohere, config.rerank.llm_provider is not None)
        claimed = (arm.hyde, arm.dedicated_rerank, arm.listwise_rerank)
        if actual != claimed:
            code = "".join("1" if b else "0" for b in actual)
            return InvalidArm(arm.arm_id, f"{arm.pipeline} is arm {code}, the arm says {arm.code}")
        citation = getattr(config, "citation", None)
        if citation is not None and citation.mode == "alone":
            # #728 configuration 1 retrieves nothing: its candidates are its citations.
            return {"citation_alone": dataclasses.asdict(citation)}
        return {"pipeline_retrieval": dataclasses.asdict(config.retrieval)}
    return {"hyde": arm.hyde, "retrieval": dict(arm.settings.get("retrieval", {}))}


@dataclass(frozen=True)
class ExecutionPlan:
    suite: str
    dataset_hash: str
    subset_hash: str
    scenario_id: str
    defaults: SearchSpec
    arms: tuple[ArmConfig, ...]
    repetitions: int
    seed: int
    corpus: CorpusIdentity
    items: tuple[PlanItem, ...]
    not_applicable: tuple[NotApplicable, ...]
    invalid_arms: tuple[InvalidArm, ...]
    # capture_key -> the inputs build_plan fingerprinted for it, so a live run can store a
    # capture under exactly that key (StageCache.put("retrieval", inputs, ...)). Derived
    # from the fields above, so it is not part of plan_hash.
    capture_inputs: Mapping[str, Mapping[str, Any]] = dataclasses.field(default_factory=dict, compare=False)
    # The exhaustive diagnostic mode: how many times deeper to look for early discards
    # (theoeval.discards); 0 is off. It is in every capture key when on, so also in plan_hash.
    exhaustive: int = 0

    @property
    def plan_hash(self) -> str:
        return sha256(json.dumps([
            "plan", PLAN_VERSION, self.suite, self.dataset_hash, self.subset_hash, self.scenario_id,
            self.defaults.to_json(), [a.model_dump(mode="json") for a in self.arms], self.repetitions,
            self.seed, self.corpus.to_json(), [i.to_json() for i in self.items],
        ], sort_keys=True))

    def attempt_id(self, item: PlanItem, try_number: int) -> str:
        """Attempt ids are derived, so a resumed run names its retries the same way."""
        return f"{item.item_id}:t{try_number}"

    def manifest_scope(self) -> dict[str, Any]:
        """What the run's Manifest.scope records about the plan."""
        return {
            "scenario": self.scenario_id, "plan_hash": self.plan_hash, "plan_version": PLAN_VERSION,
            "fresh_visitor": self.defaults.to_json(), "repetitions": self.repetitions, "seed": self.seed,
            **({"exhaustive": self.exhaustive} if self.exhaustive else {}),
        }

    def dry_run(self, cached_keys: frozenset[str] = frozenset()) -> dict[str, Any]:
        arms = {a.arm_id: a for a in self.arms}
        captures: dict[str, PlanItem] = {}
        for item in self.items:
            captures.setdefault(item.capture_key, item)
        cached = sorted(k for k in captures if k in cached_keys)
        requests: Counter[str] = Counter()
        for key, item in captures.items():
            if key in cached_keys:
                continue
            n = len(item.search.collections)
            requests["embed"] += 1
            requests["retrieve:fts"] += n
            requests["retrieve:query"] += n
            if arms[item.arm_id].hyde:
                requests["hyde"] += 1
                requests["retrieve:hyde"] += n
        cards = 0
        for item in self.items:
            arm, n = arms[item.arm_id], len(item.search.collections)
            if arm.dedicated_rerank:
                requests["cohere"] += n
            if arm.listwise_rerank:
                requests["listwise"] += 1
            cards += item.search.quota * n
        return {
            "suite": self.suite, "scenario": self.scenario_id, "plan_hash": self.plan_hash,
            "fresh_visitor": self.defaults.to_json(),
            "arms": [{"arm_id": a.arm_id, "code": a.code, "pipeline": a.pipeline} for a in self.arms],
            "repetitions": self.repetitions,
            "cases": len({i.case_id for i in self.items}),
            "attempts": len(self.items),
            "not_applicable": [dataclasses.asdict(n) for n in self.not_applicable],
            "invalid_arms": [dataclasses.asdict(a) for a in self.invalid_arms],
            "unique_captures": len(captures),
            "cached_captures": len(cached),
            "captures_to_run": len(captures) - len(cached),
            # Requests before retries. HyDE counts one generation request per capture;
            # a sampled or multi-genre HyDE makes more. Not a spend forecast.
            "estimated_provider_requests": dict(sorted(requests.items())),
            "judge_upper_bound": {
                "displayed_cards": cards,
                "set_judgments": len(self.items),
            },
            "live_calls": "none: this is a dry run",
        }


def build_plan(
    suite: Suite,
    scenario_id: str,
    arms: Sequence[ArmConfig],
    *,
    corpus: CorpusIdentity,
    repetitions: int = 1,
    seed: int = 0,
    defaults: SearchSpec | None = None,
    models: Mapping[str, Any] | None = None,
    settings: Mapping[str, Any] | None = None,
    prompts: Mapping[str, str] | None = None,
    implementation: Mapping[str, str] | None = None,
    exhaustive: int = 0,
) -> ExecutionPlan:
    """The plan for ``suite`` under one scenario. ``defaults`` defaults to the checked
    fresh-visitor search, ``models`` to the configured retrieval models
    (:func:`retrieval_models`), ``settings`` to the retrieval defaults
    (:func:`retrieval_settings`), ``implementation`` to the retrieval code's hashes;
    ``prompts`` names any prompt not in that code."""
    if repetitions < 1:
        raise ValueError("a plan has at least one repetition")
    ids = [a.arm_id for a in arms]
    if len(ids) != len(set(ids)):
        raise ValueError("arm ids must be unique")
    sc = scenario(scenario_id)
    defaults = defaults or fresh_visitor()
    impl = dict(implementation) if implementation is not None else code_hashes("retrieval")
    models = dict(models) if models is not None else retrieval_models()
    retrieval_defaults = dict(settings) if settings is not None else retrieval_settings()
    if exhaustive:
        if exhaustive < 2:
            raise ValueError("the exhaustive mode looks at least twice as deep as the search")
        # Its captures are its own: a normal one has no early discards to replay.
        retrieval_defaults["exhaustive"] = exhaustive
    arms = sorted(arms, key=lambda a: a.arm_id)

    shapes: dict[str, dict[str, Any]] = {}
    invalid: list[InvalidArm] = []
    for arm in arms:
        shape = retrieval_shape(arm)
        if isinstance(shape, InvalidArm):
            invalid.append(shape)
        else:
            shapes[arm.arm_id] = shape
    runnable = [a for a in arms if a.arm_id in shapes]

    searches: dict[str, SearchSpec] = {}
    skipped: list[NotApplicable] = []
    for case in suite.cases:
        spec = resolve(case, sc, defaults)
        if isinstance(spec, NotApplicable):
            skipped.append(spec)
        else:
            searches[case.case_id] = spec
    questions = {c.case_id: c.question for c in suite.cases}

    rng = random.Random(int(sha256(json.dumps(
        ["order", seed, suite.subset_hash, scenario_id, sorted(ids), repetitions])) [:16], 16))
    items: list[PlanItem] = []
    capture_inputs: dict[str, dict[str, Any]] = {}
    case_ids = [c.case_id for c in suite.cases if c.case_id in searches]
    for rep in range(repetitions):
        for case_id in rng.sample(case_ids, len(case_ids)):
            for arm in rng.sample(runnable, len(runnable)):
                inputs = {
                    "question": questions[case_id], "search": searches[case_id], "corpus": corpus,
                    "retrieval_shape": shapes[arm.arm_id], "settings": retrieval_defaults, "models": models,
                    "prompts": dict(prompts or {}), "implementation": impl, "draw": rep,
                }
                key = stage_fingerprint("retrieval", inputs)
                capture_inputs.setdefault(key, inputs)
                items.append(PlanItem(len(items), case_id, arm.arm_id, rep, searches[case_id], key))

    return ExecutionPlan(
        suite=suite.name, dataset_hash=suite.dataset_hash, subset_hash=suite.subset_hash,
        scenario_id=scenario_id, defaults=defaults, arms=tuple(runnable), repetitions=repetitions,
        seed=seed, corpus=corpus, items=tuple(items), not_applicable=tuple(skipped),
        invalid_arms=tuple(invalid), capture_inputs=capture_inputs, exhaustive=exhaustive,
    )
