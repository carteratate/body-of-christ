"""Comparing models for the final ranking step (theoeval/model_comparison): offline throughout."""

from __future__ import annotations

import asyncio
import json
from decimal import Decimal
from types import SimpleNamespace as NS

import pytest
import yaml
from pydantic import ValidationError

from theoeval.artifacts import ArtifactError, RunDir
from theoeval.final_selection import responses
from theoeval.final_selection.freeze import write
from theoeval.final_selection.prompts import PRODUCTION
from theoeval.final_selection.rehearsal import frozen_question
from theoeval.model_comparison import answers, build, estimate, providers, report
from theoeval.model_comparison.providers import Anthropic, Ask, Google, OpenAI, Reply, Tokens
from theoeval.model_comparison.rehearsal import StandIn, rehearse
from theoeval.model_comparison.spec import SPECS, Plan, Spec, SpecError, case_ids, catalog, load
from theoeval.policy import PolicyRefused
from theoeval.suites.suite import load_suite

CASES = ["legacy-012", "legacy-000"]
LUNA = {"provider": "openai", "model": "gpt-6-luna", "reasoning": "none"}
HAIKU = {"provider": "anthropic", "model": "claude-haiku-5-5", "reasoning": "low"}
TODAY = {"provider": "openai", "model": "gpt-5.6-luna", "reasoning": "medium"}


def spec(*models, **kw) -> Spec:
    return Spec.model_validate({"experiment": "exp007", "title": "t", "questions": CASES, "baseline": "gpt-5.6-luna-medium",
                                "models": [TODAY, *(models or (LUNA,))], "limits": {"max_usd": 5}, **kw})


@pytest.fixture
def home(tmp_path):
    for c in CASES:
        write(frozen_question(c), tmp_path)
    return tmp_path


async def no_wait(_):
    pass


def buy(plan, send, cap="5", **kw):
    return asyncio.run(answers.buy(plan, cap_usd=Decimal(cap), authorized_by="test", send=send, sleep=no_wait, **kw))


def full(body, provider="openai", score=0.5):
    from theoeval.model_comparison.rehearsal import read_body

    n = len([x for x in read_body(provider, body)[1].split("Passages:\n", 1)[1].splitlines() if x])
    return json.dumps({"results": [{"position": i, "score": score} for i in range(n)]})


async def good(provider, body):
    return Reply(full(body, provider), Tokens(1000, 200), body["model"], "r1")


# --- the spec -------------------------------------------------------------------------------


@pytest.mark.parametrize("change, words", [
    ({"models": [TODAY, {**LUNA, "model": "gpt-9"}]}, "not in catalog"),
    ({"models": [TODAY, {**LUNA, "reasoning": "minimal"}]}, "takes reasoning"),
    ({"models": [TODAY, {**LUNA, "provider": "google"}]}, "is a openai model"),
    ({"models": [TODAY, LUNA, LUNA]}, "share the name"),
    ({"baseline": "nobody"}, "is not one of the models"),
    ({"prompt": "mine"}, "no prompt"),
    ({"holdout": "allowed"}, "forbidden"),
    ({"temprature": 1}, "Extra inputs"),
    ({"limits": {"max_usd": 500}}, "less than or equal"),
])
def test_a_spec_that_cannot_run_is_refused(change, words):
    with pytest.raises(ValidationError, match=words):
        spec(**change)


def test_held_back_questions_are_refused():
    held = load_suite("holdout-25").case_ids[0]
    with pytest.raises(Exception, match="(?i)hold"):
        case_ids(spec(questions=[held]))


def test_every_shipped_spec_loads_and_screening_is_ten_open_development_questions():
    for path in SPECS.glob("*.yaml"):
        load(path.stem)
    s = load_suite("screening-10")
    assert set(s.case_ids) <= set(load_suite("development-30").case_ids)
    assert len(s.case_ids) == 10 and {c.profile for c in s.cases} == {"open"}
    with pytest.raises(SpecError, match="no spec"):
        load("nothing")


