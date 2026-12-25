"""A comparison's spec: what it may say, and what it resolves to.

A spec is refused when it names a model the catalogue lacks, a setting the model does not
accept, a held-back question or an unknown key, so a typing error costs nothing. Resolving it
gives a :class:`Plan` that names every input by hash. Two plans with one fingerprint ask the
same things of the same models.
"""

from __future__ import annotations

import dataclasses
import json
import random
from collections.abc import Sequence
from datetime import date
from decimal import Decimal
from functools import cache
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from theoeval.final_selection.arms import ALL, Arm, Design, Policy, declare
from theoeval.final_selection.freeze import Frozen, frozen_ids, read
from theoeval.final_selection.prompts import COMPARABLE, PRODUCTION, version
from theoeval.hashing import sha256
from theoeval.judge.rubrics import RUBRICS
from theoeval.suites.partitions import refuse_holdout
from theoeval.suites.suite import load_suite

HERE = Path(__file__).resolve().parent
CATALOG, SPECS = HERE / "catalog.yaml", HERE / "specs"
Provider = Literal["openai", "anthropic", "google"]
SELECTIONS: dict[str, Policy] = {"production": ALL}
# Extra request fields a spec may set. Anything else is refused: a field the adapter sets itself would
# change what is compared, and one that changes the price (a service tier, several answers) would
# make the spending cap wrong.
PARAMS: dict[str, frozenset[str]] = {
    "openai": frozenset({"verbosity", "temperature", "top_p", "seed"}),
    "anthropic": frozenset({"temperature", "top_p", "top_k"}),
    "google": frozenset({"safetySettings"}),
}
SUITES = ("development-75", "fresh-30", "development-30")


class SpecError(ValueError):
    """The spec asks for something that cannot or may not be run."""


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Price(_Strict):
    up_to: int | None = None
    input: Decimal
    cached: Decimal
    cache_write: Decimal
    output: Decimal


class ModelFacts(_Strict):
    provider: Provider
    source: str
    reasoning: tuple[str, ...]
    context: int
    max_output: int
    tokens_vs_luna: float = 1.0
    prices: tuple[Price, ...]

    @model_validator(mode="after")
    def _ends_open(self) -> ModelFacts:
        if not self.prices or self.prices[-1].up_to is not None or any(p.up_to is None for p in self.prices[:-1]):
            raise ValueError("every price row but the last says up_to, and the last does not")
        return self

    def price(self, prompt_tokens: int) -> Price:
        return next(p for p in self.prices if p.up_to is None or prompt_tokens <= p.up_to)


class RestOfSearch(_Strict):
    usd: float
    usd_source: str
    seconds: float
    seconds_source: str


class Catalog(_Strict):
    version: str
    checked: date
    models: dict[str, ModelFacts]
    rest_of_search: RestOfSearch


@cache
def catalog(path: Path = CATALOG) -> Catalog:
    return Catalog.model_validate(yaml.safe_load(path.read_text("utf-8")))


class Entry(_Strict):
    """One model to compare."""

    model: str
    provider: Provider
    reasoning: str
    # The most the answer may hold, its reasoning included. The model is not told, so a higher
    # limit changes nothing but how long an answer may run before it is cut off.
    max_output_tokens: int = Field(default=8192, ge=1024)
    # Extra fields for that provider's request, sent as written; ``PARAMS`` lists the ones allowed.
    params: dict[str, Any] = Field(default_factory=dict)
    prompt: str | None = None  # this entry's own instructions; the spec's when left out
    label: str | None = None
    name: str | None = Field(default=None, pattern=r"^[a-z0-9.-]+$")  # when two entries would share one
    # Use the answers an earlier experiment saved for this model instead of asking again.
    saved_answers: str | None = None
    saved_repeat: int = Field(default=0, ge=0, le=2)  # which of its saved answers; 0 is the experiment's own

    @property
    def key(self) -> str:
        return self.name or f"{self.model}-{self.reasoning}" + self._saved("-saved-{}", "-repeat-{}")

    @property
    def title(self) -> str:
        return self.label or f"{self.model}, reasoning {self.reasoning}" + self._saved(" (answers saved by {}", ", repeat {}", ")")

    def _saved(self, who: str, which: str, end: str = "") -> str:
        if not self.saved_answers:
            return ""
        return who.format(self.saved_answers) + (which.format(self.saved_repeat) if self.saved_repeat else "") + end


