"""Deterministic stand-ins for every provider the pipeline and the judge call.

These are fixture readers for the contracts and the vertical slice: keyed on the
question, returning the fixture's lists. They do not take the runner's step signatures
(vectors, scopes, ``RetrievalPath``s); 2B (#690) owns fakes shaped to those ports.

Each fake serves the answers a fixture recorded and nothing else: asked a question the
fixture does not hold, it raises instead of inventing output. Each bills as ``fake``,
checks the run's :class:`~theoeval.policy.SpendPolicy` before answering (so the offline
policy is exercised on every call), and records a :class:`ProviderSpan` on a fake clock.
None of them imports a client library or opens a socket.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field

from theoeval.fixture import Fixture
from theoeval.policy import SpendPolicy
from theoeval.records import Billing, Judgment, ProviderSpan


class NotInFixture(KeyError):
    """The fixture holds no recorded answer for this request."""


@dataclass
class SpanSink:
    """Collects spans on a fake monotonic clock (1 ms per call)."""

    spans: list[ProviderSpan] = field(default_factory=list)
    clock_ns: int = 0

    def record(self, provider: str, stage: str, attempt_id: str | None) -> None:
        start = self.clock_ns
        self.clock_ns += 1_000_000
        self.spans.append(ProviderSpan(
            span_id=f"fake-{len(self.spans)}", attempt_id=attempt_id, stage=stage, provider=provider,
            billing="fake", start_ns=start, end_ns=self.clock_ns,
        ))


@dataclass
class _Fake:
    fixture: Fixture
    policy: SpendPolicy
    sink: SpanSink
    attempt_id: str | None = None
    name: str = "fake"
    billing: Billing = "fake"

    def _enter(self, stage: str, question: str) -> None:
        self.policy.check(self)
        if question != self.fixture.case.question:
            raise NotInFixture(question)
        self.sink.record(self.name, stage, self.attempt_id)

    def _ids(self, aliases: list[str]) -> list[str]:
        return [self.fixture.spec["aliases"][a] for a in aliases]


@dataclass
class FakeKeywordSearch(_Fake):
    name: str = "fake-fts"

    def search(self, question: str) -> list[str]:
        self._enter("retrieve:fts", question)
        return self._ids(self.fixture.spec["retrieval"]["paths"]["fts"])


@dataclass
class FakeVectorSearch(_Fake):
    name: str = "fake-qdrant"

    def search(self, question: str, path: str) -> list[str]:
        if path not in ("query", "hyde"):
            raise ValueError(path)
        self._enter(f"retrieve:{path}", question)
        return self._ids(self.fixture.spec["retrieval"]["paths"][path])


@dataclass
class FakeHyde(_Fake):
    name: str = "fake-hyde"

    def generate(self, question: str, n: int = 1) -> list[str]:
        self._enter("hyde", question)
        return [f"[fixture hypothetical passage {i + 1}] {question}" for i in range(n)]


@dataclass
class FakeEmbedder(_Fake):
    name: str = "fake-embed"
    dimensions: int = 8

    def embed(self, question: str, texts: list[str]) -> list[list[float]]:
        self._enter("embed", question)
        out = []
        for t in texts:
            digest = hashlib.sha256(t.encode("utf-8")).digest()
            out.append([b / 255.0 for b in digest[: self.dimensions]])
        return out


@dataclass
class FakeCohere(_Fake):
    name: str = "fake-cohere"

    def rerank(self, question: str, passage_ids: list[str]) -> dict[str, float]:
        self._enter("cohere", question)
        back = {v: k for k, v in self.fixture.spec["aliases"].items()}
        scores = self.fixture.spec["cohere"]["scores"]
        missing = [p for p in passage_ids if back.get(p) not in scores]
        if missing:
            raise NotInFixture(f"no Cohere score recorded for {missing}")
        return {p: scores[back[p]] for p in passage_ids}


@dataclass
class FakeListwise(_Fake):
    name: str = "fake-listwise"

    def select(self, question: str, passage_ids: list[str]) -> list[str]:
        self._enter("listwise", question)
        chosen = self._ids(self.fixture.spec["listwise"]["selected"])
        return [p for p in chosen if p in passage_ids]


@dataclass
class FakeJudge(_Fake):
    """Returns the fixture's synthetic grades. 2C's real judge has the same shape."""

    name: str = "fake-judge"

    def grade_passage(self, question: str, passage_id: str) -> Judgment:
        self._enter("judge", question)
        for j in self.fixture.judgments:
            if j.task == "passage" and j.passage_id == passage_id:
                return j
        raise NotInFixture(passage_id)

    def grade_set(self, question: str, set_hash: str) -> Judgment:
        self._enter("judge", question)
        for j in self.fixture.judgments:
            if j.task == "set" and j.subject_hash == set_hash:
                return j
        raise NotInFixture(set_hash)
