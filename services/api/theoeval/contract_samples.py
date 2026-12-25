"""Samples of the read API's JSON, committed beside the dashboard's types (G28).

The dashboard's ``src/lib/types.ts`` mirrors these payloads by hand. Two checks keep them
together:

- ``src/lib/contract.check.ts`` imports the samples written here and assigns each to its
  TypeScript type, so ``tsc`` fails when the dashboard expects a field the API no longer
  sends, or a type it no longer has;
- ``tests/test_theoeval_contract_samples.py`` rebuilds the samples and fails when their
  shape (keys and JSON types) differs from the committed ones, so a change to a view must
  refresh them, which makes ``tsc`` look at it.

Refresh after changing a view:

    cd services/api && .venv/bin/python -m theoeval.contract_samples --write

Everything is built offline from the synthetic and sample runs in a temporary home.
"""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient

REPO = Path(__file__).resolve().parents[3]
OUT = REPO / "apps" / "eval-dashboard" / "src" / "lib" / "contract"
MAX_ITEMS = 3
MAX_CHARS = 40
# Values that change on every build (clock, commit): written as fixed text, so --write does
# not churn the committed samples. Their type (string) is still checked.
VOLATILE = {"created_at": "2026-01-01T00:00:00+00:00", "exported_at": "2026-01-01T00:00:00+00:00",
            "git_sha": "0000000", "at": "2026-01-01T00:00:00+00:00", "last_at": "2026-01-01T00:00:00+00:00"}