class JudgeSettings(_Strict):
    model: Literal["claude-opus-5-6"] = "claude-opus-5-6"
    effort: Literal["high"] = "high"
    via: Literal["claude-subscription"] = "claude-subscription"
    # Whose lists the judge also reads side by side with the baseline's: nobody's, every model's, or those of the models named.
    side_by_side: Literal["none", "baseline"] | tuple[str, ...] = "baseline"


class Limits(_Strict):
    max_usd: Decimal = Field(gt=0, le=50)
    concurrency: int = Field(default=1, ge=1, le=4)
    tries: int = Field(default=3, ge=1, le=5)
    timeout_seconds: float = Field(default=180, gt=0, le=600)
    backoff_seconds: float = Field(default=5, ge=0, le=120)


class Spec(_Strict):
    experiment: str = Field(pattern=r"^exp\d{3}$")
    title: str
    stage: Literal["final_reranker"] = "final_reranker"
    candidates: str = "exp006"           # whose frozen candidates every model reads
    questions: str | tuple[str, ...]     # a suite's name, or question IDs
    prompt: str = PRODUCTION
    selection: str = "production"
    baseline: str                        # the key of the model the others are read against
    models: tuple[Entry, ...] = Field(min_length=2)
    repetitions: int = Field(default=1, ge=1, le=5)
    seed: int = 0
    # Lay the cards out afresh for every repeat, as production does for every search. Each entry reads
    # the same layouts, and the first answer keeps the saved one.
    reshuffle: bool = False
    scoring: Literal["original"] = "original"
    judge: JudgeSettings = JudgeSettings()
    limits: Limits
    holdout: Literal["forbidden"] = "forbidden"

    @field_validator("models")
    @classmethod
    def _known(cls, models: tuple[Entry, ...]) -> tuple[Entry, ...]:
        facts = catalog().models
        for e in models:
            if (f := facts.get(e.model)) is None:
                raise ValueError(f"{e.model} is not in catalog.yaml: add its price, limits and settings first")
            if f.provider != e.provider:
                raise ValueError(f"{e.model} is a {f.provider} model, not {e.provider}")
            if e.reasoning not in f.reasoning:
                raise ValueError(f"{e.model} takes reasoning {', '.join(f.reasoning)}; not {e.reasoning}")
            if e.max_output_tokens > f.max_output:
                raise ValueError(f"{e.model} writes at most {f.max_output} tokens")
            if extra := set(e.params) - PARAMS[e.provider]:
                raise ValueError(f"params may set {', '.join(sorted(PARAMS[e.provider]))} for {e.provider}; not {', '.join(sorted(extra))}")
        asked = [json.dumps(e.model_dump(exclude={"label", "name"}), sort_keys=True) for e in models]
        if len(set(asked)) < len(asked):
            raise ValueError("two entries ask the same model with the same settings; to ask it more than once, use repetitions")
        keys = [e.key for e in models]
        if dup := sorted({k for k in keys if keys.count(k) > 1}):
            raise ValueError(f"two models share the name {dup[0]}: give one a `name`")
        return models

    @model_validator(mode="after")
    def _whole(self) -> Spec:
        if self.baseline not in {e.key for e in self.models}:
            raise ValueError(f"baseline {self.baseline} is not one of the models: {', '.join(e.key for e in self.models)}")
        if isinstance(named := self.judge.side_by_side, tuple):
            can = [e.key for e in self.models if e.key != self.baseline and not e.saved_answers]
            if wrong := sorted(set(named) - set(can)):
                raise ValueError(f"side_by_side names {', '.join(wrong)}; it may name {', '.join(can)}")
        if self.experiment == self.candidates:
            raise ValueError(f"{self.experiment} already holds its own answers: give the comparison a number of its own")
        for p in {self.prompt, *(e.prompt for e in self.models if e.prompt)}:
            if p not in COMPARABLE:
                raise ValueError(f"no prompt {p}; known: {', '.join(COMPARABLE)}")
        if any(e.saved_answers and e.prompt for e in self.models):
            raise ValueError("saved answers were given to the spec's prompt; they cannot name another")
        if self.selection not in SELECTIONS:
            raise ValueError(f"no selection policy {self.selection}; known: {', '.join(SELECTIONS)}")
        return self

    @property
    def side_by_side(self) -> list[str]:
        """The models whose lists the judge reads next to the baseline's."""
        named = self.judge.side_by_side
        return [e.key for e in self.models if e.key != self.baseline and not e.saved_answers
                and (named == "baseline" or (named != "none" and e.key in named))]

    def entry(self, key: str) -> Entry:
        return next(e for e in self.models if e.key == key)

    def prompt_of(self, e: Entry) -> str:
        return e.prompt or self.prompt


