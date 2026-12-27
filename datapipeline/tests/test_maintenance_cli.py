from pathlib import Path
import subprocess
import sys


SCRIPTS = Path(__file__).parents[1] / "scripts"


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


def test_apply_is_refused_while_locked():
    completed = subprocess.run(
        [sys.executable, str(SCRIPTS / "reconcile_qdrant_payloads.py"), "--collection", "medieval",
         "--apply", "--release", "test-release-never-approved"],
        capture_output=True, text=True, check=False, env=_remote_env(), timeout=60,
    )
    assert completed.returncode == 2, completed.stderr
    assert "locked" in completed.stderr
