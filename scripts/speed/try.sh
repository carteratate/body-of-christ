#!/usr/bin/env bash
# Build a checkout, serve it, measure it: try.sh <checkout> <port> <name> [measure.mjs options]
set -euo pipefail
here=$(dirname "$(realpath "$0")") dir=$1 port=$2 name=$3 out=${SPEED_STATE:-$HOME/.t3/speed}; shift 3
"$here/stack.sh" "$dir" "$port" build >"$out/build-$name.log" 2>&1 || { tail -40 "$out/build-$name.log"; exit 1; }
"$here/stack.sh" "$dir" "$port"
node "$here/measure.mjs" --base "https://localhost:$port" --out "$out/$name.json" "$@"