def test_the_spec_can_be_narrowed_without_editing_it():
    s = load("exp007-screening", questions=["legacy-012"], models=["gpt-6-luna-none"], repetitions=2)
    assert [e.key for e in s.models] == ["gpt-5.6-luna-medium", "gpt-6-luna-none"] and s.repetitions == 2
    assert case_ids(s) == ("legacy-012",)


def test_the_fingerprint_moves_with_what_is_asked_and_the_order_is_fair(home):
    a = Plan(spec(LUNA, HAIKU), home)
    assert a.fingerprint == Plan(spec(LUNA, HAIKU), home).fingerprint
    assert a.fingerprint != Plan(spec(LUNA, {**HAIKU, "reasoning": "medium"}), home).fingerprint
    order = a.schedule()
    assert order == Plan(spec(LUNA, HAIKU), home).schedule() and len(order) == 6 == len(set(order))
    assert len({order[0][1], order[3][1]}) == 2  # another model goes first on the next question
    whole = Plan(load("exp007-screening", questions=CASES, models=["gpt-6-luna-none"]), home).schedule()
    assert {k for _, k, _ in whole} == {"gpt-5.6-luna-medium", "gpt-6-luna-none"}  # saved answers are never asked for


# --- what is sent -----------------------------------------------------------------------------


def test_openai_is_sent_exactly_what_production_sends(home, monkeypatch):
    """Field for field, but for the cache key (which changes no answer)."""
    from app.rag.steps.llm_rerank import openai_provider

    plan, sent = Plan(spec(), home), {}

    async def create(**kw):
        sent.update(kw)
        return NS(choices=[NS(message=NS(content="", refusal=None), finish_reason="stop")], usage=NS(
            prompt_tokens=1, completion_tokens=1, prompt_tokens_details=None, completion_tokens_details=None))

    monkeypatch.setattr(openai_provider, "_client", NS(chat=NS(completions=NS(create=create))))
    f = plan.frozen["legacy-012"]
    r = asyncio.run(responses.request_for(f, PRODUCTION))
    asyncio.run(openai_provider.PROVIDER.score(r.system, r.user, r.max_tokens, r.schema))
    mine = OpenAI.body(asyncio.run(answers.ask_for(f, PRODUCTION, plan.spec.entry("gpt-5.6-luna-medium"))))
    del mine["prompt_cache_key"]
    sent.pop("prompt_cache_key", None)
    assert mine == sent


def test_every_provider_gets_the_same_words_and_schema():
    ask = Ask("m", "low", "SYSTEM", "USER", {"type": "object"}, 9000, {}, "k")
    for a in (OpenAI, Anthropic, Google):
        text = json.dumps(a.body(ask))
        assert text.count("SYSTEM") == text.count("USER") == 1 and '{"type": "object"}' in text and "9000" in text
    off = Anthropic.body(Ask("m", "none", "S", "U", {}, 9000, {}, "k"))
    assert off["thinking"] == {"type": "disabled"} and off["output_config"]["effort"] == "low"


def test_replies_are_read_with_every_token_counted_once():
    o = OpenAI.read(NS(id="1", model="x", choices=[NS(message=NS(content="t", refusal=None), finish_reason="length")], usage=NS(
        prompt_tokens=100, completion_tokens=50, prompt_tokens_details=NS(cached_tokens=10, cache_write_tokens=90),
        completion_tokens_details=NS(reasoning_tokens=20))))
    assert (o.tokens, o.kind) == (Tokens(100, 50, 10, 90, 20), "truncated")
    a = Anthropic.read(NS(id="1", model="x", stop_reason="refusal", content=[NS(type="thinking"), NS(type="text", text="t")], usage=NS(
        input_tokens=5, output_tokens=7, cache_read_input_tokens=3, cache_creation_input_tokens=2, output_tokens_details=NS(thinking_tokens=4))))
    assert (a.text, a.tokens, a.kind) == ("t", Tokens(10, 7, 3, 2, 4), "refused")
    g = Google.read({"usageMetadata": {"promptTokenCount": 9, "candidatesTokenCount": 4, "thoughtsTokenCount": 6},
                     "candidates": [{"finishReason": "STOP", "content": {"parts": [{"text": "x", "thought": True}, {"text": "t"}]}}]})
    assert (g.text, g.tokens, g.kind) == ("t", Tokens(9, 10, reasoning=6), None)
    assert Google.read({"promptFeedback": {"blockReason": "SAFETY"}}).kind == "refused"


