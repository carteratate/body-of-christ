"""Offline commands work from a checkout with no .env; a paid run never does (G-new-2).

Each test runs the CLI in a subprocess with a bare environment and a working directory that
holds no .env, as a fresh clone has: the test process itself carries conftest's stub keys.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

API = Path(__file__).resolve().parents[1]


def _bare_env(tmp_path: Path, **extra: str) -> dict[str, str]:
    env = {"PATH": os.environ.get("PATH", ""), "HOME": str(tmp_path), "PYTHONPATH": str(API),
           "THEOEVAL_HOME": str(tmp_path / "home")}
    env.update(extra)
    return env


def _run(tmp_path: Path, *args: str, **extra: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run([sys.executable, *args], cwd=tmp_path, env=_bare_env(tmp_path, **extra),
                          capture_output=True, text=True, timeout=300)


def test_offline_commands_run_without_a_dotenv(tmp_path):
    assert not (tmp_path / ".env").exists()
    for cmd in (["theoeval", "validate"], ["theoeval", "plan", "--suite", "smoke-10"],
                ["theoeval", "plan", "--suite", "smoke-10", "--approval", "--cap", "5"],
                ["theoeval.suites", "validate"], ["theoeval.suites", "plan", "--suite", "smoke-10"]):
        r = _run(tmp_path, "-m", *cmd)
        assert r.returncode == 0, (cmd, r.stderr[-800:])


def test_the_placeholders_never_outlive_the_import(tmp_path):
    # A subprocess started later (the claude judge) must not inherit a placeholder key.
    probe = ("import json, os; from theoeval import offline_settings as o; f = o.load(); "
             "print(json.dumps({'filled': f, 'left': [k for k in f if k in os.environ]}))")
    r = _run(tmp_path, "-c", probe)
    assert r.returncode == 0, r.stderr[-800:]
    out = json.loads(r.stdout.strip().splitlines()[-1])
    assert "ANTHROPIC_API_KEY" in out["filled"] and out["left"] == []


def test_a_real_setting_always_wins(tmp_path):
    probe = ("from theoeval import offline_settings as o; f = o.load(); import app.config as c; "
             "print(c.settings.openai_api_key, 'OPENAI_API_KEY' in f)")
    r = _run(tmp_path, "-c", probe, OPENAI_API_KEY="a-real-value")
    assert r.returncode == 0, r.stderr[-800:]
    assert r.stdout.split()[-2:] == ["a-real-value", "False"]


def test_a_paid_run_refuses_without_the_real_settings(tmp_path):
    r = _run(tmp_path, "-m", "theoeval", "run", "--suite", "smoke-10", "--paid", "--cap", "5",
             "--authorized-by", "nobody", "--run-id", "never")
    assert r.returncode == 3, r.stderr[-800:]
    assert "a paid run needs the real settings" in r.stderr and "OPENAI_API_KEY" in r.stderr
    assert not (tmp_path / "home" / "runs" / "never").exists()


def test_a_paid_run_refuses_in_a_process_that_filled_placeholders(tmp_path):
    probe = ("from theoeval import offline_settings as o; o.load(); print(o.refuse_placeholders())")
    r = _run(tmp_path, "-c", probe)
    assert r.returncode == 0, r.stderr[-800:]
    assert r.stdout.strip().startswith("refused: a paid run needs the real settings")
