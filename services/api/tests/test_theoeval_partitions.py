"""Experiment 006's development / holdout split: sizes, mix, families, fingerprints, guard."""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

from theoeval.suites import partitions
from theoeval.suites.partitions import HoldoutRefused, families, leaking_families, refuse_holdout
from theoeval.suites.suite import load_cases, load_suite

API = Path(__file__).resolve().parents[1]
HELD = {f"legacy-{n}" for n in (
    "001 009 010 014 022 023 027 034 042 043 047 050 052 056 057 060 068 073 077 078").split()
} | {f"new-{n}" for n in "002 008 012 014 020".split()}
# As recorded in the runs made before the split. A change here orphans their fingerprints.
DATASET = "2babb6a6a553f9a27a5f005526d78bb3c35cf49d2a8349f0033f00464dce4d33"
SUBSETS = {"smoke-10": "8d781c4e690a807b6285f4dd54e27c0268d98d7db4242d883820aac96ad1dad3", "development-30": "6495e66f0b0fcd4b9090e765986af3c7a6dd81ea1075da161f4f683e7b349850"}


def test_the_split_is_the_one_carter_set():
    assert set(load_suite("holdout-25").case_ids) == HELD
    assert set(load_suite("development-75").case_ids) == {c.case_id for c in load_cases()} - HELD


def test_check_covers_disjointness_union_mix_and_nesting():
    out = partitions.check()
    assert {n: s["questions"] for n, s in out["suites"].items()} == {
        "smoke-5": 5, "smoke-10": 10, "development-30": 30, "development-75": 75, "holdout-25": 25, "full-100": 100}
    assert partitions.check()["split_hash"] == out["split_hash"]


def test_earlier_fingerprints_are_unchanged():
    full = load_suite("full-100")
    assert full.dataset_hash == DATASET
    assert {n: load_suite(n).subset_hash for n in SUBSETS} == SUBSETS


def test_no_family_crosses_the_split():
    fam = families()
    assert fam["legacy-004"] == fam["legacy-046"] == "civil-disobedience"
    assert fam["legacy-053"] == fam["legacy-054"]
    assert not leaking_families(load_suite("development-75").case_ids, HELD, fam)
    assert leaking_families(["a", "c"], ["b"], {"a": "f", "b": "f"}) == {"f": ["a", "b"]}


def test_development_suites_hold_no_holdout_question():
    for name in partitions.DEVELOPMENT_LADDER:
        refuse_holdout(load_suite(name).case_ids)
    for name in ("holdout-25", "full-100", "legacy-80"):
        with pytest.raises(HoldoutRefused):
            refuse_holdout(load_suite(name).case_ids)
        refuse_holdout(load_suite(name).case_ids, deliberate=True)


def test_a_paid_run_refuses_holdout_before_anything_else(capsys):
    from theoeval.__main__ import main

    argv = ["run", "--suite", "holdout-25", "--paid", "--cap", "5", "--authorized-by", "x", "--run-id", "p-1"]
    assert main(argv) == 3
    assert "holdout" in capsys.readouterr().err


def test_the_live_runner_refuses_holdout_too():
    from theoeval import live
    from theoeval.suites.__main__ import EIGHT_ARMS
    from theoeval.suites.plan import CorpusIdentity, build_plan

    plan = build_plan(load_suite("holdout-25"), "fresh-visitor", EIGHT_ARMS[-1:],
                      corpus=CorpusIdentity("p", "v", "e"), repetitions=1, seed=0)
    with pytest.raises(live.PolicyRefused, match="holdout"):
        live.run_live(plan, cap_usd="5", authorized_by="x")


def test_the_legacy_runner_defaults_to_development_questions():
    spec = importlib.util.spec_from_file_location("run_eval_suite_part", API / "scripts/run_eval_suite.py")
    assert spec and spec.loader
    runner = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(runner)
    default = runner.question_indexes(None)
    assert len(default) == 60 and 1 not in default
    assert len(runner.question_indexes(None, holdout=True)) == 80
    with pytest.raises(HoldoutRefused):
        runner.question_indexes([0, 1])
    assert runner.question_indexes([0, 1], holdout=True) == [0, 1]
