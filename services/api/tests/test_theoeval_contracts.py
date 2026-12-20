"""Step 0 of the evaluation platform (#687): the shared contracts and the prayer fixture.

Every test here runs with the network blocked and provider credentials removed, which is
the exit test: all workstreams load the same fixture with no credentials and no network.
"""

from __future__ import annotations

import dataclasses
import json
import socket
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

import pytest
from pydantic import ValidationError

from theoeval.artifacts import ArtifactError, RunDir, latest_attempts, read_jsonl
from theoeval.hashing import passage_subject_hash, request_hash, set_hash
from theoeval.fakes import (
    FakeCohere,
    FakeEmbedder,
    FakeHyde,
    FakeJudge,
    FakeKeywordSearch,
    FakeListwise,
    FakeVectorSearch,
    NotInFixture,
    SpanSink,
)
from theoeval.fixture import load_fixture
from theoeval.fixture_build import FIXTURES, build
from theoeval.policy import BudgetExhausted, PolicyRefused, SpendPolicy
from theoeval.records import (
    SchemaVersionError,
    Attempt,
    Case,
    Judgment,
    Manifest,
    ProviderSpan,
    Score,
    StageEvent,
)

_CREDENTIALS = (
    "ANTHROPIC_API_KEY", "OPENAI_API_KEY", "COHERE_API_KEY", "QDRANT_API_KEY", "QDRANT_URL",
    "DATABASE_URL", "SUPABASE_URL", "SUPABASE_SERVICE_ROLE_KEY",
)


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    for key in _CREDENTIALS:
        monkeypatch.delenv(key, raising=False)

    def refuse(*_a, **_k):
        raise AssertionError("the evaluation contracts must not touch the network")

    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket, "getaddrinfo", refuse)
    monkeypatch.setattr(socket, "create_connection", refuse)


@pytest.fixture(scope="module")
def fx():
    return load_fixture("prayer")


def _alias(fx):
    return {v: k for k, v in fx.spec["aliases"].items()}


# --- The fixture ----------------------------------------------------------------------


def test_the_prayer_fixture_shows_each_arm_its_own_cards(fx):
    al = _alias(fx)
    shown = {a.arm_id: [al[p.passage_id] for p in fx.displayed(a.attempt_id)] for a in fx.attempts}
    assert shown == {
        "a111": ["P4", "P5", "P1", "P2", "P3", "P6"],
        "a110": ["P4", "P5", "P1", "P2", "P3", "P8", "P6", "P9"],
    }


def test_a_lost_passage_names_the_stage_that_removed_it(fx):
    al = _alias(fx)
    for attempt in fx.attempts:
        losses = {al[loss.passage.passage_id]: loss.event for loss in fx.losses(attempt.attempt_id)}
        # Augustine on the Sermon on the Mount: graded 4, cut by the per-collection trim.
        assert losses["P7"].stage == "collection_trim"
        assert losses["P7"].decision == "dropped" and "past the collection trim" in (losses["P7"].reason or "")
        assert fx.passage_grade(fx.spec["aliases"]["P7"]) == 4
    listwise = {al[loss.passage.passage_id]: loss.event for loss in fx.losses(fx.attempt_for("a111").attempt_id)}
    assert listwise["P8"].decision == "not_selected" and listwise["P8"].reason is None


def test_only_a_cut_is_a_loss_not_a_passage_added_later_or_shown_as_context(fx):
    att = fx.attempt_for("a111").attempt_id
    al = fx.spec["aliases"]
    extra = [
        # P12 was trimmed, then put back by the collection guarantee and displayed.
        StageEvent(attempt_id=att, stage="collection_guarantee", stage_seq=90, stage_id=f"{att}:collection_guarantee",
                   passage_id=al["P12"], output_rank=7, decision="added", reason="collection guarantee"),
        StageEvent(attempt_id=att, stage="display", stage_seq=99, stage_id=f"{att}:display",
                   passage_id=al["P12"], output_rank=7, decision="kept"),
        # P9 only ever appears as context stitched to a card.
        StageEvent(attempt_id=att, stage="attach_context", stage_seq=95, stage_id=f"{att}:attach_context",
                   passage_id=al["P9"], decision="attached", attached_to=al["P1"], relation="answered_by"),
    ]
    events = [e for e in fx.stage_events if not (e.attempt_id == att and e.passage_id == al["P9"])]
    traced = dataclasses.replace(fx, stage_events=events + extra)
    lost = {loss.passage.passage_id for loss in traced.losses(att)}
    assert al["P12"] not in lost and al["P9"] not in lost
    assert al["P7"] in lost


