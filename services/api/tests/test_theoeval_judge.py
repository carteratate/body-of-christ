"""Step 2C of the evaluation platform (#691): the subscription-only judging queue.

Exit test: mock limits, invalid outputs, oversize inputs and restarts all pass without
billing, and isolation is tested with harmless canaries. Every test runs with the network
blocked, provider credentials removed and process creation refused: the real ``claude`` CLI
is never started. Every CLI interaction goes through a fake ``CliPort``.
"""

from __future__ import annotations

import json
import os
import re
import socket
import subprocess
import tempfile
from datetime import date, datetime, timezone
from pathlib import Path

import pytest

from theoeval.artifacts import RunDir
from theoeval.hashing import passage_subject_hash
from theoeval.judge.anonymity import DictTextStore, Ineligible, LeakError, assert_no_leaks, judge_item
from theoeval.judge.backend import (
    CallResult,
    CliResult,
    ClaudeSubscriptionBackend,
    Invocation,
    clean_env,
    interpret,
    judge_argv,
)
from theoeval.judge.jobs import JobEvent, JudgeJob, plan_passage_jobs, plan_set_job
from theoeval.judge.pilot import prepare_fixture_run
from theoeval.judge.pools import (
    Candidate,
    Graded,
    PoolGrades,
    PoolStore,
    Provenance,
    Unknown,
    build_pool,
    extend_pool,
)
from theoeval.judge.preflight import PreflightReport, preflight
from theoeval.judge.queue import JobBook, JudgeQueue, Limits, QueueRefused, add_jobs, export_pending
from theoeval.judge.rubrics import RUBRICS, SYSTEM_PROMPT, render
from theoeval.judge.splitting import Budget, estimate_tokens, split_batches
from theoeval.judge.validation import Shown, quote_found, validate
from theoeval.records import Judgment, ProviderSpan

MODEL = "claude-opus-5-6"
MODEL_LINE = f"You are powered by the model named Opus 5.6. The exact model ID is {MODEL}."  # in every session
AT = datetime(2026, 12, 20, tzinfo=timezone.utc)
_CREDENTIALS = (
    "ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_BASE_URL", "OPENAI_API_KEY", "COHERE_API_KEY",
    "QDRANT_API_KEY", "QDRANT_URL", "DATABASE_URL", "SUPABASE_URL", "SUPABASE_SERVICE_ROLE_KEY",
)


@pytest.fixture(autouse=True)
def offline(monkeypatch, tmp_path):
    for key in _CREDENTIALS:
        monkeypatch.delenv(key, raising=False)

    def refuse(*_a, **_k):
        raise AssertionError("the judge tests must not touch the network or start a process")

    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket, "getaddrinfo", refuse)
    monkeypatch.setattr(subprocess, "Popen", refuse)
    monkeypatch.setattr(subprocess, "run", refuse)
    monkeypatch.setattr(os, "system", refuse)
    monkeypatch.setenv("THEOEVAL_HOME", str(tmp_path / "home"))


# --- A fake Claude Code CLI ------------------------------------------------------------


def _answer(prompt: str) -> dict:
    """A well-formed judge answer for whatever the prompt asks, quoting the real text."""
    passages = dict(re.findall(r'<(?:item|card) id="(\w+)">\n(?:attribution: [^\n]*\n)?<passage>\n(.*?)\n</passage>', prompt, re.S))
    if "\nPassages:\n" in prompt:
        return {"judgments": [{
            "id": i, "status": "graded", "grade": 3, "justification": "Direct progress.",
            "supporting_quote": t[:40], "span_location": "start", "context_sufficient": True,
            "historical_authority_fit": "good", "voice_risk": False, "misleading_attribution": False,
        } for i, t in passages.items()]}
    if "Set A, in display order" in prompt:
        return {"status": "graded", "preference": "A", "decisive": [next(iter(passages))], "justification": "A is better."}
    ids = list(passages)
    return {"cards": [{"id": i, "label": "distinct" if n == 0 else "elaboration", "reason": "Adds.", "insight": None}
                      for n, i in enumerate(ids)],
            "status": "graded", "complementarity": 3, "holistic": 3, "justification": "Good set."}


def stream(text: str, *, tools=(), mcp=(), key="none", model=MODEL, limits=(), usage=True, ok=True, provider="firstParty"):
    events = [{"type": "system", "subtype": "init", "tools": list(tools), "mcp_servers": list(mcp),
               "apiKeySource": key, "model": model, "session_id": "s"}]
    events += [{"type": "rate_limit_event", "rate_limit_info": info} for info in limits]
    result = {"type": "result", "subtype": "success" if ok else "error_during_execution", "is_error": not ok,
              "result": text, "modelUsage": {model: {"provider": provider}}}
    if usage:
        result["usage"] = {"input_tokens": 100, "output_tokens": 50, "cache_read_input_tokens": 0,
                           "cache_creation_input_tokens": 0}
    events.append(result)
    return "\n".join(json.dumps(e) for e in events) + "\n"


class FakeCli:
    """Answers like the CLI would. ``script`` overrides the n-th judge call (0-based)."""

    def __init__(self, *, script=None, auth=None, version="2.1.353 (Claude Code)", leaky=False, judge_tools=()):
        self.calls: list[dict] = []
        self.script = script or {}
        self.auth = auth or {"loggedIn": True, "authMethod": "claude.ai", "apiProvider": "firstParty",
                             "subscriptionType": "max", "orgId": "org-123", "email": "never-logged@example.com"}
        self.version = version
        self.leaky = leaky
        self.judge_tools = judge_tools
        self.judge_calls = 0

    def run(self, argv, *, env, cwd, stdin, timeout_s):
        self.calls.append({"argv": list(argv), "env": dict(env), "cwd": cwd, "stdin": stdin})
        if argv[1:] == ["--version"]:
            return CliResult(0, self.version + "\n", "")
        if argv[1:4] == ["auth", "status", "--json"]:
            # The real CLI reports the directory it read: the one CLAUDE_CONFIG_DIR names.
            auth = dict(self.auth)
            if "configDirectory" not in auth and env.get("CLAUDE_CONFIG_DIR"):
                auth["configDirectory"] = env["CLAUDE_CONFIG_DIR"]
            return CliResult(0, json.dumps(auth), "")
        assert argv == judge_argv(Invocation(), argv[-1]) or "-p" in argv
        planted = Path(cwd) / "CLAUDE.md"
        extra = MODEL_LINE + ("\n" + planted.read_text() if self.leaky and planted.exists() else "")
        if "configuration check" in stdin:
            body = json.dumps({"ok": True, "tools": list(self.judge_tools), "other_instructions": extra})
            return CliResult(0, stream(body, tools=self.judge_tools), "")
        n = self.judge_calls
        self.judge_calls += 1
        if n in self.script:
            out = self.script[n]
            return out(stdin) if callable(out) else out
        return CliResult(0, stream(json.dumps(_answer(stdin))), "")


def good_env(tmp_path):
    home = tmp_path / "operator"
    (home / ".claude").mkdir(parents=True, exist_ok=True)
    (home / ".claude-a").mkdir(parents=True, exist_ok=True)
    return {"PATH": "/usr/bin", "HOME": str(home), "LANG": "C.UTF-8", "ANTHROPIC_API_KEY": "sk-should-never-pass",
            "SECRET_THING": "x", "CLAUDE_CONFIG_DIR": str(home / ".claude-a")}


def workdir(tmp_path, name="wd"):
    return Path(tempfile.mkdtemp(prefix=name, dir=tmp_path))


def passing_preflight(tmp_path, cli=None):
    cli = cli or FakeCli()
    return preflight(cli, workdir(tmp_path, "pf"), parent_env=good_env(tmp_path), managed_settings=(),
                     extra_usage_off_confirmed=date.today())


# --- Preflight ---------------------------------------------------------------------------


def test_preflight_passes_and_logs_no_secret(tmp_path):
    cli = FakeCli()
    r = passing_preflight(tmp_path, cli)
    assert r.ok, r.failures
    assert r.subscription_type == "max" and r.identity_digest and "org-123" not in r.to_json()
    assert "sk-should" not in r.to_json()
    # The account is named as the CLI reports it, so the operator sees which login pays.
    auth = next(c for c in r.checks if c.name == "auth").detail
    assert "never-logged@example.com" in auth and str(tmp_path / "operator" / ".claude-a") in auth
    assert r.account_email == "never-logged@example.com" and (r.config_dir or "").endswith(".claude-a")
    assert "ANTHROPIC_API_KEY" in next(c for c in r.checks if c.name == "environment").detail  # named, not passed
    for call in cli.calls:
        assert "ANTHROPIC_API_KEY" not in call["env"] and "SECRET_THING" not in call["env"]
        assert set(call["env"]) <= {"PATH", "HOME", "LANG", "DISABLE_AUTOUPDATER", "CLAUDE_CONFIG_DIR"}
        assert call["env"]["CLAUDE_CONFIG_DIR"].endswith(".claude-a")  # the named account, always
    assert not list(tmp_path.glob("pf*/CLAUDE.md"))  # the canary file is cleaned up


def test_preflight_refuses_an_unnamed_or_missing_account_before_any_process(tmp_path):
    env = good_env(tmp_path)
    for bad, expect in ((None, "CLAUDE_CONFIG_DIR is unset"), (str(tmp_path / "nowhere"), "not a directory"),
                        (".claude-a", "not a full path"), ("~/.claude-a", "not a full path")):
        e = {k: v for k, v in env.items() if k != "CLAUDE_CONFIG_DIR"}
        if bad:
            e["CLAUDE_CONFIG_DIR"] = bad
        cli = FakeCli()
        r = preflight(cli, workdir(tmp_path), parent_env=e, managed_settings=(), extra_usage_off_confirmed=date.today())
        assert not r.ok and expect in next(c for c in r.checks if c.name == "account").detail
        assert cli.calls == []  # no process at all, not even claude --version


@pytest.mark.parametrize("change, expect", [
    ({"configDirectory": "/home/someone/.claude"}, "claude read /home/someone/.claude"),
    ({"email": None}, "names no account email"),
    ({"email": ""}, "names no account email"),
    ({"configDirectory": ""}, "does not say which config directory"),
])
def test_preflight_refuses_when_claude_reads_another_account(tmp_path, change, expect):
    auth = {**FakeCli().auth, **change}
    r = preflight(FakeCli(auth=auth), workdir(tmp_path), parent_env=good_env(tmp_path), managed_settings=(),
                  extra_usage_off_confirmed=date.today())
    assert not r.ok and expect in next(c for c in r.checks if c.name == "auth").detail


def test_judge_command_is_isolated():
    argv = judge_argv(Invocation())
    for flag in ("-p", "--safe-mode", "--strict-mcp-config", "--disable-slash-commands", "--no-session-persistence"):
        assert flag in argv
    assert argv[argv.index("--tools") + 1] == ""
    assert argv[argv.index("--model") + 1] == MODEL
    assert argv[argv.index("--system-prompt") + 1] == SYSTEM_PROMPT
    assert "--bare" not in argv and "--dangerously-skip-permissions" not in argv
    assert "--fallback-model" not in argv  # no silent substitution


