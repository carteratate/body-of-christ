"""The setups of Experiment 006: which saved ranking each uses and which rules it keeps."""

from __future__ import annotations

from collections.abc import Collection, Mapping
from dataclasses import dataclass
from typing import Any

from theoeval.final_selection.prompts import HOLISTIC, PRODUCTION

COHERE = "cohere"  # a ranking source beside the two prompts: the Cohere scores as they stand


@dataclass(frozen=True)
class Policy:
    """The three selection rules under test, and the score a passage needs to be shown at all.
    Everything else (merging of near-identical neighbours, the last-resort minimum) is kept in
    every setup."""

    source_cap: bool = True   # at most 2 passages per work (or chapter)
    guarantee: bool = True    # each collection with something fit to show gets one passage
    quota: bool = True        # at most 3 passages per collection
    floor: float | None = None  # lowest score shown; None is the site's own, as the ranking applied it
    # What replaces the three rules: ``site`` is the site's own choice (``rag/steps/site_choice.py``), ``listed``
    # shows the passages the ranking marked fit, in its order, because a second call already chose them.
    chooser: str | None = None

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
SITE = Policy(source_cap=False, guarantee=False, quota=False, chooser="site")
LISTED = Policy(source_cap=False, guarantee=False, quota=False, chooser="listed")
QUOTA_ONLY = Policy(source_cap=False, guarantee=False)

A, B = "A-cohere-only", "B-production"
C1, C2, C3, C4 = "C1-no-source-cap", "C2-no-guarantee", "C3-no-quota", "C4-relaxed"
C5 = "C5-guarantee-only"
C6 = "C6-quota-only"
E, F, G = "E-holistic-relaxed", "F-holistic-constrained", "G-holistic-quota-only"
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
# Added after the development-30 results were read, so what it shows is exploratory. A run holds
# it only when built with ``--follow-up``; the experiment's own stages keep their eight setups.
FOLLOW_UP: tuple[Arm, ...] = (
    Arm(C5, "C5", "Today's ranking, only the guaranteed collections",
        "The same AI answer as production, without the limits per work and per collection. The rule that "
        "gives every collection with something fit to show one place is kept.",
        PRODUCTION, Policy(source_cap=False, quota=False)),
)
WITH_FOLLOW_UP = (*ARMS[:6], *FOLLOW_UP, *ARMS[6:])

# The final study (Carter, 24 Dec 2026). Readers choose how many passages they get from each
# collection, so the limit per collection is the product's promise and not up for removal.
# These two drop only the rules that are the site's own editing.
FINAL: tuple[Arm, ...] = (
    Arm(C6, "C6", "Today's ranking, only the reader's limit per collection",
        "The same AI answer as production. The reader's chosen number of passages per collection is kept; the limit "
        "per work and the place for every collection are not.", PRODUCTION, QUOTA_ONLY),
    Arm(G, "G", "New prompt, only the reader's limit per collection",
        "The new prompt's answer. The reader's chosen number of passages per collection is kept; the limit per work "
        "and the place for every collection are not.", HOLISTIC, QUOTA_ONLY),
)
EVERY = (*WITH_FOLLOW_UP[:7], FINAL[0], *WITH_FOLLOW_UP[7:], FINAL[1])
BY_ID = {a.arm_id: a for a in EVERY}
# Every setup the site could ship: it asks the final AI step and keeps the reader's limit.
SHIPPABLE = tuple(a for a in EVERY if a.policy.quota and a.ranking != COHERE)

