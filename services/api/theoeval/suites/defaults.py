"""The search a fresh visitor gets, resolved and checked against the API.

``fresh_visitor.json`` records what the web sends on a fresh visitor's first search (a
guest with nothing stored): the collections in the web's order and the quota. The web's
test (``apps/web/src/lib/fresh-visitor-defaults.test.ts``) keeps that file equal to the
web's request. :func:`fresh_visitor` keeps it equal to the API's side: the guest route's
default quota, ``resolve_search_plan``'s resolved plan, and every enabled collection.

When a collection appears or is released, both checks fail until the file is updated, so
a benchmark never silently keeps searching the old set: :class:`DefaultsChanged` names
the difference.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
FRESH_VISITOR = HERE / "fresh_visitor.json"


class DefaultsChanged(RuntimeError):
    """The recorded fresh-visitor search no longer matches the API or the web."""


@dataclass(frozen=True)
class SearchSpec:
    """One search as it is sent: ordered collections, quota, and scopes (None: whole)."""

    collections: tuple[str, ...]
    quota: int
    scopes: dict[str, dict[str, tuple[str, ...]]] | None = None

    @property
    def focused(self) -> bool:
        return self.quota == 10

    def to_json(self) -> dict[str, Any]:
        return {
            "collections": list(self.collections),
            "quota": self.quota,
            "scopes": None if self.scopes is None else {
                c: {facet: list(v) for facet, v in sorted(sel.items())}
                for c, sel in sorted(self.scopes.items())
            },
        }


def recorded() -> dict[str, Any]:
    return json.loads(FRESH_VISITOR.read_text("utf-8"))


def fresh_visitor() -> SearchSpec:
    """The fresh visitor's search, after checking the record against the API."""
    raw = recorded()
    spec = SearchSpec(collections=tuple(raw["collections"]), quota=raw["quota"], scopes=raw["scopes"])
    check_against_api(spec, unreleased=tuple(raw["unreleased"]))
    return spec


BENCHMARK_QUOTA = 3


def check_against_api(spec: SearchSpec, unreleased: tuple[str, ...] = ()) -> None:
    """Raise DefaultsChanged unless the API resolves ``spec`` unchanged, every collection
    the API accepts is in it or recorded as unreleased (accepted, not yet offered), and its
    quota is the benchmark's. A visitor sends no quota since Dec 2026 (the site picks the
    amount); the benchmark still replays 3 per collection, so its runs stay comparable."""
    from app.rag.constants import VALID_COLLECTIONS
    from app.rag.search_plan import resolve_search_plan

    problems: list[str] = []
    added = sorted(VALID_COLLECTIONS - set(spec.collections) - set(unreleased))
    gone = sorted((set(spec.collections) | set(unreleased)) - VALID_COLLECTIONS)
    if set(spec.collections) & set(unreleased):
        problems.append(f"collections both offered and unreleased: {sorted(set(spec.collections) & set(unreleased))}")
    if added:
        problems.append(f"the API now accepts collections the record lacks: {added}")
    if gone:
        problems.append(f"the record names collections the API no longer accepts: {gone}")
    if spec.quota != BENCHMARK_QUOTA:
        problems.append(f"the benchmark's quota is {BENCHMARK_QUOTA}, the record says {spec.quota}")
    if not (set(spec.collections) - VALID_COLLECTIONS):
        plan = resolve_search_plan(list(spec.collections), spec.quota, None)
        if plan.collections != spec.collections or plan.quota != spec.quota or plan.scopes:
            problems.append(f"the API resolves the record to {plan}")
    if problems:
        raise DefaultsChanged(
            "fresh-visitor defaults changed: " + "; ".join(problems)
            + f". Update {FRESH_VISITOR.name} (and check the web's test) before running a benchmark."
        )
