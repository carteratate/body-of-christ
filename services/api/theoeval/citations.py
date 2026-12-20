"""A citation source for offline runs of the #728 arms (``citation_retrieval.CitationSource``).

It answers from a fixture keyed by question, as eval2a's ``FakeProposer`` will, and builds
each passage row from the runner-port fakes' passages, so the rest of the search runs on
the same corpus. Nothing here calls a model; ``usage`` and ``latency_ms`` are what the
fixture says, so a test can name them.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from app.rag.steps.citation_retrieval import CitationConfig, CitationRecord, CitationRetrieval
from theoeval.ports import FakePassage


@dataclass
class FakeCitation:
    """One proposed citation and its resolution, as a fixture states it."""

    raw: str
    outcome: str = "resolved"
    passage_ids: tuple[str, ...] = ()
    ineligible: Mapping[str, str] = field(default_factory=dict)
    reason: str | None = None


@dataclass
class FakeAnswer:
    citations: list[FakeCitation]
    exact_reference: bool = False
    usage: dict[str, int] = field(default_factory=lambda: {"input": 900, "output": 60})
    latency_ms: float = 420.0


@dataclass
class FakeCitationSource:
    passages: Mapping[str, FakePassage]
    answers: Mapping[str, FakeAnswer]
    version: str = "fake-resolver-1"
    # Genre and issuer per passage id, for scoped searches; a passage not listed has a row
    # without them, which a genre- or issuer-scoped search cannot check.
    scope_fields: Mapping[str, Mapping[str, str | None]] = field(default_factory=dict)
    calls: list[tuple[str, tuple[str, ...], CitationConfig]] = field(default_factory=list)

    async def retrieve(self, query: str, *, collections: Sequence[str], config: CitationConfig,
                       cost_tracker: Any, scopes: Any = None) -> CitationRetrieval:
        self.calls.append((query, tuple(collections), config))
        answer = self.answers.get(query, FakeAnswer([]))  # zero citations is a normal answer
        records, rows = [], {}
        for rank, c in enumerate(answer.citations, 1):
            ids = (*c.passage_ids, *c.ineligible)
            records.append(CitationRecord(
                rank=rank, raw=c.raw, outcome=c.outcome, reason=c.reason, version=self.version,
                passage_ids=tuple(c.passage_ids), ineligible=dict(c.ineligible),
                collections={pid: self.passages[pid].collection for pid in ids if pid in self.passages},
            ))
            for pid in c.passage_ids:
                if pid in self.passages:
                    rows[pid] = {**self.passages[pid].vector_row(), **self.scope_fields.get(pid, {})}
        return CitationRetrieval(
            citations=records, rows=rows, exact_reference=answer.exact_reference,
            model=f"fake-{config.proposer_model}", latency_ms=answer.latency_ms,
            usage=dict(answer.usage), catalogue_version=f"fake-catalogue-{config.level}",
            prompt_hash="fake",
        )