def test_prices_follow_the_tier_the_cache_and_the_reasoning():
    m = catalog().models
    assert Tokens(100_000, 1000).cost(m["claude-haiku-5-5"]) == Decimal("0.0105")
    assert Tokens(100_001, 1000).cost(m["claude-haiku-5-5"]) > Decimal("0.05")
    assert Tokens(1_000_000, 0, cache_write=1_000_000).cost(m["gpt-5.6-luna"]) == Decimal("0.5")
    assert Tokens(10_000, 0, cached=4_000, cache_write=6_000).cost(m["gpt-5.6-luna"]) == Decimal("0.00158")


@pytest.mark.parametrize("status, kind, again, billed", [
    (429, "rate_limited", True, False), (401, "no_access", False, False), (404, "no_access", False, False),
    (400, "bad_request", False, False), (529, "overloaded", True, False), (500, "provider_error", True, False), (None, "connection", True, None)])
def test_provider_errors_are_told_apart(status, kind, again, billed):
    exc = RuntimeError("x")
    exc.status_code, exc.message = status, "said"  # type: ignore[attr-defined]
    f = providers.failure(exc)
    assert (f.kind, f.again, f.billed) == (kind, again, billed)


@pytest.mark.parametrize("status, words", [
    (400, "You have reached your specified API usage limits. You will regain access on 2027-01-01"),
    (429, "You exceeded your current quota, please check your plan"), (400, "Your credit balance is too low")])
def test_an_account_at_its_limit_is_not_the_models_failure(status, words):
    exc = RuntimeError()
    exc.status_code, exc.message = status, words  # type: ignore[attr-defined]
    f = providers.failure(exc)
    assert (f.kind, f.again, f.billed) == ("no_access", False, False)


def test_a_too_long_prompt_is_named_as_that():
    exc = RuntimeError()
    exc.status_code, exc.message = 400, "This model's maximum context length is 10"  # type: ignore[attr-defined]
    assert providers.failure(exc).kind == "context_window"


# --- answers ----------------------------------------------------------------------------------


def rows(*ps, score=0.5):
    return json.dumps({"results": [{"position": p, "score": score} for p in ps]})


@pytest.mark.parametrize("text, kind", [
    (rows(0, 1, 2), None), ("", "malformed_json"), (rows(0, 1, 2)[:-5], "malformed_json"), ("[]", "wrong_shape"),
    ('{"results": [{"position": 0}]}', "wrong_shape"), (rows(0, 1, 1), "duplicate_positions"), (rows(0, 1), "missing_scores"),
    (rows(0, 1, 2, 3), "unknown_positions"), (rows(0, 2, 1), "wrong_order"), (rows(0, 1, 2, score=1.2), "score_out_of_range"),
    (rows(0, 1, 2, score=True), "score_out_of_range"), (rows(0, 1, 2, score="1"), "score_out_of_range")])
def test_each_broken_answer_is_named(text, kind):
    got = answers.diagnose(text, 3)
    assert (got and got[0]) == kind