def test_env_allowlist_drops_billing_variables():
    env = clean_env({"PATH": "/bin", "HOME": "/h", "ANTHROPIC_API_KEY": "k", "ANTHROPIC_BASE_URL": "u",
                     "CLAUDE_CODE_USE_BEDROCK": "1", "AWS_PROFILE": "p", "CLAUDE_CONFIG_DIR": "/c"})
    assert env == {"PATH": "/bin", "HOME": "/h", "CLAUDE_CONFIG_DIR": "/c", "DISABLE_AUTOUPDATER": "1"}


@pytest.mark.parametrize("settings, expect", [
    ({"apiKeyHelper": "echo key"}, "apiKeyHelper"),
    ({"env": {"ANTHROPIC_API_KEY": "x"}}, "env sets ANTHROPIC_API_KEY"),
    ({"env": {"CLAUDE_CODE_USE_VERTEX": "1"}}, "CLAUDE_CODE_USE_VERTEX"),
    ({"forceLoginMethod": "console"}, "forceLoginMethod"),
])
def test_preflight_refuses_billing_settings_before_any_process(tmp_path, settings, expect):
    env = good_env(tmp_path)
    (Path(env["CLAUDE_CONFIG_DIR"]) / "settings.json").write_text(json.dumps(settings))  # the named account
    cli = FakeCli()
    r = preflight(cli, workdir(tmp_path), parent_env=env, managed_settings=(), extra_usage_off_confirmed=date.today())
    assert not r.ok and expect in next(c for c in r.checks if c.name == "settings").detail
    assert cli.calls == []


def test_preflight_refuses_managed_hooks(tmp_path):
    managed = tmp_path / "managed.json"
    managed.write_text(json.dumps({"hooks": {"PreToolUse": []}}))
    r = preflight(FakeCli(), workdir(tmp_path), parent_env=good_env(tmp_path), managed_settings=(managed,),
                  extra_usage_off_confirmed=date.today())
    assert not r.ok and "managed hooks" in next(c for c in r.checks if c.name == "settings").detail


def test_preflight_refuses_a_workdir_inside_git_or_not_empty(tmp_path):
    repo = tmp_path / "repo"
    (repo / ".git").mkdir(parents=True)
    (repo / "wd").mkdir()
    r = preflight(FakeCli(), repo / "wd", parent_env=good_env(tmp_path), managed_settings=(),
                  extra_usage_off_confirmed=date.today())
    assert not r.ok and "Git" in next(c for c in r.checks if c.name == "workdir").detail
    wd = workdir(tmp_path)
    (wd / "notes.txt").write_text("x")
    r = preflight(FakeCli(), wd, parent_env=good_env(tmp_path), managed_settings=(), extra_usage_off_confirmed=date.today())
    assert not r.ok and "not empty" in next(c for c in r.checks if c.name == "workdir").detail


@pytest.mark.parametrize("auth, expect", [
    ({"loggedIn": True, "authMethod": "api_key", "apiProvider": "firstParty", "subscriptionType": None, "orgId": "o"}, "auth method"),
    ({"loggedIn": True, "authMethod": "claude.ai", "apiProvider": "bedrock", "subscriptionType": "max", "orgId": "o"}, "provider"),
    ({"loggedIn": True, "authMethod": "claude.ai", "apiProvider": "firstParty", "subscriptionType": "free", "orgId": "o"}, "subscription"),
    ({"loggedIn": False}, "not logged in"),
])
def test_preflight_refuses_non_subscription_auth(tmp_path, auth, expect):
    cli = FakeCli(auth=auth)
    r = preflight(cli, workdir(tmp_path), parent_env=good_env(tmp_path), managed_settings=(),
                  extra_usage_off_confirmed=date.today())
    assert not r.ok and expect in next(c for c in r.checks if c.name == "auth").detail
    assert cli.judge_calls == 0 and not any("-p" in c["argv"] for c in cli.calls)  # no canary after a failure


def test_preflight_needs_the_extra_usage_attestation_and_a_recent_cli(tmp_path):
    cli = FakeCli()
    r = preflight(cli, workdir(tmp_path), parent_env=good_env(tmp_path), managed_settings=())
    assert not r.ok and [c.name for c in r.failures] == ["extra_usage", "canary"]
    assert not any("-p" in c["argv"] for c in cli.calls)
    r = preflight(FakeCli(version="2.1.100 (Claude Code)"), workdir(tmp_path, "w2"), parent_env=good_env(tmp_path),
                  managed_settings=(), extra_usage_off_confirmed=date.today())
    assert not r.ok and "version" in [c.name for c in r.failures]


def test_canary_catches_a_session_that_reads_claude_md(tmp_path):
    r = preflight(FakeCli(leaky=True), workdir(tmp_path), parent_env=good_env(tmp_path), managed_settings=(),
                  extra_usage_off_confirmed=date.today())
    assert not r.ok and "CLAUDE.md" in next(c for c in r.checks if c.name == "canary").detail


def test_canary_refuses_a_rate_limit_event_in_an_unknown_shape(tmp_path):
    class Renamed(FakeCli):
        def run(self, argv, *, env, cwd, stdin, timeout_s):
            out = super().run(argv, env=env, cwd=cwd, stdin=stdin, timeout_s=timeout_s)
            if "configuration check" not in stdin:
                return out
            from theoeval.judge.backend import CliResult

            event = json.dumps({"type": "rate_limit_event",
                                "rate_limit_info": {"overage_status": "allowed", "is_using_overage": True}})
            return CliResult(out.returncode, event + "\n" + out.stdout, out.stderr)

    r = preflight(Renamed(), workdir(tmp_path), parent_env=good_env(tmp_path), managed_settings=(),
                  extra_usage_off_confirmed=date.today())
    assert not r.ok and "cannot tell whether paid usage is off" in next(c for c in r.checks if c.name == "canary").detail
    # No event at all is the usual case and passes.
    assert passing_preflight(tmp_path).ok


def test_canary_catches_tools_and_api_key_sessions(tmp_path):
    r = preflight(FakeCli(judge_tools=("Bash",)), workdir(tmp_path), parent_env=good_env(tmp_path), managed_settings=(),
                  extra_usage_off_confirmed=date.today())
    assert not r.ok and "tools" in next(c for c in r.checks if c.name == "canary").detail


# --- Interpreting the CLI's stream ---------------------------------------------------------


def test_interpret_ok_with_usage():
    r = interpret(stream('{"a": 1}'), 0, MODEL)
    assert r.outcome == "ok" and r.text == '{"a": 1}' and r.usage_known and r.usage["input_tokens"] == 100


@pytest.mark.parametrize("kw, outcome", [
    ({"tools": ["Read"]}, "breach"),
    ({"mcp": [{"name": "x"}]}, "breach"),
    ({"key": "ANTHROPIC_API_KEY"}, "breach"),
    ({"model": "claude-sonnet-5-5"}, "breach"),
    ({"provider": "bedrock"}, "breach"),
    ({"limits": [{"status": "rejected", "rateLimitType": "five_hour", "resetsAt": 123}]}, "limit"),
    ({"limits": [{"status": "rejected", "errorCode": "credits_required"}]}, "limit"),
    ({"limits": [{"status": "allowed_warning", "overageEnabled": True}]}, "billing"),
    ({"limits": [{"status": "allowed", "isUsingOverage": True}]}, "billing"),
    ({"limits": [{"status": "allowed", "overageStatus": "allowed"}]}, "billing"),
    ({"limits": [{"status": "allowed", "overageStatus": "allowed_warning"}]}, "billing"),
    ({"limits": [{"status": "allowed", "errorCode": "credits_required"}]}, "limit"),
    ({"limits": [{"status": "allowed"}]}, "ok"),  # the usual shape: no overage fields at all
    ({"limits": [{"overage_status": "allowed", "is_using_overage": True}]}, "billing"),  # unknown names
    ({"limits": [{"status": "throttled"}]}, "billing"),
    ({"ok": False}, "error"),
])
def test_interpret_classifies(kw, outcome):
    assert interpret(stream("{}", **kw), 0, MODEL).outcome == outcome


def test_interpret_limit_from_result_text_and_missing_events():
    limited = "\n".join(json.dumps(e) for e in [
        {"type": "system", "subtype": "init", "tools": [], "mcp_servers": [], "apiKeySource": "none", "model": MODEL},
        {"type": "result", "subtype": "error_during_execution", "is_error": True, "result": "Claude AI usage limit reached"},
    ])
    assert interpret(limited, 1, MODEL).outcome == "limit"
    assert interpret("", 1, MODEL).outcome == "error"
    no_init = json.dumps({"type": "result", "subtype": "success", "is_error": False, "result": "{}"})
    assert interpret(no_init, 0, MODEL).outcome == "breach"
    r = interpret(stream("{}", usage=False), 0, MODEL)
    assert r.outcome == "ok" and not r.usage_known


@pytest.mark.parametrize("stdout, stderr", [
    # a 429 whose only words are the error type
    ("\n".join(json.dumps(e) for e in [
        {"type": "system", "subtype": "init", "tools": [], "mcp_servers": [], "apiKeySource": "none", "model": MODEL},
        {"type": "result", "subtype": "error_during_execution", "is_error": True,
         "result": 'API Error: {"error":{"type":"rate_limit_error"}}'}]), ""),
    # the status code alone
    ("\n".join(json.dumps(e) for e in [
        {"type": "system", "subtype": "init", "tools": [], "mcp_servers": [], "apiKeySource": "none", "model": MODEL},
        {"type": "result", "subtype": "error_during_execution", "is_error": True, "result": "x",
         "api_error_status": 429}]), ""),
    # an error result whose only limit text is on stderr
    ("\n".join(json.dumps(e) for e in [
        {"type": "system", "subtype": "init", "tools": [], "mcp_servers": [], "apiKeySource": "none", "model": MODEL},
        {"type": "result", "subtype": "error_during_execution", "is_error": True, "result": "x"}]),
     "API Error: 429 rate_limit_error"),
    # plain text with no result event, on stdout or on stderr
    ("Claude AI usage limit reached|1766000000", ""),
    ("", "API Error: 429 rate_limit_error"),
])
def test_a_limit_reported_only_as_text_is_a_limit(stdout, stderr):
    assert interpret(stdout, 1, MODEL, stderr=stderr).outcome == "limit"


def test_the_backend_passes_stderr_to_the_classifier(tmp_path):
    from theoeval.judge.backend import CliResult

    class Limited(FakeCli):
        def run(self, argv, *, env, cwd, stdin, timeout_s):
            if "--version" in argv or "auth" in argv:
                return super().run(argv, env=env, cwd=cwd, stdin=stdin, timeout_s=timeout_s)
            return CliResult(1, "", "API Error: 429 rate_limit_error")

    backend = _backend(Limited(), tmp_path)
    assert backend.call("prompt").outcome == "limit"


# --- Anonymity and rubrics -----------------------------------------------------------------


