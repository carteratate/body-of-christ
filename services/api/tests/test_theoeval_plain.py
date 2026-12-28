"""The dashboard's plain-language pass (Carter, 20 Dec): every figure the read API defines has a
plain label and meaning, every setup says what its switches do, an empty comparison says why,
and the dashboard's names for the five score parts match the API's."""

from __future__ import annotations

import re
from pathlib import Path

from theoeval.plain import PLAIN, arm_meaning
from theoeval.readapi import DEFINITIONS
from theoeval.records import ArmConfig

PLAIN_TS = Path(__file__).resolve().parents[3] / "apps" / "eval-dashboard" / "src" / "lib" / "plain.ts"


def test_every_definition_has_a_plain_label_and_meaning():
    for k, d in DEFINITIONS.items():
        assert d["label"] and d["plain"], k
        assert not re.fullmatch(r"[A-Z]|nDCG.*|hit@\d+", d["label"]), (k, d["label"])  # words, not letters


def test_the_dashboard_names_the_score_parts_as_the_api_does():
    ts = PLAIN_TS.read_text("utf-8")
    for k in ("R", "Y", "P", "C", "H"):
        m = re.search(rf'\b{k}: {{\s*name: "([^"]+)"', ts)
        assert m, k
        assert m.group(1) == PLAIN[k]["label"], k


def test_a_setup_says_what_its_switches_do():
    a = ArmConfig(arm_id="a101", label="HyDE, listwise", hyde=True, dedicated_rerank=False, listwise_rerank=True)
    assert arm_meaning(a) == "sample-answer search on · Cohere reorder off · AI final pick on"
    full = ArmConfig(arm_id="a111", label="all", hyde=True, dedicated_rerank=True, listwise_rerank=True)
    assert "production" in arm_meaning(full)
    control = ArmConfig(arm_id="control", label="Production, pinned", hyde=True, dedicated_rerank=True,
                        listwise_rerank=True, pipeline="hyde_cohere_luna")
    assert arm_meaning(control).startswith("today's production search")


def _views(judgments, scores=(), paired=(), profiles=("open",)):
    """A Views with only what ``no_comparison`` reads."""
    from types import SimpleNamespace

    from theoeval.views import Views

    v = Views.__new__(Views)
    cases = {f"q{i}": SimpleNamespace(profile=p) for i, p in enumerate(profiles)}
    v.__dict__.update(r=SimpleNamespace(judgments=list(judgments), cases=cases), judgments=list(judgments),
                      scores=list(scores),
                      paired_cases=list(paired))
    return v


def test_an_empty_comparison_says_why_in_plain_words():
    from types import SimpleNamespace as J

    assert _views([], paired=["q1"]).no_comparison() is None
    assert "no grades yet" in _views([]).no_comparison()
    assert "no grades yet" in _views([J(task="passage", status="invalid")]).no_comparison()  # unusable is not graded
    assert "known-answer or no-answer" in _views([], profiles=("exact_lookup", "gap")).no_comparison()
    passage_only = [J(task="passage", status="valid")]
    assert "graded as a whole set" in _views(passage_only).no_comparison()
    graded = passage_only + [J(task="set", status="valid")]
    assert "could be scored" in _views(graded, scores=[J(case_id="q1", value=None)]).no_comparison()
    assert "every setup" in _views(graded, scores=[J(case_id="q1", value=50.0)]).no_comparison()


def test_every_figure_the_views_build_has_a_definition():
    import re
    from pathlib import Path

    from theoeval.readapi import DEFINITIONS

    theoeval = Path(__file__).resolve().parents[1] / "theoeval"
    src = (theoeval / "views.py").read_text("utf-8")
    keys = set(re.findall(r'fig\(\s*[^,()]*(?:\([^()]*\))?[^,()]*,\s*"([^"]+)"', src))
    citation_keys = set(re.findall(r'"(cite_[a-z_]+)"', (theoeval / "citation_view.py").read_text("utf-8")))
    assert citation_keys
    keys |= citation_keys
    assert keys and not keys - set(DEFINITIONS), sorted(keys - set(DEFINITIONS))