# Fields that are null, or lists that are empty, in every sample on purpose: the offline runs
# cannot produce them. Anything else always null or always empty fails the drift test,
# because tsc cannot check a type it never sees a value of (an empty JSON list types as never[]).
ALLOW_EMPTY = {
    # every citation search in the sample writes its citation record; the list names those that did not
    "citations.arms_data[].missing_records",
    # the citations sample's setups all answer some question production answered, so it compares
    "citations.no_comparison",
    # every sample run can compare its setups, so the reason they can't is always null (a string otherwise)
    "cost.no_comparison",
    "latency.no_comparison",
    "overview.no_comparison",
    # no sample run was rescored against a frozen pool, so none names one (Carter's review item 2;
    # tests/test_theoeval_views_frozen.py covers a run that was)
    "citations.pool.label",
    "cost.pool.label",
    "latency.pool.label",
    "overview.pool.label",
    "quality.pool.label",
    "reliability.pool.label",
    "trace.pool.label",
    "transition.pool.label",
    "quality.no_comparison",
    "reliability.no_comparison",
    "trace.no_comparison",
    # The synthetic runs have no per-collection step instances, no near-duplicate merges and no
    # approximated ceilings, and compare on every question (the step drill-down, G11).
    "transition.no_comparison",
    "transition.questions[].instances[].approximations",
    "transition.questions[].instances[].collection",
    "transition.questions[].instances[].passages[].merged_into",
    # synthetic set grades record no per-card contribution for a substitute to carry
    "transition.questions[].instances[].passages[].substitute.contribution",
    # the synthetic and sample runs' cases assert no includes_each_work, so no work is reported missing
    "quality.arms_data[].requested_works_missing",
    # the fixtures attach no objection or answer to a card
    "case.arms[].displayed[].attached",
    # the synthetic run's per-collection stages run once per question, so no split is reported
    "trace.stages[].per_collection",
    # a reader record's optional fields: the fixtures have no speaker, voice, genre or category, no excluded arm and no merge
    "case.arms[].displayed[].voice",
    "case.arms[].excluded",
    "case.arms[].lost[].cut.merged_into",
    "case.arms[].lost[].cut.raw_score",
    "case.arms[].lost[].speaker",
    "case.arms[].lost[].voice",
    # the funnel: no fixture search drops a passage from its own list (its reasons stay empty),
    # merges a near-duplicate, or records a priced, named call or a score at the shortlist
    # (tests/test_theoeval_funnel.py covers the counting)
    "case.arms[].funnel.all.paths[].reasons",
    "case.arms[].funnel.collections[].paths[].reasons",
    # no provider fails in the prayer fixture
    "case.arms[].funnel.problems",
    "funnel_part.calls[].estimated_usd",
    "funnel_part.calls[].models",
    "funnel_part.passages[].merged_into",
    "funnel_part.passages[].merged_into_reference",
    "funnel_part.passages[].raw_score",
    "funnel_part.passages[].score_source",
    # the passage drawer's optional fields: the offline runs attach, merge and source-cap nothing on these passages
    "passage.events[].attached_to",
    "passage.events[].merged_into",
    "passage.events[].relation",
    "passage.events[].score_source",
    "passage.events[].source_cap",
    "passage.passage.speaker",
    "passage.passage.voice",
    # every synthetic arm has a score, a time and a cost
    "overview.arms_data[].not_comparable",
    # every setup in the samples is scored the same way, so none goes unranked (Carter's review
    # item 2; tests/test_theoeval_comparable.py makes one that does)
    "overview.arms_data[].unranked",
    # the synthetic gap questions show nothing misleading or unjudged
    "quality.arms_data[].gap[].misleading",
    "quality.arms_data[].gap[].unjudged",
    # error and empty states of the judging section: the samples are healthy runs
    "reliability.arms_data[].missing_set_judgments",
    "reliability.judge.calibration",
    "reliability.judging.calibration.bad_fields",
    "reliability.judging.calibration.unknown_keys",
    "reliability.judging.error",
    "reliability.judging.pools.errors",
    "reliability.judging.queue.limits.refused",
    "reliability.judging.queue.session_error",
    # the final-selection rehearsal: every candidate graded, no paid call, and invented passages
    # with no date or genre; its few questions leave some rules without a change to report
    "selection.indicators.billing",
    "selection.report.cohere_only.outside_pool",
    "selection.report.coverage.left_out",
    "selection.report.coverage.no_whole_list_grade.*",
    "selection.report.preferences[].share_second",
    "selection.report.rules.guarantee.reordered",
    "selection.report.rules.guarantee.swapped_in",
    "selection.report.rules.guarantee.when_changed.*.effect",
    "selection.report.rules.guarantee.when_changed.*.interval",
    "selection.report.rules.quota.reordered",
    "selection.report.rules.source_cap.reordered",
    "selection.run.judge_version",
    "selection.run.metric_version",
    "selection_case.cards.*.date",
    "selection_case.cards.*.genre",
    "selection_case.cards.*.judgment_ids",
    "selection_case.cards.*.speaker",
    "selection_case.cards.*.text_withheld",
    "selection_case.cards.*.voice",
    "selection_case.indicators.billing",
    "selection_case.question.answers.production.refused_tries",
    "selection_case.question.candidates[].note.reused_from",
    "selection_case.question.cohere_only_product.outside_pool",
    "selection_case.question.setups.*.whole_list.labels.*.insight",
    "selection_case.run.judge_version",
    # the stand-in judge gives every whole list the same grades, so nothing can correlate with them
    "selection.report.methods.correlation.CH.across_lists",
    "selection.report.methods.correlation.CH.across_setups",
    "selection.report.methods.correlation.PC.across_lists",
    "selection.report.methods.correlation.PC.across_setups",
    "selection.report.methods.correlation.PH.across_lists",
    "selection.report.methods.correlation.PH.across_setups",
    "selection.report.methods.correlation.RC.across_lists",
    "selection.report.methods.correlation.RC.across_setups",
    "selection.report.methods.correlation.RH.across_lists",
    "selection.report.methods.correlation.RH.across_setups",
    "selection.report.methods.correlation.YC.across_lists",
    "selection.report.methods.correlation.YC.across_setups",
    "selection.report.methods.correlation.YH.across_lists",
    "selection.report.methods.correlation.YH.across_setups",
    "selection.report.methods.discovery.with_variety",
    # no invented Summa objection is shown for the sample question
    "selection_case.question.setups.*.attached",
    "selection_case.run.metric_version",
    # the model comparison's rehearsal: no side-by-side reading, no extra settings, every question
    # answered, no collection lost, and too few answers for a slow-case time
    # (tests/test_theoeval_model_comparison.py covers a question left out and the slow cases)
    "models.indicators.billing",
    "models.models.comparisons[].best[].collections_gained",
    "models.models.comparisons[].best[].collections_lost",
    "models.models.comparisons[].best[].judge",
    "models.models.comparisons[].collections_lost",
    "models.models.comparisons[].worst[].collections_lost",
    "models.models.comparisons[].worst[].judge",
    "models.models.config.spec.models[].name",
    "models.models.config.spec.models[].params",
    "models.models.models[].params",
    "models.models.models[].speed.p90",
    "models.models.models[].speed.p95",
    "models.models.questions.left_out",
    "models.run.judge_version",
    "models.run.metric_version",
    # the threshold study's rehearsal has too few questions to split in halves
    "thresholds.study.setups[].choice.halves",
    *(f"{name}.{f}" for name in ("thresholds", "thresholds_case")
      for f in ("indicators.billing", "run.judge_version", "run.metric_version")),
    # the step-1 overview's optional fields, unused by the offline arms
    "step1_overview.arms[].pipeline",
    "step1_overview.exclusions",
}


