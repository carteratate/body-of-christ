# theoeval dashboard

A local, read-only view of evaluation runs (#686, step 1 #688). It is never deployed and
has no production credentials: it reads only the Parquet tables `theoeval` exports under
`$THEOEVAL_HOME` (default `~/.local/share/theoeval`), through the Python read API in
`services/api/theoeval/readapi.py`.

## From a clean checkout

Once, set up the API's virtualenv as the root README says (`services/api/.venv` with
`requirements-dev.lock`). Node 20 or later must be installed. Then:

```sh
cd services/api
.venv/bin/python -m theoeval sample      # 1. build the sample artifacts (offline, fakes only)
.venv/bin/python -m theoeval dashboard   # 2. open the dashboard: http://localhost:3100
```

The second command needs the npm registry once, for its first `npm ci`; after that nothing
here touches the network. The first command runs the prayer fixture's two arms (`a111`, production's shape, and
`a110`, without the listwise step) through the step 0 contracts into a new run directory,
scores both with the `original-v1` and `position-v1` profiles, and exports the tables. The
second starts the read API on 127.0.0.1:8765, builds this app and serves it on
127.0.0.1:3100. Ctrl-C (or a TERM) stops both. A busy port is refused, never shared.

`--host 0.0.0.0` makes the dashboard reachable from other machines (the read API stays on
127.0.0.1). `--dev` runs `next dev` instead, for working on the app: localhost only, and it
is not offline (Next checks registry.npmjs.org for a newer version whenever a browser
connects, with no switch to stop it).

## What it shows

- **Runs**: every exported run, with what in it is synthetic.
- **Overview**: the leaderboard (Q and its five components per arm, median and P95
  end-to-end time, spend, completion), Q against time, and the questions.
- **Question inspector**: per arm, the displayed cards with their grades and text, the
  passages it lost, its stage flow with the grades surviving and cut at each stage, and
  both profiles' scores. Click a lost passage (or focus it and press Enter; arrow keys
  move, Escape closes) to see the stage that removed it, the recorded reason, and its path
  through every stage. A listwise omission says "not selected" with no invented reason.

Every exclusion is listed with its reason: a failed attempt, an unjudged card, a missing
set judgment, or a pool with nothing relevant (flagged for gap analysis). Arms are averaged
only over the questions every arm scored.

Every view starts with the run's indicators (fixture, replay, synthetic judgments, fake
providers, mode). Every score heading opens its definition.

**Scoring profile**: change a weight, the signal variant or the yield scale and both arms
are rescored at once by the read API, from the same judgments with the same code as the
frozen scores, with no model call. The panel says EXPLORATORY while it differs from the
frozen profile; nothing is saved, and Reset (or a reload) returns to it.

## Development

```sh
npm run lint && npm run typecheck && npm test
EVAL_API_URL=http://127.0.0.1:8765 npm run dev -- -H 127.0.0.1 -p 3100
```

Server components read the API through `src/lib/api.ts`; client components go through the
GET-only proxy `src/app/api/[...path]/route.ts`, so the browser never reaches the Python
process. Next's telemetry is off in every script.
