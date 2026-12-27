#!/usr/bin/env bash
# The evaluation platform's two first commands, from a fresh checkout (docs/eval/trials.md):
#
#   scripts/eval_clean_clone_check.sh [REF]     (default: the current HEAD)
#
# Clones this repository at REF into a temporary folder, installs services/api's locked
# dependencies into a new virtualenv, then runs `python -m theoeval validate`, `plan` (and
# `plan --approval`), `sample` and `dashboard`, and checks that the dashboard and its read API answer.
# It reads no .env file, calls no provider and writes no run outside the temporary folder.
# Needs python3, git, npm (Node 20+) and network access for pip and npm.
set -euo pipefail

REF="${1:-HEAD}"
REPO="$(git rev-parse --show-toplevel)"
SHA="$(git -C "$REPO" rev-parse "$REF")"
WORK="$(mktemp -d -t theoeval-clean-clone-XXXXXX)"
API_PORT="${API_PORT:-8790}"
WEB_PORT="${WEB_PORT:-3190}"
DASH_PID=""

cleanup() {
  if [[ -n "$DASH_PID" ]] && kill -0 "$DASH_PID" 2>/dev/null; then
    kill -INT "$DASH_PID" 2>/dev/null || true
    for _ in $(seq 1 20); do kill -0 "$DASH_PID" 2>/dev/null || break; sleep 0.5; done
    kill -KILL "$DASH_PID" 2>/dev/null || true
  fi
  if [[ "${KEEP:-0}" != "1" ]]; then rm -rf "$WORK"; else echo "kept $WORK"; fi
}
trap cleanup EXIT

step() { printf '\n== %s\n' "$*"; }

step "clone $SHA into $WORK"
git clone --quiet --no-hardlinks "$REPO" "$WORK/repo"
git -C "$WORK/repo" checkout --quiet "$SHA"
cd "$WORK/repo/services/api"
if [[ -e .env || -L .env ]]; then echo "a fresh clone has no .env; found one" >&2; exit 1; fi

step "install the locked dependencies"
python3 -m venv .venv
.venv/bin/pip install --quiet --upgrade pip
.venv/bin/pip install --quiet -r requirements-dev.lock

export THEOEVAL_HOME="$WORK/home"

step "python -m theoeval validate"
.venv/bin/python -m theoeval validate

step "python -m theoeval plan --suite smoke-10 (and --approval)"
.venv/bin/python -m theoeval plan --suite smoke-10 >/dev/null
.venv/bin/python -m theoeval plan --suite smoke-10 --approval --cap 5 >/dev/null

step "python -m theoeval sample"
.venv/bin/python -m theoeval sample --run-id clean-clone-sample

step "python -m theoeval dashboard (api :$API_PORT, web :$WEB_PORT)"
setsid .venv/bin/python -m theoeval dashboard --port "$WEB_PORT" --api-port "$API_PORT" \
  >"$WORK/dashboard.log" 2>&1 &
DASH_PID=$!
for _ in $(seq 1 600); do
  if curl -fsS "http://127.0.0.1:$WEB_PORT/" >/dev/null 2>&1; then break; fi
  if ! kill -0 "$DASH_PID" 2>/dev/null; then cat "$WORK/dashboard.log" >&2; echo "the dashboard stopped" >&2; exit 1; fi
  sleep 1
done
curl -fsS "http://127.0.0.1:$API_PORT/api/runs" | grep -q clean-clone-sample \
  || { echo "the read API does not list the sample run" >&2; exit 1; }
curl -fsS "http://127.0.0.1:$WEB_PORT/" >/dev/null \
  || { cat "$WORK/dashboard.log" >&2; echo "the dashboard did not answer" >&2; exit 1; }
curl -fsS "http://127.0.0.1:$WEB_PORT/runs/clean-clone-sample" >/dev/null \
  || { echo "the dashboard's run page did not answer" >&2; exit 1; }

step "PASSED: validate, plan, sample and dashboard work from a fresh checkout of $SHA"
