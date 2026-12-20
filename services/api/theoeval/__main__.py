"""theoeval command line. Offline by default; nothing here calls a model or a live service.

    cd services/api
    .venv/bin/python -m theoeval sample          # run the prayer fixture's two arms, score, export
    .venv/bin/python -m theoeval dashboard       # read API + the dashboard at http://127.0.0.1:3100

    .venv/bin/python -m theoeval export RUN_ID   # re-export one run's Parquet tables
    .venv/bin/python -m theoeval serve           # only the read API, http://127.0.0.1:8765

Runs live under ``$THEOEVAL_HOME`` (default ``~/.local/share/theoeval``), never in Git.
"""

from __future__ import annotations

import argparse
import os
import shutil
import signal
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

DASHBOARD = Path(__file__).resolve().parents[3] / "apps" / "eval-dashboard"
LOCAL = "127.0.0.1"


def _home(args) -> Path | None:
    return Path(args.home).expanduser() if args.home else None


def cmd_sample(args) -> int:
    from theoeval.sample import run_sample

    rd = run_sample(args.fixture, home=_home(args), run_id=args.run_id)
    print(f"run {rd.path.name}: two arms scored and exported to {rd.path / 'tables'}")
    print("open it with: .venv/bin/python -m theoeval dashboard")
    return 0


def cmd_export(args) -> int:
    from theoeval.artifacts import RunDir
    from theoeval.export import export_run

    print(export_run(RunDir.open(args.run_id, _home(args))))
    return 0


def _serve(home: Path | None, host: str, port: int) -> None:
    import uvicorn

    from theoeval.readapi import make_app

    uvicorn.run(make_app(home), host=host, port=port, log_level="warning")


def cmd_serve(args) -> int:
    print(f"read API on http://{args.host}:{args.port}/api/runs (read-only; Ctrl-C stops it)")
    _serve(_home(args), args.host, args.port)
    return 0


def _wait(url: str, seconds: float) -> bool:
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=1):
                return True
        except OSError:
            time.sleep(0.3)
    return False


def cmd_dashboard(args) -> int:
    npm = shutil.which("npm")
    if npm is None:
        print("npm is not installed; the dashboard needs Node 20 or later", file=sys.stderr)
        return 1
    if not (DASHBOARD / "node_modules").exists():
        print("installing the dashboard's packages (first run only)...")
        subprocess.run([npm, "ci", "--no-audit", "--no-fund"], cwd=DASHBOARD, check=True)
    api = f"http://127.0.0.1:{args.api_port}"
    cmd = [sys.executable, "-m", "theoeval", *(["--home", args.home] if args.home else []),
           "serve", "--host", "127.0.0.1", "--port", str(args.api_port)]
    procs = [subprocess.Popen(cmd, cwd=Path(__file__).resolve().parents[1])]
    try:
        if not _wait(f"{api}/api/runs", 20):
            print("the read API did not start", file=sys.stderr)
            return 1
        script = "start" if args.prod else "dev"
        if args.prod:
            subprocess.run([npm, "run", "build"], cwd=DASHBOARD, check=True, env={**os.environ, "EVAL_API_URL": api})
        procs.append(subprocess.Popen([npm, "run", script, "--", "-H", args.host, "-p", str(args.port)], cwd=DASHBOARD,
                                      env={**os.environ, "EVAL_API_URL": api}))
        shown = "localhost" if args.host == LOCAL else args.host
        print(f"dashboard: http://{shown}:{args.port}  (read-only; Ctrl-C stops it)", flush=True)
        while all(p.poll() is None for p in procs):
            time.sleep(0.5)
        return 0
    except KeyboardInterrupt:
        return 0
    finally:
        for p in procs:
            if p.poll() is None:
                p.send_signal(signal.SIGINT)
        for p in procs:
            try:
                p.wait(timeout=10)
            except subprocess.TimeoutExpired:
                p.kill()


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m theoeval", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--home", help="runs root (default $THEOEVAL_HOME or ~/.local/share/theoeval)")
    sub = ap.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("sample", help="run a committed fixture's arms offline, score them and export the tables")
    s.add_argument("--fixture", default="prayer")
    s.add_argument("--run-id", help="default sample-<fixture>-<UTC time>")
    s.set_defaults(fn=cmd_sample)

    e = sub.add_parser("export", help="rewrite one run's Parquet tables from its records")
    e.add_argument("run_id")
    e.set_defaults(fn=cmd_export)

    v = sub.add_parser("serve", help="the read-only API over exported runs")
    v.add_argument("--host", default=LOCAL)
    v.add_argument("--port", type=int, default=8765)
    v.set_defaults(fn=cmd_serve)

    d = sub.add_parser("dashboard", help="the read API and the local dashboard together")
    d.add_argument("--host", default=LOCAL, help="dashboard bind address (default 127.0.0.1: this machine only)")
    d.add_argument("--port", type=int, default=3100)
    d.add_argument("--api-port", type=int, default=8765)
    d.add_argument("--prod", action="store_true", help="build and serve the production bundle instead of dev mode")
    d.set_defaults(fn=cmd_dashboard)

    args = ap.parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