def test_a_corrected_attribution_or_changed_card_changes_what_a_judgment_joins_to(fx):
    p = next(iter(fx.passages.values()))
    base = passage_subject_hash(p)
    assert passage_subject_hash(p.model_copy(update={"voice": "rejected"})) != base
    assert passage_subject_hash(p.model_copy(update={"author": "Pseudo-Augustine"})) != base
    assert passage_subject_hash(p, context_sha256="ctx") != base
    assert set_hash("c", [base]) != set_hash("c", [passage_subject_hash(p.model_copy(update={"content_sha256": "x"}))])
    args = ("c", "passage", base, "r1")
    raw = request_hash(*args, model="m", effort="high", context_variant="raw")
    assert raw != request_hash(*args, model="m", effort="high", context_variant="displayed")
    assert raw != request_hash(*args, model="m", effort="low", context_variant="raw")
    assert raw != request_hash(*args, model="m2", effort="high", context_variant="raw")
    with pytest.raises(ValueError, match="context variant"):
        request_hash(*args, model="m", effort="high")


def test_the_committed_records_are_what_the_spec_builds():
    for fname, records in build("prayer").items():
        committed = (FIXTURES / "prayer" / fname).read_text("utf-8")
        assert committed == "".join(r.model_dump_json() + "\n" for r in records), (
            f"{fname} is stale: run `python -m theoeval.fixture_build prayer` in services/api"
        )


def test_every_fixture_grade_is_marked_synthetic_and_every_text_matches_its_hash(fx):
    assert fx.judgments and all(j.backend == "synthetic" for j in fx.judgments)
    assert all(fx.text(pid) for pid in fx.passages)
    assert all(p.access == "full" for p in fx.passages.values())


# --- Records --------------------------------------------------------------------------


def test_a_record_from_another_schema_version_is_refused(fx):
    raw = fx.case.model_dump()
    assert raw["v"] == Case.VERSION
    with pytest.raises(ValidationError, match="schema version 2"):
        Case.model_validate({**raw, "v": 2})


def test_a_stored_record_without_a_version_is_refused(tmp_path, fx):
    path = tmp_path / "attempts.jsonl"
    raw = fx.attempts[0].model_dump(mode="json")
    del raw["v"]
    path.write_text(json.dumps(raw) + "\n")
    with pytest.raises(SchemaVersionError, match="no schema version"):
        read_jsonl(path, Attempt)


def test_a_newer_record_in_a_run_says_it_needs_a_newer_reader_not_that_it_is_corrupt(tmp_path, fx):
    run = RunDir.create(_manifest(fx), home=tmp_path)
    run.append(fx.attempts[0])
    raw = fx.attempts[1].model_dump(mode="json") | {"v": Attempt.VERSION + 1}
    with open(run.path / "attempts.jsonl", "a") as f:
        f.write(json.dumps(raw) + "\n")
    with pytest.raises(SchemaVersionError, match="this code reads"):
        run.read(Attempt)
    manifest = json.loads((run.path / "manifest.json").read_text()) | {"v": 99}
    (run.path / "manifest.json").write_text(json.dumps(manifest))
    with pytest.raises(SchemaVersionError):
        run.manifest()


def test_a_focused_case_is_quota_ten_on_one_collection(fx):
    base = fx.case.model_dump()
    assert not fx.case.focused
    case = Case.model_validate({**base, "quota": 10, "collections": ["summa"], "profile": "exact_lookup"})
    assert case.focused and case.profile == "exact_lookup"
    with pytest.raises(ValidationError, match="exactly one collection"):
        Case.model_validate({**base, "quota": 10})