@pytest.fixture
def prep(tmp_path):
    return prepare_fixture_run("prayer", run_id="judge-test", home=None, model=MODEL, effort="high", created_at=AT)


def _queue(prep, backend, report, **kw):
    return JudgeQueue(run=prep.run, backend=backend, cases={prep.fixture.case.case_id: prep.fixture.case},
                      passages=prep.fixture.passages, texts=prep.texts, preflight=report, **kw)


def _backend(cli, tmp_path):
    return ClaudeSubscriptionBackend(cli, workdir(tmp_path, "jobs"), parent_env=good_env(tmp_path))


def _prompts(prep, tmp_path):
    q = _queue(prep, _backend(FakeCli(), tmp_path), passing_preflight(tmp_path))
    q._refuse_unless_safe()
    return {j.job_id: q._shown(j)[0] for j in prep.jobs if j.jobable}


def test_prompts_carry_no_identity_score_or_rank(prep, tmp_path):
    fx = prep.fixture
    forbidden = {fx.manifest.run_id, "judge-test", *(a.arm_id for a in fx.arms), *(a.label for a in fx.arms)}
    for p in fx.passages.values():
        forbidden |= {p.passage_id, p.document_id, p.content_sha256, p.collection}
    forbidden |= {e.stage_id for e in fx.stage_events}
    scores = {str(s) for s in fx.spec["cohere"]["scores"].values()}
    for prompt in _prompts(prep, tmp_path).values():
        for token in forbidden | scores:
            assert not re.search(rf"(?<![\w-]){re.escape(token)}(?![\w-])", prompt), token
        for word in ("score", "rank", "pipeline", "cohere", "hyde", "listwise", "cost", ".jsonl"):
            assert word not in prompt.lower().replace("rubric", ""), word


def test_no_evaluation_only_field_reaches_a_judge(prep, tmp_path):
    """Carter's amendment 6 (PR #700): rationales, expected sources, tags, difficulty,
    assertions and other evaluation-only metadata never reach the passage, set or preference
    judge. Each field gets a unique marker; no prompt and not the system prompt may hold one."""
    from theoeval.records import Assertion

    case = prep.fixture.case
    marked = case.model_copy(update={
        "rationale": "RATIONALE-MARKER-7f3a expected sources: EXPECTED-SOURCE-MARKER-19c2",
        "intent": "INTENT-MARKER-2b8e",
        "category": "CATEGORY-MARKER-a41d",
        "tags": ("TAG-MARKER-5e07", "gap:TAG-MARKER-c3d9"),
        "difficulty": "hard",
        "assertions": (Assertion(kind="cites_reference", value="ASSERT-REF-MARKER-88aa"),
                       Assertion(kind="attributed_to", value="ASSERT-AUTHOR-MARKER-0d4f"),
                       Assertion(kind="includes_each_work", value="ASSERT-WORK-MARKER-6b21"),
                       Assertion(kind="abstains", value="ASSERT-ABSTAIN-MARKER-e915")),
        "family_id": "FAMILY-MARKER-3c70",
    })
    markers = re.compile(r"[A-Z]+(?:-[A-Z]+)*-MARKER-[0-9a-f]{4}")
    q = JudgeQueue(run=prep.run, backend=_backend(FakeCli(), tmp_path), cases={case.case_id: marked},
                   passages=prep.fixture.passages, texts=prep.texts, preflight=passing_preflight(tmp_path))
    q._refuse_unless_safe()
    prompts = {j.job_id: q._shown(j)[0] for j in prep.jobs if j.jobable}
    assert {j.task for j in prep.jobs if j.jobable} >= {"passage", "set", "preference"}
    for job_id, prompt in prompts.items():
        assert not markers.search(prompt), (job_id, markers.findall(prompt))
        assert marked.question in prompt  # the question is what the judge is meant to see
    assert not markers.search(SYSTEM_PROMPT)


def test_passage_text_is_never_truncated(prep, tmp_path):
    prompts = "\n".join(_prompts(prep, tmp_path).values())
    for text in prep.fixture.texts.values():
        assert text in prompts


def test_set_and_preference_keep_display_order_passages_are_shuffled(prep, tmp_path):
    fx = prep.fixture
    prompts = _prompts(prep, tmp_path)
    for j in prep.jobs:
        if j.task == "set":
            shown = [it.passage_id for it in j.items]
            attempt = next(a for a in fx.attempts if a.displayed_set_hash == j.subject_hash)
            assert shown == [p.passage_id for p in fx.displayed(attempt.attempt_id)]
            order = [m for m in re.findall(r'<card id="(C\d+)">', prompts[j.job_id])]
            assert order == [f"C{i + 1}" for i in range(len(shown))]
    passage_jobs = [j for j in prep.jobs if j.task == "passage"]
    retrieval = [it.passage_id for j in passage_jobs for it in j.items]
    by_rank = [e.passage_id for e in sorted(
        (e for e in fx.stage_events if e.stage == "fuse" and e.output_rank), key=lambda e: e.output_rank or 0)]
    assert retrieval != by_rank[: len(retrieval)]


def test_preference_sides_swap_on_a_sample_and_map_back():
    from theoeval.judge.jobs import plan_preference_job
    from theoeval.fixture import load_fixture

    fx = load_fixture("prayer")
    a1, a2 = (fx.attempt_for(a.arm_id) for a in fx.arms)
    s1, s2 = fx.displayed(a1.attempt_id), fx.displayed(a2.attempt_id)
    swaps = [plan_preference_job(run_id=f"r{i}", case=fx.case, first=s1, first_hash=a1.displayed_set_hash, second=s2,
                                 second_hash=a2.displayed_set_hash, texts=DictTextStore(fx.texts), model=MODEL,
                                 effort=None, budget=Budget()) for i in range(40)]
    flags = [j.swapped for j in swaps]
    assert any(flags) and not all(flags)
    for j in swaps:
        assert j.subject_hash == (a2 if j.swapped else a1).displayed_set_hash


def test_leak_check_refuses_planted_identities():
    with pytest.raises(LeakError):
        assert_no_leaks("see passage 5cd56005-c38d here", {"5cd56005-c38d"})
    with pytest.raises(LeakError):
        assert_no_leaks("loaded from judgments.jsonl", set())
    assert_no_leaks("a111x is fine; so is the word production", {"a111"})


def test_ineligible_passages_never_reach_a_judge(prep):
    p = next(iter(prep.fixture.passages.values()))
    texts = prep.texts
    for lifecycle in ("retired", "held", "removed", "moved"):
        with pytest.raises(Ineligible):
            judge_item(p.model_copy(update={"lifecycle": lifecycle}), "P1", texts, "raw")
    with pytest.raises(Ineligible):
        judge_item(p.model_copy(update={"content_sha256": "0" * 64}), "P1", texts, "raw")
    with pytest.raises(Ineligible):
        judge_item(p, "P1", texts, "raw", recheck=lambda _p: False)
    with pytest.raises(Ineligible, match="does not match"):
        judge_item(p, "P1", DictTextStore({p.content_sha256: "silently updated text"}), "raw")
    excerpt = judge_item(p.model_copy(update={"access": "excerpt"}), "P1", texts, "raw")
    assert excerpt.text == texts.get(p.content_sha256)  # the whole stored passage


def test_rubric_versions_follow_their_text():
    versions = {r.version for r in RUBRICS.values()}
    assert len(versions) == 3 and all("@" in v for v in versions)
    from dataclasses import replace

    edited = replace(RUBRICS["passage"], text=RUBRICS["passage"].text + " ")
    assert edited.version != RUBRICS["passage"].version and edited.name == RUBRICS["passage"].name


# --- Splitting -------------------------------------------------------------------------------


def test_split_between_intact_passages_and_mark_oversize_unjudgeable():
    budget = Budget(context_tokens=10_000, fixed_overhead_tokens=1_000, output_base_tokens=500,
                    output_per_item_tokens=100, item_overhead_tokens=0, max_batch=10)
    items = ["a", "b", "c", "huge", "d"]
    sizes = [3_000, 3_000, 3_000, 9_000, 100]
    s = split_batches(items, sizes, budget)
    assert s.unjudgeable == ["huge"]
    assert sorted(x for b in s.batches for x in b) == ["a", "b", "c", "d"]
    for b in s.batches:
        assert sum(sizes[items.index(x)] + 100 for x in b) <= budget.available
    assert [len(b) for b in split_batches(list(range(25)), [1] * 25, Budget(max_batch=10)).batches] == [10, 10, 5]


def test_oversize_passage_and_set_jobs_are_unjudgeable_and_block_completeness(prep, tmp_path):
    fx = prep.fixture
    tiny = Budget(context_tokens=3_000, fixed_overhead_tokens=1_000, output_base_tokens=500)
    biggest = max(fx.passages.values(), key=lambda p: len(fx.text(p.passage_id)))
    assert estimate_tokens(fx.text(biggest.passage_id)) > tiny.available - tiny.cost(0)
    jobs = plan_passage_jobs(run_id="judge-tiny", case=fx.case, pool=prep.pool, texts=prep.texts, model=MODEL,
                             effort=None, budget=tiny, variants=("raw",))
    bad = [j for j in jobs if not j.jobable]
    assert bad and all(j.unjudgeable_reason and j.unjudgeable_reason.startswith("too_large") for j in bad)
    assert biggest.passage_id in {j.items[0].passage_id for j in bad}
    a = fx.attempt_for(fx.arms[0].arm_id)
    set_job = plan_set_job(run_id="judge-tiny", case=fx.case, displayed=fx.displayed(a.attempt_id),
                           displayed_set_hash=a.displayed_set_hash, texts=prep.texts, model=MODEL, effort=None, budget=tiny)
    assert not set_job.jobable and len(set_job.items) == len(fx.displayed(a.attempt_id))  # never split

    run = RunDir.create(prep.run.manifest().model_copy(update={"run_id": "judge-tiny"}))
    add_jobs(run, [*bad, set_job])
    stored = list(run.iter(Judgment))
    assert stored and {j.status for j in stored} == {"unjudgeable"}
    q = JudgeQueue(run=run, backend=_backend(FakeCli(), tmp_path), cases={fx.case.case_id: fx.case},
                   passages=fx.passages, texts=prep.texts, preflight=passing_preflight(tmp_path))
    r = q.run_queue()
    assert r.stopped == "done" and r.dispatched == 0 and not r.complete


def test_a_stale_capture_is_refused(prep):
    fx = prep.fixture
    a = fx.attempt_for(fx.arms[0].arm_id)
    shown = fx.displayed(a.attempt_id)
    with pytest.raises(ValueError, match="stale"):
        plan_set_job(run_id="x", case=fx.case, displayed=list(reversed(shown)), displayed_set_hash=a.displayed_set_hash,
                     texts=prep.texts, model=MODEL, effort=None, budget=Budget())


# --- Validation ------------------------------------------------------------------------------


