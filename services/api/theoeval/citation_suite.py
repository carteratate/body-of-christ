"""The citation resolver diagnostic suite (#729): every supported citation form, alias, range,
alternate numbering, ambiguity, missing work and invalid reference, each with the outcome the
resolver must give.

It is deterministic and offline. ``suites/citation_resolver.json`` holds its own corpus: real
passage rows (references only, no text) taken from release snapshots for the works the cases
cite, frozen so that the suite runs in CI without the corpus. A few ``synthetic_rows`` stand
in for what snapshots do not keep (retired passages); ``freeze`` leaves them alone. Each case names a citation and
its expected outcome from the resolver's taxonomy; for ``resolved`` and ``edition_mismatch``
also the references of the passages it must return, exactly. The suite stays outside the
100-question benchmark: it measures the resolver, not search.

    python -m theoeval.citation_suite run                  # the frozen corpus; exit 1 on a failure
    python -m theoeval.citation_suite run --snapshots D..  # also on the snapshots; exit 1 where they differ
    python -m theoeval.citation_suite freeze --snapshots D..  # retake the frozen rows from snapshots
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from collections import Counter, defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import MISSING, asdict, dataclass, fields, replace
from pathlib import Path

from app.citations import OUTCOMES, Citation, CitationIndex, PassageRow, resolve

SUITE_PATH = Path(__file__).parent / "suites" / "citation_resolver.json"
# What the suite must cover (Carter's #700 item 9): every category has cases.
CATEGORIES = ("formats", "aliases", "ranges", "ambiguous", "alternate_numbering", "missing_works",
              "invalid_references", "edition", "eligibility")
_RETURNS = ("resolved", "edition_mismatch")  # outcomes that return passages
_DEFAULTS = {f.name: f.default for f in fields(PassageRow) if f.default is not MISSING}


@dataclass(frozen=True)
class Case:
    id: str
    category: str
    work: str
    locator: str | None
    author: str | None
    scope: tuple[str, ...] | None   # the search's collections, when the case tests scope
    outcome: str
    references: tuple[str, ...]     # for outcomes that return passages: exactly these
    note: str


@dataclass(frozen=True)
class Suite:
    version: str                    # citation-resolver-v<n>:<hash of the file>
    rows: tuple[PassageRow, ...]
    cases: tuple[Case, ...]
    select: tuple[dict, ...]        # how ``freeze`` takes the rows: work key and a reference pattern
    snapshots: tuple[str, ...]      # the snapshot folders the rows were taken from, in order
    synthetic: tuple[PassageRow, ...] = ()  # the rows that stand in for what snapshots do not keep


@dataclass(frozen=True)
class Result:
    case: Case
    outcome: str
    references: tuple[str, ...]
    reason: str

    @property
    def passed(self) -> bool:
        if self.outcome != self.case.outcome:
            return False
        return self.case.outcome not in _RETURNS or set(self.references) == set(self.case.references)


def _row(d: dict) -> PassageRow:
    return PassageRow(**{**_DEFAULTS, **d})


# Fields the resolver never reads: left out of the frozen rows to keep the file small.
_UNREAD = ("chapter_label", "unit_label")


def _compact(r: PassageRow) -> dict:
    return {k: v for k, v in asdict(r).items()
            if k not in _UNREAD and (k not in _DEFAULTS or v != _DEFAULTS[k])}


def load(path: Path | None = None) -> Suite:
    raw = (path or SUITE_PATH).read_bytes()
    data = json.loads(raw)
    cases = tuple(Case(c["id"], c["category"], c["work"], c.get("locator"), c.get("author"),
                       tuple(c["scope"]) if c.get("scope") is not None else None, c["outcome"],
                       tuple(c.get("references", ())), c.get("note", "")) for c in data["cases"])
    version = f"citation-resolver-v{data['version']}:{hashlib.sha256(raw).hexdigest()[:16]}"
    synthetic = tuple(_row(r) for r in data["corpus"].get("synthetic_rows", []))
    rows = (*(_row(r) for r in data["corpus"]["rows"]), *synthetic)
    return Suite(version, rows, cases, tuple(data["corpus"]["select"]),
                 tuple(data["corpus"].get("snapshots", ())), synthetic)


def check(suite: Suite) -> list[str]:
    """What is wrong with the suite itself: unknown categories or outcomes, duplicate ids, an
    expected reference not in its corpus, a category with no case."""
    problems = []
    refs = {r.reference for r in suite.rows}
    if len(refs) != len(suite.rows):  # cases name passages by reference: each must be one passage
        twice = [r for r, n in Counter(r.reference for r in suite.rows).items() if n > 1]
        problems.append(f"references name more than one row: {twice[:3]}")
    seen: set[str] = set()
    for c in suite.cases:
        if c.id in seen:
            problems.append(f"{c.id}: duplicate id")
        seen.add(c.id)
        if c.category not in CATEGORIES:
            problems.append(f"{c.id}: unknown category {c.category!r}")
        if c.outcome not in OUTCOMES:
            problems.append(f"{c.id}: unknown outcome {c.outcome!r}")
        if c.outcome in _RETURNS and not c.references:
            problems.append(f"{c.id}: {c.outcome} needs its references")
        problems += [f"{c.id}: {r!r} is not in the suite's corpus" for r in c.references if r not in refs]
    problems += [f"no case in category {k}" for k in CATEGORIES if not any(c.category == k for c in suite.cases)]
    return problems


def run(suite: Suite, rows: Sequence[PassageRow] | None = None) -> list[Result]:
    """Resolve every case over ``rows`` (the suite's own corpus by default)."""
    use = suite.rows if rows is None else rows
    index = CitationIndex.from_rows(use)
    ref = {r.passage_id: r.reference for r in use}
    out = []
    for c in suite.cases:
        res = resolve(Citation(1, c.work, c.locator, c.author), index,
                      scope=frozenset(c.scope) if c.scope is not None else None)
        out.append(Result(c, res.outcome, tuple(ref[p] for p in res.passage_ids), res.reason))
    return out


def differences(frozen: Sequence[Result], full: Sequence[Result]) -> list[str]:
    """Cases whose outcome or passages on the full corpus differ from the frozen slice: a
    case that passes only because the slice left rows out (a work the corpus does hold, a
    gap the slice made)."""
    return [f"{a.case.id} ({a.case.work!r}, {a.case.locator!r}): frozen {a.outcome} {sorted(a.references)[:3]}, "
            f"full {b.outcome} {sorted(b.references)[:3]}"
            for a, b in zip(frozen, full, strict=True)
            if a.outcome != b.outcome or set(a.references) != set(b.references)]


def report(results: Iterable[Result]) -> str:
    results = list(results)
    by_cat: dict[str, Counter[bool]] = defaultdict(Counter)
    for r in results:
        by_cat[r.case.category][r.passed] += 1
    lines = [f"{k:20} {by_cat[k][True]:3} of {sum(by_cat[k].values()):3} pass" for k in CATEGORIES if k in by_cat]
    for r in results:
        if not r.passed:
            got = f" {list(r.references)[:4]}" if r.references else ""
            lines.append(f"FAIL {r.case.id} ({r.case.work!r}, {r.case.locator!r}): expected {r.case.outcome}, got "
                         f"{r.outcome}{got}: {r.reason}")
    passed = sum(r.passed for r in results)
    lines.append(f"{passed} of {len(results)} cases pass")
    return "\n".join(lines)


def freeze(path: Path, snapshots: Sequence[Path]) -> int:
    """Retake the suite's rows from snapshot folders by its ``select`` list, keeping every
    row of a selected work whose reference matches the pattern (all rows when it has none)."""
    from theoeval.citation_rows import from_snapshot_dirs

    data = json.loads(path.read_text())
    all_rows = from_snapshot_dirs(snapshots)
    index = CitationIndex.from_rows(all_rows)
    keep: list[PassageRow] = []
    for sel in data["corpus"]["select"]:
        work = index.works.get(sel["work"])
        if work is None:
            raise SystemExit(f"freeze: no work {sel['work']!r} in the snapshots")
        pattern = re.compile(sel["match"]) if sel.get("match") else None
        keep += [r for r in work.rows if pattern is None or pattern.search(r.reference)]
    # Short ids, in order: the snapshot's UUIDs mean nothing here.
    docs: dict[str, str] = {}
    rows = [_compact(replace(r, passage_id=f"p{i:04d}",
                             document_id=docs.setdefault(r.document_id, f"d{len(docs) + 1:03d}")))
            for i, r in enumerate(keep, 1)]
    data["corpus"]["rows"] = []
    data["corpus"]["snapshots"] = [Path(s).name for s in snapshots]
    write(path, data, rows)
    return len(keep)


def write(path: Path, data: dict, rows: list[dict] | None = None) -> None:
    """The suite file: readable cases, one corpus row a line."""
    rows = data["corpus"]["rows"] if rows is None else rows
    head = json.dumps({**data, "corpus": {**data["corpus"], "rows": ["@ROWS@"]}}, ensure_ascii=False, indent=1)
    body = ",\n".join("   " + json.dumps(r, ensure_ascii=False) for r in rows)
    path.write_text(head.replace('   "@ROWS@"', body) + "\n")


def main(argv: Sequence[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m theoeval.citation_suite", description=(__doc__ or "").split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run", help="run the cases; exit 1 when one fails")
    r.add_argument("--snapshots", nargs="*", type=Path,
                   help="also run on these snapshot folders; fail where a case's answer differs from the frozen corpus")
    f = sub.add_parser("freeze", help="retake the suite's corpus rows from snapshot folders")
    f.add_argument("--snapshots", nargs="+", type=Path, required=True)
    a = ap.parse_args(argv)
    if a.cmd == "freeze":
        print(f"froze {freeze(SUITE_PATH, a.snapshots)} rows into {SUITE_PATH}")
        return 0
    suite = load()
    if problems := check(suite):
        print("\n".join(problems), file=sys.stderr)
        return 2
    results = run(suite)
    print(f"{suite.version}  {len(suite.cases)} cases on the frozen corpus")
    print(report(results))
    failed = not all(r.passed for r in results)
    if a.snapshots:
        from theoeval.citation_rows import from_snapshot_dirs
        diff = differences(results, run(suite, [*from_snapshot_dirs(a.snapshots), *suite.synthetic]))
        print(f"on the snapshots: {len(suite.cases) - len(diff)} of {len(suite.cases)} cases give the same answer")
        print("\n".join(f"DIFFERS {d}" for d in diff))
        failed = failed or bool(diff)
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