def test_only_a_paid_manifest_records_a_cap_and_its_authorizer(fx):
    raw = fx.manifest.model_dump()
    Manifest.model_validate({**raw, "mode": "paid", "cap_usd": "5", "authorized_by": "Carter, 21 Dec"})
    with pytest.raises(ValidationError):
        Manifest.model_validate({**raw, "mode": "paid"})
    with pytest.raises(ValidationError):
        Manifest.model_validate({**raw, "mode": "paid", "cap_usd": "0", "authorized_by": "x"})
    with pytest.raises(ValidationError):
        Manifest.model_validate({**raw, "cap_usd": "5", "authorized_by": "x"})
    with pytest.raises(ValidationError):
        Manifest.model_validate({**raw, "mode": "fake"})


def test_records_refuse_unknown_fields(fx):
    with pytest.raises(ValidationError):
        Case.model_validate({**fx.case.model_dump(), "pipeline_name": "leak"})


@pytest.mark.parametrize("kw, ok", [
    ({"decision": "kept", "output_rank": 1}, True),
    ({"decision": "kept"}, False),
    ({"decision": "dropped", "reason": "past the cut"}, True),
    ({"decision": "dropped"}, False),
    ({"decision": "dropped", "reason": "x", "output_rank": 2}, False),
    ({"decision": "merged", "merged_into": "p2"}, True),
    ({"decision": "merged"}, False),
    ({"decision": "not_selected"}, True),
    ({"decision": "added", "output_rank": 3, "reason": "collection guarantee"}, True),
    ({"decision": "added", "output_rank": 3}, False),
    ({"decision": "attached", "attached_to": "p2", "relation": "answered_by"}, True),
    ({"decision": "attached", "attached_to": "p2"}, False),
    ({"decision": "kept", "output_rank": 1, "stage": "rerank_magic"}, False),
])
def test_a_stage_event_says_what_happened_in_the_shape_its_decision_needs(kw, ok):
    kw = {"stage": "dedup", **kw}
    make = lambda: StageEvent(attempt_id="a", stage_seq=1, stage_id="a:dedup", passage_id="p1", **kw)  # noqa: E731
    if ok:
        make()
    else:
        with pytest.raises(ValidationError):
            make()


def test_a_judgment_carries_the_grades_its_task_needs():
    base = dict(judgment_id="j", request_hash="r", case_id="c", subject_hash="s", rubric_version="x", backend="synthetic")
    Judgment(task="passage", passage_id="p", grade=3, context_variant="raw", **base)
    for status in ("invalid", "uncertain", "unjudgeable", "abstained"):
        Judgment(task="passage", status=status, **base)  # kept, without a grade
        with pytest.raises(ValidationError):
            Judgment(task="passage", status=status, grade=2, **base)
    with pytest.raises(ValidationError):
        Judgment(task="passage", passage_id="p", context_variant="raw", **base)
    with pytest.raises(ValidationError):
        Judgment(task="passage", passage_id="p", grade=3, **base)  # which context did it read?
    with pytest.raises(ValidationError):
        Judgment(task="set", complementarity=2, **base)
    with pytest.raises(ValidationError):
        Judgment(task="passage", passage_id="p", grade=5, context_variant="raw", **base)
    Judgment(task="set", complementarity=2, holistic=3, contributions=(
        {"passage_id": "p1", "label": "distinct", "reason": "first card"},
        {"passage_id": "p2", "label": "repetition", "reason": "same argument as p1"},
    ), **base)
    Judgment(task="preference", preference="B", subject_hash_b="sb", swapped=True, decisive=("p3",), **base)
    with pytest.raises(ValidationError):
        Judgment(task="preference", preference="B", **base)  # which sets, which way round?


def test_only_a_paid_span_carries_dollars():
    ProviderSpan(span_id="s", stage="cohere", provider="cohere", billing="paid", start_ns=0, end_ns=1, cost_usd=0.002)
    with pytest.raises(ValidationError):
        ProviderSpan(span_id="s", stage="judge", provider="claude", billing="subscription", start_ns=0, end_ns=1, cost_usd=0.5)
    with pytest.raises(ValidationError):
        ProviderSpan(span_id="s", stage="embed", provider="x", billing="fake", start_ns=5, end_ns=1)


# --- Spending policy ------------------------------------------------------------------


