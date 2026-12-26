from pathlib import Path
import subprocess
import sys

import pytest


SCRIPTS = Path(__file__).parents[1] / "scripts"


MAINTENANCE = ("backfill_missing_vectors.py", "reembed_drifted_vectors.py",
               "reconcile_qdrant_payloads.py")


@pytest.mark.parametrize("script", MAINTENANCE)
def test_cli_reports_an_unknown_collection_without_crashing(script):
    completed = subprocess.run(
        [sys.executable, str(SCRIPTS / script), "--collection", "not-a-collection"],
        capture_output=True,
        text=True,
        check=False,
    )

    assert completed.returncode == 2
    assert "unknown collection" in completed.stderr
    assert "ImportError" not in completed.stderr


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
    ("backfill_missing_vectors.py", ["--release", "test-release-never-approved"]),
])
def test_apply_is_refused_while_locked(script, extra):
    completed = subprocess.run(
        [sys.executable, str(SCRIPTS / script), "--collection", "medieval", "--apply", *extra],
        capture_output=True, text=True, check=False, env=_remote_env(), timeout=60,
    )
    assert completed.returncode == 2, completed.stderr
    assert "locked" in completed.stderr


@pytest.mark.parametrize("script", MAINTENANCE)
def test_apply_needs_the_write_collection(script):
    """Loopback targets pass the lock, so only the missing collection name stops it. The
    ports are closed, so a run that went on would fail differently."""
    env = _remote_env()
    env.update(DATABASE_URL="postgresql://u:p@127.0.0.1:1/postgres",
               QDRANT_URL="http://127.0.0.1:1", QDRANT_WRITE_COLLECTION="")
    completed = subprocess.run(
        [sys.executable, str(SCRIPTS / script), "--collection", "medieval", "--apply"],
        capture_output=True, text=True, check=False, env=env, timeout=60,
    )
    assert completed.returncode != 0
    assert "QDRANT_WRITE_COLLECTION" in completed.stderr
    assert "Traceback" not in completed.stderr
