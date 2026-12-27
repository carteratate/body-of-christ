"""Citation resolution: a reusable corpus capability (#728).

Resolves a citation ("Summa II-II, q. 83, a. 2", "CCC 2559", "City of God XIX.13") to the
corpus's passages, deterministically, and says why when it cannot. It is wired into no
API route: the evaluation's citation-directed arms use it, and a direct citation lookup
or Deep Research can later. It imports no database, network or model client.
"""
from app.citations.model import (
    OUTCOMES,
    RESOLVER_VERSION,
    Citation,
    IneligibleReason,
    Outcome,
    PassageRow,
    Resolution,
)
from app.citations.resolver import CitationIndex, is_exact_reference, parse_reference, resolve

__all__ = [
    "OUTCOMES", "RESOLVER_VERSION", "Citation", "CitationIndex", "IneligibleReason", "Outcome", "PassageRow",
    "Resolution", "is_exact_reference", "parse_reference", "resolve",
]