def _passage_job(prep) -> tuple[JudgeJob, dict[str, Shown]]:
    job = next(j for j in prep.jobs if j.task == "passage" and len(j.items) >= 2)
    shown = {it.anon_id: Shown(prep.texts.get(it.content_sha256) or "") for it in job.items}
    return job, shown


def _good_rows(job, shown):
    return [{"id": it.anon_id, "status": "graded", "grade": 2, "justification": "ok",
             "supporting_quote": shown[it.anon_id].text[5:45], "span_location": None, "context_sufficient": True,
             "historical_authority_fit": "n/a", "voice_risk": False, "misleading_attribution": False} for it in job.items]


def test_valid_passage_output(prep):
    job, shown = _passage_job(prep)
    v = validate(job, json.dumps({"judgments": _good_rows(job, shown)}), shown, try_no=1, backend="claude-subscription")
    assert v.ok and v.state == "valid" and len(v.judgments) == len(job.items)
    assert {j.passage_id for j in v.judgments} == {it.passage_id for it in job.items}  # mapped back
    assert all(j.batch_id == f"{job.job_id}#1" for j in v.judgments)


@pytest.mark.parametrize("mutate, error", [
    (lambda rows: rows[:-1], "missing ids"),
    (lambda rows: rows + [rows[0]], "repeated ids"),
    (lambda rows: rows + [{**rows[0], "id": "P99"}], "never showed"),
    (lambda rows: [{**rows[0], "grade": 5}, *rows[1:]], "integer 0-4"),
    (lambda rows: [{**rows[0], "grade": True}, *rows[1:]], "integer 0-4"),
    (lambda rows: [{**rows[0], "grade": 2.0}, *rows[1:]], "integer 0-4"),
    (lambda rows: [{**rows[0], "supporting_quote": "words the passage never says at all"}, *rows[1:]], "not in the passage"),
    (lambda rows: [{**rows[0], "supporting_quote": None, "grade": 3}, *rows[1:]], "needs a supporting quote"),
    (lambda rows: [{**rows[0], "status": "uncertain"}, *rows[1:]], "carries no grade"),
    (lambda rows: [{**rows[0], "voice_risk": "no"}, *rows[1:]], "true or false"),
])
def test_invalid_passage_output_invalidates_the_whole_try(prep, mutate, error):
    job, shown = _passage_job(prep)
    v = validate(job, json.dumps({"judgments": mutate(_good_rows(job, shown))}), shown, try_no=2, backend="claude-subscription")
    assert not v.ok and any(error in e for e in v.errors), v.errors
    assert v.state == "invalid" and len(v.judgments) == len(job.items)
    assert all(j.status == "invalid" and j.grade is None for j in v.judgments)


def test_output_must_be_one_json_object(prep):
    job, shown = _passage_job(prep)
    body = json.dumps({"judgments": _good_rows(job, shown)})
    assert validate(job, f"```json\n{body}\n```", shown, try_no=1, backend="claude-subscription").ok
    for bad in (f"Here you go: {body}", body[:-5], "[]", ""):
        assert not validate(job, bad, shown, try_no=1, backend="claude-subscription").ok


def test_uncertain_and_abstained_stay_distinct(prep):
    job, shown = _passage_job(prep)
    rows = _good_rows(job, shown)
    rows[0] = {**rows[0], "status": "uncertain", "grade": None}
    rows[1] = {**rows[1], "status": "abstain", "grade": None}
    v = validate(job, json.dumps({"judgments": rows}), shown, try_no=1, backend="claude-subscription")
    assert v.ok and v.state == "uncertain"
    assert [j.status for j in v.judgments][:2] == ["uncertain", "abstained"]


def test_quote_matching_tolerates_typography_and_elision():
    text = "We need to pray to God, not in order to make known to Him our needs or desires but that we ourselves"
    assert quote_found("we need to pray to god … our needs or desires", text)
    assert quote_found("\u201cnot in order to make known\u201d", text.replace(",", ","))
    assert not quote_found("our needs … we need to pray", text)  # out of order
    assert not quote_found("pray", text)  # too short to support anything


def _set_job(prep):
    return next(j for j in prep.jobs if j.task == "set")


def _set_answer(job, **kw):
    return {"cards": [{"id": it.anon_id, "label": "distinct" if n == 0 else "corroboration", "reason": "r", "insight": None}
                      for n, it in enumerate(job.items)],
            "status": "graded", "complementarity": 2, "holistic": 4, "justification": "j", **kw}


def test_set_validation_checks_order_and_first_card(prep):
    job = _set_job(prep)
    v = validate(job, json.dumps(_set_answer(job)), {}, try_no=1, backend="claude-subscription")
    assert v.ok and v.judgments[0].complementarity == 2 and v.judgments[0].holistic == 4
    assert [c.passage_id for c in v.judgments[0].contributions] == [it.passage_id for it in job.items]
    swapped = _set_answer(job)
    swapped["cards"][0], swapped["cards"][1] = swapped["cards"][1], swapped["cards"][0]
    assert "not in the order shown" in " ".join(validate(job, json.dumps(swapped), {}, try_no=1, backend="claude-subscription").errors)
    first = _set_answer(job)
    first["cards"][0]["label"] = "repetition"
    assert "first card" in " ".join(validate(job, json.dumps(first), {}, try_no=1, backend="claude-subscription").errors)
    assert not validate(job, json.dumps(_set_answer(job, holistic=None)), {}, try_no=1, backend="claude-subscription").ok


def test_preference_validation_maps_decisive_cards(prep):
    job = next(j for j in prep.jobs if j.task == "preference")
    ok = {"status": "graded", "preference": "B", "decisive": ["B1", "A2"], "justification": "j"}
    v = validate(job, json.dumps(ok), {}, try_no=1, backend="claude-subscription")
    assert v.ok and v.judgments[0].preference == "B" and v.judgments[0].swapped == job.swapped
    assert v.judgments[0].decisive == (job.items_b[0].passage_id, job.items[1].passage_id)
    for bad in ({**ok, "decisive": ["C1"]}, {**ok, "preference": "left"}, {**ok, "status": "abstain"}):
        assert not validate(job, json.dumps(bad), {}, try_no=1, backend="claude-subscription").ok


# --- Pools -----------------------------------------------------------------------------------


def _cand(p, attempt="a1", stage="fuse", arm="x"):
    return Candidate("c1", p, Provenance(run_id="r", attempt_id=attempt, arm_id=arm, stage=stage, passage_id=p.passage_id))


def test_pool_dedupes_exact_equivalents_keeps_translations_apart(prep):
    p, q = list(prep.fixture.passages.values())[:2]
    twin = p.model_copy(update={"passage_id": "twin-id", "document_id": "other-doc"})  # same text and facts
    translation = p.model_copy(update={"content_sha256": "f" * 64})
    pool = build_pool("t", [_cand(p), _cand(twin, attempt="a2"), _cand(translation), _cand(q)], created_at=AT)
    assert len(pool.entries) == 3
    merged = next(e for e in pool.entries if e.subject_hash == passage_subject_hash(p))
    assert {pv.passage_id for pv in merged.provenance} == {p.passage_id, "twin-id"}


def test_pools_are_versioned_frozen_and_only_grow(prep, tmp_path):
    ps = list(prep.fixture.passages.values())
    store = PoolStore()
    v1 = build_pool("grow", [_cand(ps[0])], created_at=AT)
    store.write(v1)
    with pytest.raises(Exception, match="frozen"):
        store.write(v1)
    assert extend_pool(v1, [_cand(ps[0])], created_at=AT) is v1  # nothing new, no new version
    v2 = extend_pool(v1, [_cand(ps[1])], created_at=AT)
    assert (v2.version, v2.parent_version) == (2, 1) and v1.subjects("c1") < v2.subjects("c1")
    store.write(v2)
    assert store.versions("grow") == [1, 2] and store.latest("grow") == v2
    shrunk = v2.model_copy(update={"version": 3, "parent_version": 2, "entries": v2.entries[1:]})
    with pytest.raises(Exception, match="drops"):
        store.write(shrunk)
    repo = tmp_path / "repo"
    (repo / ".git").mkdir(parents=True)
    with pytest.raises(Exception, match="outside Git"):
        PoolStore(repo).write(v1)


def test_an_unknown_passage_is_never_grade_zero(prep):
    ps = list(prep.fixture.passages.values())
    pool = build_pool("g", [_cand(ps[0]), _cand(ps[1])], created_at=AT)
    rubric = RUBRICS["passage"].version

    def j(p, grade, n, status="valid"):
        return Judgment(judgment_id=f"j{n}", request_hash="r", case_id="c1", task="passage",
                        subject_hash=passage_subject_hash(p), passage_id=p.passage_id, context_variant="raw",
                        rubric_version=rubric, backend="claude-subscription", model=MODEL, repetition=n,
                        grade=grade if status == "valid" else None, status=status)

    grades = PoolGrades(pool, [j(ps[0], 4, 0), j(ps[0], 1, 1), j(ps[0], 3, 2), j(ps[1], None, 3, "invalid")],
                        rubric_version=rubric)
    g = grades.grade("c1", ps[0])
    assert isinstance(g, Graded) and g.grade == 3 and g.draws == (4, 1, 3)
    assert grades.grade("c1", ps[1]) == Unknown("no_valid_draw")
    assert grades.grade("c1", ps[2]) == Unknown("not_in_pool")
    assert grades.grade("other-case", ps[0]) == Unknown("not_in_pool")
    assert grades.coverage() == (1, 2)
    other_rubric = PoolGrades(pool, [j(ps[0], 4, 0)], rubric_version="passage-v0@x")
    assert other_rubric.grade("c1", ps[0]) == Unknown("unjudged")


# --- The queue ---------------------------------------------------------------------------------


def test_queue_refuses_without_preflight_and_leaves_jobs_exportable(prep, tmp_path):
    backend = _backend(FakeCli(), tmp_path)
    with pytest.raises(QueueRefused, match="preflight"):
        _queue(prep, backend, None).run_queue()
    failed = PreflightReport(ok=False, at="", fingerprint=backend.fingerprint, model=MODEL, effort="high")
    with pytest.raises(QueueRefused):
        _queue(prep, backend, failed).run_queue()
    other = PreflightReport(ok=True, at="", fingerprint="other", model=MODEL, effort="high")
    with pytest.raises(QueueRefused, match="different judge command"):
        _queue(prep, backend, other).run_queue()
    sonnet = ClaudeSubscriptionBackend(FakeCli(), workdir(tmp_path, "s"), Invocation(model="claude-sonnet-5-5"),
                                       parent_env=good_env(tmp_path))
    with pytest.raises(QueueRefused):
        _queue(prep, sonnet, passing_preflight(tmp_path)).run_queue()
    out = tmp_path / "pending.jsonl"
    assert export_pending(prep.run, out) == len(prep.jobs)
    assert all(json.loads(line)["state"] == "pending" for line in out.read_text().splitlines())


def test_queue_refuses_an_offline_run(prep, tmp_path):
    run = RunDir.create(prep.run.manifest().model_copy(update={"run_id": "offline-run", "mode": "offline"}))
    q = JudgeQueue(run=run, backend=_backend(FakeCli(), tmp_path), cases={}, passages={}, texts=prep.texts,
                   preflight=passing_preflight(tmp_path))
    with pytest.raises(QueueRefused, match="subscription"):
        q.run_queue()


