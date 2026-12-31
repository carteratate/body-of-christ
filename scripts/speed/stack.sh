#!/usr/bin/env bash
# One copy of the site for measuring: stack.sh <checkout> <base port> [start|stop|build]
# API on base+1, `next start` on base+2, HTTPS (HTTP/2) on base. Needs the bench database
# on 55432 (README.md). Every model key is a dummy, so no search can run.
set -euo pipefail
dir=$(realpath "$1") base=$2 cmd=${3:-start} state=${SPEED_STATE:-$HOME/.t3/speed}
here=$(dirname "$(realpath "$0")") auth=http://127.0.0.1:54399 run=$state/run-$base
mkdir -p "$run"
ours() { [ -e "$1" ] && [ "$(ps -o lstart= -p "$(head -1 "$1")" 2>/dev/null)" = "$(tail -1 "$1")" ]; }  # the same process, not a later one with its number
note() { printf '%s\n' "$1" "$(ps -o lstart= -p "$1")" >"$2"; }
stop() {
  for f in "$run"/*.pid; do
    [ -e "$f" ] || continue
    if ours "$f"; then kill "$(head -1 "$f")" || true; fi
    rm -f "$f"
  done
}
taken() { ss -ltnH "( sport = :$base or sport = :$((base+1)) or sport = :$((base+2)) )" | grep -q .; }
export NEXT_PUBLIC_SUPABASE_URL=$auth NEXT_PUBLIC_SUPABASE_ANON_KEY=bench NEXT_PUBLIC_POSTHOG_KEY=phc_bench \
  API_URL=http://127.0.0.1:$((base+1)) INTERNAL_API_SECRET=bench NEXT_TELEMETRY_DISABLED=1
case $cmd in
  stop) stop; exit ;;
  build) cd "$dir/apps/web"; exec npm run build ;;
esac
stop
# Another program on these ports could answer for ours, with the live database behind it.
for _ in $(seq 30); do taken || break; sleep .5; done
if taken; then echo "ports $base to $((base+2)) are in use"; exit 1; fi
curl -sf $auth/auth/v1/.well-known/jwks.json >/dev/null || {
  setsid node "$here/auth-stub.mjs" >"$state/auth.log" 2>&1 & echo $! >"$state/auth.pid"; sleep 1; }
[ -e "$state/cert.pem" ] || openssl req -x509 -newkey rsa:2048 -nodes -days 3650 -subj /CN=localhost \
  -keyout "$state/key.pem" -out "$state/cert.pem" 2>/dev/null
cd "$dir/services/api"
env DATABASE_URL=postgresql://postgres@127.0.0.1:55433/tc SUPABASE_PROJECT_URL=$auth SUPABASE_JWT_AUDIENCE=authenticated \
  QDRANT_URL=http://127.0.0.1:9 QDRANT_API_KEY=x COHERE_API_KEY=x OPENAI_API_KEY=x ANTHROPIC_API_KEY=x ANTHROPIC_API_KEY_B= ANTHROPIC_API_KEY_C= ANTHROPIC_API_KEY_D= VOYAGE_API_KEY=x APP_ENV=development \
  setsid .venv/bin/python -m uvicorn app.main:app --port $((base+1)) >"$run/api.log" 2>&1 & note $! "$run/api.pid"
cd "$dir/apps/web"
setsid node_modules/.bin/next start -p $((base+2)) >"$run/web.log" 2>&1 & note $! "$run/web.pid"
setsid node "$here/front.mjs" "$base" $((base+2)) "$state" >"$run/front.log" 2>&1 & note $! "$run/front.pid"
for _ in $(seq 60); do curl -sf http://127.0.0.1:$((base+1))/health >/dev/null && curl -skf https://127.0.0.1:$base/robots.txt >/dev/null && ours "$run/api.pid" && ours "$run/web.pid" && ours "$run/front.pid" && { echo "up https://localhost:$base"; exit; }; sleep .5; done
echo "did not start"; tail -5 "$run"/*.log; exit 1
