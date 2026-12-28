"""Experiment 017: two new ways for passages to reach the reranker, each alone against today's search.

``named``: a model names real passages, code looks them up, and they lead what the reranker reads.
``angles``: a model writes three more searches, which join the merge as one new vote.
``straight``: named passages go past the reranker to the first ranking call, at most 30 a search (Carter, 27 Dec 2026,
after ``named`` showed the reranker's cut dropping most good finds). Everything else is today's search.
Approved by Carter with the prompts in ``prompts``; plan and results: docs/eval/experiment-017.md.
"""

EXPERIMENT = "exp017"
TODAY, NAMED, ANGLES, STRAIGHT = "today", "named", "angles", "straight"
IDEAS = (NAMED, ANGLES)      # the two compared by what reaches the ranking
ALL = (*IDEAS, STRAIGHT)
