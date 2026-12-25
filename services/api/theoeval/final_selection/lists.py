"""What the lists are made of: contributions, breadth and concentration, and whether they hold
what the question named. Descriptions for reading beside the score, never part of it."""

from __future__ import annotations

from collections import Counter
from collections.abc import Mapping, Sequence
from statistics import mean
from typing import Any

from theoeval.final_selection.arms import B, BY_ID, Design
from theoeval.final_selection.freeze import Frozen
from theoeval.final_selection.question_facts import REQUIREMENTS, TYPE_OF, TYPES

LABELS = ("distinct", "corroboration", "elaboration", "repetition", "none")
FIELDS = ("exceptional", "strong", "supporting", "weak", *LABELS, "collections", "works", "authors", "most_from_work",
          "most_from_collection", "work_share", "collection_share")
GENEROUS = 70.0  # a score this high reads as a good result


def make_up(q: Mapping[str, Any], arm: str, frozen: Frozen) -> dict[str, Any]:
    """One list, counted. A work is one stored document: each Bible book and each book of
    Against Heresies is its own, while the whole Summa is one."""
    s = q["setups"][arm]
    grade = {c["passage_id"]: c["grade"] for c in q["candidates"]}
    chunks = [frozen.chunk(i) for i in s["shown"]]
    works, cols = Counter(c.document_id for c in chunks), Counter(c.collection for c in chunks)
    labels = Counter(x["label"] for x in s["whole_list"]["labels"].values()) if s["whole_list"] else None
    title = {c.document_id: c.document_title for c in chunks}
    n = len(chunks)
    top_work, top_col = works.most_common(1)[0] if works else (None, 0), cols.most_common(1)[0] if cols else (None, 0)
    return {
        "exceptional": sum(grade[i] == 4 for i in s["shown"]), "strong": sum(grade[i] == 3 for i in s["shown"]),
        "supporting": sum(grade[i] == 2 for i in s["shown"]), "weak": sum(grade[i] <= 1 for i in s["shown"]),
        **{k: labels[k] if labels is not None else None for k in LABELS},
        "collections": len(cols), "works": len(works), "authors": len({c.author for c in chunks if c.author}),
        "most_from_work": top_work[1], "most_from_collection": top_col[1],
        "work_share": 100 * top_work[1] / n if n else None, "collection_share": 100 * top_col[1] / n if n else None,
        "top_work": title.get(top_work[0]), "top_collection": top_col[0], "cards": n,
    }


def composition(questions: Sequence[Mapping[str, Any]], arms: Sequence[str], frozen: Mapping[str, Frozen],
                base: str = B) -> dict[str, Any]:
    rows = [q for q in questions if q["profile"] == "open" and q["complete"]]
    per = {q["case_id"]: {a: make_up(q, a, frozen[q["case_id"]]) for a in arms} for q in rows}

    def average(cases: Sequence[str], a: str) -> dict[str, float | None]:
        out = {}
        for f in FIELDS:
            got = [v for c in cases if (v := per[c][a][f]) is not None]
            out[f] = mean(got) if got else None
        return out

    kinds: dict[str, list[str]] = {}
    for q in rows:
        kinds.setdefault(TYPE_OF.get(q["case_id"], "theological"), []).append(q["case_id"])
    by = {q["case_id"]: q for q in rows}

    def change(cases: Sequence[str], a: str) -> dict[str, Any]:
        """Against production: how much more concentrated, and what the score and judge said."""
        out: dict[str, Any] = {}
        for m in ("Q", "C", "H", "R", "Y", "P"):
            got = [(y[m] - x[m]) for c in cases if (x := by[c]["setups"][base]["measures"]) and (y := by[c]["setups"][a]["measures"])
                   and x.get(m) is not None and y.get(m) is not None]
            out[m] = mean(got) if got else None
        for f in ("work_share", "collection_share", "repetition", "distinct"):
            got = [per[c][a][f] - per[c][base][f] for c in cases if per[c][a][f] is not None and per[c][base][f] is not None]
            out[f] = mean(got) if got else None
        prefers = Counter(by[c]["preferences"].get(f"{base}>{a}", {}).get("result") for c in cases)
        out["judge"] = {"setup": prefers[a], "production": prefers[base], "neither": prefers["tie"] + prefers["depends_on_order"]}
        return out

    return {
        "labels": LABELS, "averages": {a: average(list(per), a) for a in arms}, "per_question": per,
        "types": [{"type": k, "label": TYPES[k], "cases": kinds[k], "setups": {a: average(kinds[k], a) for a in arms},
                   "change": {a: change(kinds[k], a) for a in arms if a != base and base in arms}} for k in TYPES if k in kinds],
    }


def fulfilment(questions: Sequence[Mapping[str, Any]], arms: Sequence[str], frozen: Mapping[str, Frozen]) -> list[dict[str, Any]]:
    """For each thing a question names: how far passages from it got. ``found`` counts the
    candidates the search scored; ``seated`` those of them the final step received."""
    out = []
    for q in questions:
        f = frozen[q["case_id"]]
        grade = {c["passage_id"]: c["grade"] for c in q["candidates"]}
        for r in REQUIREMENTS.get(q["case_id"], ()):
            found = [c.chunk_id for c in f.scored_chunks() if r.match(c)]
            seated = [i for i in f.pool if i in set(found)]
            shown = {a: [i for i in q["setups"][a]["shown"] if i in set(found)] for a in arms}
            stage = ("not_found" if not found else "cut_before_final_step" if not seated else
                     "discarded" if not all(shown.values()) else "shown")
            row = {"case_id": q["case_id"], "question": q["question"], "profile": q["profile"], "kind": r.kind, "asks": r.asks,
                   "how": r.how, "found": len(found), "seated": len(seated), "stage": stage,
                   "best_seated": max((grade[i] for i in seated if grade.get(i) is not None), default=None),
                   "shown": {a: len(v) for a, v in shown.items()},
                   "strong_shown": {a: sum((grade.get(i) or 0) >= 3 for i in v) for a, v in shown.items()},
                   "scores": {a: (q["setups"][a]["measures"] or {}).get("Q") for a in arms}}
            row["generous"] = [a for a in arms if not shown[a] and (row["scores"][a] or 0) >= GENEROUS]
            out.append(row)
    return out


def labels(arms: Sequence[str], design: Design | None = None) -> dict[str, str]:
    by = design.by_id if design else BY_ID
    return {a: by[a].label for a in arms}