def _trim(v: Any, key: str | None = None) -> Any:
    """Small and stable: lists keep a few items (the first, then any adding a key the kept ones
    lack), long strings are cut, volatile values are fixed."""
    if key in VOLATILE and isinstance(v, str):
        return VOLATILE[key]
    if isinstance(v, dict):
        return {k: _trim(x, k) for k, x in v.items()}
    if isinstance(v, list):
        kept: list[Any] = []
        filled: set[str] = set()
        for x in v:
            # A key counts as filled once a kept item has a value there that is not null or empty.
            mine = {k for k, y in x.items() if y not in (None, [], {})} if isinstance(x, dict) else set()
            if len(kept) < MAX_ITEMS or (mine - filled):
                kept.append(x)
                filled |= mine
        return [_trim(x) for x in kept]
    if isinstance(v, str) and len(v) > MAX_CHARS:
        return v[:MAX_CHARS]
    return v


def _selection_samples(home: Path) -> dict[str, Any]:
    """The final-selection study's two payloads, from its rehearsal on invented passages."""
    import asyncio

    from theoeval.final_selection.rehearsal import rehearse
    from theoeval.readapi import make_app

    asyncio.run(rehearse(home, ["legacy-007", "legacy-019", "new-019"], run_id="exp006-contract", repeats=True))
    client = TestClient(make_app(home))
    out = {}
    for name, path in (("selection", "selection"), ("selection_case", "selection/legacy-007")):
        r = client.get(f"/api/runs/exp006-contract/{path}")
        if r.status_code != 200:
            raise RuntimeError(f"{path}: {r.status_code} {r.text[:200]}")
        out[name] = r.json()
    out |= _models_sample(home / "models")
    out["selection_case"]["cards"] = dict(sorted(out["selection_case"]["cards"].items())[:2])
    return out


def _models_sample(home: Path) -> dict[str, Any]:
    """The model comparison's payload, from its rehearsal."""
    import asyncio

    from theoeval.model_comparison.rehearsal import rehearse
    from theoeval.model_comparison.spec import load
    from theoeval.readapi import make_app
    from theoeval.threshold_study.study import write

    spec = load("exp007-screening", questions=["legacy-007", "legacy-019", "new-003", "new-019"], repetitions=2)
    asyncio.run(rehearse(spec, home))
    asyncio.run(write("exp007-rehearsal", home))
    client = TestClient(make_app(home))
    r = client.get("/api/runs/exp007-rehearsal/selection/models")
    if r.status_code != 200:
        raise RuntimeError(f"models: {r.status_code} {r.text[:200]}")
    out = r.json()
    out["models"]["config"] = {k: out["models"]["config"][k] for k in ("spec", "prompt", "catalog")}
    for unused in ("weights", "flips", "special"):  # in the file for the written report; no page reads them
        del out["models"][unused]
    out["measures"] = {k: out["measures"][k] for k in ("Q", "R")}
    for c in out["models"]["comparisons"]:
        c["measures"] = {k: c["measures"][k] for k in ("Q", "R")}
        c["counts"] = {k: c["counts"][k] for k in ("works", "distinct")}
    out["references"] = dict(sorted(out["references"].items())[:2])
    return {"models": out, **_threshold_samples(client)}


def _threshold_samples(client: TestClient) -> dict[str, Any]:
    """The threshold study's two payloads, over the same rehearsal, with two setups and measures."""
    base = "/api/runs/exp007-rehearsal/selection/thresholds"
    whole = client.get(base).json()
    study = whole["study"]
    one = client.get(f"{base}/{study['questions'][0]['case_id']}").json()
    study["measures"] = {k: study["measures"][k] for k in ("points", "weak")}
    study["possible"] = {k: study["possible"][k] for k in ("points", "weak")}
    study["setups"] = study["setups"][:2]
    for s in study["setups"]:
        s["curves"] = {k: s["curves"][k] for k in ("points", "weak")}
        s["against_own"] = {k: s["against_own"][k] for k in ("0.0", "0.5")}
        s["meaning"]["bars"] = {k: s["meaning"]["bars"][k] for k in ("0", "4")}
    keep = [s["key"] for s in study["setups"]]
    one["question"]["setups"] = {k: one["question"]["setups"][k] for k in keep}
    one["guide"]["titles"] = {k: one["guide"]["titles"][k] for k in keep}
    for p in one["question"]["passages"]:
        p["scores"] = {k: p["scores"][k] for k in keep}
    for s in one["question"]["setups"].values():
        s["lost"] = dict(sorted(s["lost"].items())[:2])
        for step in s["steps"]:
            step["why"] = dict(sorted(step["why"].items())[:2])
    return {"thresholds": whole, "thresholds_case": one}


