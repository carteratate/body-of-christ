"""Search scenarios: how each case is searched in one run.

A run measures exactly one scenario (``Manifest.scope["scenario"]``), so fresh-visitor
results, a quota sweep, focused search and filtered search are never averaged together,
and a case with several variants never counts more than once in one score.

- ``standard`` scenarios apply to every case. What the case leaves unset comes from the
  scenario, then from the fresh-visitor defaults (``defaults.fresh_visitor``).
- ``focused``, ``scoped`` and ``narrow`` scenarios apply only to the cases they list, each with
  its own collections or filter. ``narrow`` is a reader who picked some of the collections and no
  amount. One collection alone is recorded as quota 10, which retrieves exactly what the site
  does then: every Bible genre, 25 candidates for the final step (tests/test_theoeval_confirm.py). The other cases are reported as not applicable.

Every resolved search goes through the API's ``resolve_search_plan``, so a scenario can
only ask for what a visitor could: an unknown genre, a second focused collection or a
filter on a collection that cannot be narrowed is refused at plan time, not at run time.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from functools import cache
from pathlib import Path
from typing import Any, Literal

from theoeval.records import Case
from theoeval.suites.defaults import SearchSpec

HERE = Path(__file__).resolve().parent
SCENARIOS = HERE / "scenarios.json"

Mode = Literal["standard", "focused", "scoped", "narrow"]


class ScenarioError(ValueError):
    """A scenario that is malformed or asks for a search the API would refuse."""


@dataclass(frozen=True)
class Scenario:
    scenario_id: str
    mode: Mode
    description: str
    quota: int | None = None
    cases: dict[str, dict[str, Any]] = field(default_factory=dict)

    @property
    def per_case(self) -> bool:
        return self.mode != "standard"


@dataclass(frozen=True)
class NotApplicable:
    case_id: str
    scenario_id: str
    reason: str


@cache
def load_scenarios() -> dict[str, Scenario]:
    raw = json.loads(SCENARIOS.read_text("utf-8"))
    out: dict[str, Scenario] = {}
    for s in raw["scenarios"]:
        unknown = set(s) - {"id", "mode", "description", "quota", "cases"}
        if unknown:
            raise ScenarioError(f"scenario {s.get('id')}: unknown keys {sorted(unknown)}")
        sc = Scenario(s["id"], s["mode"], s.get("description", ""), s.get("quota"), s.get("cases", {}))
        if sc.scenario_id in out:
            raise ScenarioError(f"scenario {sc.scenario_id} defined twice")
        if sc.mode not in ("standard", "focused", "scoped", "narrow"):
            raise ScenarioError(f"scenario {sc.scenario_id}: unknown mode {sc.mode!r}")
        if sc.per_case != bool(sc.cases):
            raise ScenarioError(f"scenario {sc.scenario_id}: only focused, scoped and narrow scenarios list cases")
        if sc.mode == "focused" and sc.quota != 10:
            raise ScenarioError(f"scenario {sc.scenario_id}: focused search is quota 10")
        for case_id, entry in sc.cases.items():
            allowed = {"scopes"} if sc.mode == "scoped" else {"collections"}
            if set(entry) != allowed:
                raise ScenarioError(f"{sc.scenario_id}/{case_id}: a {sc.mode} entry gives exactly {sorted(allowed)}")
        out[sc.scenario_id] = sc
    return out


def scenario(scenario_id: str) -> Scenario:
    scenarios = load_scenarios()
    if scenario_id not in scenarios:
        raise ScenarioError(f"unknown scenario {scenario_id!r}; known: {sorted(scenarios)}")
    return scenarios[scenario_id]


def _tuple_scopes(scopes: dict[str, dict[str, list[str]]]) -> dict[str, dict[str, tuple[str, ...]]]:
    return {c: {facet: tuple(v) for facet, v in sel.items()} for c, sel in scopes.items()}


def resolve(case: Case, sc: Scenario, defaults: SearchSpec) -> SearchSpec | NotApplicable:
    """The exact search ``case`` runs under ``sc``, or why it does not run there.

    A case's own settings win over a standard scenario only when they agree: a case
    that fixes quota 4 is not applicable to ``quota-5`` rather than silently run at 4."""
    if sc.per_case:
        entry = sc.cases.get(case.case_id)
        if entry is None:
            return NotApplicable(case.case_id, sc.scenario_id, f"not listed in the {sc.mode} scenario")
        if case.collections is not None or case.quota is not None or case.scopes is not None:
            return NotApplicable(case.case_id, sc.scenario_id, "the case fixes its own search settings")
        if sc.mode == "focused":
            spec = SearchSpec(tuple(entry["collections"]), 10, None)
        elif sc.mode == "narrow":
            spec = SearchSpec(tuple(entry["collections"]), 10 if len(entry["collections"]) == 1 else defaults.quota, None)
        else:
            spec = SearchSpec(defaults.collections, defaults.quota, _tuple_scopes(entry["scopes"]))
    else:
        quota = case.quota if case.quota is not None else (sc.quota if sc.quota is not None else defaults.quota)
        if sc.quota is not None and case.quota is not None and case.quota != sc.quota:
            return NotApplicable(case.case_id, sc.scenario_id, f"the case fixes quota {case.quota}")
        collections = case.collections if case.collections is not None else defaults.collections
        scopes = case.scopes if case.scopes is not None else defaults.scopes
        spec = SearchSpec(tuple(collections), quota, scopes)
    check_spec(spec, where=f"{sc.scenario_id}/{case.case_id}")
    return spec


def check_spec(spec: SearchSpec, *, where: str) -> None:
    """Refuse a search the API would refuse or silently change."""
    from app.rag.search_plan import SearchPlanError, resolve_search_plan

    scope_filters = None if spec.scopes is None else {
        c: {facet: list(v) for facet, v in sel.items()} for c, sel in spec.scopes.items()
    }
    try:
        plan = resolve_search_plan(list(spec.collections), spec.quota, scope_filters)
    except SearchPlanError as exc:
        raise ScenarioError(f"{where}: the API refuses this search ({exc.code}): {exc.detail}") from exc
    if plan.collections != spec.collections:
        raise ScenarioError(f"{where}: the API would search {plan.collections}, not {spec.collections}")
    if spec.scopes:
        narrowed = {s.collection for s in plan.scopes}
        if narrowed != set(spec.scopes):
            raise ScenarioError(f"{where}: filters narrow {sorted(narrowed)}, not {sorted(spec.scopes)}")