def load(path: str | Path, *, questions: str | Sequence[str] | None = None, models: Sequence[str] | None = None,
         repetitions: int | None = None) -> Spec:
    """Read a spec: a file, or the name of one in ``specs/``. ``questions``, ``models`` (keys; the
    baseline always stays) and ``repetitions`` narrow or widen it without editing the file."""
    p = Path(path)
    if not p.exists() and p.suffix == "":
        p = SPECS / f"{path}.yaml"
    if not p.exists():
        raise SpecError(f"no spec {path}; known: {', '.join(sorted(s.stem for s in SPECS.glob('*.yaml')))}")
    raw = yaml.safe_load(p.read_text("utf-8"))
    if questions is not None:
        raw["questions"] = questions if isinstance(questions, str) else list(questions)
    if repetitions is not None:
        raw["repetitions"] = repetitions
    spec = Spec.model_validate(raw)
    if models is not None:
        if unknown := set(models) - {e.key for e in spec.models}:
            raise SpecError(f"no model {', '.join(sorted(unknown))}; known: {', '.join(e.key for e in spec.models)}")
        kept = tuple(e for e in spec.models if e.key in {*models, spec.baseline})
        judge = spec.judge
        if isinstance(judge.side_by_side, tuple):  # a model left out is not compared either
            judge = judge.model_copy(update={"side_by_side": tuple(k for k in judge.side_by_side if k in {e.key for e in kept})})
        spec = spec.model_copy(update={"models": kept, "judge": judge})
    return spec


def case_ids(spec: Spec) -> tuple[str, ...]:
    ids = load_suite(spec.questions).case_ids if isinstance(spec.questions, str) else spec.questions
    if len(set(ids)) != len(ids):
        raise SpecError("a question is listed twice")
    refuse_holdout(ids)
    return tuple(ids)


def suite_of(spec: Spec, ids: Sequence[str]) -> str:
    """The suite a run of these questions belongs to."""
    if isinstance(spec.questions, str):
        return spec.questions
    for name in reversed(SUITES):
        if set(ids) <= set(load_suite(name).case_ids):
            return name
    raise SpecError("the questions are not all development questions")