def build() -> dict[str, Any]:
    from theoeval.judging_sample import run_judging_sample
    from theoeval.readapi import make_app
    from theoeval.citation_synthetic import run_citation_synthetic
    from theoeval.synthetic import run_synthetic

    with tempfile.TemporaryDirectory(prefix="theoeval-contract-") as tmp:
        home = Path(tmp)
        selection = _selection_samples(home / "selection")
        run_synthetic(home=home, run_id="contract-syn", n_cases=5, seed=0)
        judging = run_judging_sample(home, run_id="contract-judging")
        run_citation_synthetic(home=home, run_id="contract-cites", n_cases=6, seed=0)
        client = TestClient(make_app(home))

        def get(path: str, **params: Any) -> Any:
            r = client.get(path, params=params)
            if r.status_code != 200:
                raise RuntimeError(f"{path}: {r.status_code} {r.text[:200]}")
            return r.json()

        syn = "/api/runs/contract-syn"
        attempt = get(f"{syn}/views/latency")["per_arm"]["a111"]["attempts"][0]["attempt_id"]
        # A synthetic question and a passage some stage dropped with a reason, so the drawer's
        # fields carry values.
        syn_case = get(f"{syn}/cases/{get(f'{syn}/overview')['cases'][0]['case_id']}")
        syn_arm = next(a for a in syn_case["arms"] if a["lost"])
        syn_lost = next((x for x in syn_arm["lost"] if x["cut"].get("reason")), syn_arm["lost"][0])
        case = get(f"/api/runs/{judging.path.name}/cases/fixture-prayer")
        arm = case["arms"][0]
        lost = arm["lost"][0]["passage_id"] if arm["lost"] else arm["displayed"][0]["passage_id"]
        out = {
            "runs": get("/api/runs"),
            "definitions": get("/api/definitions"),
            "overview": get(f"{syn}/views/overview"),
            "overview_filtered": get(f"{syn}/views/overview", cost_cap=0, latency_cap=0, blocked="exclude"),
            "quality": get(f"{syn}/views/quality"),
            "trace": get(f"{syn}/views/trace", arm="a111"),
            # One question at a step that cuts strong passages (substitutes), and a finding step
            # (path labels, no place in).
            "transition": get(f"{syn}/views/transition", arm="a111", stage="collection_trim", case="synthetic-00"),
            "transition_synthetic": get(f"{syn}/views/transition", arm="a111", stage="retrieve:fts"),
            "latency": get(f"{syn}/views/latency", attempt=attempt),
            "cost": get(f"{syn}/views/cost"),
            "reliability": get(f"/api/runs/{judging.path.name}/views/reliability"),
            "reliability_synthetic": get(f"{syn}/views/reliability"),
            "case": case,
            "case_synthetic": syn_case,
            "passage": get(f"/api/runs/{judging.path.name}/attempts/{arm['attempt_id']}/passages/{lost}"),
            "passage_synthetic": get(f"{syn}/attempts/{syn_arm['attempt_id']}/passages/{syn_lost['passage_id']}"),
            # One step's passages, cuts first, and one search's finds (the funnel's panel).
            "funnel_part": get(f"/api/runs/{judging.path.name}/attempts/{arm['attempt_id']}/funnel/shortlist",
                               collection="church-fathers"),
            "funnel_part_synthetic": get(f"{syn}/attempts/{syn_arm['attempt_id']}/funnel/path:query"),
            "citations": get("/api/runs/contract-cites/views/citations"),
            # The eight-arm synthetic run has no citation setups: the view's empty state.
            "citations_synthetic": get(f"{syn}/views/citations"),
            "step1_overview": get(f"/api/runs/{judging.path.name}/overview"),
            **selection,
        }
    return {k: _trim(v) for k, v in out.items()}


def shape(v: Any) -> Any:
    """Keys and JSON types, recursively; a list's shape is its items' shapes merged."""
    if isinstance(v, dict):
        return {k: shape(x) for k, x in sorted(v.items())}
    if isinstance(v, list):
        return ["list", sorted({json.dumps(shape(x), sort_keys=True) for x in v})]
    if v is None:
        return "null"
    if isinstance(v, bool):
        return "bool"
    if isinstance(v, (int, float)):
        return "number"
    return "string"


