"""The setups of Experiment 006: which saved ranking each uses and which rules it keeps."""

from __future__ import annotations

from dataclasses import dataclass

from theoeval.final_selection.prompts import HOLISTIC, PRODUCTION

COHERE = "cohere"  # a ranking source beside the two prompts: the Cohere scores as they stand


@dataclass(frozen=True)
class Policy:
    """The three selection rules under test. Everything else (eligibility floor, merging of
    near-identical neighbours, the last-resort minimum) is kept in every setup."""

    source_cap: bool = True   # at most 2 passages per work (or chapter)
    guarantee: bool = True    # each collection with something fit to show gets one passage
    quota: bool = True        # at most 3 passages per collection

    @property
    def dropped(self) -> tuple[str, ...]:
        return tuple(n for n in ("source_cap", "guarantee", "quota") if not getattr(self, n))


@dataclass(frozen=True)
class Arm:
    arm_id: str
    letter: str  # the experiment brief's name for it
    label: str
    plain: str   # what it is, for a reader who knows nothing of the experiment
    ranking: str  # COHERE or a prompt name
    policy: Policy


ALL, NONE = Policy(), Policy(source_cap=False, guarantee=False, quota=False)

A, B = "A-cohere-only", "B-production"
C1, C2, C3, C4 = "C1-no-source-cap", "C2-no-guarantee", "C3-no-quota", "C4-relaxed"
E, F = "E-holistic-relaxed", "F-holistic-constrained"
D = "D-judge-pick"  # not an arm: built from the grades (oracle.py), never ranked beside these

ARMS: tuple[Arm, ...] = (
    Arm(A, "A", "No final AI ranking",
        "Skips the final AI step. Candidates stay in the order of the scoring model before it (Cohere), "
        "and production's three rules pick from that order.", COHERE, ALL),
    Arm(B, "B", "Production today",
        "What the site does now: the final AI step (Luna) scores the candidates with today's prompt, "
        "then the three rules pick.", PRODUCTION, ALL),
    Arm(C1, "C1", "Today's ranking, no limit per work",
        "The same AI answer as production, without the rule that allows at most 2 passages from one work.",
        PRODUCTION, Policy(source_cap=False)),
    Arm(C2, "C2", "Today's ranking, no guaranteed collections",
        "The same AI answer as production, without the rule that gives every collection a place.",
        PRODUCTION, Policy(guarantee=False)),
    Arm(C3, "C3", "Today's ranking, no limit per collection",
        "The same AI answer as production, without the rule that allows at most 3 passages from one collection.",
        PRODUCTION, Policy(quota=False)),
    Arm(C4, "C4", "Today's ranking, none of the three rules",
        "The same AI answer as production, simply taking its highest-ranked passages.", PRODUCTION, NONE),
    Arm(E, "E", "New prompt, none of the three rules",
        "The same AI model with a new prompt that asks it to weigh the selection as a whole, "
        "simply taking its highest-ranked passages.", HOLISTIC, NONE),
    Arm(F, "F", "New prompt, with the three rules",
        "The new prompt's answer, with production's three rules picking from it.", HOLISTIC, ALL),
)
BY_ID = {a.arm_id: a for a in ARMS}

# (first, second, what the difference tells). Declared before any result: these are the
# comparisons the report leads with, and anything else is exploratory.
COMPARISONS: tuple[tuple[str, str, str], ...] = (
    (A, B, "What the final AI step adds"),
    (B, C1, "What the limit per work does"),
    (B, C2, "What guaranteeing every collection does"),
    (B, C3, "What the limit per collection does"),
    (B, C4, "What the three rules do together"),
    (C4, E, "What the new prompt does without the rules"),
    (B, F, "What the new prompt does with the rules"),
    (F, E, "What the rules do to the new prompt's ranking"),
    (B, E, "The whole change: new prompt and no rules, against production"),
)
# Reversible pairs judged side by side, both ways round.
HEAD_TO_HEAD = ((B, E), (B, C4))
# prompt x rules: (production, rules), (production, none), (new, rules), (new, none)
FACTORIAL = {"today_rules": B, "today_free": C4, "new_rules": F, "new_free": E}