class Plan:
    """A spec with every input found and named by hash."""

    def __init__(self, spec: Spec, home: Path | None = None) -> None:
        self.spec, self.home = spec, home
        self.case_ids = case_ids(spec)
        have = set(frozen_ids(home, experiment=spec.candidates))
        if lacking := [c for c in self.case_ids if c not in have]:
            raise SpecError(f"{spec.candidates} has no frozen candidates for {', '.join(lacking)}")
        self.frozen: dict[str, Frozen] = {c: read(c, home, experiment=spec.candidates) for c in self.case_ids}
        self.catalog = catalog()

    @property
    def draws(self) -> range:
        return range(self.spec.repetitions)

    def cards(self, case_id: str, draw: int = 0) -> Frozen:
        """The question's candidates, laid out as this repeat reads them."""
        f = self.frozen[case_id]
        if not (self.spec.reshuffle and draw):
            return f
        order = list(f.pool)
        random.Random(f"{self.spec.experiment}:{case_id}:{draw}").shuffle(order)
        return dataclasses.replace(f, order=order)

    def resolved(self) -> dict[str, Any]:
        """The whole configuration, as recorded with a run and shown on the dashboard."""
        s, cat = self.spec, self.catalog
        said = json.loads(s.model_dump_json())
        # Left out when unused, so a comparison made before these existed keeps its fingerprint.
        if not s.reshuffle:
            del said["reshuffle"]
        for e in said["models"]:
            if e["prompt"] is None:
                del e["prompt"]
        own = sorted({e.prompt for e in s.models if e.prompt})
        return {
            "spec": said, "questions": list(self.case_ids),
            "candidates": {c: f.digest for c, f in self.frozen.items()},
            "prompt": {"name": s.prompt, "sha256": version(s.prompt)["sha256"]},
            **({"own_prompts": {p: version(p)["sha256"] for p in own}} if own else {}),
            "judge": {**s.judge.model_dump(), "rubrics": {k: r.version for k, r in sorted(RUBRICS.items())}},
            "catalog": {"version": cat.version, "checked": cat.checked.isoformat(),
                        "models": {e.model: json.loads(cat.models[e.model].model_dump_json()) for e in s.models}},
        }

    @property
    def fingerprint(self) -> str:
        said = self.resolved()
        said["catalog"] = said["catalog"]["models"]  # rereading the price pages changes nothing by itself
        return sha256(json.dumps(said, sort_keys=True, ensure_ascii=False))

    def design(self) -> Design:
        """The run's setups: one per model, all with the same selection rules."""
        s = self.spec
        policy = SELECTIONS[s.selection]
        arms = [Arm(e.key, chr(65 + i) if i < 26 else str(i), e.title,
                    f"{e.model} from {e.provider}, reasoning {e.reasoning}, scores the candidates with the {s.prompt_of(e)} prompt. "
                    + (f"Its answers were saved by {e.saved_answers}. " if e.saved_answers else "")
                    + "Then production's own rules pick.", e.key, policy) for i, e in enumerate(s.models)]
        base = s.entry(s.baseline)
        others = [e for e in s.models if e.key != s.baseline]
        pairs = [(s.baseline, k) for k in s.side_by_side]
        return declare(s.experiment, arms, s.baseline, [(s.baseline, e.key, f"{e.title} instead of {base.title}") for e in others], pairs)

    def schedule(self) -> list[tuple[str, str, int]]:
        """(question, model, repeat) in the order they are asked.

        The shortest and the longest list of candidates come first, so a model that cannot take
        the request is found at once. Within each question the models take turns, one place later
        each time, so none is always first or always follows the same one."""
        s = self.spec
        keys = [e.key for e in s.models if not e.saved_answers]
        rng = random.Random(f"{s.experiment}:{s.seed}")
        rng.shuffle(keys)
        size = {c: len(f.pool) for c, f in self.frozen.items()}
        by_size = sorted(self.case_ids, key=lambda c: (size[c], c))
        ends = list(dict.fromkeys((by_size[0], by_size[-1])))
        rest = [c for c in self.case_ids if c not in ends]
        rng.shuffle(rest)
        out = []
        for d in self.draws:
            for n, case in enumerate((*ends, *rest)):
                # Forward on one question and backward on the next, so neighbours change too.
                turn, way = n + d, -1 if n % 2 else 1
                order = [keys[(turn + way * i) % len(keys)] for i in range(len(keys))]
                out += [(case, k, d) for k in order]
        return out

    def first_pair(self) -> tuple[str, ...]:
        return tuple(dict.fromkeys(c for c, _, _ in self.schedule()))[:2]
