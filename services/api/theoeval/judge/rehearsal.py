"""A stand-in for the ``claude`` command, for rehearsing the subscription trials.

:class:`RehearsalCli` is a :class:`~theoeval.judge.backend.CliPort` that answers every call
the judge makes (``--version``, ``auth status``, the preflight canary, each judge prompt)
the way the real CLI does, without starting a process or using the subscription. Its judge
answers are well formed and quote the prompt's own text, so validation, the queue, pools
and scoring all run exactly as they will for real. The grades it gives are fixed and mean
nothing. ``theoeval.trials`` swaps it in for ``SubprocessPort`` during a rehearsal.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from theoeval.judge.backend import DEFAULT_MODEL, CliResult
from theoeval.judge.cli_context import model_line

_ITEM = re.compile(r'<(?:item|card) id="(\w+)">\n(?:attribution: [^\n]*\n)?<passage>\n(.*?)\n</passage>', re.S)


def _answer(prompt: str) -> dict:
    passages = dict(_ITEM.findall(prompt))
    if "\nPassages:\n" in prompt:
        return {"judgments": [{
            "id": i, "status": "graded", "grade": 3, "justification": "Rehearsal grade.",
            "supporting_quote": t[:40], "span_location": "start", "context_sufficient": True,
            "historical_authority_fit": "good", "voice_risk": False, "misleading_attribution": False,
        } for i, t in passages.items()]}
    if "Set A, in display order" in prompt:
        return {"status": "graded", "preference": "A", "decisive": [next(iter(passages))],
                "justification": "Rehearsal preference."}
    return {"cards": [{"id": i, "label": "distinct" if n == 0 else "elaboration", "reason": "Rehearsal.",
                       "insight": None} for n, i in enumerate(passages)],
            "status": "graded", "complementarity": 3, "holistic": 3, "justification": "Rehearsal set."}


def _stream(text: str, model: str) -> str:
    events = [
        {"type": "system", "subtype": "init", "tools": [], "mcp_servers": [], "apiKeySource": "none",
         "model": model, "session_id": "rehearsal"},
        {"type": "result", "subtype": "success", "is_error": False, "result": text,
         "modelUsage": {model: {"provider": "firstParty"}},
         "usage": {"input_tokens": 1000, "output_tokens": 200, "cache_read_input_tokens": 0,
                   "cache_creation_input_tokens": 0}},
    ]
    return "".join(json.dumps(e) + "\n" for e in events)


class RehearsalCli:
    """Answers as the subscription CLI would; records every call; starts nothing."""

    def __init__(self) -> None:
        self.calls: list[list[str]] = []

    def run(self, argv, *, env, cwd, stdin, timeout_s) -> CliResult:
        self.calls.append(list(argv))
        args = list(argv[1:])
        if args == ["--version"]:
            return CliResult(0, "2.1.353 (Claude Code)\n", "")
        if args[:3] == ["auth", "status", "--json"]:
            # Like the real CLI: the account's email and the directory CLAUDE_CONFIG_DIR named.
            return CliResult(0, json.dumps({"loggedIn": True, "authMethod": "claude.ai", "apiProvider": "firstParty",
                                            "subscriptionType": "max", "orgId": "rehearsal-org",
                                            "email": "rehearsal@example.invalid",
                                            "configDirectory": env.get("CLAUDE_CONFIG_DIR")}), "")
        model = args[args.index("--model") + 1] if "--model" in args else DEFAULT_MODEL
        if "configuration check" in stdin:
            # The canary: report no tools, and only the line naming the model. The planted
            # CLAUDE.md is never read, as `--safe-mode` guarantees for the real CLI.
            assert (Path(cwd) / "CLAUDE.md").exists()
            return CliResult(0, _stream(json.dumps({"ok": True, "tools": [],
                                                        "other_instructions": model_line(model) or ""}), model), "")
        return CliResult(0, _stream(json.dumps(_answer(stdin)), model), "")

    @property
    def judge_calls(self) -> int:
        return sum(1 for a in self.calls if "-p" in a)
