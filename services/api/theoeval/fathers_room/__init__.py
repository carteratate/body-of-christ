"""Experiment 020: more room for the Church Fathers, less for passages that never help.

Against today's site, the whole idea (approved by Carter, 29 Dec 2026):

* the Summa's objections are left out of the search, so Cohere reads other Summa passages in their place;
* every search of the Church Fathers goes 150 deep instead of 50, Cohere reads two calls' worth, and the best 22 go on, not 10;
* Church law sends on its best 4, not 10.

The other six collections, the Roman Curia included, and everything after Cohere stay as they are.
Step 1 (``reach``): which passages gain and lose a place before the first ranking call, and their grades. No OpenAI calls.
Plan and results: docs/eval/experiment-020.md.
"""

EXPERIMENT = "exp020"
SUMMA, FATHERS, LAW = "summa", "church-fathers", "church-law"
DEPTH = {SUMMA: 50, FATHERS: 150}        # results of each search
UNITS = {SUMMA: 1, FATHERS: 2}           # Cohere calls' worth of text read
PLACES = {FATHERS: 22, LAW: 4}           # everything else keeps today's 10
TODAY_PLACES = 10
PASS = 15                                # exceptional passages gained less those lost, over the 30 questions, for step 2
EXCEPTIONAL, STRONG = 4, 3
