"""Compare models for the final ranking step, from one small spec file.

A spec (``specs/*.yaml``) names the models, the questions and the limits. Everything else is
Experiment 006's: its frozen candidates, production's prompt, decoding and selection rules, the
judging queue, the grades already given, the scores and the dashboard. A model's answers become
one setup of an ordinary final-selection run.

    catalog.yaml  each model's price, limits and settings, with the page and day they were read
    spec          reads and checks a spec, and resolves it to a fingerprinted plan
    providers     one small adapter per provider: production's request, that provider's format
    answers       the saved answers, the paid caller and its ledger
    estimate      what a plan would cost, take and reuse; sends nothing
    build         the run: every model's list for every question
    report        the model table, speed, cost, reliability, trade-offs, repeats
    rehearsal     the whole thing on invented material, offline

How to add a model, change the questions, run and resume: docs/eval/model-comparison.md.
"""
