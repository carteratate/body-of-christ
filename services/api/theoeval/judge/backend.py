"""The Claude Code subscription judge, behind a port so tests never run the real CLI.

The only process this module ever starts is the one :func:`judge_argv` describes, through a
:class:`CliPort`. :class:`SubprocessPort` is the real one; tests pass fakes. The exact
command, run in a fresh empty directory outside Git with an allowlisted environment
(:func:`clean_env`), the prompt on stdin:

    env -i PATH=... HOME=... [USER LANG LC_ALL LC_CTYPE TERM TMPDIR CLAUDE_CONFIG_DIR]=... \\
        DISABLE_AUTOUPDATER=1 \\
    claude -p --output-format stream-json --verbose \\
        --model claude-opus-5-6 --effort high \\
        --safe-mode --tools "" --strict-mcp-config --disable-slash-commands \\
        --no-session-persistence --permission-mode dontAsk --permission-prompts none \\
        --system-prompt "<rubrics.SYSTEM_PROMPT>"

- ``--safe-mode`` turns off CLAUDE.md, skills, plugins, hooks, MCP servers and custom agents,
  while auth works normally; ``--bare`` is not used because it refuses the subscription login.
- ``--tools ""`` removes every built-in tool; ``--strict-mcp-config`` with no ``--mcp-config``
  loads no MCP server; ``--no-session-persistence`` keeps no history.
- ``--system-prompt`` replaces the default prompt, so no repo or memory section is sent.
  Claude Code still adds a few lines of its own (the login's email, the workdir and machine,
  the model, the date); ``cli_context.py`` lists them and the canary accepts nothing else.

Every run's ``system/init`` event is checked before its answer is used: no tools, no MCP
servers, ``apiKeySource`` "none" (the subscription login, not a key) and the requested model.
Anything else is an isolation breach and stops the queue. ``rate_limit_event`` drives the
limit handling: a rejection is a subscription limit (stop scheduling, never buy), and any
sign that usage credits or overage are on or in use is a billing breach. The CLI sends the
event only when the limit status changes, so most calls carry none; one in a shape these
checks do not know (no ``status`` of ``allowed``, ``allowed_warning`` or ``rejected``) is
also a billing stop, since it cannot show that paid usage is off.
"""

from __future__ import annotations

import json
import os
import subprocess
import time
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal, Protocol

from theoeval.judge.rubrics import SYSTEM_PROMPT

DEFAULT_MODEL = "claude-opus-5-6"
DEFAULT_EFFORT = "high"

# Passed through from the operator's environment when set; nothing else is. CLAUDE_CONFIG_DIR
# says which local login to use (this machine has two).
ENV_ALLOWLIST = ("PATH", "HOME", "USER", "LANG", "LC_ALL", "LC_CTYPE", "TERM", "TMPDIR", "CLAUDE_CONFIG_DIR")
ENV_FIXED = {"DISABLE_AUTOUPDATER": "1"}

# Variables that would move Claude Code off the subscription or change what it calls. They
# are never passed (the environment is built from the allowlist), and the preflight reports
# any it finds in the operator's environment by name.
BILLING_ENV_PREFIXES = ("ANTHROPIC_", "CLAUDE_CODE_USE_", "AWS_", "GOOGLE_", "VERTEX", "CLOUD_ML_", "OPENAI_", "AZURE_")
BILLING_ENV_NAMES = ("CLAUDE_CODE_OAUTH_TOKEN", "CLAUDE_CODE_API_KEY_HELPER_TTL_MS", "HTTPS_PROXY", "HTTP_PROXY")


def is_billing_var(name: str) -> bool:
    return name.startswith(BILLING_ENV_PREFIXES) or name in BILLING_ENV_NAMES


def clean_env(parent: Mapping[str, str]) -> dict[str, str]:
    env = {k: parent[k] for k in ENV_ALLOWLIST if k in parent}
    env.update(ENV_FIXED)
    assert not any(is_billing_var(k) for k in env)
    return env


@dataclass(frozen=True)
class Invocation:
    claude_bin: str = "claude"
    model: str = DEFAULT_MODEL
    effort: str | None = DEFAULT_EFFORT
    timeout_s: float = 600.0

    @property
    def fingerprint(self) -> str:
        from theoeval.hashing import sha256

        return sha256(json.dumps([judge_argv(self, "<system>"), sorted(ENV_ALLOWLIST), ENV_FIXED]))[:16]


