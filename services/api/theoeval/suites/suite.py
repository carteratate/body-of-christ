"""Benchmark cases and the named suites (manifests) over them.

``cases.jsonl`` holds the 80 questions of ``scripts/run_eval_suite.py`` (``legacy-000``
to ``legacy-079``, their text, index, category and rationale unchanged).
``new_cases.jsonl`` holds the 20 new cases for the gaps the plan lists; it comes in its
own change once Carter has read them, and until then a suite that ``requires`` it
(full-100) is unavailable (:class:`SuiteUnavailable`). ``diagnostics.jsonl`` holds cases
kept outside the 100, which no benchmark score averages in.

A suite is a manifest in ``manifests/``: explicit ``case_ids`` or a ``select`` (tags,
profiles, all). ``subset_of`` names the suites it must sit inside, ``expect_count`` its
size and ``requires`` the case files it needs; :func:`validate` checks them, so smoke-5 ⊂ smoke-10 ⊂ development-30 ⊂ development-75 ⊂ full-100 and
legacy-80 ⊂ full-100 hold or nothing loads. A suite's cases always come in file order,
whatever order its manifest lists them in.
"""

from __future__ import annotations

import json
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from functools import cache
from pathlib import Path
from typing import Any

from theoeval.artifacts import check_version
from theoeval.hashing import sha256
from theoeval.records import Case

HERE = Path(__file__).resolve().parent
# A source is one or more case files, read in order. new_cases.jsonl holds the 20 new
# cases; it arrives in its own change, after Carter has read them, so it may be absent.
SOURCES: dict[str, tuple[Path, ...]] = {
    "cases": (HERE / "cases.jsonl", HERE / "new_cases.jsonl"),
    "diagnostics": (HERE / "diagnostics.jsonl",),
}
REQUIRED_FILES = frozenset({"cases.jsonl", "diagnostics.jsonl"})
MANIFESTS = HERE / "manifests"

# The hash of run_eval_suite.py's QUERIES before the migration, as that script computes
# its query_manifest_sha256. The legacy runner's fingerprint keeps this value, so its
# reports keep their identity; a test fails if the migrated questions change by a byte.
LEGACY_QUERIES_SHA256 = "6cc52fc07f073c1f169344bcfc7b37b8c04f293ba1772a0dfc88fca1a3813747"


class SuiteError(ValueError):
    """A case file or manifest that breaks the suite rules."""


class SuiteUnavailable(SuiteError):
    """A suite whose manifest ``requires`` a case file that is not in yet."""


@dataclass(frozen=True)
class Suite:
    name: str
    description: str
    source: str
    cases: tuple[Case, ...]
    subset_of: tuple[str, ...]

    @property
    def case_ids(self) -> tuple[str, ...]:
        return tuple(c.case_id for c in self.cases)

    @property
    def dataset_hash(self) -> str:
        return dataset_hash(self.source)

    @property
    def subset_hash(self) -> str:
        return subset_hash(self.source, self.case_ids)


def _read_cases(path: Path) -> tuple[Case, ...]:
    cases: list[Case] = []
    for n, line in enumerate(path.read_text("utf-8").splitlines(), 1):
        if not line.strip():
            continue
        raw = json.loads(line)
        check_version(raw, Case)
        try:
            cases.append(Case.model_validate(raw, context={"stored": True}))
        except ValueError as exc:
            raise SuiteError(f"{path.name} line {n}: {exc}") from exc
    ids = [c.case_id for c in cases]
    if len(ids) != len(set(ids)):
        raise SuiteError(f"{path.name} repeats a case id")
    return tuple(cases)


@cache
def load_cases(source: str = "cases") -> tuple[Case, ...]:
    if source not in SOURCES:
        raise SuiteError(f"unknown case source {source!r}")
    cases: tuple[Case, ...] = ()
    for path in SOURCES[source]:
        if path.exists():
            cases += _read_cases(path)
        elif path.name in REQUIRED_FILES:
            raise SuiteError(f"{path.name} is missing")
    if len({c.case_id for c in cases}) != len(cases):
        raise SuiteError(f"the {source} files repeat a case id")
    if source == "cases":
        diag = {c.case_id for c in load_cases("diagnostics")}
        if diag & {c.case_id for c in cases}:
            raise SuiteError("a diagnostic case id is also a benchmark case id")
    return cases


def dataset_hash(source: str = "cases") -> str:
    """Every case in a source, as stored: a changed word anywhere changes it."""
    records = sorted((c.model_dump(mode="json") for c in load_cases(source)), key=lambda r: r["case_id"])
    return sha256(json.dumps(["dataset", source, records], sort_keys=True, ensure_ascii=False))


def subset_hash(source: str, case_ids: Iterable[str]) -> str:
    return sha256(json.dumps(["subset", dataset_hash(source), sorted(case_ids)]))