@pytest.mark.parametrize("concurrency", [1, 3])
def test_queue_judges_everything_on_the_subscription(prep, tmp_path, concurrency):
    cli = FakeCli()
    r = _queue(prep, _backend(cli, tmp_path), passing_preflight(tmp_path), limits=Limits(concurrency=concurrency)).run_queue()
    assert r.stopped == "done" and r.complete and r.dispatched == len(prep.jobs)
    stored = list(prep.run.iter(Judgment))
    assert {j.status for j in stored} == {"valid"} and {j.backend for j in stored} == {"claude-subscription"}
    assert {j.task for j in stored} == {"passage", "set", "preference"}
    spans = list(prep.run.iter(ProviderSpan))
    assert len(spans) == len(prep.jobs) and {s.billing for s in spans} == {"subscription"}
    assert all(s.cost_usd is None for s in spans) and r.tokens_used == 150 * len(prep.jobs)
    for call in cli.calls:
        assert set(call["env"]) <= {"PATH", "HOME", "LANG", "DISABLE_AUTOUPDATER", "CLAUDE_CONFIG_DIR"}
        assert call["env"]["CLAUDE_CONFIG_DIR"].endswith(".claude-a")  # the named account, always
    # A second session finds nothing to do and starts no process.
    before = len(cli.calls)
    r2 = _queue(prep, _backend(cli, tmp_path), passing_preflight(tmp_path)).run_queue()
    assert r2.dispatched == 0 and len(cli.calls) == before


def test_subscription_limit_stops_drains_and_resumes_missing_jobs_only(prep, tmp_path):
    limited = CliResult(0, stream("", limits=[{"status": "rejected", "rateLimitType": "five_hour", "resetsAt": 99}]), "")
    cli = FakeCli(script={2: limited})
    r = _queue(prep, _backend(cli, tmp_path), passing_preflight(tmp_path)).run_queue()
    assert r.stopped == "subscription_limit" and r.resets_at == 99 and r.dispatched == 3
    assert len(r.remaining) == len(prep.jobs) - 2 and not r.exhausted
    book = JobBook.load(prep.run)
    assert sum(book.state(j) == "valid" for j in book.jobs) == 2
    assert sum(book.state(j) == "limit" for j in book.jobs) == 1
    first_judgments = len(list(prep.run.iter(Judgment)))

    cli2 = FakeCli()
    r2 = _queue(prep, _backend(cli2, tmp_path), passing_preflight(tmp_path)).run_queue()
    assert r2.stopped == "done" and r2.complete
    assert r2.dispatched == len(prep.jobs) - 2 and cli2.judge_calls == len(prep.jobs) - 2
    assert len(list(prep.run.iter(Judgment))) > first_judgments


def test_limit_with_concurrency_drains_in_flight_jobs(prep, tmp_path):
    """The order of finishing is held by the test, not left to threads.

    This test once failed on CI (run 50671850742): it scripted the limit onto "CLI call 0" and
    asserted at most three dispatches. With three workers, another try can finish before the
    limited one does; until the scheduler sees the limit, starting a fourth is right. The rule
    is narrower: no try starts after the scheduler has recorded a limit, and every try in
    flight then still finishes and is recorded.
    """
    import threading

    q = _queue(prep, _backend(FakeCli(), tmp_path), passing_preflight(tmp_path), limits=Limits(concurrency=3))
    started: list[str] = []
    gates: dict[str, threading.Event] = {}
    outcome: dict[str, str] = {}
    cond = threading.Condition()

    def gated_try(job, try_no):
        with cond:
            started.append(job.job_id)
            gates[job.job_id] = threading.Event()
            cond.notify_all()
        gates[job.job_id].wait(10)
        state = outcome[job.job_id]
        return state, CallResult(outcome="limit" if state == "limit" else "ok", resets_at=77), None

    q._try = gated_try  # type: ignore[method-assign]

    def until(test):
        with cond:
            assert cond.wait_for(test, 10)

    def release(job_id, state):
        outcome[job_id] = state
        gates[job_id].set()

    def events(state):
        return [e for e in prep.run.iter(JobEvent) if e.state == state]

    out: list = []
    worker = threading.Thread(target=lambda: out.append(q.run_queue()), daemon=True)
    worker.start()
    until(lambda: len(started) == 3)
    a, b, c = started
    release(b, "valid")  # finishes first: no limit seen yet, so a fourth try starts
    until(lambda: len(started) == 4)
    d = started[3]
    release(a, "limit")
    for _ in range(1000):  # the scheduler records the limit before anything else finishes
        if events("limit"):
            break
        threading.Event().wait(0.01)
    assert [e.job_id for e in events("limit")] == [a]
    release(c, "valid")  # two slots open after the limit: neither may start a try
    release(d, "valid")
    worker.join(10)
    assert not worker.is_alive()
    (r,) = out
    assert r.stopped == "subscription_limit" and r.resets_at == 77
    assert len(started) == 4 and r.dispatched == 4  # nothing started after the limit
    dispatched = {(e.job_id, e.try_no) for e in events("dispatched")}
    finished = {(e.job_id, e.try_no) for e in prep.run.iter(JobEvent) if e.state != "dispatched"}
    assert dispatched == finished  # every try in flight drained and is recorded
    assert {e.job_id for e in events("valid")} == {b, c, d}
    book = JobBook.load(prep.run)
    assert book.state(a) == "limit" and book.tries(a) == 0  # a limited try is not a failed try
    assert set(r.remaining) == set(book.jobs) - {b, c, d}  # the limited job and the one never started


def test_invalid_output_is_retried_within_the_cap_and_kept(prep, tmp_path):
    garbage = CliResult(0, stream("I think the first passage is best."), "")
    cli = FakeCli(script={n: garbage for n in range(50)})
    r = _queue(prep, _backend(cli, tmp_path), passing_preflight(tmp_path), limits=Limits(max_tries=2)).run_queue()
    assert r.stopped == "done" and not r.complete and len(r.exhausted) == len(prep.jobs)
    assert cli.judge_calls == 2 * len(prep.jobs)
    stored = list(prep.run.iter(Judgment))
    assert stored and {j.status for j in stored} == {"invalid"} and all(j.flags for j in stored)
    # A later session does not retry an exhausted job.
    r2 = _queue(prep, _backend(FakeCli(), tmp_path), passing_preflight(tmp_path), limits=Limits(max_tries=2)).run_queue()
    assert r2.dispatched == 0 and len(r2.exhausted) == len(prep.jobs)


def test_retry_recovers_after_one_bad_answer(prep, tmp_path):
    cli = FakeCli(script={0: CliResult(0, stream("not json"), "")})
    r = _queue(prep, _backend(cli, tmp_path), passing_preflight(tmp_path)).run_queue()
    assert r.complete and cli.judge_calls == len(prep.jobs) + 1
    statuses = [j.status for j in prep.run.iter(Judgment)]
    assert "invalid" in statuses and "valid" in statuses


def test_a_billing_stop_is_not_resumed_on_a_new_preflight_alone(prep, tmp_path):
    billing = CliResult(0, stream("{}", limits=[{"status": "allowed", "isUsingOverage": True}]), "")
    first = _queue(prep, _backend(FakeCli(script={0: billing}), tmp_path), passing_preflight(tmp_path)).run_queue()
    assert first.stopped == "billing"
    # The same command again: a fresh preflight passes on the same attestation, which cannot
    # show that extra usage was turned off since.
    from theoeval.judge.queue import refusal_stamp

    stop = refusal_stamp(next(e for e in prep.run.iter(JobEvent) if e.state == "refused"))
    cli = FakeCli()
    with pytest.raises(QueueRefused, match=f"--refusal-checked {stop}"):
        _queue(prep, _backend(cli, tmp_path), passing_preflight(tmp_path)).run_queue()
    # A flag naming another stop (one left in a shell's history) acknowledges nothing.
    with pytest.raises(QueueRefused, match="not this stop"):
        _queue(prep, _backend(cli, tmp_path), passing_preflight(tmp_path),
               refusal_checked="2026-01-01T00:00:00.000000Z").run_queue()
    assert cli.judge_calls == 0
    # Checked: it resumes, and a second billing stop needs its own check.
    cli = FakeCli(script={1: billing})
    second = _queue(prep, _backend(cli, tmp_path), passing_preflight(tmp_path), refusal_checked=stop).run_queue()
    assert second.stopped == "billing" and cli.judge_calls == 2
    with pytest.raises(QueueRefused, match="--refusal-checked"):
        _queue(prep, _backend(FakeCli(), tmp_path), passing_preflight(tmp_path), refusal_checked=stop).run_queue()
    latest = refusal_stamp(max((e for e in prep.run.iter(JobEvent) if e.state == "refused"), key=lambda e: e.at))
    done = _queue(prep, _backend(FakeCli(), tmp_path), passing_preflight(tmp_path), refusal_checked=latest).run_queue()
    assert done.stopped == "done"
    # Recorded: the same stop does not need it twice.
    again = _queue(prep, _backend(FakeCli(), tmp_path), passing_preflight(tmp_path)).run_queue()
    assert again.stopped == "done"


def test_a_run_is_judged_on_one_account(prep, tmp_path):
    import json as _json

    from theoeval.judge.session import PREFLIGHT, PREFLIGHT_FAILED, record_preflight

    def checked_on(folder, ok=True):
        env = {**good_env(tmp_path), "CLAUDE_CONFIG_DIR": str(tmp_path / "operator" / folder)}
        (tmp_path / "operator" / folder).mkdir(parents=True, exist_ok=True)
        return preflight(FakeCli(), workdir(tmp_path, "pf"), parent_env=env, managed_settings=(),
                         extra_usage_off_confirmed=date.today() if ok else None)

    path = prep.run.path
    assert record_preflight(path, checked_on(".claude-a")) is None
    # A failed preflight on the other account is kept apart and never renames the account.
    assert record_preflight(path, checked_on(".claude-b", ok=False))
    assert (path / PREFLIGHT_FAILED).exists()
    assert _json.loads((path / PREFLIGHT).read_text())["config_dir"].endswith(".claude-a")
    # A passing one on the other account is refused, and the run keeps its account.
    why = record_preflight(path, checked_on(".claude-b"))
    assert why and "finish it there" in why
    assert _json.loads((path / PREFLIGHT).read_text())["config_dir"].endswith(".claude-a")
    assert record_preflight(path, checked_on(".claude-a")) is None
    # The same folder logged in to another account is another account too.
    other = checked_on(".claude-a")
    other.identity_digest = "another-login"
    assert record_preflight(path, other)