def judge_argv(inv: Invocation, system_prompt: str = SYSTEM_PROMPT) -> list[str]:
    argv = [
        inv.claude_bin, "-p", "--output-format", "stream-json", "--verbose",
        "--model", inv.model,
    ]
    if inv.effort:
        argv += ["--effort", inv.effort]
    argv += [
        "--safe-mode", "--tools", "", "--strict-mcp-config", "--disable-slash-commands",
        "--no-session-persistence", "--permission-mode", "dontAsk", "--permission-prompts", "none",
        "--system-prompt", system_prompt,
    ]
    return argv


# --- The port -------------------------------------------------------------------------


@dataclass(frozen=True)
class CliResult:
    returncode: int
    stdout: str
    stderr: str
    duration_ns: int = 0


class CliPort(Protocol):
    def run(
        self, argv: Sequence[str], *, env: Mapping[str, str], cwd: Path, stdin: str, timeout_s: float,
    ) -> CliResult: ...


class SubprocessPort:
    """The real port. Starts the CLI with exactly the given environment and directory."""

    def run(self, argv, *, env, cwd, stdin, timeout_s) -> CliResult:  # pragma: no cover - never run in tests
        t0 = time.monotonic_ns()
        try:
            p = subprocess.run(
                # Decoded as UTF-8 whatever the parent's locale: an undecodable byte must not lose
                # a limit or billing signal in the rest of the output.
                list(argv), input=stdin, capture_output=True, text=True, encoding="utf-8", errors="replace",
                env=dict(env), cwd=cwd,
                timeout=timeout_s, check=False,
            )
        except subprocess.TimeoutExpired as e:
            return CliResult(124, (e.stdout or b"").decode() if isinstance(e.stdout, bytes) else (e.stdout or ""),
                             "timeout", time.monotonic_ns() - t0)
        return CliResult(p.returncode, p.stdout, p.stderr, time.monotonic_ns() - t0)


# --- One judge call -------------------------------------------------------------------

Outcome = Literal["ok", "limit", "error", "breach", "billing"]


@dataclass
class CallResult:
    outcome: Outcome
    text: str | None = None
    detail: str | None = None
    usage: dict[str, float] = field(default_factory=dict)
    usage_known: bool = False
    resolved_model: str | None = None
    duration_ns: int = 0
    resets_at: int | None = None


_USAGE_KEYS = ("input_tokens", "output_tokens", "cache_creation_input_tokens", "cache_read_input_tokens")


def parse_stream(stdout: str) -> tuple[dict[str, Any] | None, list[dict[str, Any]], dict[str, Any] | None]:
    """(init event, rate-limit infos, result event) from stream-json output."""
    init, limits, result = None, [], None
    for line in stdout.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            ev = json.loads(line)
        except json.JSONDecodeError:
            continue
        if not isinstance(ev, dict):
            continue
        if ev.get("type") == "system" and ev.get("subtype") == "init":
            init = ev
        elif ev.get("type") == "rate_limit_event" and isinstance(ev.get("rate_limit_info"), dict):
            limits.append(ev["rate_limit_info"])
        elif ev.get("type") == "result":
            result = ev
    return init, limits, result


def check_init(init: dict[str, Any] | None, model: str) -> str | None:
    """Why this session is not the isolated subscription session asked for, or None."""
    if init is None:
        return "no init event: cannot confirm the session's tools, MCP servers or login"
    if init.get("tools"):
        return f"the session has {len(init['tools'])} tools; a judge has none"
    if init.get("mcp_servers"):
        return f"the session has {len(init['mcp_servers'])} MCP servers; a judge has none"
    if init.get("apiKeySource") != "none":
        return f"apiKeySource is {init.get('apiKeySource')!r}: the session is not on the subscription login"
    if init.get("model") != model:
        return f"the session resolved model {init.get('model')!r}, not {model!r}; no substitution"
    return None


_LIMIT_STATUSES = ("allowed", "allowed_warning", "rejected")


def check_limits(infos: list[dict[str, Any]]) -> tuple[Outcome | None, str | None, int | None]:
    """A billing breach, a subscription limit, or nothing, from the rate-limit events."""
    for info in infos:
        if info.get("status") not in _LIMIT_STATUSES:
            return ("billing", f"a rate-limit event in a shape these checks do not know (status "
                    f"{info.get('status')!r}): cannot tell whether paid usage is off", None)
    for info in infos:
        if info.get("isUsingOverage") or info.get("overageEnabled"):
            return "billing", "usage credits or overage are on for this account; judging never spends them", None
        if info.get("overageStatus") in ("allowed", "allowed_warning"):
            return "billing", "overage is available to this session; judging would spill into paid usage", None
    for info in infos:
        if info.get("status") == "rejected" or info.get("errorCode") == "credits_required":
            return "limit", f"subscription limit reached ({info.get('rateLimitType') or 'unknown window'})", info.get("resetsAt")
    return None, None, None


