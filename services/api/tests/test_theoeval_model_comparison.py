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
    ({"models": [TODAY, LUNA, {**LUNA, "max_output_tokens": 9000}]}, "share the name"),
    ({"models": [TODAY, LUNA, {**LUNA, "name": "again"}]}, "use repetitions"),
    ({"models": [TODAY, {**LUNA, "params": {"service_tier": "priority"}}]}, "params may set"),
    ({"models": [TODAY, {**LUNA, "params": {"model": "gpt-6.1-terra"}}]}, "params may set"),
    ({"models": [TODAY, {**LUNA, "params": {"seed": 1, "top_p": 1}}, {**LUNA, "name": "x", "params": {"top_p": 1, "seed": 1}}]}, "use repetitions"),
    ({"experiment": "exp006"}, "a number of its own"),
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


def test_the_judge_reads_side_by_side_only_whom_the_spec_names(home):
    luna, haiku, base = "gpt-6-luna-none", "claude-haiku-5-5-low", "gpt-5.6-luna-medium"
    for said, pairs in ({}, [(base, luna), (base, haiku)]), ({"side_by_side": [haiku]}, [(base, haiku)]), ({"side_by_side": "none"}, []):
        plan = Plan(spec(LUNA, HAIKU, judge=said), home)
        assert list(plan.design().head_to_head) == pairs
        assert estimate.judging_needs(plan)["requests"]["preference"] == 2 * len(CASES) * len(pairs)
    for wrong in "gpt-9", base:
        with pytest.raises(ValidationError, match="side_by_side names"):
            spec(LUNA, HAIKU, judge={"side_by_side": [wrong]})
    # Leaving a model out leaves its comparison out too.
    assert load("exp007-stage-2", models=[luna]).side_by_side == [luna]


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


def test_an_entry_may_bring_its_own_prompt_and_repeats_may_lay_the_cards_out_afresh(home):
    plain = Plan(spec(), home).resolved()
    assert "reshuffle" not in plain["spec"] and all("prompt" not in e for e in plain["spec"]["models"])  # old fingerprints stand
    s = spec({**LUNA, "name": "a"}, {**LUNA, "name": "b", "prompt": "direct-v1"}, repetitions=2, reshuffle=True)
    plan = Plan(s, home)
    got = {(i.case_id, i.entry.key, i.draw): i.ask for i in asyncio.run(answers.items(plan))}
    c = CASES[1]
    assert got[c, "a", 0].system != got[c, "b", 0].system and got[c, "a", 0].user == got[c, "b", 0].user
    assert got[c, "a", 1].user == got[c, "b", 1].user != got[c, "a", 0].user
    assert plan.cards(c, 0) is plan.frozen[c] and sorted(plan.cards(c, 1).order) == sorted(plan.frozen[c].pool)

    async def by_place(provider, body):
        n = len(json.loads(full(body, provider))["results"])
        return Reply(json.dumps({"results": [{"position": i, "score": round(i / n, 3)} for i in range(n)]}), Tokens(1000, 200), body["model"], "r1")

    assert buy(plan, by_place).valid == 12
    for i in asyncio.run(answers.items(plan)):
        ranked, _ = asyncio.run(build.ranked_by(plan, i.entry, i.case_id, i.tries, i.draw))
        assert ranked[0].chunk_id == plan.cards(i.case_id, i.draw).order[-1]  # each score reached the card that was in its place
    with pytest.raises(ValidationError, match="no prompt"):
        spec({**LUNA, "prompt": "mine"})


def test_openai_is_sent_exactly_what_production_sends(home, monkeypatch):
    """Field for field, but for the cache key (which changes no answer)."""
    from app.rag.steps.llm_rerank import openai_provider

    plan, sent = Plan(spec({**LUNA, "reasoning": "medium"}), home), {}

    async def create(**kw):
        sent.update(kw)
        return NS(choices=[NS(message=NS(content="", refusal=None), finish_reason="stop")], usage=NS(
            prompt_tokens=1, completion_tokens=1, prompt_tokens_details=None, completion_tokens_details=None))

    monkeypatch.setattr(openai_provider, "_client", NS(chat=NS(completions=NS(create=create))))
    f = plan.frozen["legacy-012"]
    r = asyncio.run(responses.request_for(f, PRODUCTION))
    asyncio.run(openai_provider.PROVIDER.score(r.system, r.user, r.max_tokens, r.schema))
    mine = OpenAI.body(asyncio.run(answers.ask_for(f, PRODUCTION, plan.spec.entry("gpt-6-luna-medium"))))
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
    (400, "bad_request", False, False), (529, "overloaded", True, False), (500, "provider_error", True, None), (408, "timeout", True, None), (409, "provider_error", True, False), (None, "connection", True, None)])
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


