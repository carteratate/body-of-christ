"""One hunt per question: Claude Opus on the subscription, in an empty folder, with the library's tools and nothing else."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import threading
import time
from collections.abc import Callable, Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any

from theoeval.artifacts import ArtifactError, atomic_write_text
from theoeval.judge.backend import DEFAULT_MODEL, check_limits, clean_env, parse_stream
from theoeval.judge.preflight import ATTESTATION_MAX_AGE
from theoeval.more_ways import STRAIGHT, reach
from theoeval.never_find import embedders, library
from theoeval.never_find.desk import TOOLS, Desk, shown_text
from theoeval.never_find.prompts import HUNT
from theoeval.never_find.server import ALLOWANCE, API
from theoeval.policy import PolicyRefused
from theoeval.suites.partitions import refuse_holdout

SERVER = "library"
EFFORT = "high"             # the judge's
AT_ONCE = 2                 # Carter: at most two agents
TOKENS_A_HUNT = 3_000_000   # a safety stop, every kind of token counted, re-read ones too
SECONDS_A_HUNT = 3 * 3600
SYSTEM = "You are a careful researcher in a library of Catholic texts. Use the library's tools; nothing else is available."
ALLOWED = tuple(f"mcp__{SERVER}__{t['name']}" for t in TOOLS)
KINDS = ("input_tokens", "output_tokens", "cache_creation_input_tokens", "cache_read_input_tokens")


def argv(folder: Path, effort: str = EFFORT) -> list[str]:
    server = {"mcpServers": {SERVER: {"type": "stdio", "command": sys.executable, "args": ["-m", "theoeval.never_find.server", str(folder)], "env": {"PYTHONPATH": str(API)}}}}
    return ["claude", "-p", "--output-format", "stream-json", "--verbose", "--model", DEFAULT_MODEL, "--effort", effort, "--tools", "", "--setting-sources", "",
            "--strict-mcp-config", "--mcp-config", json.dumps(server), "--allowedTools", ",".join(ALLOWED), "--disable-slash-commands", "--no-session-persistence",
            "--permission-mode", "dontAsk", "--permission-prompts", "none", "--system-prompt", SYSTEM]


def breach(init: Mapping[str, Any]) -> str | None:
    """Why this is not the isolated session asked for, or None."""
    if extra := set(init.get("tools") or []) - set(ALLOWED):
        return f"the session has other tools: {sorted(extra)}"
    if [s.get("name") for s in init.get("mcp_servers") or []] != [SERVER]:
        return f"the session's tool servers are {init.get('mcp_servers')}"
    if init.get("apiKeySource") != "none":
        return "the session is not on the subscription login"
    if init.get("model") != DEFAULT_MODEL:
        return f"the session runs {init.get('model')!r}, not {DEFAULT_MODEL}"
    return None


def folder_of(key: str, home: Path | None = None) -> Path:
    return library.folder(home).parent / "hunts" / key


def finds(key: str, home: Path | None = None) -> list[dict[str, str]] | None:
    """A finished hunt's finds; None when it has not finished."""
    folder = folder_of(key, home)
    if not (folder / "done.json").exists():
        return None
    path = folder / "finds.json"
    return json.loads(path.read_text("utf-8")) if path.exists() else []


def prepare(key: str, authorized_by: str, home: Path | None = None) -> tuple[Path, str]:
    """The folder of one hunt, and the prompt with the question and what the site showed."""
    refuse_holdout([key])
    today = reach.saved(STRAIGHT, key, True, home)
    if today is None:
        raise ArtifactError(f"{key}: the site's own search is not saved")
    at = {r["id"]: n for n, r in enumerate(library.passages(home))}
    if gone := [c["reference"] for c in today["shown"] if c["chunk_id"] not in at]:
        raise ArtifactError(f"{key}: no longer in the library: {gone}")
    ids = [c["chunk_id"] for c in today["shown"]]
    folder = folder_of(key, home)
    if folder.exists():  # an unfinished hunt starts over; what it did is kept beside it
        folder.rename(folder.with_name(f"{key}.stopped-{time.time_ns()}"))
    folder.mkdir(parents=True)
    atomic_write_text(folder / "hunt.json", json.dumps({"key": key, "question": today["question"], "shown": ids, "authorized_by": authorized_by}, indent=1) + "\n")
    prompt = HUNT.replace("{shown}", shown_text(today["shown"], {i: Desk.name(at[i]) for i in ids})).replace("{question}", today["question"])
    atomic_write_text(folder / "prompt.txt", prompt)
    return folder, prompt


def used(events: Sequence[Mapping[str, Any]]) -> dict[str, int]:
    """Tokens so far. A message arrives in several events with the same usage, so each counts once."""
    by = {e["message"]["id"]: e["message"].get("usage") or {} for e in events if e.get("type") == "assistant"}
    return {k: sum(int(u.get(k) or 0) for u in by.values()) for k in KINDS}


