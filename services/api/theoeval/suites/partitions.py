"""The development / holdout split of the 100 benchmark questions, and its guard.

``manifests/development-75.json`` and ``holdout-25.json`` list the questions;
``partitions.json`` records the expected mix and the question families the cases
themselves do not name. The split lives here and not in each case's ``split`` field on
purpose: the dataset hash covers every stored field, so editing the cases would orphan
every earlier run's fingerprint.

Engineering work uses the development suites. Anything that would search or rank a
holdout question calls :func:`refuse_holdout`, which stops unless the caller said, in so
many words, that this is a holdout run.
"""

from __future__ import annotations

import json
from collections import Counter, defaultdict
from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import Any

from theoeval.hashing import sha256
from theoeval.records import Case
from theoeval.suites.suite import SuiteError, load_cases, load_suite

PARTITIONS = Path(__file__).resolve().parent / "partitions.json"
DEVELOPMENT, HOLDOUT, FULL = "development-75", "holdout-25", "full-100"
# Smallest first; each sits inside the next.
DEVELOPMENT_LADDER = ("smoke-5", "smoke-10", "development-30", DEVELOPMENT)


class HoldoutRefused(RuntimeError):
    """A run would use holdout questions without saying so."""


def recorded() -> dict[str, Any]:
    return json.loads(PARTITIONS.read_text("utf-8"))


def holdout_ids() -> frozenset[str]:
    return frozenset(load_suite(HOLDOUT).case_ids)


def refuse_holdout(case_ids: Iterable[str], *, deliberate: bool = False) -> None:
    """Raise unless ``case_ids`` holds no holdout question or the caller asked for them."""
    held = sorted(set(case_ids) & holdout_ids())
    if held and not deliberate:
        raise HoldoutRefused(
            f"{len(held)} of these questions are in the holdout ({', '.join(held[:3])}{', …' if len(held) > 3 else ''}). "
            f"Use {DEVELOPMENT} or a smaller development suite; a deliberate holdout run says so (--holdout)."
        )


def families(cases: Iterable[Case] | None = None) -> dict[str, str]:
    """case_id -> family, from the cases' own family_id and partitions.json. A case in no
    family is its own. Statistics resample these as units."""
    chosen = tuple(load_cases() if cases is None else cases)
    out = {c.case_id: c.family_id or c.case_id for c in chosen}
    for name, members in recorded()["families"].items():
        if clash := sorted(m for m in members if m in out and out[m] != m):
            raise SuiteError(f"family {name}: {clash} already have a family")
        out.update({m: name for m in members if m in out})
    return out


def leaking_families(development: Iterable[str], holdout: Iterable[str], family: Mapping[str, str]) -> dict[str, list[str]]:
    """Families with members on both sides of the split."""
    dev, held = set(development), set(holdout)
    members: dict[str, list[str]] = defaultdict(list)
    for case_id in sorted(dev | held):
        members[family.get(case_id, case_id)].append(case_id)
    return {f: m for f, m in members.items() if set(m) & dev and set(m) & held}


def check() -> dict[str, Any]:
    """Check the split and return its summary; :class:`SuiteError` names what is wrong."""
    rec = recorded()
    dev, held, full = (load_suite(n) for n in (DEVELOPMENT, HOLDOUT, FULL))
    if both := set(dev.case_ids) & set(held.case_ids):
        raise SuiteError(f"in both partitions: {sorted(both)}")
    if missing := set(full.case_ids) ^ (set(dev.case_ids) | set(held.case_ids)):
        raise SuiteError(f"the partitions are not the full benchmark: {sorted(missing)}")
    out: dict[str, Any] = {"version": rec["version"], "suites": {}}
    for suite in (dev, held):
        want = rec["partitions"][suite.name]
        got = {"difficulty": dict(Counter(c.difficulty for c in suite.cases)),
               "profile": dict(Counter(c.profile for c in suite.cases))}
        if got != want:
            raise SuiteError(f"{suite.name} holds {got}, expected {want}")
    if leaks := leaking_families(dev.case_ids, held.case_ids, families()):
        raise SuiteError(f"question families cross the split: {leaks}")
    for small, big in zip(DEVELOPMENT_LADDER, DEVELOPMENT_LADDER[1:]):
        if extra := set(load_suite(small).case_ids) - set(load_suite(big).case_ids):
            raise SuiteError(f"{small} is not inside {big}: {sorted(extra)}")
    for name in (*DEVELOPMENT_LADDER, HOLDOUT, FULL):
        s = load_suite(name)
        out["suites"][name] = {"questions": len(s.cases), "subset_hash": s.subset_hash}
    out["dataset_hash"] = full.dataset_hash
    out["split_hash"] = sha256(json.dumps([rec, {n: v["subset_hash"] for n, v in out["suites"].items()}], sort_keys=True))
    return out
