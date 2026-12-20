"""TheoCorpus evaluation platform (issue #686).

Offline tooling, never deployed: the API image copies only ``app/``. Step 0 (#687) fixes
the shared contracts every later step builds on:

- ``records``    the eight versioned record types (Case, Manifest, Attempt, Passage,
                 StageEvent, ProviderSpan, Judgment, Score) and the arm configuration;
- ``artifacts``  the run-directory layout: append-only JSONL, atomic writes, outside Git;
- ``policy``     who may be called in a run (offline, subscription, paid) and spend caps;
- ``fakes``      deterministic providers that serve a fixture and never touch the network;
- ``fixture``    loads and checks a committed fixture (``fixtures/prayer``).

Step 1 (#688) adds the vertical slice on top: ``sample`` (a fixture's arms through the
fakes into a run), ``scoring_run`` (scores from a run's records), ``export`` (Parquet tables
for DuckDB), ``readapi`` (the read-only API) and the CLI, ``python -m theoeval``. The
dashboard is ``apps/eval-dashboard``.
Step 2A (#689) adds ``suites``: the benchmark cases, named suites, search scenarios,
execution plans, cache fingerprints and restart recovery.

The contract note is ``docs/eval/eval-platform-contracts.md``.
"""
