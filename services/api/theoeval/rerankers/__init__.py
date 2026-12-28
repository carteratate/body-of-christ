"""Experiment 012: would a newer reranker give readers better lists?

    providers  the four rerankers, their request and price, over plain HTTP
    study      part 1: the scores, the two ways of choosing, the grading and the rule for going on
    lists      part 2: the chosen setup's whole lists beside today's, and the rule for switching
    rehearsal  both parts on invented data behind a stand-in transport

Design, rules and results: docs/eval/experiment-012.md.
"""

EXPERIMENT = "exp012"
