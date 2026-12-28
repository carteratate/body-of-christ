"""Experiment 017: two new ways for passages to reach the reranker, each alone against today's search.

``named``: a model names real passages, code looks them up, and they lead what the reranker reads.
``angles``: a model writes three more searches, which join the merge as one new vote.
Approved by Carter on 28 Dec 2026 with the prompts in ``prompts``; plan and results: docs/eval/experiment-017.md.
"""

EXPERIMENT = "exp017"
TODAY, NAMED, ANGLES = "today", "named", "angles"
IDEAS = (NAMED, ANGLES)