_LIMIT_TEXT = ("usage limit", "rate limit", "rate_limit_error", "limit reached", "hit your limit", "credits_required",
               "out of extra usage")


def _says_limit(text: str) -> bool:
    low = text.lower()
    return any(s in low for s in _LIMIT_TEXT)


def interpret(stdout: str, returncode: int, model: str, duration_ns: int = 0, stderr: str = "") -> CallResult:
    """What one CLI call came to. A limit the CLI reports only as text (in the result, on
    stdout with no result event, or on stderr) is a limit, not an error: it stops the queue."""
    init, limits, result = parse_stream(stdout)
    breach = check_init(init, model)
    if init is not None and breach:
        return CallResult("breach", detail=breach, duration_ns=duration_ns)
    outcome, detail, resets = check_limits(limits)
    usage: dict[str, float] = {}
    known = False
    resolved = None
    if result is not None:
        u = result.get("usage")
        if isinstance(u, dict) and any(k in u for k in _USAGE_KEYS):
            usage = {k: float(u[k]) for k in _USAGE_KEYS if isinstance(u.get(k), (int, float))}
            known = True
        mu = result.get("modelUsage")
        if isinstance(mu, dict) and mu and model not in mu:
            return CallResult("breach", detail=f"the answer was served by {sorted(mu)}, not {model!r}; no substitution",
                              duration_ns=duration_ns)
        if isinstance(mu, dict):
            for name, row in mu.items():
                if isinstance(row, dict) and row.get("provider") not in (None, "firstParty"):
                    return CallResult("breach", detail=f"model usage served by {row.get('provider')!r}", duration_ns=duration_ns)
                if resolved is None or name == model:
                    resolved = name
    if outcome == "billing":
        return CallResult("billing", detail=detail, usage=usage, usage_known=known, duration_ns=duration_ns)
    if outcome == "limit":
        return CallResult("limit", detail=detail, usage=usage, usage_known=known, duration_ns=duration_ns, resets_at=resets)
    if result is None:
        if _says_limit(stdout) or _says_limit(stderr):
            return CallResult("limit", detail="subscription limit reported outside a result event", duration_ns=duration_ns)
        return CallResult("error", detail=f"no result event (exit {returncode})", duration_ns=duration_ns)
    text = result.get("result") if isinstance(result.get("result"), str) else None
    if result.get("is_error") or result.get("subtype") != "success":
        said = (text or "") + " " + " ".join(str(e) for e in result.get("errors") or []) + " " + stderr
        if _says_limit(said) or result.get("api_error_status") == 429:
            return CallResult("limit", detail="subscription limit reported in the result", usage=usage,
                              usage_known=known, duration_ns=duration_ns)
        return CallResult("error", detail=f"result {result.get('subtype')!r}", usage=usage, usage_known=known,
                          duration_ns=duration_ns)
    if breach:  # a successful answer with no init event: refuse to use it
        return CallResult("breach", detail=breach, duration_ns=duration_ns)
    return CallResult("ok", text=text or "", usage=usage, usage_known=known, resolved_model=resolved or model,
                      duration_ns=duration_ns)


class JudgeBackend(Protocol):
    @property
    def name(self) -> str: ...
    @property
    def billing(self) -> Literal["subscription"]: ...
    @property
    def model(self) -> str: ...
    @property
    def effort(self) -> str | None: ...
    @property
    def fingerprint(self) -> str: ...

    def call(self, prompt: str) -> CallResult: ...


@dataclass
class ClaudeSubscriptionBackend:
    """Runs one judge request per fresh session, through ``port``, in ``workdir``."""

    port: CliPort
    workdir: Path
    invocation: Invocation = field(default_factory=Invocation)
    parent_env: Mapping[str, str] = field(default_factory=lambda: dict(os.environ))
    name: str = "claude-subscription"
    billing: Literal["subscription"] = "subscription"

    @property
    def model(self) -> str:
        return self.invocation.model

    @property
    def effort(self) -> str | None:
        return self.invocation.effort

    @property
    def fingerprint(self) -> str:
        return self.invocation.fingerprint

    def call(self, prompt: str) -> CallResult:
        r = self.port.run(
            judge_argv(self.invocation), env=clean_env(self.parent_env), cwd=self.workdir, stdin=prompt,
            timeout_s=self.invocation.timeout_s,
        )
        return interpret(r.stdout, r.returncode, self.invocation.model, r.duration_ns, r.stderr)
