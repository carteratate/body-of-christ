#!/usr/bin/env bash
# Makes a fresh worktree runnable: links the gitignored env files and corpus data from
# the main checkout, then installs web and API dependencies.
# Usage: run from anywhere inside the worktree. --datapipeline also builds that venv.
set -euo pipefail

wt=$(git rev-parse --show-toplevel)
main=$(dirname "$(git rev-parse --path-format=absolute --git-common-dir)")
if [ "$wt" = "$main" ]; then
  echo "This is the main checkout; run it inside a worktree." >&2; exit 1
fi

link() {  # link <path relative to the repo root>
  if [ -e "$main/$1" ] && [ ! -e "$wt/$1" ]; then
    mkdir -p "$(dirname "$wt/$1")"
    ln -s "$main/$1" "$wt/$1"
    echo "linked $1"
  fi
}
for f in apps/web/.env.local services/api/.env datapipeline/.env \
         datapipeline/sources datapipeline/releases/snapshots datapipeline/cache.db; do
  link "$f"
done

export NVM_DIR="$HOME/.nvm"
[ -s "$NVM_DIR/nvm.sh" ] && . "$NVM_DIR/nvm.sh"

# Dependencies are hard-linked from one shared copy per lock file, so a worktree costs
# seconds and almost no disk (a private copy was about 1.7 GB). Later installs are safe:
# installers replace files, and the shared npm files are read-only so nothing can change
# them in place.
uv=$(command -v uv || true)
if [ -z "$uv" ]; then
  uv="$HOME/.local/share/home-server/uv/bin/uv"
  [ -x "$uv" ] || { python3 -m venv "${uv%/bin/uv}" && "${uv%/uv}/pip" install -q uv; }
fi

node_deps() {  # node_deps <app directory>
  local app="$wt/$1" key store tmp
  key=$({ node --version; cat "$app/package.json" "$app/package-lock.json"; } | sha256sum | cut -c1-16)
  store="${XDG_CACHE_HOME:-$HOME/.cache}/theocorpus-node/$key"
  if [ ! -d "$store/node_modules" ]; then
    mkdir -p "$(dirname "$store")"
    tmp=$(mktemp -d "$store.XXXXXX")
    cp "$app/package.json" "$app/package-lock.json" "$tmp/"
    [ ! -f "$app/.npmrc" ] || cp "$app/.npmrc" "$tmp/"
    (cd "$tmp" && npm ci --no-audit --no-fund)
    find "$tmp/node_modules" -type f -exec chmod a-w {} +
    mv -T "$tmp" "$store" 2>/dev/null || rm -rf "$tmp"  # another worktree got there first
  fi
  touch "$store"
  rm -rf "$app/node_modules"
  cp -al "$store/node_modules" "$app/node_modules"
}

python_deps() {  # python_deps <directory> <lock file>
  # A borrowed environment (a link to another worktree's) is let go, never rebuilt in place.
  [ ! -L "$wt/$1/.venv" ] || rm "$wt/$1/.venv"
  "$uv" venv -q --clear --seed --python "$(command -v python3)" "$wt/$1/.venv"
  "$uv" pip install -q --python "$wt/$1/.venv/bin/python" --require-hashes -r "$wt/$1/$2"
}

node_deps apps/web
python_deps services/api requirements-dev.lock
"$uv" pip install -q --python "$wt/services/api/.venv/bin/python" --no-deps -e "$wt/services/api"
if [ "${1:-}" = "--datapipeline" ]; then
  python_deps datapipeline requirements.lock
fi
echo "worktree ready: $wt"
