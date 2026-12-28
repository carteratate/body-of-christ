"""Experiment 006: how close does the final selection come to the best set its candidates allow?

Every question's candidates are frozen as they reach the final ranking step (``freeze``).
Eight setups then choose from exactly those candidates (``arms``): six replay one of two
saved model answers under different selection rules, one skips the model, and one, the
judge's-pick reference, is built from the grades afterwards (``oracle``). Nothing here
changes ``app/``: the setups call production's own step functions.

    freeze     the frozen input of one question, and the read-only live step that makes it
    prompts    the experiment's one new ranking prompt, versioned
    responses  the saved model answers, their replay, and the paid caller
    arms       the setups and the selection rules each one keeps
    select     one setup's list, through production's step functions, with its trace
    build      a run directory of every setup's list, for judging and the dashboard
    judging    reuse of earlier grades and the judging plan
    oracle     the judge's-pick reference
    analysis   the experiment's measures

The design, methods and commands are in docs/eval/experiment-006.md.
"""

import re

EXPERIMENT = "exp006"


def is_experiment_run(name: str) -> bool:
    """Whether a run belongs to a final-selection experiment (``exp006-...``, ``exp007-...``).
    Their judging runs share one pool of grades, so one experiment's answers serve the next."""
    return re.match(r"exp\d{3}\b", name) is not None
