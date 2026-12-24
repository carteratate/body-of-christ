"""theoeval command line. Offline by default; nothing here calls a model or a live service.

    cd services/api
    .venv/bin/python -m theoeval sample          # run the prayer fixture's two arms, score, export
    .venv/bin/python -m theoeval dashboard       # read API + the dashboard at http://127.0.0.1:3100
                                                 # (builds the app, then serves it; offline after npm ci)

    .venv/bin/python -m theoeval export RUN_ID   # re-export one run's Parquet tables
    .venv/bin/python -m theoeval serve           # only the read API, http://127.0.0.1:8765

    .venv/bin/python -m theoeval validate        # check every case, suite, scenario and fixture
    .venv/bin/python -m theoeval plan --suite smoke-10   # dry-run plan and budget forecast
    .venv/bin/python -m theoeval run --fixture prayer    # an offline fixture run (= sample)
    .venv/bin/python -m theoeval compare --runs RUN_ID --baseline a111 --candidate a110
    .venv/bin/python -m theoeval losses --run RUN_ID --stage collection_trim
    .venv/bin/python -m theoeval judge ...       # the judge queue (#691), as python -m theoeval.judge

The operator runbook is docs/eval/runbook.md.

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
    if args.judging:
        from theoeval.judging_sample import run_judging_sample

        rd = run_judging_sample(home=_home(args), run_id=args.run_id or "sample-judging")
        print(f"run {rd.path.name}: the prayer sample plus a synthetic judge queue, pools and calibration report")
        print("see its Reliability view: .venv/bin/python -m theoeval dashboard")
        return 0
    if args.citations:
        from theoeval.citation_synthetic import run_citation_synthetic

        rd = run_citation_synthetic(home=_home(args), run_id=args.run_id, n_cases=args.cases, seed=args.seed)
        print(f"run {rd.path.name}: {args.cases} synthetic questions x six citation setups and production")
        print("see its Citations view: .venv/bin/python -m theoeval dashboard")
        return 0
    if args.synthetic:
        from theoeval.synthetic import run_synthetic

        rd = run_synthetic(home=_home(args), run_id=args.run_id, n_cases=args.cases, seed=args.seed)
        print(f"run {rd.path.name}: {args.cases} synthetic questions x 8 arms scored and exported to {rd.path / 'tables'}")
        print("open it with: .venv/bin/python -m theoeval dashboard")
        return 0
    from theoeval.sample import run_sample

    rd = run_sample(args.fixture, home=_home(args), run_id=args.run_id)
    print(f"run {rd.path.name}: two arms scored and exported to {rd.path / 'tables'}")
    print("open it with: .venv/bin/python -m theoeval dashboard")
    return 0


def _account(text: str) -> str:
    """``trial show --account``: ``a`` or ``b`` for Carter's two accounts, or a full path
    (``/...`` or ``$HOME/...``). Anything else would print a CLAUDE_CONFIG_DIR the preflight
    refuses, so it is refused here."""
    import argparse

    if text in ("a", "b"):
        return f"$HOME/.claude-{text}"
    import re

    rest = text.removeprefix("$HOME")
    # Printed unquoted into a shell command: a space or shell character would split or change it.
    if rest.startswith("/") and re.fullmatch(r"[\w./+-]+", rest):
        return text
    raise argparse.ArgumentTypeError(f"{text!r} is not an account: give a or b ($HOME/.claude-a or "
                                     "$HOME/.claude-b) or a full path, which the judge's preflight needs")


def cmd_trial(args) -> int:
    from datetime import date

    from theoeval.trials import _prayer_case, rehearse, trials

    chosen = sorted(trials()) if args.number == "all" else [int(args.number)]
    if args.action == "list":
        for n, tr in trials().items():
            kinds = sorted({s.kind for s in tr.steps} - {"offline", "view"}) or ["offline"]
            print(f"trial {n}: {tr.title}  (uses: {', '.join(kinds)})")
        print("details: docs/eval/trials.md; steps: python -m theoeval trial show N")
        return 0
    if args.action == "show":
        values = {"date": "YYYY-MM-DD", "cap": args.cap, "who": "Carter", "case": _prayer_case(),
                  "account": args.account, "usage_before": "S/W", "usage_after": "S/W"}
        for n in chosen:
            tr = trials()[n]
            print(f"trial {n}: {tr.title}  (run from services/api)")
            for i, step in enumerate(tr.steps, 1):
                print(f"  {i}. [{step.kind}] {step.says}\n     {step.command(**values)}")
        print(f"\n--extra-usage-off-confirmed takes the date you checked claude.ai (today is {date.today()}).")
        return 0
    failed = 0
    for n in chosen:
        r = rehearse(n, cap=args.cap)
        print(r.render() + "\n")
        failed += not r.ok
        if r.ok:  # a passing rehearsal's throwaway folder goes; a failing one stays to look at
            import shutil

            shutil.rmtree(r.home, ignore_errors=True)
    return 1 if failed else 0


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
    """Whether ``url`` answers in time. One try may use all the time left: listing the runs
    takes over a second with a few dozen of them, so a short limit per try never succeeds."""
    deadline = time.monotonic() + seconds
    while (left := deadline - time.monotonic()) > 0:
        try:
            with urllib.request.urlopen(url, timeout=max(left, 0.1)):
                return True
        except OSError:
            time.sleep(0.3)
    return False


def _port_free(host: str, port: int) -> bool:
    import socket

    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        # As uvicorn and Next bind: connections a just-stopped server left in TIME_WAIT do not
        # count, while a live listener still refuses the bind.
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            s.bind((host, port))
        except OSError:
            return False
    # On macOS and the BSDs, SO_REUSEADDR lets a specific-address bind succeed beside a wildcard
    # listener: a server that answers means the port is taken.
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as c:
        c.settimeout(0.5)
        if c.connect_ex(("127.0.0.1" if host in ("0.0.0.0", "") else host, port)) == 0:
            return False
    return True


def _stop(procs: list[subprocess.Popen], waits: tuple[float, float, float] = (8, 5, 2)) -> None:
    """Stop each child's whole process group (npm -> sh -> node -> next-server), politely
    first. Each child runs in its own session, so a signal reaches every process under it."""
    for sig, wait in zip((signal.SIGINT, signal.SIGTERM, signal.SIGKILL), waits):
        live = [p for p in procs if p.poll() is None]
        for p in live:
            try:
                os.killpg(p.pid, sig)
            except ProcessLookupError:
                pass
        deadline = time.monotonic() + wait
        for p in live:
            try:
                p.wait(timeout=max(0.1, deadline - time.monotonic()))
            except subprocess.TimeoutExpired:
                pass
    for p in procs:  # a grandchild can outlive its parent: clear the group regardless
        try:
            os.killpg(p.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass


def _interrupted(signum, _frame):
    raise KeyboardInterrupt


def cmd_dashboard(args) -> int:
    # Ctrl-C or a TERM from a supervisor stops both servers. Installing the handlers also
    # undoes an inherited "ignore SIGINT" (a shell's background job).
    signal.signal(signal.SIGINT, _interrupted)
    signal.signal(signal.SIGTERM, _interrupted)
    try:
        return _dashboard(args)
    except KeyboardInterrupt:
        return 130


def _dashboard(args) -> int:
    npm = shutil.which("npm")
    if npm is None:
        print("npm is not installed; the dashboard needs Node 20 or later", file=sys.stderr)
        return 1
    for host, port in ((LOCAL, args.api_port), (args.host, args.port)):
        if not _port_free(host, port):
            print(f"port {port} is in use; pick another with --port / --api-port", file=sys.stderr)
            return 1
    if not (DASHBOARD / "node_modules").exists():
        print("installing the dashboard's packages (first run only)...", flush=True)
        subprocess.run([npm, "ci", "--no-audit", "--no-fund"], cwd=DASHBOARD, check=True)
    api = f"http://{LOCAL}:{args.api_port}"
    env = {**os.environ, "EVAL_API_URL": api, "NEXT_TELEMETRY_DISABLED": "1"}
    if args.dev and args.host != LOCAL:
        print("--dev serves only this machine (Next refuses dev assets to other origins); "
              "drop --dev to serve the built app on another address", file=sys.stderr)
        return 1
    if not args.dev:
        # The built app makes no outbound call. `next dev` does: it asks registry.npmjs.org
        # whether Next is current as soon as a browser connects, and nothing turns that off.
        print("building the dashboard...", flush=True)
        if subprocess.run([npm, "run", "build"], cwd=DASHBOARD, env=env).returncode != 0:
            print("the dashboard did not build", file=sys.stderr)
            return 1

    cmd = [sys.executable, "-m", "theoeval", *(["--home", args.home] if args.home else []),
           "serve", "--host", LOCAL, "--port", str(args.api_port)]
    procs: list[subprocess.Popen] = []
    try:
        procs.append(subprocess.Popen(cmd, cwd=Path(__file__).resolve().parents[1], start_new_session=True))
        if not _wait(f"{api}/api/runs", 45) or procs[0].poll() is not None:
            print("the read API did not start", file=sys.stderr)
            return 1
        script = "dev" if args.dev else "start"
        procs.append(subprocess.Popen([npm, "run", script, "--", "-H", args.host, "-p", str(args.port)],
                                      cwd=DASHBOARD, env=env, start_new_session=True))
        shown = "localhost" if args.host == LOCAL else args.host
        print(f"dashboard: http://{shown}:{args.port}  (read-only; Ctrl-C stops it)", flush=True)
        while all(p.poll() is None for p in procs):
            time.sleep(0.5)
        print("a server stopped; shutting down", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 0
    finally:
        _stop(procs)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m theoeval", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--home", help="runs root (default $THEOEVAL_HOME or ~/.local/share/theoeval)")
    sub = ap.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("sample", help="run a committed fixture's arms offline, score them and export the tables")
    s.add_argument("--fixture", default="prayer")
    s.add_argument("--run-id", help="default sample-<fixture>-<UTC time>")
    s.add_argument("--synthetic", action="store_true",
                   help="instead, a seeded synthetic run of all eight arms over several invented questions")
    s.add_argument("--judging", action="store_true",
                   help="instead, the prayer sample with a synthetic judge queue, pool versions and calibration report")
    s.add_argument("--citations", action="store_true",
                   help="instead, a seeded synthetic run of citation-directed retrieval setups beside production (#728)")
    s.add_argument("--cases", type=int, default=10, help="--synthetic, --citations: how many questions (3-10)")
    s.add_argument("--seed", type=int, default=0, help="--synthetic, --citations: the random seed")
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
    d.add_argument("--dev", action="store_true",
                   help="next dev instead of the built app, for working on the dashboard (localhost only; "
                        "it checks registry.npmjs.org for a newer Next)")
    d.set_defaults(fn=cmd_dashboard)

    t = sub.add_parser("trial", help="the trial kit: list the real trials, show one's steps, or rehearse it with stand-ins")
    t.add_argument("action", choices=("list", "show", "rehearse"))
    t.add_argument("number", nargs="?", default="all", help="1, 2, 3 or all (default)")
    t.add_argument("--cap", default="10", help="rehearse/show: the dollar cap trial 3 uses (default 10)")
    t.add_argument("--account", default="$HOME/.claude-a", type=_account,
                   help="show: the account the judging steps name in CLAUDE_CONFIG_DIR: a or b (Carter's "
                        "$HOME/.claude-a or $HOME/.claude-b), or a full path (default a)")
    t.set_defaults(fn=cmd_trial)

    from theoeval.cli_ops import forward_judge, register

    register(sub, _home)  # validate, plan, run, judge, compare, losses (#693)

    if (forwarded := forward_judge(sys.argv[1:] if argv is None else argv)) is not None:
        return forwarded
    args = ap.parse_args(argv)
    if not getattr(args, "paid", False):
        # Offline commands work from a checkout with no .env (G-new-2); a paid run reads the real one.
        from theoeval import offline_settings

        offline_settings.load()
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