def run(folder: Path, prompt: str) -> dict[str, Any]:
    """The hunt itself. Stops at once on a session that is not isolated, a sign of paid usage, a limit, or the safety stop."""
    began, events, stopped = time.monotonic(), [], None
    with tempfile.TemporaryDirectory(prefix="hunt-") as empty, (folder / "stream.jsonl").open("w", encoding="utf-8") as log, (folder / "stderr.txt").open("w") as err:
        p = subprocess.Popen(argv(folder), stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=err, text=True, encoding="utf-8", errors="replace", cwd=empty,
                             env=clean_env(os.environ) | {"MCP_TIMEOUT": "120000", "MCP_TOOL_TIMEOUT": "300000"})
        assert p.stdin is not None and p.stdout is not None
        clock = threading.Timer(SECONDS_A_HUNT, p.kill)
        clock.start()
        try:
            p.stdin.write(prompt)
            p.stdin.close()
            for line in p.stdout:
                log.write(line)
                log.flush()
                try:
                    event = json.loads(line)
                except json.JSONDecodeError:
                    continue
                events.append(event)
                if event.get("type") == "system" and event.get("subtype") == "init":
                    stopped = breach(event)
                elif event.get("type") == "rate_limit_event":
                    outcome, why, _ = check_limits([event.get("rate_limit_info") or {}])
                    stopped = f"{outcome}: {why}" if outcome else None
                elif sum(used(events).values()) > TOKENS_A_HUNT:
                    stopped = f"safety stop at {TOKENS_A_HUNT:,} tokens"
                if stopped:
                    p.kill()
                    break
            code = p.wait()
        finally:
            clock.cancel()
            if p.poll() is None:
                p.kill()
    _, _, result = parse_stream("\n".join(json.dumps(e) for e in events))
    seconds = time.monotonic() - began
    if stopped is None and not any(e.get("subtype") == "init" for e in events):
        stopped = "no start event: cannot confirm what the session could use"
    if stopped is None and (result is None or result.get("is_error") or code != 0):
        stopped = f"ended without an answer (exit {code})" if seconds < SECONDS_A_HUNT else "ran out of time"
    # The result's own count covers messages whose events carried a partial one.
    tokens = {k: int(result["usage"].get(k) or 0) for k in KINDS} if result and result.get("usage") else used(events)
    return {"stopped": stopped, "seconds": seconds, "tokens": tokens, "turns": (result or {}).get("num_turns"), "said": (result or {}).get("result")}


def hunt(keys: Sequence[str], authorized_by: str, max_tokens: int, home: Path | None = None, say: Callable[[str], None] = print,
         running: Callable[[Path, str], dict[str, Any]] = run) -> None:
    """Every question not hunted yet, two at a time. ``max_tokens`` covers every hunt of the experiment so far and to come."""
    store = embedders.store(home)
    halt, counted = threading.Event(), threading.Lock()
    with store.alone():
        policy = embedders.policy_for(store, authorized_by)

        def one(key: str) -> None:
            if halt.is_set() or finds(key, home) is not None:
                return
            if spent(home) + AT_ONCE * TOKENS_A_HUNT > max_tokens:
                halt.set()
                say(f"stopped before {key}: {spent(home):,} tokens used, and the two that may run could pass {max_tokens:,}")
                return
            held = policy.reserve(ALLOWANCE)
            folder, prompt = prepare(key, authorized_by, home)
            say(f"{key}: started")
            got = running(folder, prompt)
            atomic_write_text(folder / ("stopped.json" if got["stopped"] else "done.json"), json.dumps(got, indent=1, ensure_ascii=False) + "\n")
            with counted:  # its searches are in the ledger, so the cap sees them before the next hunt starts
                policy.settle(held, Decimal(0))
                policy._spent = max(policy._spent, store.spent())
            if got["stopped"]:
                halt.set()
            say(f"{key}: {got['stopped'] or 'done'}; {len(finds(key, home) or [])} finds, {sum(got['tokens'].values()):,} tokens, {got['seconds'] / 60:.0f} minutes")

        with ThreadPoolExecutor(AT_ONCE) as pool:
            list(pool.map(one, keys))


def spent(home: Path | None = None) -> int:
    """Every token of every hunt, stopped ones too."""
    total = 0
    for path in (library.folder(home).parent / "hunts").glob("*/*.json"):
        if path.name in ("done.json", "stopped.json"):
            total += sum(json.loads(path.read_text("utf-8"))["tokens"].values())
    return total


def confirm_no_extra_usage(day: date, today: date | None = None) -> None:
    """The judge's own rule: the day Carter last said paid extra usage is off, at most a week ago."""
    if not timedelta(0) <= (today or date.today()) - day <= ATTESTATION_MAX_AGE:
        raise PolicyRefused(f"extra usage was last confirmed off on {day}; ask Carter again")