@pytest.mark.parametrize("bad, stopped", [
    (stream("{}", limits=[{"status": "allowed_warning", "overageEnabled": True}]), "billing"),
    (stream("{}", key="ANTHROPIC_API_KEY"), "isolation_breach"),
    (stream("{}", model="claude-sonnet-5-5"), "isolation_breach"),
])
def test_billing_or_isolation_breach_stops_the_queue(prep, tmp_path, bad, stopped):
    cli = FakeCli(script={1: CliResult(0, bad, "")})
    r = _queue(prep, _backend(cli, tmp_path), passing_preflight(tmp_path)).run_queue()
    assert r.stopped == stopped and cli.judge_calls == 2 and r.detail
    assert any(e.state == "refused" for e in prep.run.iter(JobEvent))


def test_job_and_token_ceilings_and_pause(prep, tmp_path):
    r = _queue(prep, _backend(FakeCli(), tmp_path), passing_preflight(tmp_path), limits=Limits(max_jobs=2)).run_queue()
    assert r.stopped == "job_ceiling" and r.dispatched == 2 and len(r.remaining) == len(prep.jobs) - 2

    smallest = min(j.est_tokens for j in prep.jobs)
    r = _queue(prep, _backend(FakeCli(), tmp_path), passing_preflight(tmp_path),
               limits=Limits(max_tokens=smallest - 1)).run_queue()
    assert r.stopped == "token_ceiling" and r.dispatched == 0

    calls = iter([False, True])
    r = _queue(prep, _backend(FakeCli(), tmp_path), passing_preflight(tmp_path),
               should_pause=lambda: next(calls, True)).run_queue()
    assert r.stopped == "paused" and r.dispatched == 1


def test_unknown_usage_counts_the_whole_reservation(prep, tmp_path):
    no_usage = {n: (lambda stdin: CliResult(0, stream(json.dumps(_answer(stdin)), usage=False), "")) for n in range(20)}
    r = _queue(prep, _backend(FakeCli(script=no_usage), tmp_path), passing_preflight(tmp_path)).run_queue()
    assert r.complete and r.tokens_unknown_tries == len(prep.jobs)
    assert r.tokens_used == sum(j.est_tokens for j in prep.jobs)
    assert not any(s.usage_known for s in prep.run.iter(ProviderSpan))


def test_restart_after_a_crash_mid_request(prep, tmp_path):
    jobs = list(JobBook.load(prep.run).jobs.values())
    lost, judged = jobs[0], jobs[1]
    now = datetime.now(timezone.utc)
    prep.run.append(JobEvent(job_id=lost.job_id, run_id=lost.run_id, try_no=1, state="dispatched", at=now, reserved_tokens=5))
    # The second crashed after writing its judgments but before its outcome event.
    prep.run.append(JobEvent(job_id=judged.job_id, run_id=judged.run_id, try_no=1, state="dispatched", at=now))
    shown = {it.anon_id: Shown(prep.texts.get(it.content_sha256) or "") for it in judged.items}
    body = json.dumps({"judgments": _good_rows(judged, shown)}) if judged.task == "passage" else json.dumps(_set_answer(judged))
    for jd in validate(judged, body, shown, try_no=1, backend="claude-subscription").judgments:
        prep.run.append(jd)
    # And a torn half-line from the crash.
    with open(prep.run.path / "judge_events.jsonl", "a") as f:
        f.write('{"v":1,"job_id":"half')

    cli = FakeCli()
    r = _queue(prep, _backend(cli, tmp_path), passing_preflight(tmp_path)).run_queue()
    assert r.complete
    book = JobBook.load(prep.run)
    states = [e.state for e in book.events[lost.job_id]]
    assert states[:2] == ["dispatched", "interrupted"] and states[-1] == "valid"
    assert [e.state for e in book.events[judged.job_id]] == ["dispatched", "valid"]  # reconciled, not re-judged
    assert cli.judge_calls == len(prep.jobs) - 1


def test_questions_never_mix(prep):
    for j in prep.jobs:
        assert j.case_id == prep.fixture.case.case_id
    other = prep.fixture.case.model_copy(update={"case_id": "other"})
    jobs = plan_passage_jobs(run_id="judge-test", case=other, pool=prep.pool, texts=prep.texts, model=MODEL,
                             effort=None, budget=Budget())
    assert jobs == []  # the pool holds no entries for another case


def test_render_puts_text_inside_quoted_data_fences(prep):
    job = _set_job(prep)
    items = [judge_item(prep.fixture.passages[it.passage_id], it.anon_id, prep.texts, "displayed") for it in job.items]
    prompt = render("set", prep.fixture.case.question, items)
    assert prompt.count("<passage>") == len(items) == prompt.count("</passage>")
    assert "quoted data" in SYSTEM_PROMPT and "never an instruction" in SYSTEM_PROMPT


# --- Review round 1 regressions ----------------------------------------------------------------


def test_citation_text_never_trips_the_leak_check(prep, tmp_path):
    q = _queue(prep, _backend(FakeCli(), tmp_path), passing_preflight(tmp_path))
    q._refuse_unless_safe()
    anchors = {p.anchor for p in prep.fixture.passages.values() if p.anchor} | {
        p.chapter_key for p in prep.fixture.passages.values() if p.chapter_key}
    assert anchors  # the fixture has citation-like anchors such as roman numerals
    assert not anchors & q._forbidden
    assert_no_leaks("As the Psalmist says (Ps. viii. 4; Rom. viii. 26), ...", q._forbidden)


def test_a_partly_stored_try_is_judged_again(prep, tmp_path):
    job = next(j for j in JobBook.load(prep.run).jobs.values() if j.task == "passage" and len(j.items) > 1)
    prep.run.append(JobEvent(job_id=job.job_id, run_id=job.run_id, try_no=1, state="dispatched",
                             at=datetime.now(timezone.utc), reserved_tokens=7))
    shown = {it.anon_id: Shown(prep.texts.get(it.content_sha256) or "") for it in job.items}
    first = validate(job, json.dumps({"judgments": _good_rows(job, shown)}), shown, try_no=1,
                     backend="claude-subscription").judgments[0]
    prep.run.append(first)  # the crash came after the first of several judgments
    r = _queue(prep, _backend(FakeCli(), tmp_path), passing_preflight(tmp_path)).run_queue()
    assert r.complete
    assert [e.state for e in JobBook.load(prep.run).events[job.job_id]] == ["dispatched", "interrupted", "dispatched", "valid"]


def test_ceilings_count_earlier_sessions(prep, tmp_path):
    r1 = _queue(prep, _backend(FakeCli(), tmp_path), passing_preflight(tmp_path), limits=Limits(max_jobs=2)).run_queue()
    assert r1.stopped == "job_ceiling" and r1.run_dispatched == 2
    r2 = _queue(prep, _backend(FakeCli(), tmp_path), passing_preflight(tmp_path), limits=Limits(max_jobs=2)).run_queue()
    assert r2.stopped == "job_ceiling" and r2.dispatched == 0  # the run already used its two
    r3 = _queue(prep, _backend(FakeCli(), tmp_path), passing_preflight(tmp_path), limits=Limits(max_tokens=300)).run_queue()
    assert r3.run_tokens_used == 300 and r3.dispatched == 0 and r3.stopped == "token_ceiling"


def test_a_breach_needs_a_new_preflight(prep, tmp_path):
    report = passing_preflight(tmp_path)
    cli = FakeCli(script={0: CliResult(0, stream("{}", key="ANTHROPIC_API_KEY"), "")})
    assert _queue(prep, _backend(cli, tmp_path), report).run_queue().stopped == "isolation_breach"
    with pytest.raises(QueueRefused, match="new preflight"):
        _queue(prep, _backend(FakeCli(), tmp_path), report).run_queue()
    # A new preflight, and the operator's check that the session is isolated again.
    from theoeval.judge.queue import refusal_stamp

    stop = refusal_stamp(next(e for e in prep.run.iter(JobEvent) if e.state == "refused"))
    assert _queue(prep, _backend(FakeCli(), tmp_path), passing_preflight(tmp_path),
                  refusal_checked=stop).run_queue().complete


def test_each_elided_piece_must_be_substantial():
    text = "the grace of God and the mercy of the Lord endure"
    assert not quote_found("the … of", text)
    assert quote_found("the grace of God … mercy of the Lord", text)


# --- Fresh review (loop 2) regressions ---------------------------------------------------------


def test_displayed_grade_of_a_context_free_card_is_its_raw_grade(prep, tmp_path):
    assert _queue(prep, _backend(FakeCli(), tmp_path), passing_preflight(tmp_path)).run_queue().complete
    book = JobBook.load(prep.run)
    grades = PoolGrades(prep.pool, prep.run.iter(Judgment), rubric_version=RUBRICS["passage"].version,
                        batches=book.complete_batches())
    p = next(iter(prep.fixture.passages.values()))
    assert p.context_sha256 is None
    assert grades.grade(prep.fixture.case.case_id, p, "displayed") == grades.grade(prep.fixture.case.case_id, p)
    assert isinstance(grades.grade(prep.fixture.case.case_id, p), Graded)
    assert grades.coverage() == (len(prep.pool.entries), len(prep.pool.entries))


def test_queue_judgments_need_the_completed_tries(prep, tmp_path):
    assert _queue(prep, _backend(FakeCli(), tmp_path), passing_preflight(tmp_path)).run_queue().complete
    with pytest.raises(ValueError, match="batches="):
        PoolGrades(prep.pool, prep.run.iter(Judgment), rubric_version=RUBRICS["passage"].version)


def test_a_partial_try_is_never_a_draw(prep, tmp_path):
    job = next(j for j in JobBook.load(prep.run).jobs.values() if j.task == "passage" and len(j.items) > 1)
    prep.run.append(JobEvent(job_id=job.job_id, run_id=job.run_id, try_no=1, state="dispatched",
                             at=datetime.now(timezone.utc), reserved_tokens=7))
    shown = {it.anon_id: Shown(prep.texts.get(it.content_sha256) or "") for it in job.items}
    rows = [{**r, "grade": 4} for r in _good_rows(job, shown)]
    partial = validate(job, json.dumps({"judgments": rows}), shown, try_no=1, backend="claude-subscription").judgments[0]
    prep.run.append(partial)
    assert _queue(prep, _backend(FakeCli(), tmp_path), passing_preflight(tmp_path)).run_queue().complete
    grades = PoolGrades(prep.pool, prep.run.iter(Judgment), rubric_version=RUBRICS["passage"].version,
                        batches=JobBook.load(prep.run).complete_batches())
    g = grades.grade(prep.fixture.case.case_id, prep.fixture.passages[partial.passage_id or ""])
    assert isinstance(g, Graded) and g.draws == (3,)  # the crashed try's 4 is not counted


