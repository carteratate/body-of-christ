from pathlib import Path
import subprocess
import sys

import pytest


SCRIPTS = Path(__file__).parents[1] / "scripts"


MAINTENANCE = ("reconcile_qdrant_payloads.py",)


def _remote_env():
    import os

    env = os.environ.copy()
    env.update(
        DATABASE_URL="postgresql://u:p@db.example.supabase.co:5432/postgres",
        QDRANT_URL="https://cluster.example.qdrant.io:6333",
        QDRANT_API_KEY="x",
        OPENAI_API_KEY="sk-test",
    )
    return env


@pytest.mark.parametrize("script, extra", [
    *((script, []) for script in MAINTENANCE),
    ("reconcile_qdrant_payloads.py", ["--release", "test-release-never-approved"]),
])
def test_apply_is_refused_while_locked(script, extra):
    completed = subprocess.run(
        [sys.executable, str(SCRIPTS / script), "--collection", "medieval", "--apply", *extra],
        capture_output=True, text=True, check=False, env=_remote_env(), timeout=60,
    )
    assert completed.returncode == 2, completed.stderr
    assert "locked" in completed.stderr
