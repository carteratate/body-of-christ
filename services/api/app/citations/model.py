"""The resolver's records: a proposed citation, a passage row, and what resolving gave.

Everything here is plain data: no database, network or model client. The integration
(issue #728) records a ``Resolution`` per citation in its stage trace.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

RESOLVER_VERSION = "citations-v1"

Outcome = Literal[
    "resolved",          # one location, its passages found and eligible
    "ambiguous",         # more than one work or location fits; ``candidates`` lists them
    "unsupported_form",  # a form this resolver cannot read (an edition's page or column, a whole work)
    "edition_mismatch",  # valid in another numbering or edition; ``passage_ids`` is the mapped place
    "corpus_gap",        # the work is held but this part of it is not (a missing homily or letter)
    "not_found",         # no such work in the corpus, or no such place in a work it holds
    "ineligible",        # found, but every passage may not be shown (retired, unsearchable, out of scope)
    "other",             # anything else, with a reason
]
OUTCOMES: tuple[str, ...] = Outcome.__args__  # type: ignore[attr-defined]

IneligibleReason = Literal["retired", "document_retired", "unsearchable", "out_of_scope"]


@dataclass(frozen=True)
class Citation:
    """One proposed citation. ``work`` is a catalogue work key ("summa", "ccc",
    "bible/matthew", "<collection>/<slug>") or the work's title as the proposer wrote it;
    ``locator`` the place in it ("II-II q. 83 a. 2 ad 1", "2559", "6:8", "Book XIX,
    chapter 13"). ``rank`` is the proposer's order, from 1; ``raw`` its text, if any."""

    rank: int
    work: str
    locator: str | None = None
    author: str | None = None
    raw: str | None = None


@dataclass(frozen=True)
class PassageRow:
    """One passage as the resolver sees it: where it is and whether it may be shown. It
    carries no text. ``position`` is the passage's order in its document (ties: passage_id)."""

    passage_id: str
    document_id: str
    collection: str
    title: str
    author: str | None
    reference: str
    chapter_label: str | None = None
    unit_label: str | None = None
    searchable: bool = True
    retired: bool = False
    document_retired: bool = False
    access: str = "full"  # "excerpt" stays eligible: the reader refuses it, search does not
    position: int = 0
    genre: str | None = None   # for the caller's genre and issuer scopes; None is never excluded
    issuer: str | None = None
    # False when the source could not say what genre and issuer the document has (None then
    # means "unknown", not "none"): a search that excludes genres or issuers cannot clear it.
    scope_fields_known: bool = True

    @property
    def eligible(self) -> bool:
        """Whether search and the reader may show the passage at all."""
        return self.searchable and not self.retired and not self.document_retired


@dataclass(frozen=True)
class Resolution:
    """What one citation resolved to. ``passage_ids`` are eligible passages in reading
    order; ``ineligible`` maps each hit that may not be shown to why. ``collections`` covers
    both. ``candidates`` lists the works or places an ambiguous citation could mean."""

    outcome: Outcome
    reason: str
    passage_ids: tuple[str, ...] = ()
    ineligible: dict[str, IneligibleReason] = field(default_factory=dict)
    collections: dict[str, str] = field(default_factory=dict)
    work_key: str | None = None
    candidates: tuple[str, ...] = ()
    locator_norm: str | None = None
    version: str = RESOLVER_VERSION
