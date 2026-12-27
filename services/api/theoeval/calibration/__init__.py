"""Judge calibration (plan #686 step 4a, issue #694): what to judge, the job plan, the
subscription forecast and the agreement report.

    sources    captured runs (records plus texts.jsonl) that calibration draws from
    manifest   ten varied questions, ~100 pairs, 20 sets, 10 comparisons, with reasons
    plan       jobs for batch sizes 1/5/10/25, three repeats, both preference sides;
               the forecast Carter reads before starting
    agreement  exact, within-one, severe, weighted kappa, order effects, side reversals

Everything here is offline. Judging goes through ``theoeval.judge``'s queue, behind its
preflight. See ``docs/eval/judging.md``, "Calibration".
"""
