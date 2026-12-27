"""The citation resolver diagnostic suite (#729) runs in CI on its frozen corpus."""
from __future__ import annotations

from collections import Counter

from app.citations import OUTCOMES
from theoeval.citation_suite import CATEGORIES, check, load, main, run


def test_the_suite_is_well_formed():
    suite = load()
    assert check(suite) == []
    assert suite.version.startswith("citation-resolver-v1:")


def test_every_case_gives_its_expected_outcome():
    failed = [f"{r.case.id}: expected {r.case.outcome} {list(r.case.references)}, got {r.outcome} "
              f"{list(r.references)}: {r.reason}" for r in run(load()) if not r.passed]
    assert failed == []


def test_the_suite_covers_every_category_and_every_failure_the_resolver_names():
    cases = load().cases
    assert set(Counter(c.category for c in cases)) == set(CATEGORIES)
    # "other" is the resolver's catch-all: no citation is meant to reach it.
    assert {c.outcome for c in cases} == set(OUTCOMES) - {"other"}


def test_a_wrong_expectation_fails_the_run(tmp_path, monkeypatch, capsys):
    import json

    from theoeval import citation_suite

    data = json.loads(citation_suite.SUITE_PATH.read_text())
    data["cases"][0]["outcome"] = "not_found"
    path = tmp_path / "suite.json"
    citation_suite.write(path, data)
    monkeypatch.setattr(citation_suite, "SUITE_PATH", path)
    assert main(["run"]) == 1
    assert "FAIL" in capsys.readouterr().out


def test_a_case_that_holds_only_on_the_slice_is_reported():
    # A work the full corpus holds but the slice left out: the frozen answer is not_found.
    from dataclasses import replace

    from theoeval.citation_suite import differences

    suite = load()
    case = next(c for c in suite.cases if c.outcome == "resolved")
    title = suite_title(suite, case)
    missing = replace(suite, cases=(case,), rows=tuple(r for r in suite.rows if r.title != title))
    frozen, full = run(missing), run(replace(suite, cases=(case,)))
    assert frozen[0].outcome != "resolved" and differences(frozen, full)
    assert differences(full, full) == []


def suite_title(suite, case):
    from app.citations import Citation, CitationIndex, resolve

    res = resolve(Citation(1, case.work, case.locator, case.author), CitationIndex.from_rows(suite.rows))
    return next(r.title for r in suite.rows if r.passage_id == res.passage_ids[0])
