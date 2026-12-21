"""Carter's ruling on #745 (20 Dec 2026): an expected-work check (``includes_each_work``) is a
diagnostic only. It never lowers Q or adds a promotion block, never reaches a judge, and is
never shown as a retrieval failure. The judge side is locked by
``test_theoeval_judge.py::test_no_evaluation_only_field_reaches_a_judge``, whose markers
include an ``includes_each_work`` value; these tests lock the rest."""

from __future__ import annotations

import json
import socket

import pytest

from theoeval.artifacts import RunDir
from theoeval.export import export_run
from theoeval.metrics import promotion_blocks
from theoeval.readapi import RunReader
from theoeval.records import Assertion, Case, Passage
from theoeval.synthetic import run_synthetic
from theoeval.views import Views

MISSING = "A Work No Run Ever Shows"


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    def refuse(*_a, **_k):
        raise AssertionError("network access in an offline test")

    monkeypatch.setattr(socket, "create_connection", refuse)


def _with_expected_work(rd: RunDir) -> None:
    """Give every case of a run an expected work none of its cards comes from."""
    path = rd.path / "cases.jsonl"
    rows = [json.loads(ln) for ln in path.read_text("utf-8").splitlines() if ln]
    for r in rows:
        r["assertions"] = [*r.get("assertions", []), {"kind": "includes_each_work", "value": MISSING}]
    path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), "utf-8")
    export_run(rd)


@pytest.fixture(scope="module")
def views(tmp_path_factory):
    home = tmp_path_factory.mktemp("home")
    plain = run_synthetic(home=home, run_id="ew-plain", n_cases=3, seed=0)
    marked = run_synthetic(home=home, run_id="ew-marked", n_cases=3, seed=0)
    _with_expected_work(marked)
    return Views(RunReader(plain.path), baseline="a111"), Views(RunReader(marked.path), baseline="a111")


def _strip(x):
    """A view without the one place the diagnostic belongs, the run id or its creation and export times."""
    if isinstance(x, dict):
        return {k: _strip(v) for k, v in x.items() if k not in ("requested_works_missing", "created_at", "exported_at")}
    if isinstance(x, list):
        return [_strip(v) for v in x]
    if isinstance(x, str):
        return x.replace("ew-marked", "ew-plain")
    return x


def test_the_check_is_reported_where_it_belongs(views):
    _, marked = views
    q = marked.quality()
    missing = [m for a in q["arms_data"] for m in a["requested_works_missing"]]
    assert missing and all(m["works"] == [MISSING] for m in missing)


def test_an_unmet_expected_work_changes_no_score_block_or_failure_list(views):
    plain, marked = views
    # Q, its components, the grade figures, blocks and the frontier: identical with and
    # without the check. Only quality's requested_works_missing differs.
    assert _strip(marked.quality()) == _strip(plain.quality())
    assert _strip(marked.overview()) == _strip(plain.overview())
    assert _strip(marked.reliability()) == _strip(plain.reliability())
    for arm in ("a111", "a000"):
        assert _strip(marked.trace(arm)) == _strip(plain.trace(arm))


def test_the_diagnostic_appears_in_no_failure_or_trace_view(views):
    _, marked = views
    # citations() has no citation arm here; it is listed because it never reads assertions either.
    for view in (marked.overview(), marked.reliability(), marked.trace("a111"), marked.citations()):
        text = json.dumps(view)
        assert MISSING not in text and "requested_works_missing" not in text


def test_promotion_blocks_ignore_an_unmet_expected_work():
    case = Case(case_id="c", question="q", intent="i", split="development", family_id="c",
                assertions=(Assertion(kind="includes_each_work", value=MISSING),))
    card = Passage(passage_id="p", document_id="d", corpus_version="v", content_sha256="0" * 64,
                   collection="papal", document_title="Rerum Novarum", access="full")
    assert promotion_blocks(case, [card], {}, {}) == []
    assert promotion_blocks(case.model_copy(update={"assertions": ()}), [card], {}, {}) == []


def test_q_is_scored_without_reading_assertions(views):
    # Q as score_run computes it (the CLI stores the same) agrees to the last digit.
    plain, marked = views

    def qs(v):
        return {a["arm_id"]: (a["Q"]["value"], {k: c["value"] for k, c in a["components"].items()})
                for a in v.quality()["arms_data"]}
    assert qs(marked) == qs(plain)