def test_a_broken_answer_is_asked_again_and_never_counted_as_a_success(home):
    seen = []

    async def send(p, body):
        seen.append(body["model"])
        first = seen.count(body["model"]) == 1
        return Reply("{" if first else full(body), Tokens(1000, 200), body["model"])

    plan = Plan(spec(), home)
    buy(plan, send)
    mine = [i for i in asyncio.run(answers.items(plan)) if i.entry.key == "gpt-6-luna-none"]
    r = report.reliability(mine)
    assert (r["first_try"], r["after_retry"], r["failed"], r["kinds"]) == (1, 1, 0, {"malformed_json": 1})


def test_a_question_no_model_could_answer_is_left_out_and_named(home):
    async def send(p, body):
        if body["model"] == "gpt-6-luna" and "Jacob" in json.dumps(body):
            return Reply("{", Tokens(10, 1), "x")
        return await good(p, body)

    plan = Plan(spec(), home)
    jacob = next(c for c in CASES if "Jacob" in plan.frozen[c].question)
    got = buy(plan, send)
    assert got.asked == 6 and buy(plan, send).asked == 0  # three tries, and no more next time
    run = asyncio.run(build.build(plan, "exp007-t"))
    assert run.manifest().scope["left_out"] == {jacob: ["gpt-6-luna-none"]}
    with pytest.raises(ArtifactError, match="name the run"):
        asyncio.run(build.build(plan, "other"))


def test_stopping_and_resuming_asks_only_what_is_missing(home):
    n = 0

    async def dies(p, body):
        nonlocal n
        n += 1
        if n == 3:
            raise KeyboardInterrupt
        return await good(p, body)

    plan = Plan(spec(), home)
    with pytest.raises(KeyboardInterrupt):
        buy(plan, dies)
    held = answers.Store("exp007", home).spent()
    assert held > Decimal("0.005")  # the request that never came back counts at its worst case
    assert buy(plan, good).asked == 2
    assert buy(plan, good).asked == 0


def test_changing_one_model_asks_that_model_only(home):
    buy(Plan(spec(LUNA, HAIKU), home), good)
    changed = Plan(spec(LUNA, {**HAIKU, "reasoning": "medium"}), home)
    want = asyncio.run(answers.items(changed))
    assert {i.entry.key for i in want if not i.answer} == {"claude-haiku-5-5-medium"}
    more = Plan(spec(LUNA, {**HAIKU, "max_output_tokens": 20000}), home)
    assert {i.entry.key for i in asyncio.run(answers.items(more)) if not i.answer} == {"claude-haiku-5-5-low"}


def test_the_cap_is_never_passed(home):
    plan = Plan(spec(), home)
    with pytest.raises(PolicyRefused, match="allows"):
        buy(plan, good, cap="6")
    got = buy(plan, good, cap="0.01")
    assert got.stopped and answers.Store("exp007", home).spent() <= Decimal("0.01")


def test_a_model_without_access_is_left_alone_and_the_others_go_on(home):
    async def send(p, body):
        if p == "anthropic":
            exc = RuntimeError()
            exc.status_code, exc.message = 403, "no"  # type: ignore[attr-defined]
            raise exc
        return await good(p, body)

    got = buy(Plan(spec(HAIKU), home), send)
    assert list(got.left_alone) == ["claude-haiku-5-5-low"] and got.valid == 2 and got.asked == 3
    assert buy(Plan(spec(HAIKU), home), good).valid == 2  # access mended: it is asked after all


def test_what_a_provider_asks_us_to_wait_is_waited_and_kept_apart_from_its_speed(home):
    waits = []

    async def sleep(s):
        waits.append(s)

    async def send(p, body, seen=set()):  # noqa: B006
        if body["model"] not in seen:
            seen.add(body["model"])
            exc = RuntimeError()
            exc.status_code, exc.response = 429, NS(headers={"retry-after": "30"}, status_code=429)  # type: ignore[attr-defined]
            raise exc
        return await good(p, body)

    plan = Plan(spec(), home)
    asyncio.run(answers.buy(plan, cap_usd=Decimal(5), authorized_by="t", send=send, sleep=sleep))
    assert waits == [30, 30]
    second = [t for i in asyncio.run(answers.items(plan)) for t in i.tries if t.try_no == 2]
    assert all(t.waited == 30 and t.seconds < 5 for t in second) and len(second) == 2


