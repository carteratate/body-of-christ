"""Subscription-only judging (plan #686 step 2C, issue #691).

    preflight   prove the judge runs on the Claude Code subscription, isolated, or refuse
    rubrics     the passage, set and preference rubrics and the prompts built from them
    anonymity   what the judge may see, and the leak check on every prompt
    splitting   fit jobs in context between intact passages; oversize is unjudgeable
    jobs        question-isolated jobs and their event history
    validation  check an output against its job; build Judgment records
    pools       versioned pools across runs; an unknown passage is never grade 0
    backend     the CLI behind a port; the exact command it runs
    queue       dispatch with ceilings, pause, limits, capped retries and restart

Nothing here runs the real CLI in tests: every process goes through ``backend.CliPort``.
See ``docs/eval/judging.md``.
"""