def differences(a: Any, b: Any, path: str = "$") -> list[str]:
    """Where two samples' shapes differ. A null on either side matches any type (a value
    that happens to be missing in one build is not a contract change)."""
    if a == "null" or b == "null":
        return []
    if isinstance(a, dict) and isinstance(b, dict):
        out = [f"{path}.{k}: only in the committed sample" for k in a.keys() - b.keys()]
        out += [f"{path}.{k}: new in the API" for k in b.keys() - a.keys()]
        for k in a.keys() & b.keys():
            out += differences(a[k], b[k], f"{path}.{k}")
        return out
    if isinstance(a, list) and isinstance(b, list):
        ia = [json.loads(x) for x in a[1]]
        ib = [json.loads(x) for x in b[1]]
        if not ia and not ib:
            return []
        if not ia or not ib:
            return [f"{path}[]: empty in the {'committed sample' if not ia else 'API'}, not in the other"]
        # Every item counts: the items' shapes merged (keys of any item; a key's types merged).
        return differences(_merge(ia), _merge(ib), f"{path}[]")
    return [] if a == b else [f"{path}: {a} in the committed sample, {b} from the API"]


def _merge(shapes: list[Any]) -> Any:
    """One shape for a list's items: dicts merge key by key; a scalar type list keeps the
    non-null one when there is one."""
    dicts = [x for x in shapes if isinstance(x, dict)]
    if dicts and len(dicts) == len(shapes):
        keys = sorted(set().union(*dicts))
        return {k: _merge([d[k] for d in dicts if k in d]) for k in keys}
    lists = [x for x in shapes if isinstance(x, list)]
    if lists and len(lists) == len(shapes):
        return ["list", sorted({y for x in lists for y in x[1]})]
    typed = sorted({json.dumps(x, sort_keys=True) for x in shapes if x != "null"})
    return json.loads(typed[0]) if len(typed) == 1 else ("null" if not typed else ["mixed", typed])


FIGURE_KEYS = {"value", "key", "scope", "version", "contributing"}


def gaps(samples: dict[str, Any]) -> list[str]:
    """Fields tsc never sees a value of: null in every occurrence, or a list or object empty
    in every occurrence, across all samples. A figure's fields are pooled under "Figure", since
    the dashboard has one Figure type for them all."""
    from theoeval.final_selection.analysis import MEASURES

    seen: dict[str, set[str]] = {}

    def keyed(k: str, p: str) -> str:
        """The final-selection payloads are maps by setup, measure, question or passage: one
        type for every key, so their values are pooled under "*"."""
        by_name = k in MEASURES or k[:1] in "ABCDEF" and "-" in k or k.startswith("legacy-")
        return "*" if p.startswith("selection") and by_name else k

    def walk(x: Any, p: str) -> None:
        kind = "null" if x is None else "empty" if x == [] or x == {} else "value"
        seen.setdefault(p, set()).add(kind)
        if isinstance(x, dict):
            base = "Figure" if FIGURE_KEYS <= set(x) else p
            for k, y in x.items():
                walk(y, f"{base}.{keyed(k, p)}")
        elif isinstance(x, list):
            for y in x:
                walk(y, f"{p}[]")

    for name, v in samples.items():
        walk(v, name.removesuffix("_synthetic").removesuffix("_filtered"))  # one type, several samples
    return sorted(p for p, kinds in seen.items() if "value" not in kinds and p not in ALLOW_EMPTY)


def write(samples: dict[str, Any], out: Path = OUT) -> None:
    out.mkdir(parents=True, exist_ok=True)
    for name, payload in samples.items():
        (out / f"{name}.json").write_text(json.dumps(payload, indent=1, sort_keys=True, ensure_ascii=False) + "\n",
                                          "utf-8")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m theoeval.contract_samples")
    ap.add_argument("--write", action="store_true", help=f"rewrite the samples under {OUT.relative_to(REPO)}")
    a = ap.parse_args(argv)
    samples = build()
    if a.write:
        write(samples)
        print(f"wrote {len(samples)} samples to {OUT.relative_to(REPO)}")
        return 0
    bad = []
    for name, payload in samples.items():
        path = OUT / f"{name}.json"
        if not path.exists():
            bad.append(f"{name}: no committed sample")
            continue
        bad += [f"{name}: {d}" for d in differences(shape(json.loads(path.read_text("utf-8"))), shape(payload))]
    print("\n".join(bad) or "samples match the API's shapes")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
