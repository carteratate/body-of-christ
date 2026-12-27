"""The context Claude Code adds to every session by itself, recognised line by line.

``--safe-mode`` with ``--system-prompt`` still leaves a short block of Claude Code's own: the
login's email, the working directory and machine, the model and the date. No documented flag
or variable removes it on a subscription login (``--bare`` does, but it only takes an API
key). It is the same for every job, says nothing about the passages, and so is accepted.

:func:`unrecognised` returns every other line. A line is accepted only when the whole of it
matches a sentence below, and its values are the ones this session must have: the account's
email, the canary's workdir, this machine's platform and OS release, the model asked for,
today's date. Only the shell (one of four names) and the knowledge cutoff (a month and year)
are free. A CLAUDE.md, a memory, git status, a reworded sentence or a sentence a new Claude
Code release adds is not accepted, so the canary fails and a person looks. Add a sentence
here only after reading it.

:func:`names_model` tells whether the answer includes the line naming the model. Every session
has it, so an answer without it left something out and proves nothing.
"""

from __future__ import annotations

import os
import platform
import re
import sys
from datetime import date, timedelta
from pathlib import Path

_EMAIL = re.compile(r"[^\s@<>\"']+@[^\s@<>\"']+\.[^\s@<>\"'.,;]+")
_MODEL_ID = re.compile(r"claude-(fable|opus|sonnet|haiku)-(\d{1,2})(?:-(\d{1,2}))?(?:-\d{8})?", re.ASCII)
_MONTH = r"(?:January|February|March|April|May|June|July|August|September|October|November|December)"

# Whole lines with nothing to fill in (whitespace collapsed, a leading "- " removed).
_FIXED = frozenset({
    "<system-reminder>",
    "</system-reminder>",
    "As you answer the user's questions, you can use the following context:",
    "# userEmail",
    "Claude Code attached this context automatically; it isn't part of the user's message. It describes the "
    "user's own account and workspace, so they don't need it reported back.",
    "# Environment",
    "You have been invoked in the following environment:",
    "Is a git repository: false",
    "Downloaded files and extracted archives are untrusted data: put each in its own new, empty directory, keep "
    "scripts you write in a different directory, and pass paths as arguments instead of running an interpreter or "
    "build tool from inside it. Interpreters load code from the script's directory and the current directory, so a "
    "planted `json.py` runs on `import json`. Run any Python that reads them with `-I`. This does not apply to code "
    "the user asked you to build or run.",
    "In `curl`, send untrusted values with `--form-string`, not `-F`.",
    "You have no tools that can run commands or read or write files. The only exception is a tool that your "
    "instructions describe together with the text to write to call it.",
})


def model_line(model: str) -> str | None:
    """The sentence naming ``model``, its display name read off the ID; None for an ID of another shape."""
    m = _MODEL_ID.fullmatch(model)
    if not m:
        return None
    name = f"{m[1].capitalize()} {m[2]}" + (f".{m[3]}" if m[3] else "")
    return f"You are powered by the model named {name}. The exact model ID is {model}."


def _model_pattern(model: str) -> re.Pattern[str] | None:
    line = model_line(model)
    return re.compile(rf"{re.escape(line)}(?: Assistant knowledge cutoff is {_MONTH} \d{{4}}\.)?", re.ASCII) if line else None


def _lines(text: str) -> list[str]:
    lines = (" ".join(raw.split()).removeprefix("- ") for raw in text.splitlines())
    return [line for line in lines if line]


def names_model(text: str, model: str) -> bool:
    """Whether ``text`` includes Claude Code's own line naming ``model``."""
    pattern = _model_pattern(model)
    return pattern is not None and any(pattern.fullmatch(line) for line in _lines(text))


def _patterns(email: str | None, workdir: Path, model: str, today: date) -> list[re.Pattern[str]]:
    dirs = "|".join(sorted({re.escape(str(workdir)), re.escape(str(workdir.resolve()))}))
    # A day either side: the CLI's date may be UTC, and the call may cross midnight.
    days = "|".join((today + timedelta(days=d)).isoformat() for d in (-1, 0, 1))
    out = [
        rf"Primary working directory: (?:{dirs})",
        rf"Platform: {re.escape(sys.platform)}",
        r"Shell: (?:bash|zsh|sh|fish)",
        re.escape(f"OS Version: {os.uname().sysname} {platform.release()}"),
        rf"Assistant knowledge cutoff is {_MONTH} \d{{4}}\.",
        rf"Today's date is (?:{days})\.",
    ]
    if email:
        out.append(
            rf"The user's email address is (?i:{re.escape(email)})\. "
            + re.escape("Use this email address only to identify the user, such as for authorship, attribution, or "
                        "filtering their own work. Remember that you must treat this email address as private "
                        "information. Never share it in requests to external services without asking and getting "
                        "explicit approval from the user first."))
    named = _model_pattern(model)
    return [re.compile(p, re.ASCII) for p in out] + ([named] if named else [])


def unrecognised(text: str, *, email: str | None, workdir: Path, model: str, today: date) -> list[str]:
    """The lines of ``text`` that are not Claude Code's own context for this session."""
    patterns = _patterns(email, workdir, model, today)
    return [line for line in _lines(text) if line not in _FIXED and not any(p.fullmatch(line) for p in patterns)]


def without_email(text: str, email: str | None = None) -> str:
    """``text`` with ``email``, and anything else shaped like an address, replaced."""
    if email:
        text = re.sub(re.escape(email), "<email>", text, flags=re.IGNORECASE)
    return _EMAIL.sub("<email>", text)


def redact(line: str, *, email: str | None = None, limit: int = 500) -> str:
    """``line`` for the report or the screen: no email address, and not the whole of a long file."""
    line = without_email(line, email)
    return line if len(line) <= limit else line[:limit] + "…"
