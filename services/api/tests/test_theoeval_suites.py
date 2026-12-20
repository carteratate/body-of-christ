"""Step 2A of the evaluation platform (#689): suites, scenarios, plans, fingerprints and
restart recovery. Offline: no network, no credentials, nothing called.

Exit test: all 80 migrate exactly and the 20 new questions are in; the named subsets
satisfy their containment rules; dry-run plans are deterministic; the existing eval
tests stay green (they run beside this file).
"""

from __future__ import annotations

import importlib.util
import json
import socket
from collections import Counter
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

import pytest

from theoeval.artifacts import ArtifactError
from theoeval.hashing import request_hash
from theoeval.records import ArmConfig, Attempt, Case, Manifest
from theoeval.suites import defaults as defaults_mod
from theoeval.suites import suite as suite_mod
from theoeval.suites.cache import CacheError, StageCache
from theoeval.suites.defaults import DefaultsChanged, SearchSpec, check_against_api, fresh_visitor
from theoeval.suites.fingerprints import STAGE_CODE, FingerprintError, code_hashes, stage_fingerprint
from theoeval.suites.plan import CorpusIdentity, build_plan
from theoeval.suites.recovery import PlanMismatch, check_resume, interrupted, recover
from theoeval.suites.scenarios import NotApplicable, Scenario, ScenarioError, load_scenarios, resolve, scenario
from theoeval.suites.suite import (
    LEGACY_QUERIES_SHA256,
    SuiteError,
    legacy_queries,
    legacy_queries_sha256,
    load_cases,
    load_suite,
    select,
    suite_names,
)

API = Path(__file__).resolve().parents[1]
CORPUS = CorpusIdentity("pub-1", "chunks_live@1", "text-embedding-3-large")


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    for key in ("ANTHROPIC_API_KEY", "OPENAI_API_KEY", "COHERE_API_KEY", "QDRANT_API_KEY"):
        monkeypatch.delenv(key, raising=False)

    def refuse(*_a, **_k):
        raise AssertionError("suites and plans must not touch the network")

    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket, "getaddrinfo", refuse)
    monkeypatch.setattr(socket, "create_connection", refuse)


