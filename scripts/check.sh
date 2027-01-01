#!/usr/bin/env bash
# Runs CI's checks for what you changed, side by side, and prints only what failed.
#
#   scripts/check.sh [base]     base defaults to where the branch left origin/master
#
# Which checks run comes from scripts/ci_changes.sh, as in CI. The datapipeline suite runs
# only when datapipeline/ or a file its tests read changed, and waits for the machine-wide
# lock: it can hold several GB, and two at once have run the Lenovo out of memory.
#
# Left to CI: `next build` and scripts/check_page_size.mjs, because a build here would replace
# the one a running copy of the site serves.
set -uo pipefail
cd "$(git rev-parse --show-toplevel)"
base=${1:-$(git merge-base HEAD origin/master 2>/dev/null || git rev-list --max-parents=0 HEAD | tail -1)}
changed=$( { git diff --name-only "$base"; git ls-files --others --exclude-standard; } | sort -u)
eval "$(scripts/ci_changes.sh <<<"$changed")"
out=$(mktemp -d)
stop() {  # <pid>: a check and everything it started, so an interrupted run leaves no suite behind
  local child; for child in $(pgrep -P "$1"); do stop "$child"; done; kill "$1" 2>/dev/null
}
trap 'for job in $(jobs -p); do stop "$job"; done; rm -rf "$out"' EXIT
trap 'exit 130' INT TERM
python() { [ -x "$1/.venv/bin/python" ] && echo "$PWD/$1/.venv/bin/python" || command -v python3; }
api=$(python services/api); pipe=$(python datapipeline)

names=()
check() {  # check <name> <directory> <command...>
  names+=("$1")
  (cd "$2" && "${@:3}") >"$out/$1" 2>&1 && touch "$out/$1.ok" &
}
if [ "$web" = true ]; then
  check web-lint apps/web npm run -s lint
  check web-types apps/web npx tsc --noEmit
  check web-tests apps/web npx vitest run --maxWorkers=8
fi
if [ "$tests" = true ]; then
  check migrations . python3 scripts/check_migrations.py --base "$base"
  check python-lint . "$api" -m ruff check services/api datapipeline scripts
  check python-types services/api "$api" -m basedpyright
  check api-tests services/api "$api" -m pytest -q -n 3 --dist loadscope --ignore-glob='tests/test_theoeval_*.py'
fi
if grep -qE '^services/api/(theoeval/|tests/test_theoeval_|app/rag/)' <<<"$changed"; then
  check eval-tests services/api bash -c "\"$api\" -m pytest -q -n 3 --dist loadscope tests/test_theoeval_*.py"
fi
failed=0; ran=0
report() {  # waits for the checks started so far and prints each result
  wait
  for name in ${names[@]+"${names[@]}"}; do
    ran=1
    if [ -e "$out/$name.ok" ]; then echo "ok    $name"
    else failed=1; echo "FAIL  $name"; tail -40 "$out/$name" | sed 's/^/      /'; fi
  done
  names=()
}
report
if grep -qE '^(datapipeline|supabase|docs/adr)/' <<<"$changed"; then
  echo "      datapipeline-tests: waiting for the machine-wide suite lock"
  check datapipeline-tests datapipeline flock /tmp/datapipeline-suite.lock "$pipe" -m pytest -q -m "not smoke" -n 2 --dist loadscope
  report
fi
[ $ran = 1 ] || echo "nothing to check: only documentation changed"
exit $failed