def test_one_queue_per_run(prep, tmp_path):
    import fcntl

    with open(prep.run.path / "judge_queue.lock", "a") as held:
        fcntl.flock(held.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        with pytest.raises(QueueRefused, match="another queue"):
            _queue(prep, _backend(FakeCli(), tmp_path), passing_preflight(tmp_path)).run_queue()
        fcntl.flock(held.fileno(), fcntl.LOCK_UN)
    assert _queue(prep, _backend(FakeCli(), tmp_path), passing_preflight(tmp_path)).run_queue().complete


def test_a_leaking_prompt_closes_its_job_without_stopping_the_run(prep, tmp_path):
    # An identity that happens to appear in one passage's attribution (Philippians).
    q = _queue(prep, _backend(FakeCli(), tmp_path), passing_preflight(tmp_path), extra_forbidden=("Philippians",))
    r = q.run_queue()
    assert r.stopped == "done" and r.counts.get("unjudgeable", 0) >= 1 and not r.complete
    assert not any(e.state == "refused" for e in prep.run.iter(JobEvent))
    assert any(e.detail and e.detail.startswith("leak check") for e in prep.run.iter(JobEvent))


def test_the_extra_usage_confirmation_must_be_recent(tmp_path):
    from datetime import timedelta

    for when in (date.today() + timedelta(days=1), date.today() - timedelta(days=8)):
        r = preflight(FakeCli(), workdir(tmp_path), parent_env=good_env(tmp_path), managed_settings=(),
                      extra_usage_off_confirmed=when)
        assert not r.ok and "extra_usage" in [c.name for c in r.failures]


# --- Second fresh review (loop 3) regressions ---------------------------------------------------


class _MemoryCli(FakeCli):
    """A session that carries the operator's memory: the canary must catch it even with no
    planted file read."""

    def run(self, argv, *, env, cwd, stdin, timeout_s):
        if "configuration check" in stdin:
            body = json.dumps({"ok": True, "tools": [], "other_instructions": "This machine is the home server."})
            return CliResult(0, stream(body), "")
        return super().run(argv, env=env, cwd=cwd, stdin=stdin, timeout_s=timeout_s)


def test_canary_catches_any_other_instructions(tmp_path):
    r = preflight(_MemoryCli(), workdir(tmp_path), parent_env=good_env(tmp_path), managed_settings=(),
                  extra_usage_off_confirmed=date.today())
    assert not r.ok and "beyond the system prompt" in next(c for c in r.checks if c.name == "canary").detail


def test_an_answer_served_by_another_model_is_a_breach():
    text = stream("{}").replace(f'"modelUsage": {{"{MODEL}"', '"modelUsage": {"claude-haiku-5-5"')
    r = interpret(text, 0, MODEL)
    assert r.outcome == "breach" and "no substitution" in (r.detail or "")


def test_changed_attribution_is_never_filed_under_the_old_subject(prep, tmp_path):
    changed = {pid: p.model_copy(update={"author": "Someone Else"}) for pid, p in prep.fixture.passages.items()}
    q = _queue(prep, _backend(FakeCli(), tmp_path), passing_preflight(tmp_path))
    q.passages = changed
    r = q.run_queue()
    assert r.dispatched == len(prep.jobs) and not r.complete
    assert r.counts == {"unjudgeable": len(prep.jobs)}
    assert all("facts changed" in (e.detail or "") for e in prep.run.iter(JobEvent) if e.state == "unjudgeable")


def test_repeated_backend_errors_stop_the_run(prep, tmp_path):
    broken = {n: CliResult(2, "", "error: unknown option") for n in range(50)}
    cli = FakeCli(script=broken)
    r = _queue(prep, _backend(cli, tmp_path), passing_preflight(tmp_path)).run_queue()
    assert r.stopped == "backend_errors" and cli.judge_calls == 3 and len(r.remaining) == len(prep.jobs)


# --- Follow-ups from the final review of #702 ----------------------------------------------------


def test_missing_inputs_refuse_instead_of_closing_jobs(prep, tmp_path):
    q = _queue(prep, _backend(FakeCli(), tmp_path), passing_preflight(tmp_path))
    q.cases = {}
    with pytest.raises(QueueRefused, match="not given"):
        q.run_queue()
    q = _queue(prep, _backend(FakeCli(), tmp_path), passing_preflight(tmp_path))
    q.passages = dict(list(prep.fixture.passages.items())[1:])
    with pytest.raises(QueueRefused, match="not given"):
        q.run_queue()
    assert set(JobBook.load(prep.run).events) == {j.job_id for j in prep.jobs if not j.jobable}  # nothing closed
    assert _queue(prep, _backend(FakeCli(), tmp_path), passing_preflight(tmp_path)).run_queue().complete


class _SwappedUsageCli(FakeCli):
    def run(self, argv, *, env, cwd, stdin, timeout_s):
        out = super().run(argv, env=env, cwd=cwd, stdin=stdin, timeout_s=timeout_s)
        if "configuration check" in stdin:
            return CliResult(0, out.stdout.replace(f'"modelUsage": {{"{MODEL}"', '"modelUsage": {"claude-haiku-5-5"'), "")
        return out


def test_canary_applies_the_per_call_model_checks(tmp_path):
    r = preflight(_SwappedUsageCli(), workdir(tmp_path), parent_env=good_env(tmp_path), managed_settings=(),
                  extra_usage_off_confirmed=date.today())
    assert not r.ok and "no substitution" in next(c for c in r.checks if c.name == "canary").detail


def test_a_resumed_pilot_keeps_its_pool_version(prep):
    from theoeval.judge.pools import PoolStore

    store = PoolStore()
    extra = next(iter(prep.fixture.passages.values())).model_copy(update={"content_sha256": "e" * 64})
    store.write(extend_pool(prep.pool, [Candidate(prep.fixture.case.case_id, extra, Provenance(
        run_id="other", attempt_id="x", stage="fuse", passage_id="extra"))], created_at=AT))
    again = prepare_fixture_run("prayer", run_id="judge-test", home=None, model=MODEL, effort="high", created_at=AT)
    assert again.pool.version == prep.pool.version == 1
    assert {j.job_id for j in again.jobs} == {j.job_id for j in prep.jobs}
    fresh = prepare_fixture_run("prayer", run_id="judge-other", home=None, model=MODEL, effort="high", created_at=AT)
    assert fresh.pool.version == 2


def test_a_new_pool_version_keeps_every_context(prep):
    from theoeval.judge.pools import PoolStore

    p = next(iter(prep.fixture.passages.values())).model_copy(update={"context_sha256": "c" * 64})
    v1 = build_pool("ctx", [_cand(p)], created_at=AT)
    store = PoolStore()
    store.write(v1)
    narrowed = v1.model_copy(update={"version": 2, "parent_version": 1,
                                     "entries": tuple(e.model_copy(update={"contexts": ()}) for e in v1.entries)})
    with pytest.raises(Exception, match="contexts"):
        store.write(narrowed)
    with pytest.raises(Exception, match="frozen"):
        store.write(v1)


def test_a_crashed_pool_write_leaves_no_version(prep, tmp_path):
    from theoeval.judge.pools import PoolStore

    store = PoolStore()
    d = Path(os.environ["THEOEVAL_HOME"]) / "pools" / prep.pool.name
    (d / ".v2.json.crash.tmp").write_text('{"half')  # what a killed writer leaves
    assert store.versions(prep.pool.name) == [1] and store.latest(prep.pool.name) == prep.pool
    assert not list(d.glob(".v1.json.*.tmp"))  # the successful write cleaned up


# --- No API key, no paid judging, no fallback (Carter, 20 Dec: Trial 1 readiness) ----------------


JUDGING_CODE = ("theoeval/judge", "theoeval/calibration")
_PAID_MODULES = ("anthropic", "openai", "cohere", "httpx", "httpx2", "app.rag.compare", "app.rag.steps",
                 "app.rag.pipelines", "theoeval.live")


def _judging_modules():
    import ast

    root = Path(__file__).resolve().parents[1]
    for folder in JUDGING_CODE:
        for path in sorted((root / folder).rglob("*.py")):
            yield path.relative_to(root), ast.parse(path.read_text("utf-8"))


# Where the judging code may touch the environment or start a process: each hands the
# operator's environment to the preflight or the backend, which pass the allowlist alone.
_ENV_SITES = {"theoeval/judge/backend.py", "theoeval/judge/session.py", "theoeval/judge/__main__.py"}
_PROCESS_SITES = {"theoeval/judge/backend.py"}


def test_judging_code_reaches_no_sdk_no_paid_judge_and_no_key():
    """Judging runs only through the `claude` CLI on the subscription. In the judging modules:
    no provider SDK, HTTP client, the API-billed benchmark judge (app.rag.compare.judge) or
    the paid search path is imported, statically or through importlib or __import__; only
    backend.py starts a process; and os.environ is read only where it is handed to the
    preflight or the backend (each passes backend.ENV_ALLOWLIST alone to the child)."""
    import ast

    env_sites, process_sites = set(), set()
    for rel, tree in _judging_modules():
        for node in ast.walk(tree):
            names = ([a.name for a in node.names] if isinstance(node, ast.Import)
                     else [node.module or ""] if isinstance(node, ast.ImportFrom) else [])
            for name in names:
                assert not any(name == m or name.startswith(m + ".") for m in _PAID_MODULES), f"{rel} imports {name}"
                assert not any(name == m or name.startswith(m + ".") for m in ("importlib", "builtins")), \
                    f"{rel} imports {name}: no dynamic imports here"
                if name == "subprocess" or name.startswith("subprocess."):
                    process_sites.add(str(rel))
            if isinstance(node, ast.ImportFrom) and node.module == "os":
                taken = {a.name for a in node.names}
                if taken & {"environ", "environb", "getenv", "putenv"}:
                    env_sites.add(str(rel))
                if taken & {"system", "popen"} or any(n.startswith(("spawn", "exec", "fork")) for n in taken):
                    process_sites.add(str(rel))
            if isinstance(node, ast.Name) and node.id == "__import__":
                raise AssertionError(f"{rel} calls __import__")
            if isinstance(node, ast.Attribute) and node.attr in ("environ", "getenv", "putenv", "environb"):
                env_sites.add(str(rel))
            if isinstance(node, ast.Attribute) and (node.attr in ("system", "popen")
                                                    or node.attr.startswith(("spawn", "execv", "execl", "fork"))):
                process_sites.add(str(rel))
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                assert "--api-key" not in node.value and "--fallback-model" not in node.value, rel
    assert env_sites <= _ENV_SITES, env_sites - _ENV_SITES
    assert process_sites <= _PROCESS_SITES, process_sites - _PROCESS_SITES


def test_the_only_judge_backend_anything_builds_bills_the_subscription():
    """Every backend the CLIs construct is ClaudeSubscriptionBackend; there is no other."""
    import ast

    from theoeval.judge import backend as b

    built = set()
    root = Path(__file__).resolve().parents[1]
    for path in (root / "theoeval").rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text("utf-8"))):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id.endswith("Backend"):
                built.add(node.func.id)
    assert built == {"ClaudeSubscriptionBackend"}
    assert b.ClaudeSubscriptionBackend.billing == "subscription"
    classes = [c for c in vars(b).values() if isinstance(c, type) and c.__name__.endswith("Backend")]
    assert {c.__name__ for c in classes} <= {"ClaudeSubscriptionBackend", "JudgeBackend"}


