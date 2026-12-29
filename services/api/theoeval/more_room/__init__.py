"""Experiment 019: does the reader's list get better when Terra reads more passages, and when collections share places?

Three setups on the 30 questions of Experiment 018, over nine collections (approved by Carter, 28 Dec 2026):

``today``   the live site: each collection's best 10 go to the first ranking call, and Terra reads the best 30.
``longer``  the same, but Terra reads the best 60.
``shared``  Terra reads the best 60, and the collections share 90 places: each keeps its best 5, the highest reranker
            scores take the rest, and none gets more than 20.

Nothing else changes: searches, reranker scores, cut-offs, named passages, prompts, models, at most 20 shown.
Plan and results: docs/eval/experiment-019.md.
"""

EXPERIMENT = "exp019"
TODAY, LONGER, SHARED = SETUPS = ("today", "longer", "shared")
PAIRS = ((TODAY, LONGER), (LONGER, SHARED), (TODAY, SHARED))
READS = {TODAY: 30, LONGER: 60, SHARED: 60}     # passages the second ranking call reads
PLACES, LEAST, MOST = 90, 5, 20                 # shared by all collections; for each, at least and at most
