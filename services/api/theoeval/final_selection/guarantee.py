"""What keeping a place for every collection buys, card by card: setup C5 against C4.

Both start from the same ranking and end at the same number of cards. A card is in C5 and
not in C4 for one of two reasons, and they are not the same rule:

- ``brought_in``: production's guarantee added it. Its score was under the minimum for being
  shown (0.30) but at least the guarantee's own (0.25), and nothing else came from its
  collection.
- ``held_at_cut``: it had passed the minimum, but its place came after the cut to the matched
  number of cards. The experiment's cut spares a collection's last card while another can go
  (``select.trim``). Production has no such cut, so this part is the experiment's own reading
  of "a place for every collection", not a rule running on the site.

Which card made way for which cannot be known when several change at once: the lowest-ranked
cards go, whatever came in. They are paired in ranking order for reading only.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from statistics import mean
from typing import Any

from theoeval.final_selection.arms import C4, C5
from theoeval.final_selection.prompts import PRODUCTION
from theoeval.final_selection.weights import PARTS, paired

STRONG, USEFUL = 3, 2
BANDS = ((0.25, 0.30), (0.30, 0.45), (0.45, 0.60), (0.60, 1.01))  # Luna's score; the guarantee asks for 0.25
DIFFERENT = ("distinct", "corroboration")  # what the judge calls new, or an independent witness


def _card(q: Mapping[str, Any], cand: Mapping[str, Any], arm: str) -> dict[str, Any]:
    """One card as ``arm`` showed it. The label is the judge's, given while reading that list."""
    s, rank = q["setups"][arm], cand["rankings"][PRODUCTION]
    label = ((s["whole_list"] or {}).get("labels") or {}).get(cand["passage_id"]) or {}
    return {"passage_id": cand["passage_id"], "work": cand["work"], "collection": cand["collection"],
            "grade": cand["grade"], "luna_score": rank["score"], "luna_rank": rank["rank"],
            "label": label.get("label"), "reason": label.get("reason"), "insight": label.get("insight"),
            "place": s["shown"].index(cand["passage_id"]) + 1}


def swap(q: Mapping[str, Any]) -> dict[str, Any] | None:
    """What C5 changed in C4's list for one question, or None when it changed nothing."""
    x, y = q["setups"][C4], q["setups"][C5]
    by_id = {c["passage_id"]: c for c in q["candidates"]}
    came = [i for i in y["shown"] if i not in x["shown"]]
    went = [i for i in x["shown"] if i not in y["shown"]]
    if not came and not went:
        return None
    before = {by_id[i]["collection"] for i in x["shown"]}
    after = {by_id[i]["collection"] for i in y["shown"]}
    introduced = [{**_card(q, by_id[i], C5), "how": "brought_in" if i in y["guaranteed"] else "held_at_cut",
                   "new_collection": by_id[i]["collection"] not in before} for i in came]
    a, b = x["measures"] or {}, y["measures"] or {}
    return {
        "case_id": q["case_id"], "question": q["question"], "family": q["family"],
        "introduced": introduced, "displaced": [_card(q, by_id[i], C4) for i in went],
        "collections": [len(before), len(after)], "gained": sorted(after - before), "lost": sorted(before - after),
        "change": {m: None if a.get(m) is None or b.get(m) is None else b[m] - a[m] for m in ("Q", "base", *PARTS)},
        "prefers": q["preferences"].get(f"{C4}>{C5}", {}).get("result"),
    }


def _tally(cards: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    return {
        "cards": len(cards), "grades": dict(Counter(str(c["grade"]) for c in cards)),
        "labels": dict(Counter(c["label"] or "not_judged" for c in cards)),
        "mean_grade": mean(c["grade"] for c in cards) if cards else None,
        "strong": sum(c["grade"] >= STRONG for c in cards), "supporting": sum(c["grade"] == USEFUL for c in cards),
        "weak": sum(c["grade"] < USEFUL for c in cards),
        # Worth its place: useful by itself, and new beside the others or a second witness.
        "useful_and_different": sum(c["grade"] >= USEFUL and c["label"] in DIFFERENT for c in cards),
        "redundant": sum(c["label"] in ("repetition", "none") for c in cards),
    }


def study(questions: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """The swaps over all open, fully graded questions, and their effect with and without
    production's own guarantee having acted."""
    rows = [q for q in questions if q["profile"] == "open" and q["complete"]]
    swaps = [s for q in rows if (s := swap(q))]
    acted = {s["case_id"] for s in swaps if any(c["how"] == "brought_in" for c in s["introduced"])}
    came = [c for s in swaps for c in s["introduced"]]
    family = {q["case_id"]: q["family"] for q in rows}

    def effect(only: Callable[[str], bool]) -> dict[str, Any]:
        out = {}
        for m in ("Q", "base", *PARTS):
            diffs = {}
            for q in rows:
                a, b = (q["setups"][x]["measures"] or {} for x in (C4, C5))
                if only(q["case_id"]) and a.get(m) is not None and b.get(m) is not None:
                    diffs[q["case_id"]] = b[m] - a[m]
            got = paired(diffs, family)
            out[m] = {**{k: v for k, v in got.items() if k != "ranges"}, "interval": got["ranges"][0]}
        return out

    changed = {s["case_id"] for s in swaps}
    by_collection: dict[str, list[dict[str, Any]]] = {}
    for c in came:
        by_collection.setdefault(c["collection"], []).append(c)
    return {
        "questions": len(rows), "changed": len(swaps), "acted": sorted(acted), "swaps": swaps,
        "introduced": _tally(came), "displaced": _tally([c for s in swaps for c in s["displaced"]]),
        "by_how": {how: _tally([c for c in came if c["how"] == how]) for how in ("brought_in", "held_at_cut")},
        # Where good introductions sit on Luna's scale. Read after the fact, on few cards.
        "by_score": [{"from": lo, "to": hi, **_tally([c for c in came if lo <= c["luna_score"] < hi])} for lo, hi in BANDS],
        "by_collection": {k: _tally(v) for k, v in sorted(by_collection.items())},
        # A collection gained by a card that is weak, or that the judge called a repeat or no use.
        "breadth_only": sum(1 for c in came if c["new_collection"] and (c["grade"] < USEFUL or c["label"] in ("repetition", "none"))),
        "new_collections": sum(1 for c in came if c["new_collection"]),
        "effect": {"all": effect(lambda c: True), "changed": effect(changed.__contains__),
                   "acted": effect(acted.__contains__), "only_the_cut": effect(lambda c: c in changed - acted)},
    }