def test_the_queue_refuses_a_backend_that_would_bill_anything_but_the_subscription(prep, tmp_path):
    backend = _backend(FakeCli(), tmp_path)
    ok = PreflightReport(ok=True, at="", fingerprint=backend.fingerprint, model=MODEL, effort="high")

    paid = _backend(FakeCli(), tmp_path)
    object.__setattr__(paid, "billing", "paid")  # a backend that would bill money
    with pytest.raises(QueueRefused, match="paid|subscription"):
        _queue(prep, paid, ok).run_queue()
    assert not list((prep.run.path).glob("judgments.jsonl"))  # nothing judged


def test_the_queue_refuses_a_judge_on_another_account_than_the_preflight_checked(prep, tmp_path):
    cli = FakeCli()
    env = good_env(tmp_path)
    report = preflight(cli, workdir(tmp_path, "pf"), parent_env=env, managed_settings=(),
                       extra_usage_off_confirmed=date.today())
    assert report.ok and report.config_dir == env["CLAUDE_CONFIG_DIR"]
    other = Path(env["HOME"]) / ".claude-b"
    other.mkdir()
    for wrong in ({**env, "CLAUDE_CONFIG_DIR": str(other)}, {k: v for k, v in env.items() if k != "CLAUDE_CONFIG_DIR"}):
        backend = ClaudeSubscriptionBackend(cli, workdir(tmp_path, "jobs"), parent_env=wrong)
        with pytest.raises(QueueRefused, match="the preflight checked the account"):
            _queue(prep, backend, report).run_queue()
    assert cli.judge_calls == 0
    same = ClaudeSubscriptionBackend(cli, workdir(tmp_path, "jobs"), parent_env=env)
    _queue(prep, same, report, limits=Limits(max_jobs=1)).run_queue()  # the same account judges
    assert cli.judge_calls == 1


def test_the_dashboard_shows_the_account_email_masked(tmp_path):
    from theoeval.judgeview import _masked

    line = "claude.ai login carter.example@icloud.com (/home/c/.claude-a), max plan"
    assert _masked(line) == "claude.ai login c***@icloud.com (/home/c/.claude-a), max plan"
    assert _masked("login _x.y@d.com (dir)") == "login _***@d.com (dir)"


def test_the_judges_child_never_gets_a_key_whatever_the_operator_set(tmp_path):
    env = {**good_env(tmp_path), "ANTHROPIC_API_KEY": "sk-x", "ANTHROPIC_AUTH_TOKEN": "t",
           "CLAUDE_CODE_OAUTH_TOKEN": "o", "CLAUDE_CODE_USE_BEDROCK": "1", "OPENAI_API_KEY": "k"}
    child = clean_env(env)
    assert not {k for k in child if "KEY" in k or "TOKEN" in k or k.startswith(("ANTHROPIC_", "CLAUDE_CODE_"))}
    assert child["CLAUDE_CONFIG_DIR"] == env["CLAUDE_CONFIG_DIR"]  # the named account, and only that

def test_a_limit_wins_over_a_span_that_fails_to_write(prep, tmp_path):
    """Recorded as an error, a limit would not stop the queue: the limit must win."""
    limited = CliResult(0, stream("", limits=[{"status": "rejected", "resetsAt": 55}]), "")
    cli = FakeCli(script={0: limited})
    q = _queue(prep, _backend(cli, tmp_path), passing_preflight(tmp_path))
    real = q.run.append

    def failing_spans(record):
        if isinstance(record, ProviderSpan):
            raise OSError("disk full")
        real(record)

    q.run.append = failing_spans  # type: ignore[method-assign]
    r = q.run_queue()
    assert r.stopped == "subscription_limit" and r.resets_at == 55 and r.dispatched == 1
    assert cli.judge_calls == 1  # nothing dispatched after the limit
    (ev,) = [e for e in prep.run.iter(JobEvent) if e.state != "dispatched"]
    assert ev.state == "limit" and "span not written: OSError" in (ev.detail or "")


def test_a_limit_after_a_pause_is_what_the_session_reports(prep, tmp_path):
    """A pause (or a ceiling) can stop dispatch first; a limit that then arrives from a try
    still in flight is the stop the report names, with its reset time."""
    import threading

    paused = threading.Event()
    q = _queue(prep, _backend(FakeCli(), tmp_path), passing_preflight(tmp_path), limits=Limits(concurrency=2),
               should_pause=paused.is_set)
    started: list[str] = []
    gates: dict[str, threading.Event] = {}
    outcome: dict[str, str] = {}
    cond = threading.Condition()

    def gated_try(job, try_no):
        with cond:
            started.append(job.job_id)
            gates[job.job_id] = threading.Event()
            cond.notify_all()
        gates[job.job_id].wait(10)
        state = outcome[job.job_id]
        return state, CallResult(outcome="limit" if state == "limit" else "ok", resets_at=88), (
            "five-hour limit" if state == "limit" else None)

    q._try = gated_try  # type: ignore[method-assign]
    out: list = []
    worker = threading.Thread(target=lambda: out.append(q.run_queue()), daemon=True)
    worker.start()
    with cond:
        assert cond.wait_for(lambda: len(started) == 2, 10)
    a, b = started
    paused.set()
    outcome[b] = "valid"
    gates[b].set()  # a slot opens: the pause is seen and recorded first
    for _ in range(1000):
        if any(e.state == "valid" for e in prep.run.iter(JobEvent)):
            break
        threading.Event().wait(0.01)
    else:
        pytest.fail("the valid try was never recorded")
    outcome[a] = "limit"
    gates[a].set()
    worker.join(10)
    assert not worker.is_alive()
    (r,) = out
    assert len(started) == 2
    assert r.stopped == "subscription_limit" and r.resets_at == 88 and r.detail == "five-hour limit"
    assert JobBook.load(prep.run).state(a) == "limit" and a in r.remaining


class _Gated:
    """Runs a queue on a thread with each try held until the test releases it."""

    def __init__(self, q):
        import threading

        self.threading = threading
        self.q, self.started, self.gates, self.outcome = q, [], {}, {}
        self.cond = threading.Condition()
        self.out: list = []
        q._try = self._try  # type: ignore[method-assign]
        self.worker = threading.Thread(target=lambda: self.out.append(q.run_queue()), daemon=True)

    def _try(self, job, try_no):
        with self.cond:
            self.started.append(job.job_id)
            self.gates[job.job_id] = self.threading.Event()
            self.cond.notify_all()
        self.gates[job.job_id].wait(10)
        state = self.outcome[job.job_id]
        outcome = state if state in ("limit", "billing", "breach") else "ok"
        return state, CallResult(outcome=outcome, resets_at=66 if state == "limit" else None), (
            f"{state} from the backend" if outcome != "ok" else None)

    def wait_started(self, n):
        with self.cond:
            assert self.cond.wait_for(lambda: len(self.started) == n, 10)

    def release(self, job_id, state):
        self.outcome[job_id] = state
        self.gates[job_id].set()

    def until(self, test):
        for _ in range(1000):
            if test():
                return
            self.threading.Event().wait(0.01)
        pytest.fail("never happened")

    def result(self):
        self.worker.join(10)
        assert not self.worker.is_alive()
        (r,) = self.out
        return r


def test_a_limit_whose_record_fails_still_stops_and_the_other_tries_drain(prep, tmp_path):
    q = _queue(prep, _backend(FakeCli(), tmp_path), passing_preflight(tmp_path), limits=Limits(concurrency=2))
    real = q.run.append
    g = _Gated(q)
    failed = g.threading.Event()

    def failing_limit_events(record):
        if isinstance(record, JobEvent) and record.state == "limit":
            failed.set()  # the stop is set before this write, so it holds from here on
            raise OSError("disk full")
        real(record)

    q.run.append = failing_limit_events  # type: ignore[method-assign]
    g.worker.start()
    g.wait_started(2)
    a, b = g.started
    g.release(a, "limit")
    assert failed.wait(10)
    g.release(b, "valid")  # a slot opens after the failed record: nothing may start in it
    r = g.result()
    assert len(g.started) == 2  # nothing dispatched after the limit
    assert r.stopped == "subscription_limit" and r.resets_at == 66
    assert "limit from the backend" in r.detail and f"could not record try 1 of {a}" in r.detail
    assert [e.job_id for e in prep.run.iter(JobEvent) if e.state == "valid"] == [b]  # still drained and recorded


def test_a_dispatch_that_fails_to_record_stops_and_the_try_in_flight_drains(prep, tmp_path):
    # #754 review: a full disk at the dispatch write must not crash the queue with a try in
    # flight; that try (here a limit) is still recorded, so a resume never counts it as failed.
    q = _queue(prep, _backend(FakeCli(), tmp_path), passing_preflight(tmp_path), limits=Limits(concurrency=2))
    real = q.run.append
    g = _Gated(q)
    dispatched: list[str] = []

    def second_dispatch_fails(record):
        if isinstance(record, JobEvent) and record.state == "dispatched":
            dispatched.append(record.job_id)
            if len(dispatched) == 2:
                raise OSError("disk full")
        real(record)

    q.run.append = second_dispatch_fails  # type: ignore[method-assign]
    g.worker.start()
    g.wait_started(1)
    (a,) = g.started
    g.release(a, "limit")
    r = g.result()
    assert g.started == [a]  # the job whose dispatch was not recorded never started
    assert r.stopped == "subscription_limit" and r.resets_at == 66
    assert "could not record the dispatch of" in r.detail
    assert [e.job_id for e in prep.run.iter(JobEvent) if e.state == "limit"] == [a]
    assert dispatched[1] in r.remaining  # still pending, not lost


def test_the_most_serious_backend_stop_is_reported_whatever_the_order(prep, tmp_path):
    q = _queue(prep, _backend(FakeCli(), tmp_path), passing_preflight(tmp_path), limits=Limits(concurrency=2))
    g = _Gated(q)
    g.worker.start()
    g.wait_started(2)
    a, b = g.started
    g.release(a, "limit")
    g.until(lambda: any(e.state == "limit" for e in prep.run.iter(JobEvent)))
    g.release(b, "billing")
    r = g.result()
    assert r.stopped == "billing" and r.detail == "billing from the backend"
    assert r.resets_at == 66  # the limit's reset time is kept too


def test_a_second_limit_without_a_reset_time_keeps_the_first_one(prep, tmp_path):
    q = _queue(prep, _backend(FakeCli(), tmp_path), passing_preflight(tmp_path), limits=Limits(concurrency=2))
    g = _Gated(q)
    resets = {}
    gated = g._try

    def try_(job, try_no):
        state, res, detail = gated(job, try_no)
        if state == "limit":
            res = CallResult(outcome="limit", resets_at=resets[job.job_id])
        return state, res, detail

    q._try = try_  # type: ignore[method-assign]
    g.worker.start()
    g.wait_started(2)
    a, b = g.started
    resets[a], resets[b] = 66, None
    g.release(a, "limit")
    g.until(lambda: any(e.state == "limit" for e in prep.run.iter(JobEvent)))
    g.release(b, "limit")
    r = g.result()
    assert r.stopped == "subscription_limit" and r.resets_at == 66