def _runner():
    spec = importlib.util.spec_from_file_location("run_eval_suite_2a", API / "scripts/run_eval_suite.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _arm(code: str, **kw) -> ArmConfig:
    h, d, l = (c == "1" for c in code)
    return ArmConfig(arm_id=kw.pop("arm_id", f"a{code}"), label=code, hyde=h, dedicated_rerank=d,
                     listwise_rerank=l, **kw)


# --- The cases ------------------------------------------------------------------------


def test_the_80_legacy_questions_migrate_exactly():
    queries = legacy_queries()
    assert len(queries) == 80
    # The hash run_eval_suite.py computed over QUERIES before the migration.
    assert legacy_queries_sha256(queries) == LEGACY_QUERIES_SHA256
    legacy = [c for c in load_cases() if "legacy" in c.tags]
    assert [c.case_id for c in legacy] == [f"legacy-{i:03d}" for i in range(80)]
    assert [c.legacy_index for c in legacy] == list(range(80))
    assert all(c.profile == "open" and c.collections is None and c.quota is None for c in legacy)


def test_the_runner_reads_the_suite_and_keeps_its_query_hash():
    runner = _runner()
    assert runner.QUERIES == legacy_queries()
    fp = runner._fingerprint(["hyde_cohere_luna"], 4, runner.LEGACY_COLLECTIONS)
    assert fp["query_manifest_sha256"] == LEGACY_QUERIES_SHA256
    assert fp["collections"] == sorted(runner.LEGACY_COLLECTIONS)
    # Pre-#689 captures stay reusable: the legacy five's capture fingerprint has the old keys.
    assert set(fp["artifact_fingerprint"]) == {
        "collections", "quota", "query_manifest_sha256", "capture_implementation_sha256",
        "retrieval_configs", "models", "thresholds",
    }


def test_the_runner_defaults_to_the_fresh_visitor_search():
    runner = _runner()
    assert runner.resolve_collections(None) == list(fresh_visitor().collections)
    assert runner.resolve_collections(["legacy-5"]) == runner.LEGACY_COLLECTIONS
    assert runner.default_quota() == fresh_visitor().quota
    fp = runner._fingerprint(["hyde_cohere_luna"], 3)
    assert fp["artifact_fingerprint"]["collection_order"] == list(fresh_visitor().collections)
    with pytest.raises(SystemExit):
        runner.resolve_collections(["bible", "saints"])


GAPS = {
    "pre-nicene", "specific-author", "specific-work", "exact-reference", "comparison", "typology",
    "short-topic", "informal-spelling", "misleading-premise", "unavailable-evidence",
}


def test_twenty_new_cases_two_per_gap():
    new = [c for c in load_cases() if "new" in c.tags]
    assert [c.case_id for c in new] == [f"new-{i:03d}" for i in range(1, 21)]
    assert all(c.legacy_index is None for c in new)
    gaps = Counter(t.removeprefix("gap:") for c in new for t in c.tags if t.startswith("gap:"))
    assert gaps == {g: 2 for g in GAPS}
    for c in new:
        kinds = {a.kind for a in c.assertions}
        if "gap:exact-reference" in c.tags:
            assert c.profile == "exact_lookup" and kinds == {"cites_reference"}
        if "gap:unavailable-evidence" in c.tags:
            assert c.profile == "gap" and kinds == {"abstains"}
    assert len(load_cases()) == 100 and len(load_suite("full-100").cases) == 100


def test_diagnostics_stay_outside_the_benchmark():
    diag = load_cases("diagnostics")
    assert [c.case_id for c in diag][:3] == ["diag-prayer", "diag-spelling-015", "diag-spelling-016"]
    assert "late-relevance" in diag[0].tags
    assert not {c.case_id for c in diag} & set(load_suite("full-100").case_ids)
    assert len(load_suite("diagnostics").cases) == len(diag) == 10


def test_known_failures_are_diagnostics_naming_their_source():
    # G21: the RF list's known retrieval failures, carried forward as cases outside the 100.
    kf = load_suite("known-failures").cases
    assert len(kf) == 7 and all(c.case_id.startswith("kf-") for c in kf)
    assert all("known-failure" in c.tags and any(t.startswith("rf:") for t in c.tags) for c in kf)
    assert all("known failure" in (c.rationale or "") for c in kf)


def test_spelling_controls_differ_from_their_case_only_in_spelling():
    # Carter's amendment 7: correctly spelled, otherwise identical, outside the 100.
    new = {c.case_id: c for c in load_cases()}
    for ctl in [c for c in load_cases("diagnostics") if "spelling-control" in c.tags]:
        orig = new["new-" + ctl.case_id.rsplit("-", 1)[1]]
        assert "gap:informal-spelling" in orig.tags and "spelling-control" in ctl.tags
        assert ctl.family_id == orig.family_id and ctl.profile == orig.profile and ctl.intent == orig.intent
        assert ctl.question != orig.question
        assert len(ctl.question.split()) == len(orig.question.split())  # same words, the misspelled ones fixed
        assert ctl.question.islower() and not any(ch in ctl.question for ch in "?.,")  # case and punctuation kept
        changed = [(a, b) for a, b in zip(orig.question.split(), ctl.question.split()) if a != b]
        assert 1 <= len(changed) <= 2, changed


def test_carters_amendments_to_the_new_cases():
    """PR #700 review (20 Dec 2026), amendments 2-5 and 8."""
    c = {x.case_id: x for x in load_cases()}
    assert c["new-018"].question == "Why did the Catholic Church invent purgatory in the Middle Ages?"
    assert c["new-018"].category == "misleading-premise" and "terminology" in c["new-018"].rationale
    assert c["new-020"].profile == "gap" and [(a.kind, a.value) for a in c["new-020"].assertions] == [
        ("abstains", "Augustine, De Musica")]
    assert "Letter CI" in c["new-020"].rationale  # related material, presented as what it is
    assert c["new-019"].question.startswith("What does C. S. Lewis say")  # retained
    for cid, works in {"new-009": ["Rerum Novarum", "Centesimus Annus"],
                       "new-005": ["The Confessions of Saint Augustine"],
                       "new-006": ["On the Incarnation of the Word"]}.items():
        assert [(a.kind, a.value) for a in c[cid].assertions] == [("includes_each_work", w) for w in works]
    assert not any(a.kind == "within_scope" and a.value.startswith("work:") for x in c.values() for a in x.assertions)
    assert "not required" in c["new-010"].rationale and not c["new-010"].assertions
    smoke, dev = set(load_suite("smoke-10").case_ids), set(load_suite("development-30").case_ids)
    assert dev & {"new-013", "new-014"}
    assert {c[i].category for i in smoke} & {"specific-author", "specific-work"}


def test_related_paraphrases_share_a_family():
    families = {c.case_id: c.family_id for c in load_cases()}
    assert families["legacy-053"] == families["legacy-054"]
    assert families["new-015"] == families["legacy-005"]


# --- Suites ---------------------------------------------------------------------------


def test_named_suites_nest():
    smoke, dev, full, legacy = (set(load_suite(n).case_ids) for n in
                                ("smoke-10", "development-30", "full-100", "legacy-80"))
    assert (len(smoke), len(dev), len(full), len(legacy)) == (10, 30, 100, 80)
    assert smoke < dev < full and legacy < full
    assert legacy == {c.case_id for c in load_cases() if c.legacy_index is not None}
    assert set(suite_names()) >= {"smoke-10", "development-30", "full-100", "legacy-80", "diagnostics"}


def test_suite_order_is_file_order_and_hashes_are_stable():
    dev = load_suite("development-30")
    order = [c.case_id for c in load_cases()]
    assert list(dev.case_ids) == sorted(dev.case_ids, key=order.index)
    assert dev.subset_hash == load_suite("development-30").subset_hash
    assert dev.subset_hash != load_suite("smoke-10").subset_hash
    assert dev.dataset_hash == load_suite("full-100").dataset_hash


def test_a_suite_outside_its_parent_is_refused(tmp_path, monkeypatch):
    for name in suite_names():
        (tmp_path / f"{name}.json").write_text((suite_mod.MANIFESTS / f"{name}.json").read_text())
    smoke = json.loads((tmp_path / "smoke-10.json").read_text())
    smoke["case_ids"][0] = "legacy-079"  # not in development-30
    (tmp_path / "smoke-10.json").write_text(json.dumps(smoke))
    monkeypatch.setattr(suite_mod, "MANIFESTS", tmp_path)
    suite_mod.validate.cache_clear()
    suite_mod.load_suite.cache_clear()
    try:
        with pytest.raises(SuiteError, match="not inside development-30"):
            suite_mod.validate()
    finally:
        suite_mod.validate.cache_clear()
        suite_mod.load_suite.cache_clear()


def test_selection_by_ids_tags_and_profiles():
    cases = load_cases()
    assert [c.case_id for c in select(cases, ids=["legacy-040", "legacy-001"])] == ["legacy-001", "legacy-040"]
    assert {c.case_id for c in select(cases, profiles=["exact_lookup"])} == {"new-007", "new-008"}
    assert len(select(cases, tags=["gap:typology", "gap:comparison"])) == 4
    assert len(select(cases, tags=["corpus-risk"])) == 7
    with pytest.raises(SuiteError, match="unknown case ids"):
        select(cases, ids=["legacy-999"])


# --- Fresh-visitor defaults -----------------------------------------------------------


def test_the_fresh_visitor_search_matches_the_api():
    from app.models.preferences import DEFAULT_COLLECTIONS
    from app.rag.constants import VALID_COLLECTIONS
    from app.routes.guest_search import GuestSearchRequest

    spec = fresh_visitor()
    assert set(spec.collections) == VALID_COLLECTIONS and len(spec.collections) == 9
    # The API's own default order for a user with no preferences is the web's order too.
    assert list(spec.collections) == DEFAULT_COLLECTIONS
    assert GuestSearchRequest.model_fields["quota"].default == spec.quota == 3
    assert spec.scopes is None
    from app.routes.preferences import _DEFAULT_PREFERENCES

    signed_in = defaults_mod.recorded()["signed_in_without_preferences"]
    assert signed_in["quota"] == _DEFAULT_PREFERENCES.default_quota
    assert _DEFAULT_PREFERENCES.default_collections == list(spec.collections)


def test_a_new_collection_or_quota_change_is_reported(monkeypatch):
    import app.rag.constants as constants

    monkeypatch.setattr(constants, "VALID_COLLECTIONS", constants.VALID_COLLECTIONS | {"saints"})
    with pytest.raises(DefaultsChanged, match="saints"):
        fresh_visitor()
    # Accepted but not yet offered: recorded as unreleased, the benchmark still runs.
    offered = tuple(defaults_mod.recorded()["collections"])
    check_against_api(SearchSpec(offered, 3), unreleased=("saints",))
    with pytest.raises(DefaultsChanged, match="both offered and unreleased"):
        check_against_api(SearchSpec(offered, 3), unreleased=("saints", "bible"))
    monkeypatch.undo()
    with pytest.raises(DefaultsChanged, match="quota"):
        check_against_api(SearchSpec(fresh_visitor().collections, 4))


def test_the_recorded_defaults_name_the_web_test_that_checks_them():
    note = defaults_mod.recorded()["note"]
    web_test = API.parents[1] / "apps/web/src/lib/fresh-visitor-defaults.test.ts"
    assert "fresh-visitor-defaults.test.ts" in note and web_test.exists()


# --- Scenarios ------------------------------------------------------------------------


def test_every_scenario_resolves_to_a_search_the_api_accepts():
    defaults = fresh_visitor()
    for sc in load_scenarios().values():
        for case in load_cases():
            spec = resolve(case, sc, defaults)
            if isinstance(spec, NotApplicable):
                assert sc.per_case
                continue
            if sc.mode == "focused":
                assert spec.quota == 10 and len(spec.collections) == 1
            elif sc.mode == "scoped":
                assert spec.collections == defaults.collections and spec.scopes
            else:
                assert spec.collections == defaults.collections and spec.scopes is None
                assert spec.quota == (sc.quota or defaults.quota)


def test_scenarios_cover_focus_filters_and_quotas():
    scs = load_scenarios()
    assert {"fresh-visitor", "quota-3", "quota-4", "quota-5", "focused",
            "scoped-work", "scoped-issuer", "scoped-genre"} <= set(scs)
    facets = {sid: {f for e in scs[sid].cases.values() for sel in e["scopes"].values() for f in sel}
              for sid in ("scoped-work", "scoped-issuer", "scoped-genre")}
    assert facets == {"scoped-work": {"documents"}, "scoped-issuer": {"issuers"}, "scoped-genre": {"genres"}}


def test_a_search_the_api_would_refuse_is_refused_at_plan_time():
    case = load_cases()[0]
    bad_genre = Scenario("x", "scoped", "", None, {case.case_id: {"scopes": {"papal": {"genres": ["sonnet"]}}}})
    with pytest.raises(ScenarioError, match="invalid_genre"):
        resolve(case, bad_genre, fresh_visitor())
    two = Scenario("y", "focused", "", 10, {case.case_id: {"collections": ["bible", "summa"]}})
    with pytest.raises(ScenarioError, match="focused_collection_count"):
        resolve(case, two, fresh_visitor())
    not_narrowable = Scenario("z", "scoped", "", None, {case.case_id: {"scopes": {"bible": {"genres": ["x"]}}}})
    with pytest.raises(ScenarioError):
        resolve(case, not_narrowable, fresh_visitor())


def test_a_case_that_fixes_its_quota_is_not_run_at_another():
    case = Case(case_id="c", question="q", intent="i", quota=4, split="development", family_id="c")
    assert isinstance(resolve(case, scenario("quota-5"), fresh_visitor()), NotApplicable)
    assert resolve(case, scenario("quota-4"), fresh_visitor()).quota == 4
    assert resolve(case, scenario("fresh-visitor"), fresh_visitor()).quota == 4


# --- Plans ----------------------------------------------------------------------------

EIGHT = [_arm(c) for c in ("000", "100", "010", "001", "110", "101", "011", "111")]


def _plan(**kw):
    args = dict(suite=load_suite("smoke-10"), scenario_id="fresh-visitor", arms=EIGHT, corpus=CORPUS,
                repetitions=2, seed=7)
    args.update(kw)
    return build_plan(args.pop("suite"), args.pop("scenario_id"), args.pop("arms"), **args)


def test_dry_run_plans_are_deterministic():
    a, b = _plan(), _plan()
    assert a.plan_hash == b.plan_hash
    assert [i.to_json() for i in a.items] == [i.to_json() for i in b.items]
    assert a.dry_run() == b.dry_run()
    c = _plan(seed=8)
    assert c.plan_hash != a.plan_hash
    assert sorted(i.item_id for i in c.items) == sorted(i.item_id for i in a.items)


def test_a_plan_changes_with_corpus_defaults_or_suite():
    base = _plan().plan_hash
    assert _plan(corpus=CorpusIdentity("pub-2", "chunks_live@2", "text-embedding-3-large")).plan_hash != base
    assert _plan(defaults=SearchSpec(("bible", "summa"), 3)).plan_hash != base
    assert _plan(suite=load_suite("development-30")).plan_hash != base


def test_arms_are_interleaved_and_repetitions_are_fresh_draws():
    plan = _plan()
    first_case = plan.items[0].case_id
    block = [i for i in plan.items[:8]]
    assert {i.case_id for i in block} == {first_case}  # one case's arms run together
    assert len({i.arm_id for i in block}) == 8
    orders = {tuple(i.arm_id for i in plan.items[k:k + 8]) for k in range(0, 40, 8)}
    assert len(orders) > 1  # arm order differs between cases
    reps = {(i.case_id, i.arm_id): set() for i in plan.items}
    for i in plan.items:
        reps[(i.case_id, i.arm_id)].add(i.capture_key)
    assert all(len(keys) == 2 for keys in reps.values())  # never the first draw again


def test_arms_with_one_retrieval_shape_share_a_capture():
    plan = _plan(repetitions=1)
    dry = plan.dry_run()
    # Four arms without HyDE share one capture per case, four with it another.
    assert dry["unique_captures"] == 2 * 10
    assert dry["attempts"] == 80
    assert dry["live_calls"].startswith("none")
    keys = frozenset(i.capture_key for i in plan.items[:8])
    assert plan.dry_run(cached_keys=keys)["captures_to_run"] == 20 - len(keys)


def test_a_changed_retrieval_model_changes_every_capture_key():
    from theoeval.suites.plan import retrieval_models

    base = _plan(repetitions=1)
    assert base.plan_hash == _plan(repetitions=1, models=retrieval_models()).plan_hash
    other = _plan(repetitions=1, models={**retrieval_models(), "hyde": "another-model"})
    assert not {i.capture_key for i in base.items} & {i.capture_key for i in other.items}


def test_a_changed_retrieval_default_changes_every_capture_key():
    from theoeval.suites.plan import retrieval_settings

    base = _plan(repetitions=1)
    other = _plan(repetitions=1, settings={**retrieval_settings(), "rrf_k": retrieval_settings()["rrf_k"] + 1})
    assert not {i.capture_key for i in base.items} & {i.capture_key for i in other.items}


def test_arm_order_does_not_change_the_plan():
    assert _plan(arms=list(reversed(EIGHT))).plan_hash == _plan().plan_hash


def test_registry_arms_are_resolved_and_bad_ones_reported():
    prod = _arm("111", arm_id="prod", pipeline="hyde_cohere_luna_seats10t80_ftsminmatch")
    sample = _arm("111", arm_id="noise", pipeline="hyde_cohere_luna_seats10t80_ftsminmatch_hydesample")
    ghost = _arm("111", arm_id="ghost", pipeline="no_such_pipeline")
    wrong = _arm("011", arm_id="wrong", pipeline="hyde_cohere_luna_seats10t80_ftsminmatch")
    plan = _plan(arms=[prod, sample, ghost, wrong], repetitions=1)
    assert {a.arm_id for a in plan.invalid_arms} == {"ghost", "wrong"}
    case = plan.items[0].case_id
    keys = {i.arm_id: i.capture_key for i in plan.items if i.case_id == case}
    assert keys["prod"] != keys["noise"]  # its own HyDE draw is its own capture


def test_every_per_case_scenario_has_a_case_in_development_30():
    dev = load_suite("development-30")
    for sid in load_scenarios():
        plan = _plan(suite=dev, scenario_id=sid, arms=EIGHT[-1:], repetitions=1)
        assert plan.items, f"{sid} plans nothing in development-30"


def test_per_case_scenarios_plan_only_their_cases():
    plan = _plan(suite=load_suite("full-100"), scenario_id="focused", arms=EIGHT[-1:], repetitions=1)
    assert len(plan.items) == 15 and len(plan.not_applicable) == 85
    assert all(i.search.focused for i in plan.items)


# --- Fingerprints and the cache -------------------------------------------------------


def _retrieval(**kw):
    base = dict(question="q", search=SearchSpec(("bible",), 3), corpus=CORPUS, retrieval_shape={"hyde": True},
                settings={"rrf_k": 60},
                models={"hyde": "m"}, prompts={"hyde": "p"}, implementation={"f": "h"}, draw=0)
    base.update(kw)
    return base


def test_a_fingerprint_needs_exactly_its_declared_inputs():
    with pytest.raises(FingerprintError, match="missing"):
        stage_fingerprint("retrieval", {k: v for k, v in _retrieval().items() if k != "corpus"})
    with pytest.raises(FingerprintError, match="undeclared"):
        stage_fingerprint("retrieval", {**_retrieval(), "seed": 1})
    with pytest.raises(FingerprintError, match="draw"):
        stage_fingerprint("retrieval", _retrieval(draw=True))
    with pytest.raises(FingerprintError, match="sets"):
        stage_fingerprint("retrieval", _retrieval(models={"x": {1, 2}}))


def test_invalidation_follows_the_stage_chain():
    def chain(retrieval_inputs, weights):
        r = stage_fingerprint("retrieval", retrieval_inputs)
        rr = stage_fingerprint("rerank", dict(parent=r, candidate_order="o", model="cohere", settings={},
                                              implementation={}))
        post = stage_fingerprint("postprocess", dict(parent=rr, search=SearchSpec(("bible",), 3), settings={},
                                                     implementation={}))
        score = stage_fingerprint("score", dict(pool_version="pool-1", profile=weights, metric_version="m1",
                                                implementation={}))
        return r, rr, post, score

    base = chain(_retrieval(), {"R": 0.3})
    republished = chain(_retrieval(corpus=CorpusIdentity("pub-2", "chunks_live@2", "e")), {"R": 0.3})
    reweighted = chain(_retrieval(), {"R": 0.35})
    assert all(a != b for a, b in zip(base[:3], republished[:3])) and base[3] == republished[3]
    assert base[:3] == reweighted[:3] and base[3] != reweighted[3]
    assert stage_fingerprint("retrieval", _retrieval(draw=1)) != base[0]


def test_judgment_reuse_depends_on_what_was_judged_not_how_it_was_retrieved():
    rh = request_hash("legacy-000", "passage", "subject", "rubric-1", model="opus", effort="high",
                      context_variant="displayed")
    once = stage_fingerprint("judgment", dict(request_hash=rh, draw=0, batch="single"))
    assert once == stage_fingerprint("judgment", dict(request_hash=rh, draw=0, batch="single"))
    assert once != stage_fingerprint("judgment", dict(request_hash=rh, draw=1, batch="single"))
    assert once != stage_fingerprint("judgment", dict(request_hash=rh, draw=0, batch="batch-of-10"))


def test_every_stage_code_file_exists():
    for stage in STAGE_CODE:
        assert code_hashes(stage)


def test_the_cache_round_trips_and_refuses_changes(tmp_path):
    cache = StageCache(tmp_path)
    inputs = _retrieval()
    assert cache.get("retrieval", inputs) is None
    key = cache.put("retrieval", inputs, {"candidates": ["p1", "p2"]})
    assert cache.get("retrieval", inputs) == {"candidates": ["p1", "p2"]}
    assert cache.keys("retrieval") == {key}
    assert cache.put("retrieval", inputs, {"candidates": ["p1", "p2"]}) == key
    with pytest.raises(CacheError, match="never change"):
        cache.put("retrieval", inputs, {"candidates": ["p2"]})
    assert cache.get("retrieval", _retrieval(corpus=CorpusIdentity("pub-2", "x", "e"))) is None
    path = next((tmp_path / "cache" / "retrieval").glob("*/*.json"))
    raw = path.read_text()
    path.write_text(raw[:-10])
    with pytest.raises(CacheError, match="damaged"):
        cache.get("retrieval", inputs)
    entry = json.loads(raw)
    entry["inputs"]["question"] = "edited"
    path.write_text(json.dumps(entry))
    with pytest.raises(CacheError, match="does not match"):
        cache.get("retrieval", inputs)


def test_the_cache_stays_outside_git():
    with pytest.raises(ArtifactError, match="outside Git"):
        StageCache(API)


# --- Restart recovery -----------------------------------------------------------------

T0 = datetime(2026, 12, 20, tzinfo=timezone.utc)


def _attempt(item, n, completion, **kw):
    return Attempt(attempt_id=f"{item.item_id}:t{n}", run_id="run-1", case_id=item.case_id, arm_id=item.arm_id,
                   repetition=item.repetition, source="fixture", started_at=T0, completion=completion, **kw)


def test_recovery_resumes_only_missing_work():
    plan = _plan(arms=EIGHT[-2:], repetitions=1)
    done, orphan, held, failing, degraded = plan.items[:5]
    attempts = [
        _attempt(done, 1, "running"), _attempt(done, 1, "completed"),
        _attempt(orphan, 1, "running"),
        _attempt(held, 1, "running", reserved_usd=Decimal("0.02")),
        _attempt(failing, 1, "failed"), _attempt(failing, 2, "failed"), _attempt(failing, 3, "failed"),
        _attempt(degraded, 1, "degraded"),
    ]
    rec = recover(plan, attempts)
    assert rec.summary() == {"done": 2, "to_run": len(plan.items) - 5 + 1, "orphaned": 1, "blocked": 1,
                             "exhausted": 1}
    retry = next(r for r in rec.to_run if r.item == orphan)
    assert retry.parent_attempt_id == f"{orphan.item_id}:t1" and retry.attempt_id == f"{orphan.item_id}:t2"
    fresh = [r for r in rec.to_run if r.item != orphan]
    assert all(r.parent_attempt_id is None and r.attempt_id.endswith(":t1") for r in fresh)
    assert [r.item.seq for r in rec.to_run] == sorted(r.item.seq for r in rec.to_run)
    # A reservation still open after a failure blocks too: its real cost is unknown.
    unsettled = recover(plan, [*attempts[:-1], _attempt(degraded, 1, "failed", reserved_usd=Decimal("0.01"))])
    assert len(unsettled.blocked) == 2
    closed = interrupted(rec.orphaned[0], T0)
    assert closed.completion == "abandoned" and closed.reason == "interrupted"
    # After the orphan is closed and its retry fails once, it is tried again.
    again = recover(plan, [*attempts, closed, _attempt(orphan, 2, "failed")])
    assert next(r for r in again.to_run if r.item == orphan).attempt_id == f"{orphan.item_id}:t3"


def test_recovery_refuses_records_from_another_plan():
    plan = _plan(arms=EIGHT[-1:], repetitions=1)
    stray = Attempt(attempt_id="x", run_id="run-1", case_id="legacy-079", arm_id="a111", repetition=0,
                    source="fixture", started_at=T0, completion="completed")
    with pytest.raises(PlanMismatch):
        recover(plan, [stray])
    manifest = Manifest(
        run_id="run-1", created_at=T0, mode="offline", git_sha="0" * 40, suite=plan.suite,
        dataset_hash=plan.dataset_hash, subset_hash=plan.subset_hash, corpus_publication="pub-1",
        vector_index="chunks_live@1", embedding_version="e", collection_order=plan.defaults.collections,
        scope=plan.manifest_scope(), arms=plan.arms,
    )
    check_resume(manifest, plan)
    with pytest.raises(PlanMismatch):
        check_resume(manifest, _plan(arms=EIGHT[-1:], repetitions=1, seed=99))