# (first, second, what the difference tells). Declared before any result: these are the
# comparisons the report leads with, and anything else is exploratory.
COMPARISONS: tuple[tuple[str, str, str], ...] = (
    (A, B, "Adding the final AI step"),
    (B, C1, "Removing the limit per work"),
    (B, C2, "Removing the place for every collection"),
    (B, C3, "Removing the limit per collection"),
    (B, C4, "Removing all three rules"),
    (C4, E, "The new prompt, when there are no rules"),
    (B, F, "The new prompt, with the rules kept"),
    (F, E, "Removing the rules from the new prompt's ranking"),
    (B, E, "The whole change: the new prompt and no rules"),
)
FOLLOW_UP_COMPARISONS: tuple[tuple[str, str, str], ...] = (
    (B, C5, "Removing both limits, keeping every collection's place"),
    (C4, C5, "Putting back a place for every collection"),
)
# Named before C6 or G was built, but on questions whose other results were known: exploratory.
FINAL_COMPARISONS: tuple[tuple[str, str, str], ...] = (
    (B, C6, "Removing the site's own two rules, today's prompt"),
    (F, G, "Removing the site's own two rules, new prompt"),
    (C6, G, "The new prompt, when only the reader's limit is kept"),
    (B, G, "The whole change: the new prompt, only the reader's limit kept"),
    (C2, C6, "Removing the limit per work, once no collection has a guaranteed place"),
    (C1, C6, "Removing the place for every collection, once there is no limit per work"),
)
# Reversible pairs judged side by side, both ways round.
HEAD_TO_HEAD = ((B, E), (B, C4))
FOLLOW_UP_HEAD_TO_HEAD = ((B, C5), (C4, C5))
FINAL_HEAD_TO_HEAD = ((B, C6), (B, G), (C6, G), (F, G))
# prompt x rules: (production, rules), (production, none), (new, rules), (new, none)
FACTORIAL = {"today_rules": B, "today_free": C4, "new_rules": F, "new_free": E}
# The final study's two tables of four. Each: (neither change, first change, second, both).
FINAL_FACTORIALS = {
    "prompt_and_rules": {"first": "Removing the site's own two rules", "second": "The new prompt", "cells": (B, C6, F, G)},
    "work_and_place": {"first": "Removing the limit per work", "second": "Removing the place for every collection",
                       "cells": (B, C1, C2, C6)},
}


def asked(arms: Collection[str]) -> list[tuple[str, str, str]]:
    """The comparisons a run holding ``arms`` can make, the declared ones first."""
    return [c for c in (*COMPARISONS, *FOLLOW_UP_COMPARISONS, *FINAL_COMPARISONS) if {c[0], c[1]} <= set(arms)]


def side_by_side(arms: Collection[str]) -> list[tuple[str, str]]:
    return [p for p in (*HEAD_TO_HEAD, *FOLLOW_UP_HEAD_TO_HEAD, *FINAL_HEAD_TO_HEAD) if set(p) <= set(arms)]


@dataclass(frozen=True)
class Design:
    """What a run compares: its setups, the declared comparisons and the one setup the others are
    read against. Experiment 006's runs are described by the lists above; any later run says it
    in its own manifest (``scope["design"]``), so the analysis needs no new code for one."""

    experiment: str
    arms: tuple[Arm, ...]
    comparisons: tuple[tuple[str, str, str], ...]
    head_to_head: tuple[tuple[str, str], ...]
    baseline: str
    declared: frozenset[tuple[str, str, str]]
    planned: int  # comparisons the strict range allows for

    @property
    def by_id(self) -> dict[str, Arm]:
        return {a.arm_id: a for a in self.arms}

    def scope(self) -> dict[str, Any]:
        """As a manifest keeps it. The setups themselves are the manifest's ``arms``."""
        return {"baseline": self.baseline, "comparisons": [list(c) for c in self.comparisons],
                "head_to_head": [list(p) for p in self.head_to_head]}


def declare(experiment: str, arms: Collection[Arm], baseline: str, comparisons: Collection[tuple[str, str, str]],
            head_to_head: Collection[tuple[str, str]] = ()) -> Design:
    """A design whose every comparison was declared with it."""
    known, has = {a.arm_id for a in arms}, tuple(comparisons)
    if unknown := {baseline, *(x for c in has for x in c[:2]), *(x for p in head_to_head for x in p)} - known:
        raise ValueError(f"the design names setups it does not hold: {sorted(unknown)}")
    return Design(experiment, tuple(arms), has, tuple(head_to_head), baseline, frozenset(has), max(1, len(has)))


def design_of(manifest: Any) -> Design:
    """The design of a built run, from its manifest."""
    ids = [a.arm_id for a in manifest.arms]
    saved: Mapping[str, Any] | None = manifest.scope.get("design")
    if saved is None:
        has = tuple(asked(ids))
        return Design(manifest.scope.get("experiment", "exp006"), tuple(a for a in EVERY if a.arm_id in ids), has,
                      tuple(side_by_side(ids)), B, frozenset(COMPARISONS), max(len(COMPARISONS), len(has)))
    arms = tuple(Arm(a.arm_id, a.settings["letter"], a.label, a.settings["plain"], a.settings["ranking"],
                     Policy(a.settings["source_cap"], a.settings["guarantee"], a.settings["quota"],
                            a.settings.get("floor"), a.settings.get("chooser"))) for a in manifest.arms)
    return declare(manifest.scope["experiment"], arms, saved["baseline"], [(a, b, why) for a, b, why in saved["comparisons"]],
                   [(a, b) for a, b in saved["head_to_head"]])