class _Provider:
    def __init__(self, billing):
        self.name, self.billing = f"{billing}-provider", billing


def test_an_offline_run_refuses_anything_but_a_fake():
    p = SpendPolicy()
    p.check(_Provider("fake"))
    for billing in ("subscription", "paid"):
        with pytest.raises(PolicyRefused):
            p.check(_Provider(billing))


def test_a_subscription_run_never_reaches_a_paid_provider():
    p = SpendPolicy("subscription")
    p.check(_Provider("subscription"))
    with pytest.raises(PolicyRefused):
        p.check(_Provider("paid"))
    with pytest.raises(PolicyRefused):
        SpendPolicy("subscription", cap_usd=Decimal("5"))


def test_a_paid_run_needs_an_authorized_cap_and_reserves_the_worst_case_first():
    with pytest.raises(PolicyRefused):
        SpendPolicy("paid")
    with pytest.raises(PolicyRefused):
        SpendPolicy("paid", cap_usd=Decimal("1"))
    p = SpendPolicy("paid", cap_usd=Decimal("1.00"), authorized_by="test")
    held = p.reserve(Decimal("0.60"))
    with pytest.raises(BudgetExhausted):
        p.reserve(Decimal("0.50"))
    p.settle(held, Decimal("0.20"))
    assert (p.spent, p.reserved) == (Decimal("0.20"), Decimal("0"))
    held = p.reserve(Decimal("0.80"))
    with pytest.raises(BudgetExhausted):
        p.reserve(Decimal("0.01"))
    with pytest.raises(PolicyRefused):
        p.settle(Decimal("0.90"), Decimal("0"))  # more than is reserved
    with pytest.raises(BudgetExhausted, match="above its worst case"):
        p.settle(held, Decimal("0.85"))
    assert p.spent == Decimal("1.05")  # what was spent is still recorded
    with pytest.raises(PolicyRefused):
        SpendPolicy("paid", cap_usd=Decimal("1"), authorized_by="t").reserve(Decimal("0"))


def test_a_resumed_paid_run_starts_from_what_it_already_spent(fx):
    m = fx.manifest.model_copy(update={"mode": "paid", "cap_usd": Decimal("1.00"), "authorized_by": "test"})
    done = [a.model_copy(update={"spend_usd": Decimal("0.70")}) for a in fx.attempts[:1]]
    p = SpendPolicy.from_manifest(m, done)
    assert p.spent == Decimal("0.70")
    with pytest.raises(BudgetExhausted):
        p.reserve(Decimal("0.40"))
    opened = fx.attempts[0].model_copy(update={"reserved_usd": Decimal("0.10")})
    with pytest.raises(PolicyRefused, match="settle it first"):
        SpendPolicy.from_manifest(m, [opened])
    # Appended open, then settled: only the last record of an attempt counts.
    opened = opened.model_copy(update={"completion": "running"})
    settled = fx.attempts[0].model_copy(update={"spend_usd": Decimal("0.07")})
    assert SpendPolicy.from_manifest(m, [opened, settled]).spent == Decimal("0.07")
    assert latest_attempts([opened, settled]) == [settled]


# --- Fakes ----------------------------------------------------------------------------


def test_every_fake_serves_the_fixture_offline_and_records_a_span(fx):
    sink, policy, q = SpanSink(), SpendPolicy(), fx.case.question
    kw = dict(fixture=fx, policy=policy, sink=sink)
    ids = fx.spec["aliases"]
    assert FakeKeywordSearch(**kw).search(q)[0] == ids["P10"]
    assert FakeVectorSearch(**kw).search(q, "hyde")[1] == ids["P2"]
    assert len(FakeHyde(**kw).generate(q, n=2)) == 2
    vecs = FakeEmbedder(**kw).embed(q, ["a", "a", "b"])
    assert vecs[0] == vecs[1] != vecs[2]
    assert FakeCohere(**kw).rerank(q, [ids["P1"]]) == {ids["P1"]: 0.93}
    assert FakeListwise(**kw).select(q, [ids["P8"], ids["P1"]]) == [ids["P1"]]
    assert FakeJudge(**kw).grade_passage(q, ids["P3"]).grade == 4
    assert len(sink.spans) == 7 and all(s.billing == "fake" and s.cost_usd is None for s in sink.spans)


