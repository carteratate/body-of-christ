"""eval2a's proposer and resolver as the citation arms' source (#728, PR B).

``citation_retrieval.CitationSource`` is what the #728 arms ask for their citations. This
adapter answers it with eval2a's pieces: ``theoeval.proposer.Proposer`` names citations
from the catalogue, ``app.citations.resolve`` turns each into passages (scoped to the
search's collections), and ``CitationSetup.rows`` supplies each eligible passage's row in
the retrieval shape the runner already reads.

**Genre and issuer.** A row carries ``genre`` and ``issuer`` only when the index's own row
knows them (``PassageRow.scope_fields_known``). Otherwise both keys are left out, so a
genre- or issuer-scoped search marks the passage ``scope_unchecked`` instead of reading a
None as "no genre" and admitting it under every selection.

**Cost.** ``propose_once`` records the proposer's usage on the search's cost tracker under
``PROPOSER_STEP``. ``Completion.usage`` counts ``input`` apart from ``cache_read`` and
``cache_write``; the three are summed at the input price, except that a cache write on a
Claude model counts double (Anthropic bills a write at 1.25x input for 5 minutes, 2x for an
hour), so the estimate is an upper one for either provider. A port that reports input as
OpenAI's ``prompt_tokens`` (cached included) is counted twice over: safe, never under.
``theoeval.live`` wraps the call in its paid seam and its proposal cache; offline callers
use ``propose_once`` as it is.

Nothing here opens a network connection: the proposer's port does, and only a live port
would (none exists until Carter approves one).
"""
from __future__ import annotations

import asyncio
import dataclasses
from collections.abc import Awaitable, Callable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from app.citations import Citation, PassageRow, is_exact_reference, resolve
from app.rag.steps.citation_retrieval import CitationConfig, CitationRecord, CitationRetrieval
from app.rag.steps.cost_tracker import CostTracker
from theoeval.proposer import Proposal, Proposer

PROPOSER_STEP = "citation_proposer"
SCOPE_FIELDS = ("genre", "issuer")

RowLookup = Callable[[Sequence[str]], Mapping[str, Mapping[str, Any]]]
ProposeFn = Callable[[str, tuple[str, ...], CitationConfig, CostTracker], Awaitable[Proposal]]


@dataclass
class CitationSetup:
    """What a run needs to run citation arms: the proposer (its port and the index its
    catalogue and the resolver share) and a passage-row lookup by id."""

    proposer: Proposer
    rows: RowLookup
    _by_id: dict[str, PassageRow] = field(default_factory=dict, init=False, repr=False)

    def __post_init__(self) -> None:
        self._by_id = {r.passage_id: r for w in self.proposer.index.works.values() for r in w.rows}

    def index_row(self, passage_id: str) -> PassageRow | None:
        return self._by_id.get(passage_id)

    def worst_tokens(self, level: str, collections: Sequence[str]) -> tuple[int, int]:
        """(input, output) tokens one proposer call can use at most (``Proposer.worst_case_tokens``)."""
        return self.proposer.worst_case_tokens(level, tuple(collections))  # type: ignore[arg-type]

    def catalogue_version(self, level: str, collections: Sequence[str]) -> str:
        return self.proposer.catalogue(level, tuple(collections)).version  # type: ignore[arg-type]


def record_usage(tracker: CostTracker, proposal: Proposal) -> None:
    u = proposal.usage
    if not u:
        return
    write = u.get("cache_write", 0) * (2 if proposal.model.startswith("claude") else 1)
    tracker.record(PROPOSER_STEP, proposal.model, int(u.get("input", 0) + u.get("cache_read", 0) + write),
                   int(u.get("output", 0)))


async def propose_once(setup: CitationSetup, question: str, collections: tuple[str, ...],
                       config: CitationConfig, tracker: CostTracker) -> Proposal:
    """One proposer call, its usage recorded on ``tracker``. The port is synchronous, so it
    runs in a thread."""
    proposal = await asyncio.to_thread(setup.proposer.propose, question, collections=collections,
                                       level=config.level, model=config.proposer_model)
    record_usage(tracker, proposal)
    return proposal


def proposal_to_json(p: Proposal) -> dict[str, Any]:
    return dataclasses.asdict(p)


def proposal_from_json(value: Mapping[str, Any]) -> Proposal:
    return Proposal(**{**value, "citations": tuple(Citation(**c) for c in value["citations"]),
                       "usage": dict(value["usage"])})


def _raw(c: Citation) -> str:
    return c.raw or " ".join(x for x in (c.author, c.work, c.locator) if x)


@dataclass
class ProposerCitationSource:
    """``CitationSource`` over a ``CitationSetup``. ``propose`` defaults to ``propose_once``."""

    setup: CitationSetup
    propose: ProposeFn | None = None
    proposals: list[Proposal] = field(default_factory=list)
    # Every row handed to the runner, by passage id: the run records a Passage for each, so a
    # cited passage a later stage cut is still judged (the pool reads every passage seen).
    rows_seen: dict[str, dict[str, Any]] = field(default_factory=dict)

    async def retrieve(self, query: str, *, collections: Sequence[str], config: CitationConfig,
                       cost_tracker: CostTracker, scopes: Any = None) -> CitationRetrieval:
        cols = tuple(sorted(set(collections)))
        if self.propose is not None:
            proposal = await self.propose(query, cols, config, cost_tracker)
        else:
            proposal = await propose_once(self.setup, query, cols, config, cost_tracker)
        self.proposals.append(proposal)
        index = self.setup.proposer.index
        records: list[CitationRecord] = []
        wanted: list[str] = []
        for c in proposal.citations:
            res = resolve(c, index, scope=frozenset(cols))
            records.append(CitationRecord(
                rank=c.rank, raw=_raw(c), outcome=res.outcome, reason=res.reason, version=res.version,
                passage_ids=tuple(res.passage_ids), ineligible=dict(res.ineligible),
                collections=dict(res.collections)))
            for p in res.passage_ids:
                if p not in res.ineligible and p not in wanted:
                    wanted.append(p)
        # A real lookup reads Postgres or Qdrant: off the event loop.
        found = await asyncio.to_thread(self.setup.rows, wanted) if wanted else {}
        rows: dict[str, dict[str, Any]] = {}
        for pid, row in found.items():
            out = {k: v for k, v in row.items() if k not in SCOPE_FIELDS}
            known = self.setup.index_row(pid)
            if known is not None and known.scope_fields_known:
                out.update(genre=known.genre, issuer=known.issuer)
            rows[pid] = out
        self.rows_seen.update(rows)
        return CitationRetrieval(
            citations=records, rows=rows, exact_reference=is_exact_reference(query, index),
            model=proposal.model, latency_ms=proposal.latency_ms, usage=dict(proposal.usage),
            catalogue_version=proposal.catalogue_version, prompt_hash=proposal.prompt_hash,
            error=proposal.error,
        )