def test_an_outage_uses_up_no_question(home):
    async def down(p, body):
        raise ConnectionError("no network")

    plan = Plan(spec(), home)
    got = buy(plan, down)
    assert got.valid == 0 and "in a row" not in json.dumps(got.stopped)
    r = report.reliability(asyncio.run(answers.items(plan)))
    assert (r["questions"], r["failed"], r["never_reached"], r["outside"]) == (0, 0, 4, 12)
    assert buy(plan, good).valid == 4  # the network is back: every question is still open


def test_why_a_model_is_left_alone_is_not_overwritten(home):
    calls = 0

    async def send(p, body):
        nonlocal calls
        if p == "anthropic":
            calls += 1
            exc = RuntimeError()
            exc.status_code, exc.message = 400, "You have reached your specified API usage limits."  # type: ignore[attr-defined]
            raise exc
        return await good(p, body)

    got = buy(Plan(spec(HAIKU, repetitions=3), home), send)
    assert calls == 1 and "usage limits" in got.left_alone["claude-haiku-5-5-low"]
    poor = buy(Plan(spec(LUNA, experiment="exp008"), home), good, cap="0.0001")
    assert poor.asked == 0 and poor.stopped and not poor.left_alone


def test_saved_answers_to_other_instructions_are_refused(home, monkeypatch):
    e = Spec.model_validate({**json.loads(spec().model_dump_json()), "models": [TODAY, {**TODAY, "saved_answers": "exp006"}]}).models[1]
    f = Plan(spec(), home).frozen["legacy-012"]
    old = NS(frozen=f.digest, model="gpt-5.6-luna", effort="medium", system_sha256="x", user_sha256="y")
    monkeypatch.setattr(responses, "chosen", lambda *a: old)
    with pytest.raises(ArtifactError, match="than today's"):
        asyncio.run(answers.archived(e, "legacy-012", PRODUCTION, f, home))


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


def test_speed_says_nothing_of_a_tail_it_cannot_see_and_flags_what_production_would_drop():
    s = report.speed([saved(1.0), saved(63.0)], 1, [])
    assert (s["n"], s["left_out"], s["median"], s["p90"], s["p95"], s["over_production_limit"]) == (2, 1, 32.0, None, None, 1)
    assert report.speed([saved(float(i)) for i in range(20)], 0, [])["p95"] is not None


def test_speed_and_cost_are_read_on_the_answers_every_model_gave_afresh(home):
    plan = Plan(spec(repetitions=2), home)

    async def send(p, body):
        # The first question fails for one model; the other model's repeats come from the provider's memory.
        if body["model"] == "gpt-6-luna" and "Jacob" in json.dumps(body):
            return Reply("{", Tokens(10, 1), "x")
        again = body["model"] == "gpt-5.6-luna" and body["prompt_cache_key"].endswith("-1")
        return Reply(full(body), Tokens(1000, 200, cached=900 if again else 0), body["model"])

    buy(plan, send)
    by = {(i.case_id, i.entry.key, i.draw): i for i in asyncio.run(answers.items(plan))}
    other = next(c for c in CASES if "Jacob" not in plan.frozen[c].question)
    assert report.even(plan, CASES, by) == {(other, 0)}


def test_an_unknown_bill_is_named_and_kept_out_of_the_cost_of_an_answer():
    lost = NS(**{**vars(saved(1.0, cost="0.28")), "valid": False, "cost_known": False})
    spoiled = NS(**{**vars(saved(1.0, cost="0.02")), "valid": False})
    good_one = saved(1.0)
    c = report.cost([good_one], [good_one], [good_one, spoiled, lost], [good_one, spoiled, lost], catalog().rest_of_search)
    assert c["per_answer_usd"] == pytest.approx(0.03) and c["unknown_bills"] == 1 and c["spent_usd"] == pytest.approx(0.31)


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
