"""The API's settings for an offline command, from a checkout with no ``.env`` (G-new-2).

Offline commands (``validate``, ``plan``, ``plan --approval``, ``run --fixture``/``--fastlane``)
reach ``app.config`` through the production registry, and ``app.config`` builds its ``Settings``
when it is imported: with no ``.env`` the required keys are missing and the import fails.
Nothing offline calls a provider, so a missing key gets a placeholder for that one import.

The placeholders live in ``os.environ`` only while ``app.config`` is imported, and are removed
straight after. A subprocess started later (the ``claude`` judge above all, where a stray
``ANTHROPIC_API_KEY`` would switch it off the subscription login) never inherits them. A real
``.env`` or a real environment variable always wins: only missing fields are filled. A paid run
never uses this; ``refuse_placeholders`` stops it in plain words.

In such a process ``app.config.settings`` keeps the placeholder values in memory. Never copy
``settings.*`` into a child process's environment, and never build a provider client from
them: an offline command has no business calling one.
"""

from __future__ import annotations

import os
import sys

# Well-formed stand-ins where a field is parsed (the same ones tests/conftest.py uses).
_SHAPED = {
    "DATABASE_URL": "postgresql://offline:offline@localhost:5432/offline",
    "SUPABASE_PROJECT_URL": "https://offline.invalid",
    "QDRANT_URL": "http://localhost:6333",
}
_PLACEHOLDER = "offline-placeholder-not-a-key"

filled: tuple[str, ...] = ()  # the settings this process filled with placeholders


def load() -> tuple[str, ...]:
    """Import ``app.config``, filling any missing required setting. Returns what was filled."""
    global filled
    if "app.config" in sys.modules:
        return filled
    from pydantic import ValidationError

    try:
        import app.config  # noqa: F401
        return filled
    except ValidationError as e:
        errors = e.errors()
        missing = [str(err["loc"][0]).upper() for err in errors if err.get("type") == "missing" and err.get("loc")]
        if not missing or len(missing) != len(errors):
            raise  # an invalid value, not a missing one: say so as before
    added = {k: _SHAPED.get(k, _PLACEHOLDER) for k in missing if k not in os.environ}
    os.environ.update(added)
    try:
        import app.config  # noqa: F401,F811
    finally:
        for k in added:
            os.environ.pop(k, None)
    filled = tuple(sorted(added))
    return filled


def refuse_placeholders() -> str | None:
    """Why a paid run cannot start on placeholder settings, or None when they are real."""
    if not filled:
        return None
    return ("refused: a paid run needs the real settings in services/api/.env; this process "
            f"has placeholders for {', '.join(filled)}")
