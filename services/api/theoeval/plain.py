"""Plain-language labels and one-line meanings for every number the dashboard shows.

Carter reads the dashboard without an evaluation glossary (20 Dec), so every figure carries
a ``label`` (words, not letters) and a ``plain`` line saying what it tells you, beside the
technical ``name`` and ``formula`` the read API already gives. Checked against
``theoeval/scoring.py`` and the judge's rubrics (``theoeval/judge/rubrics.py``).

Words used throughout: a *setup* is one way of running the search (an "arm"); a *grade* is
the judge's 0-4 mark for one passage (4 exceptional, 3 strong, 2 supporting, 1 tangential,
0 irrelevant); a *strong* passage is graded 3 or 4.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from theoeval.records import ArmConfig

PLAIN: dict[str, dict[str, str]] = {
    "Q": {"label": "Overall score",
          "plain": "One number out of 100 for how good the results were: the five parts below, weighted and added."},
    "R": {"label": "Ranking",
          "plain": "Are the best passages near the top? 100 means the best possible order of everything any setup "
                   "found for the question."},
    "Y": {"label": "Useful passages",
          "plain": "How much valuable material it shows. Each strong passage adds, a supporting one adds a "
                   "little, and each adds less than the one before."},
    "P": {"label": "Precision",
          "plain": "How much of what it shows is worth reading: weak or repeated cards pull it down."},
    "C": {"label": "Variety",
          "plain": "Do the passages add different things rather than repeat each other? The judge grades the whole set."},
    "H": {"label": "Usefulness as a whole",
          "plain": "The judge's grade of the whole set as a starting point for the question."},
    "ndcg3": {"label": "Ranking, top 3",
              "plain": "The ranking score counting only the first three cards: what a reader sees first."},
    "ndcg5": {"label": "Ranking, top 5", "plain": "The ranking score counting only the first five cards."},
    "base": {"label": "Points from the passages alone",
             "plain": "Ranking, useful passages and precision together: the part that needs no grade of the whole set."},
    "latency": {"label": "Typical time",
                "plain": "How long a search took from start to finish. The middle value: half were faster."},
    "latency_p95": {"label": "Slow-case time",
                    "plain": "19 searches in 20 took this long or less: how long the slow ones take. With "
                             "few searches it is close to the slowest one."},
    "critical_path": {"label": "Waiting chain",
                      "plain": "The chain of steps the search actually waited on, start to finish. Steps that ran "
                               "at the same time are not added up."},
    "cost_per_attempt": {"label": "Cost per search",
                         "plain": "What one search would cost at the run's fixed prices, failed ones included. An "
                                  "estimate, not money spent."},
    "cost_estimate": {"label": "Estimated cost",
                      "plain": "What all of this setup's searches would cost at the run's fixed prices. Not money "
                               "spent."},
    "cost_shared": {"label": "Reused retrieval",
                    "plain": "The part of this setup's estimated cost that is retrieval bought once and reused "
                             "here: another setup (or an earlier run, or an earlier try) paid for it. It counts in "
                             "the estimate because this setup alone would have had to buy it."},
    "cost_per_success": {"label": "Cost per good search",
                         "plain": "The estimated cost of every search divided by the ones that finished: failures "
                                  "still cost money."},
    "spend": {"label": "Money spent",
              "plain": "Dollars actually paid to providers. Fake calls and judging on a subscription count as $0."},
    "reliability": {"label": "Worked first time",
                    "plain": "Share of searches that finished on the first try, without a retry or fallback. "
                             "100% = all."},
    "experienced_success": {"label": "Worked in the end",
                            "plain": "Share of questions where a search finished normally, after any second try. A "
                                     "search that fell back to a simpler step does not count. 100% = all."},
    "blocks": {"label": "Problems that rule it out",
               "plain": "Problems in what it showed: a wrong author or speaker, a passage that should be hidden "
                        "or is not cleared to show, one outside the chosen collections, or an asked-for passage "
                        "not shown. Any one rules the setup out, whatever its score."},
    "grade_histogram": {"label": "Cards by grade",
                        "plain": "How many shown cards got each grade, 4 (exceptional) down to 0 (irrelevant). A "
                                 "repeated card counts as 0."},
    "strong_precision": {"label": "Share of cards that are strong",
                         "plain": "Of the cards shown, the share graded 3 or 4."},
    "weak_burden": {"label": "Share of cards that waste time",
                    "plain": "Of the cards shown, the share graded 0 or 1, or repeated."},
    "first_strong_rank": {"label": "First strong card at",
                          "plain": "The position of the first card graded 3 or 4. 1 means the very first card."},
    "reciprocal_rank": {"label": "How soon the first strong card comes",
                        "plain": "1 when it is the first card, 0.5 when second, and so on; 0 when there is none."},
    "known_recall": {"label": "Strong passages found",
                     "plain": "Of the strong passages any setup found for the question, the share this one showed."},
    "paired_diff": {"label": "Difference from the comparison setup",
                    "plain": "Average score gap against the setup you compare with, on the same questions. The range "
                             "says how sure: if it crosses 0, the difference may be chance."},
    "transition.efficiency": {"label": "How well it chose",
                              "plain": "Of the best it could have kept from what it was given, the share of value it "
                                       "kept. 100% = it kept the best possible."},
    "transition.topk_efficiency": {"label": "Just keeping the top",
                                   "plain": "The same, if the step had simply kept the top of the list it was given. "
                                            "Compare with \"How well it chose\" to see whether the step helps."},
    "transition.cap_cost": {"label": "Cost of the per-collection limit",
                            "plain": "How much the limit on passages per collection cost, against keeping the best "
                                     "from all collections together. 0% = it cost nothing."},
    "transition.strong_survival": {"label": "Strong passages kept",
                                   "plain": "Of the passages graded 3 or 4 coming in, the share this step kept."},
    "transition.grade4_survival": {"label": "Exceptional passages kept",
                                   "plain": "Of the passages graded 4 coming in, the share this step kept."},
    "transition.low_removed": {"label": "Weak passages removed",
                               "plain": "Of the passages graded 0 or 1 coming in, the share this step removed."},
    "transition.n_in": {"label": "Passages in", "plain": "How many passages the step was given, per question."},
    "transition.n_out": {"label": "Passages out", "plain": "How many it passed on, per question."},
    "transition.unjudged_in": {"label": "Ungraded in", "plain": "Passages coming in that the judge never graded."},
    "transition.unjudged_out": {"label": "Ungraded out", "plain": "Passages going out that the judge never graded."},
    "transition.grade4_in": {"label": "Exceptional in", "plain": "Passages graded 4 coming in, per question."},
    "transition.grade4_out": {"label": "Exceptional out", "plain": "Passages graded 4 going out, per question."},
    "transition.strong_in": {"label": "Strong in", "plain": "Passages graded 3 or 4 coming in, per question."},
    "transition.strong_out": {"label": "Strong out", "plain": "Passages graded 3 or 4 going out, per question."},
    "first_backend_result": {"label": "Time to the first passages found",
                             "plain": "Typical time from the start of a search until the first search path returns "
                                      "passages. Unknown for live runs, which time only paid calls."},
    "first_strong_displayed": {"label": "Time to the first strong card",
                               "plain": "Typical time until a search could show a card graded 3 or 4: when ranking "
                                        "ends, since every card is sent at once. The page itself takes a little longer."},
    "cite_proposed": {"label": "Citations named per question",
                      "plain": "How many passages the AI named per question, such as \"Summa I, q. 2, a. 3\". "
                               "Naming none is allowed: it never has to invent one."},
    "cite_zero_share": {"label": "Questions where it named nothing",
                        "plain": "Share of searches where the AI named no passage. Nothing stands in for it: "
                                 "the fallback below only shows what one would have done."},
    "cite_admitted": {"label": "Cited passages used per question",
                      "plain": "Passages found from the AI's citations that went into the search: found in the "
                               "corpus, allowed to be shown, inside the chosen collections, and within the limit."},
    "cite_found_by_retrieval": {"label": "Also found by the normal search",
                                "plain": "Share of the cited passages the normal search found on its own anyway. "
                                         "High means the citations add little the search did not already have."},
    "cite_new_strong": {"label": "New strong passages per question",
                        "plain": "Cited passages graded 3 or 4 that production did not show for the same question: "
                                 "either it never found them, or it found them and cut them."},
    "cite_new_strong_shown": {"label": "New strong passages shown per question",
                              "plain": "Of those new strong passages, the ones this setup actually showed the reader."},
    "cite_new_exceptional": {"label": "New exceptional passages per question",
                             "plain": "The new strong passages graded 4, the best grade, counted on their own."},
    "cite_q_delta": {"label": "Score against production",
                     "plain": "This setup's overall score minus production's, on the questions both answered. "
                              "Above 0: better. The Quality view says how sure that is."},
    "cite_fallback_q_delta": {"label": "Score against production, with a fallback",
                              "plain": "The same, if the search had fallen back to production whenever fewer than "
                                       "this many cited passages were found. No fallback ran: this is worked out "
                                       "afterwards."},
    "cite_added_cost": {"label": "Cost added by the citations",
                        "plain": "What the AI's citation request and the lookup cost per search, at the run's fixed "
                                 "prices. Unknown when none of those calls has a price."},
    "cite_proposer_ms": {"label": "Time to name the passages",
                         "plain": "Typical time the AI took to answer with its citations."},
    "cite_time_delta": {"label": "Time against production",
                        "plain": "How much longer this setup's typical search takes than production's (negative: "
                                 "quicker)."},
    "cite_cost_delta": {"label": "Cost against production",
                        "plain": "How much more each search costs than production's, every call counted: a setup "
                                 "that skips the normal search can come out cheaper."},
    "cite_shown_share": {"label": "Cards that came from citations",
                         "plain": "Share of the cards this setup showed that were passages the AI named (new or "
                                  "not)."},
    "cite_worked": {"label": "Searches that finished",
                    "plain": "Share of this setup's searches that finished normally. 100% = all."},
    "transition.redundant_out": {"label": "Repeats kept",
                                 "plain": "Passages this step kept whose text repeats another one it kept, per "
                                          "question. On the cards shown, also the cards the judge called repeats."},
    "stage_cost": {"label": "Cost of this step",
                   "plain": "What this step's paid calls would cost per search, at the run's fixed prices. Unknown "
                            "when none of its calls has a price."},
    "stage_critical_delay": {"label": "Wait added by this step",
                             "plain": "How long the reader waits on this step per search. Calls that run while "
                                      "something slower runs alongside add nothing."},
    "bypass_q_delta": {"label": "Score gained by this step",
                       "plain": "This setup's overall score minus the score of the same setup with only this step "
                                "skipped, on the same questions. Above 0: the step helps."},
    "bypass_cost_delta": {"label": "Cost added by this step",
                          "plain": "This setup's cost per search minus the same setup's with only this step "
                                   "skipped. Unknown when either has no priced calls."},
    "bypass_path_delta": {"label": "Wait added by this step, against skipping it",
                          "plain": "This setup's typical wait minus the same setup's with only this step skipped "
                                   "(the difference of the two middle values)."},
    "judge_done": {"label": "Grading done",
                   "plain": "Share of the planned grading jobs that have an answer."},
    "judge_left": {"label": "Grading left",
                   "plain": "Grading jobs not done yet: never tried, paused at a subscription limit, or waiting."},
    "judge_failed_tries": {"label": "Failed grading tries",
                           "plain": "Tries that gave unusable output, hit an error or were cut off. Each job gets a "
                                    "limited number."},
    "pool_coverage": {"label": "Passages graded",
                      "plain": "Of the passages that need a grade for this run, the share that has one. Ungraded "
                               "passages are unknown, never counted as 0."},
}
for _k in (1, 3, 5, 10):
    PLAIN[f"hit@{_k}"] = {"label": f"Strong card in the first {_k}",
                          "plain": f"Share of searches with a card graded 3 or 4 among the first {_k} shown."}


def add_plain(definitions: dict[str, dict[str, str]]) -> None:
    """Give every definition its ``label`` and ``plain`` line; one without either is an error."""
    missing = sorted(set(definitions) - set(PLAIN))
    if missing:
        raise KeyError(f"no plain-language text for {missing}")
    for k, d in definitions.items():
        d.update(PLAIN[k])


# A setup's three switches, short (ArmConfig: hyde, dedicated_rerank, listwise_rerank). The
# dashboard's legend (apps/eval-dashboard/src/lib/plain.ts) says what each does.
SWITCHES = (("hyde", "sample-answer search"), ("dedicated_rerank", "Cohere reorder"),
            ("listwise_rerank", "AI final pick"))


def arm_meaning(arm: ArmConfig) -> str:
    """A setup's switches in plain words; the production control and the all-on setup say so."""
    from theoeval.citation_arms import parse

    if (cite := parse(arm.pipeline)) is not None:
        return cite.meaning()
    parts = " · ".join(f"{text} {'on' if getattr(arm, key) else 'off'}" for key, text in SWITCHES)
    if arm.pipeline and not arm.pipeline.startswith("fastlane_") and "production" in arm.label.lower():
        return f"today's production search, unchanged, as the yardstick ({parts})"
    return parts + (" (= production's switches)" if arm.code == "111" else "")