# --- the report -------------------------------------------------------------------------------


def saved(seconds, prompt=100, cached=0, cost="0.01"):
    return NS(case_id="c", draw=0, seconds=seconds, waited=0, prompt_tokens=prompt, cached_tokens=cached, cost_usd=cost, valid=True, cost_known=True)


def test_speed_leaves_out_reused_prompts_and_says_nothing_of_a_tail_it_cannot_see():
    s = report.speed([saved(1.0), saved(3.0), saved(0.1, cached=90)], [])
    assert (s["n"], s["left_out_reused"], s["median"], s["p90"], s["p95"]) == (2, 1, 2.0, None, None)
    assert report.speed([saved(float(i)) for i in range(20)], [])["p95"] is not None


def test_the_frontier_names_who_beats_whom():
    got = report.frontier({"a": (80, 10, 1), "b": (79, 12, 2), "c": (85, 20, 3), "d": (None, 1, 1)})
    assert got == {"a": [], "b": ["a"], "c": [], "d": None}


def test_adding_a_model_needs_one_entry_and_shows_up_in_the_plan_and_the_dashboard(tmp_path):
    """The promise of the whole module: no Python, no page and no report changes for a new model."""
    from theoeval.readapi import RunReader

    raw = yaml.safe_load((SPECS / "exp007-screening.yaml").read_text())
    raw["questions"] = CASES
    raw["models"] = [m for m in raw["models"] if m["model"] == "gpt-5.6-luna" and "saved_answers" not in m]
    raw["models"].append({"provider": "google", "model": "gemini-3.5-flash-lite", "reasoning": "minimal", "label": "Brand new"})
    s = Spec.model_validate(raw)
    got = asyncio.run(rehearse(s, tmp_path))
    plan = Plan(s, tmp_path)
    e = asyncio.run(estimate.estimate(plan))
    assert [m["key"] for m in e["models"]] == ["gpt-5.6-luna-medium", "gemini-3.5-flash-lite-minimal"]
    new = next(m for m in got["models"] if m["title"] == "Brand new")
    assert new["scores"]["Q"] is not None and new["change"]["n"] == 2 and new["speed"]["n"] == 2
    assert [(c["first"], c["second"]) for c in got["comparisons"]] == [("gpt-5.6-luna-medium", "gemini-3.5-flash-lite-minimal")]
    r = RunReader(RunDir.open("exp007-rehearsal", tmp_path).path)
    page, case = r.selection_models(), r.selection_case("legacy-012")
    assert [m["title"] for m in page["models"]["models"]][-1] == "Brand new"
    assert "gemini-3.5-flash-lite-minimal" in case["question"]["setups"]


def test_a_comparison_with_repeats_and_saved_answers_reports_both(tmp_path):
    s = load("exp007-screening", questions=CASES, models=["gpt-6-luna-none", "gpt-5.6-luna-medium-saved-exp006"], repetitions=2)
    got = asyncio.run(rehearse(s, tmp_path, judge=False))
    old = next(m for m in got["models"] if m["kind"] == "saved")
    assert old["speed"]["median"] is None and old["cost"]["per_answer_usd"] is None and old["beaten_by"] is None
    want = asyncio.run(answers.items(Plan(s, tmp_path)))
    assert {i.draw for i in want} == {0, 1} and got["questions"]["asked"] == CASES


def test_the_stand_in_reads_every_providers_request():
    ask = Ask("m", "low", "S", "U", {}, 9000, {}, "k")
    from theoeval.model_comparison.rehearsal import read_body

    assert {read_body(a.name, a.body(ask)) for a in (OpenAI, Anthropic, Google)} == {("S", "U")}
    assert callable(StandIn())