def select(
    cases: Sequence[Case],
    *,
    ids: Iterable[str] | None = None,
    tags: Iterable[str] | None = None,
    profiles: Iterable[str] | None = None,
    all_cases: bool = False,
) -> tuple[Case, ...]:
    """Cases matching any given id, any given tag or any given profile (or every case), in
    file order. An id that names no case is refused rather than dropped."""
    ids_set = set(ids or ())
    known = {c.case_id for c in cases}
    if ids_set - known:
        raise SuiteError(f"unknown case ids: {sorted(ids_set - known)}")
    tag_set, prof_set = set(tags or ()), set(profiles or ())
    return tuple(
        c for c in cases
        if all_cases or c.case_id in ids_set or tag_set & set(c.tags) or c.profile in prof_set
    )


def _manifest(name: str) -> dict[str, Any]:
    path = MANIFESTS / f"{name}.json"
    if not path.exists():
        raise SuiteError(f"no suite {name!r}; known: {suite_names()}")
    raw = json.loads(path.read_text("utf-8"))
    unknown = set(raw) - {"name", "description", "source", "subset_of", "expect_count", "requires", "case_ids", "select"}
    if unknown:
        raise SuiteError(f"{path.name}: unknown keys {sorted(unknown)}")
    if raw.get("name") != name:
        raise SuiteError(f"{path.name} names itself {raw.get('name')!r}")
    if ("case_ids" in raw) == ("select" in raw):
        raise SuiteError(f"{name}: give exactly one of case_ids or select")
    return raw


def suite_names() -> list[str]:
    return sorted(p.stem for p in MANIFESTS.glob("*.json"))


def _build(name: str) -> Suite:
    raw = _manifest(name)
    source = raw.get("source", "cases")
    missing = [f for f in raw.get("requires", ()) if not (HERE / f).exists()]
    if missing:
        raise SuiteUnavailable(f"suite {name} needs {', '.join(missing)}, which is not in yet")
    cases = load_cases(source)
    if "case_ids" in raw:
        listed = raw["case_ids"]
        if len(listed) != len(set(listed)):
            raise SuiteError(f"{name} lists a case twice")
        chosen = select(cases, ids=listed)
    else:
        sel = raw["select"]
        unknown = set(sel) - {"tags", "profiles", "all"}
        if unknown:
            raise SuiteError(f"{name}: unknown select keys {sorted(unknown)}")
        chosen = select(cases, tags=sel.get("tags"), profiles=sel.get("profiles"), all_cases=bool(sel.get("all")))
    if "expect_count" in raw and len(chosen) != raw["expect_count"]:
        raise SuiteError(f"{name} selects {len(chosen)} cases, expected {raw['expect_count']}")
    return Suite(name, raw.get("description", ""), source, chosen, tuple(raw.get("subset_of", ())))


@cache
def load_suite(name: str) -> Suite:
    """A named suite, after checking every suite's containment rules."""
    validate()
    return _build(name)


@cache
def validate() -> None:
    """Check every manifest: sizes, ids, and that each sits inside its ``subset_of``."""
    suites: dict[str, Suite] = {}
    unavailable: set[str] = set()
    for n in suite_names():
        try:
            suites[n] = _build(n)
        except SuiteUnavailable:
            unavailable.add(n)
    for s in suites.values():
        for parent in s.subset_of:
            if parent in unavailable:
                continue  # checked once its case file is in
            if parent not in suites:
                raise SuiteError(f"{s.name} is declared inside unknown suite {parent!r}")
            p = suites[parent]
            if p.source != s.source:
                raise SuiteError(f"{s.name} and {parent} read different case sources")
            missing = set(s.case_ids) - set(p.case_ids)
            if missing:
                raise SuiteError(f"{s.name} is not inside {parent}: {sorted(missing)}")


def legacy_queries() -> list[tuple[str, str, str]]:
    """run_eval_suite.py's QUERIES: (question, category, rationale) by legacy index."""
    legacy = sorted((c for c in load_cases() if c.legacy_index is not None), key=lambda c: c.legacy_index or 0)
    if [c.legacy_index for c in legacy] != list(range(len(legacy))):
        raise SuiteError("legacy indexes are not 0..n-1 without gaps")
    out: list[tuple[str, str, str]] = []
    for c in legacy:
        if c.category is None or c.rationale is None:
            raise SuiteError(f"{c.case_id} lost its category or rationale")
        out.append((c.question, c.category, c.rationale))
    return out


def legacy_queries_sha256(queries: Sequence[tuple[str, str, str]]) -> str:
    """The legacy runner's own recipe (run_eval_suite.py, query_manifest_sha256)."""
    return sha256(json.dumps(list(queries), ensure_ascii=False, separators=(",", ":")))