def test_a_fake_asked_something_the_fixture_lacks_refuses_instead_of_inventing(fx):
    kw = dict(fixture=fx, policy=SpendPolicy(), sink=SpanSink())
    with pytest.raises(NotInFixture):
        FakeKeywordSearch(**kw).search("What is grace?")
    with pytest.raises(NotInFixture):
        FakeCohere(**kw).rerank(fx.case.question, ["not-a-passage"])


# --- Run directories ------------------------------------------------------------------


def _manifest(fx, run_id="r1") -> Manifest:
    return fx.manifest.model_copy(update={"run_id": run_id})


def test_a_run_directory_refuses_to_live_inside_git(tmp_path, fx):
    (tmp_path / ".git").mkdir()
    with pytest.raises(ArtifactError, match="outside Git"):
        RunDir.create(_manifest(fx), home=tmp_path / "eval")


def test_a_run_appends_validated_records_and_is_immutable(tmp_path, fx):
    run = RunDir.create(_manifest(fx), home=tmp_path)
    assert run.manifest() == _manifest(fx)
    for a in fx.attempts:
        run.append(a)
    assert [a.attempt_id for a in run.iter(Attempt)] == [a.attempt_id for a in fx.attempts]
    with pytest.raises(ArtifactError, match="immutable"):
        RunDir.create(_manifest(fx), home=tmp_path)
    with pytest.raises(ArtifactError, match="not an append-only"):  # a derived record
        run.append(Score(score_id="s", run_id="r1", arm_id="a111", pool_version="p", profile="x", eligible=0))
    assert RunDir.open("r1", home=tmp_path).manifest().run_id == "r1"
    with pytest.raises(ArtifactError, match="bad run id"):
        RunDir.open("../r1", home=tmp_path)


def test_a_torn_last_line_is_skipped_but_corruption_elsewhere_raises(tmp_path, fx):
    run = RunDir.create(_manifest(fx), home=tmp_path)
    run.append(fx.attempts[0])
    path = run.path / "attempts.jsonl"
    with open(path, "a") as f:
        f.write('{"v": 1, "attempt_id": "half')
    result = run.read(Attempt)
    assert result.torn_tail and len(result.records) == 1

    # The crashed run resumes: the next append cuts the torn line and every record reads.
    run.append(fx.attempts[1])
    result = run.read(Attempt)
    assert not result.torn_tail
    assert [a.attempt_id for a in result.records] == [a.attempt_id for a in fx.attempts[:2]]

    # A complete record that lost only its newline counts as torn on read and is cut on append.
    with open(path, "a") as f:
        f.write(fx.attempts[0].model_dump_json())
    assert run.read(Attempt).torn_tail and len(run.read(Attempt).records) == 2
    run.append(fx.attempts[0])
    assert len(run.read(Attempt).records) == 3

    path.write_text(fx.attempts[0].model_dump_json() + "\n\n" + fx.attempts[1].model_dump_json() + "\n")
    with pytest.raises(ArtifactError, match="blank line"):
        read_jsonl(path, Attempt)

    path.write_text('{"broken"\n' + fx.attempts[0].model_dump_json() + "\n")
    with pytest.raises(ArtifactError):
        read_jsonl(path, Attempt)


def test_an_attempt_record_round_trips_through_json():
    a = Attempt(
        attempt_id="x", run_id="r", case_id="c", arm_id="a", source="replay",
        started_at=datetime(2026, 12, 20, tzinfo=timezone.utc), completion="degraded",
        degradations=("cohere:summa",),
    )
    assert Attempt.model_validate(json.loads(a.model_dump_json())) == a


def test_the_fixture_needs_no_repo_outside_services_api():
    # The fixture is self-contained: everything it reads sits in its own directory.
    assert {p.name for p in (FIXTURES / "prayer").iterdir()} >= {
        "spec.json", "passages.jsonl", "texts.jsonl", "attempts.jsonl",
        "stage_events.jsonl", "provider_spans.jsonl", "judgments.jsonl",
    }
    assert Path(FIXTURES).is_relative_to(Path(__file__).resolve().parents[1])
