"""Experiment 013: the live site's lists with Rerank 5 Pro (PR #882) against the lists it gave just before.

The new side is production's own runner (``live``), from the saved searches; the old side is Experiment
012's saved "today" lists, proven to be what the code before #882 gives (``old_side``). ``compare`` holds
the rule, committed before anything was bought. Report: docs/eval/experiment-013.md.
"""

EXPERIMENT = "exp013"
