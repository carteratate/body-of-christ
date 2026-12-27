"""Run a committed fixture's arms through the contracts into a fresh run directory.

This is the step 1 vertical slice (#688): every provider answer comes from a fake, under
the offline spend policy, and is written through ``artifacts.RunDir`` exactly as a traced
run writes it. Then both scoring profiles are scored into ``derived/`` and the run is
exported to Parquet for the read API and the dashboard.

    cd services/api && .venv/bin/python -m theoeval sample

What is synthetic stays labelled: attempts are ``source="fixture"``, spans bill ``fake``,
judgments are ``backend="synthetic"``, and the stage timings are the spec's hand-written
milliseconds, not measurements.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

from theoeval.artifacts import RunDir, git_sha
from theoeval.export import export_run
from theoeval.fakes import (
    FakeCohere,
    FakeEmbedder,
    FakeHyde,
    FakeJudge,
    FakeKeywordSearch,
    FakeListwise,
    FakeVectorSearch,
    SpanSink,
    _Fake,
)
from theoeval.fixture import Fixture, load_fixture
from theoeval.fixture_build import trace
from theoeval.policy import SpendPolicy
from theoeval.records import ArmConfig, Attempt, Case, Judgment, Manifest, Passage, StageEvent
from theoeval.scoring import PROFILES
from theoeval.scoring_run import score_run


class SampleError(RuntimeError):
    pass


@dataclass
class FakeProviders:
    """Answers ``fixture_build.trace`` through the fakes, so every call passes the spend
    policy and is recorded on the span sink under its attempt."""

    fixture: Fixture
    policy: SpendPolicy
    sink: SpanSink = field(default_factory=SpanSink)

    def __post_init__(self) -> None:
        def make(cls):
            return cls(fixture=self.fixture, policy=self.policy, sink=self.sink)
        self.fts, self.vectors, self.hyde = make(FakeKeywordSearch), make(FakeVectorSearch), make(FakeHyde)
        self.embedder, self.cohere_fake, self.listwise_fake = make(FakeEmbedder), make(FakeCohere), make(FakeListwise)
        self.back = {pid: a for a, pid in self.fixture.spec["aliases"].items()}

    @property
    def question(self) -> str:
        return self.fixture.case.question

    def _on(self, fake: _Fake, attempt_id: str) -> _Fake:
        fake.attempt_id = attempt_id
        return fake

    def _aliases(self, ids: list[str]) -> list[str]:
        return [self.back[i] for i in ids]

    def paths(self, arm: ArmConfig, attempt_id: str) -> dict[str, list[str]]:
        q = self.question
        out = {"fts": self._aliases(self._on(self.fts, attempt_id).search(q))}
        hypotheticals = self._on(self.hyde, attempt_id).generate(q) if arm.hyde else []
        self._on(self.embedder, attempt_id).embed(q, [q, *hypotheticals])
        out["query"] = self._aliases(self._on(self.vectors, attempt_id).search(q, "query"))
        if arm.hyde:
            out["hyde"] = self._aliases(self.vectors.search(q, "hyde"))
        return out

    def cohere(self, aliases: list[str], attempt_id: str) -> dict[str, float]:
        alias = self.fixture.spec["aliases"]
        scores = self._on(self.cohere_fake, attempt_id).rerank(self.question, [alias[a] for a in aliases])
        return {self.back[p]: s for p, s in scores.items()}

    def listwise(self, aliases: list[str], attempt_id: str) -> list[str]:
        alias = self.fixture.spec["aliases"]
        chosen = self._on(self.listwise_fake, attempt_id).select(self.question, [alias[a] for a in aliases])
        return self._aliases(chosen)

    def stages_called(self) -> dict[str, set[str]]:
        out: dict[str, set[str]] = defaultdict(set)
        for s in self.sink.spans:
            if s.attempt_id:
                out[s.attempt_id].add(s.stage)
        return out


def as_running(attempt: Attempt) -> Attempt:
    """The attempt as first written, before it ended: every result field cleared."""
    return attempt.model_copy(update={"completion": "running", "finished_at": None, "outcome": None,
                                      "collection_outcomes": {}, "displayed_set_hash": None})


def score_and_export(rd: RunDir, manifest: Manifest, attempts: list[Attempt], events: list[StageEvent],
                     judgments: list[Judgment], passages: dict[str, Passage], cases: dict[str, Case]) -> None:
    for profile in PROFILES.values():
        rd.write_derived(f"scores-{profile.name}",
                         score_run(manifest, attempts, events, judgments, profile, passages, cases))
    export_run(rd)


def default_run_id(fixture: str, now: datetime) -> str:
    return f"sample-{fixture}-{now.strftime('%Y%m%dT%H%M%S%fZ')}"


def run_sample(fixture: str = "prayer", home: Path | None = None, run_id: str | None = None) -> RunDir:
    fx = load_fixture(fixture)
    now = datetime.now(UTC)
    run_id = run_id or default_run_id(fixture, now)
    manifest = Manifest.model_validate({
        **fx.manifest.model_dump(), "run_id": run_id, "created_at": now, "git_sha": git_sha(),
        "metric_version": "scoring-v1",
    })
    if manifest.mode != "offline":
        raise SampleError("a sample run is offline")
    policy = SpendPolicy.from_manifest(manifest)
    providers = FakeProviders(fx, policy)

    records = trace(fx.spec, fx.passages, run_id, providers)
    attempts: list[Attempt] = records["attempts.jsonl"]

    # A disabled stage makes no call, and every stage the spec times was called.
    called = providers.stages_called()
    for a in attempts:
        timed = set(fx.spec["timings_ms"][a.arm_id])
        if called[a.attempt_id] != timed:
            raise SampleError(f"{a.arm_id} called {sorted(called[a.attempt_id])}; the spec times {sorted(timed)}")

    rd = RunDir.create(manifest, home)
    rd.append(fx.case)
    # The fixture's public-domain text beside the records, as a live run writes its own:
    # calibration takes only a source run that carries its texts (judging.md).
    from theoeval.calibration.sources import TEXTS, write_texts

    write_texts(rd.path / TEXTS, {p.content_sha256: fx.texts[p.content_sha256] for p in fx.passages.values()})
    for p in fx.passages.values():
        rd.append(p)
    for a in attempts:
        rd.append(as_running(a))
    for e in records["stage_events.jsonl"]:
        rd.append(e)
    for s in records["provider_spans.jsonl"]:
        rd.append(s)

    # Judging: every passage any arm saw (the pool, across arms), then each displayed set.
    judge = FakeJudge(fixture=fx, policy=policy, sink=providers.sink)
    pool = list(dict.fromkeys(e.passage_id for e in records["stage_events.jsonl"]))
    judgments: list[Judgment] = [judge.grade_passage(fx.case.question, p) for p in pool]
    judgments += [judge.grade_set(fx.case.question, a.displayed_set_hash or "") for a in attempts]
    for j in judgments:
        rd.append(j)
    for s in providers.sink.spans:
        if s.stage == "judge":
            rd.append(s.model_copy(update={"span_id": f"{run_id}:{s.span_id}"}))
    for a in attempts:
        rd.append(a)

    score_and_export(rd, manifest, attempts, records["stage_events.jsonl"], judgments, fx.passages,
                     {fx.case.case_id: fx.case})
    return rd
