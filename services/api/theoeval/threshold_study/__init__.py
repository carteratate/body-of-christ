"""What the lowest score shown does to each model's lists (Experiment 008).

A model scores every candidate from 0 to 1 and production drops those under one fixed score.
This replays saved answers under every other cut-off. No model is asked, no list is judged:
the passages' own grades say what each list holds.

- ``replay``  one question's list at every cut-off, through production's own rules;
- ``study``   the curves, what the scores mean, where good passages are lost, and which
  cut-off holds up on questions it was not chosen on;
- ``build``   an ordinary run of a few chosen cut-offs, for the judge.

``python -m theoeval.threshold_study --help``; docs/eval/threshold-study.md.
"""
