"""The last study of Experiment 006 (24 Dec 2026): with the reader's limit per collection kept,
are the site's own two rules, and the new prompt, worth having?

The main reading is over **uncut** lists: what a reader would get if a setup were live. The same
comparisons at production's length stand beside it when that run is given. Everything here is
exploratory: the setups were named after other results on these questions were known.

Reads built and judged runs, writes ``derived/final_selection/final_study.json`` beside the
uncut one, sends nothing and changes no grade, score or earlier run."""

from __future__ import annotations

import json
from collections import Counter
from collections.abc import Mapping, Sequence
from pathlib import Path
from statistics import mean
from typing import Any

from theoeval.artifacts import ArtifactError, RunDir, atomic_write_text
from theoeval.final_selection import analysis, lists, weights
from theoeval.final_selection.arms import (B, BY_ID, C1, C6, COHERE, COMPARISONS, EVERY, F, FINAL_FACTORIALS, G, SHIPPABLE, asked)
from theoeval.final_selection.build import lists as build_lists
from theoeval.final_selection.build import saved_rankings
from theoeval.suites.suite import load_suite

NAME = "final_study"
SCORES = ("Q", "R", "Y", "P", "C", "H", "base")
MEASURED = (*SCORES, "ndcg3", "exceptional", "strong", "supporting", "weak", "exceptional_recall", "strong_precision",
            "first_exceptional", "avoidable_misses", "cautions")
COUNTED = ("distinct", "corroboration", "elaboration", "repetition", "none", "collections", "works", "authors",
           "most_from_work", "most_from_collection", "work_share", "cards")
# The questions the study was set, in the order it was set them; the rest follow.
MAIN = ((B, C6), (F, G), (B, F), (C6, G), (B, G))
MOST = 5  # improvements and regressions named per comparison

Question = Mapping[str, Any]


def _cards(q: Question, ids: Sequence[str], arm: str) -> list[dict[str, Any]]:
    """Cards of ``arm``'s list with what is known of them. ``label`` is the judge's reading of the
    card within that list; ``reach`` is its score from the setup's own ranking."""
    by = {c["passage_id"]: c for c in q["candidates"]}
    labels = (q["setups"][arm]["whole_list"] or {}).get("labels", {})
    ranking = BY_ID[arm].ranking if arm in BY_ID else arm  # a model's setup is named after its ranking
    return [{"passage_id": i, "grade": by[i]["grade"], "collection": by[i]["collection"], "work": by[i]["work"],
             "label": labels.get(i, {}).get("label"),
             "ai_score": (by[i]["cohere"] if ranking == COHERE else by[i]["rankings"][ranking])["score"]} for i in ids]


def moves(q: Question, a: str, b: str) -> dict[str, Any]:
    """What a reader gains and loses going from ``a`` to ``b`` on one question."""
    x, y = q["setups"][a], q["setups"][b]
    gained = _cards(q, [i for i in y["shown"] if i not in x["shown"]], b)
    lost = _cards(q, [i for i in x["shown"] if i not in y["shown"]], a)
    col = {c["passage_id"]: c["collection"] for c in q["candidates"]}
    was, now = {col[i] for i in x["shown"]}, {col[i] for i in y["shown"]}

    def change(m: str) -> float | None:
        u, v = (x["measures"] or {}).get(m), (y["measures"] or {}).get(m)
        return None if u is None or v is None else v - u

    return {"case_id": q["case_id"], "question": q["question"], "change": {m: change(m) for m in SCORES},
            "judge": q["preferences"].get(f"{a}>{b}", {}).get("result"), "gained": gained, "lost": lost,
            "collections_lost": sorted(was - now), "collections_gained": sorted(now - was),
            "lengths": [len(x["shown"]), len(y["shown"])]}


def _tally(cards: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    g, known = Counter(c["grade"] for c in cards), [c["grade"] for c in cards if c["grade"] is not None]
    return {"cards": len(cards), "exceptional": g[4], "strong": g[3], "supporting": g[2], "weak": g[1] + g[0],
            "mean_grade": mean(known) if known else None, "labels": dict(Counter(c["label"] or "unread" for c in cards))}


def _counted(rows: Sequence[Question], made: Mapping[str, Mapping[str, Mapping[str, Any]]], a: str, b: str) -> dict[str, Any]:
    out = {}
    for f in COUNTED:
        d = {c: y - x for q in rows if (c := q["case_id"]) and (x := made[c][a][f]) is not None and (y := made[c][b][f]) is not None}
        got = weights.paired(d, {q["case_id"]: q["family"] for q in rows})
        out[f] = {"mean": got["mean"], "interval": got["ranges"][0], "n": got["n"]}
    return out


def compare(rows: Sequence[Question], a: str, b: str, asks: str, level: float,
            made: Mapping[str, Mapping[str, Mapping[str, Any]]] | None = None) -> dict[str, Any]:
    """One comparison, with every difference read as ``b`` minus ``a``."""
    each = [moves(q, a, b) for q in rows]
    ranked = sorted((m for m in each if m["change"]["Q"] is not None), key=lambda m: -m["change"]["Q"])
    margin = analysis.MEASURES["Q"]["margin"]
    gone = [{**{k: m[k] for k in ("case_id", "question")}, "change": m["change"]["Q"], "judge": m["judge"], "collection": c,
             "cards": [x for x in m["lost"] if x["collection"] == c]} for m in each for c in m["collections_lost"]]
    measured = {m: {k: v for k, v in analysis._paired(rows, a, b, m).items() if k != "per_question"} for m in MEASURED}
    out = {
        "first": a, "second": b, "asks": asks, "measures": measured,
        "strict_interval": analysis._paired(rows, a, b, "Q", level=level)["interval"],
        "changed": sum(bool(m["gained"] or m["lost"]) for m in each), "questions": len(rows),
        "gained": _tally([c for m in each for c in m["gained"]]), "lost": _tally([c for m in each for c in m["lost"]]),
        "collections_lost": gone,
        "collections_gained": sum(len(m["collections_gained"]) for m in each),
        "best": [m for m in ranked[:MOST] if m["change"]["Q"] > margin],
        "worst": [m for m in ranked[::-1][:MOST] if m["change"]["Q"] < -margin],
    }
    if all(f"{a}>{b}" in q["preferences"] for q in rows):
        out["judge"] = analysis._preference_totals(rows, a, b)
    if made is not None:
        out["counts"] = _counted(rows, made, a, b)
    return out


def factorial(rows: Sequence[Question], cells: Sequence[str], name: str) -> dict[str, Any]:
    """Two changes, apart and together. ``interaction`` is what both give beyond the sum of each."""
    neither, one, two, both = cells
    v = {c: {q["case_id"]: x for q in rows if (x := (q["setups"][c]["measures"] or {}).get(name)) is not None} for c in cells}
    ids = [c for c in v[neither] if all(c in v[x] for x in cells)]
    families = {q["case_id"]: q["family"] for q in rows}

    def effect(d: Mapping[str, float]) -> dict[str, Any]:
        got = weights.paired(d, families)
        return {"mean": got["mean"], "interval": got["ranges"][0]}

    return {"n": len(ids), "cells": {c: mean(v[c][i] for i in ids) if ids else None for c in cells},
            "first_alone": effect({i: v[one][i] - v[neither][i] for i in ids}),
            "second_alone": effect({i: v[two][i] - v[neither][i] for i in ids}),
            "both": effect({i: v[both][i] - v[neither][i] for i in ids}),
            "interaction": effect({i: v[both][i] - v[one][i] - v[two][i] + v[neither][i] for i in ids})}


def rescued(rows: Sequence[Question], arm: str) -> dict[str, Any]:
    """The cards that are in ``arm``'s lists only because every collection has a place."""
    cards = [{**c, "case_id": q["case_id"], "question": q["question"]} for q in rows
             for c in _cards(q, [i for i in q["setups"][arm]["guaranteed"] if i in q["setups"][arm]["shown"]], arm)]
    return {**_tally(cards), "questions": len({c["case_id"] for c in cards}), "list": cards}


async def repeats(ev: analysis._Evidence, questions: Mapping[str, Question], home: Path | None) -> dict[str, Any] | None:
    """The same comparisons under the three saved answers to the ten repeated questions. Only the
    points from the passages can be compared: the repeats' uncut lists were never graded whole."""
    ids = [c for c in load_suite("stability-10").case_ids if c in questions and questions[c]["complete"]]
    arms = [BY_ID[a] for a in ev.arms]
    base: dict[int, dict[str, dict[str, float]]] = {}
    for draw in (0, 1, 2):
        for c in ids:
            ranked, _ = await saved_rankings(ev.frozen_for(c), home, draw)
            if any(a.ranking not in ranked for a in arms):
                return None
            grades = {x["passage_id"]: x["grade"] for x in questions[c]["candidates"]}
            for a, s in (await build_lists(ev.frozen_for(c), ranked, arms, uncut=True)).items():
                m = analysis.measures([x.chunk_id for x in s.shown], grades, count=None)
                if m and m["base"] is not None:
                    base.setdefault(draw, {}).setdefault(a, {})[c] = m["base"]
    if len(base) < 3:
        return None
    out = []
    for a, b, asks in asked(ev.arms):
        d = [{c: base[n][b][c] - base[n][a][c] for c in ids} for n in base]
        out.append({"first": a, "second": b, "asks": asks, "means": [mean(x.values()) for x in d],
                    "switched": sum(min(x[c] for x in d) < -0.5 and max(x[c] for x in d) > 0.5 for c in ids)})
    return {"questions": len(ids), "answers": len(base), "comparisons": out}


async def _read(run_id: str, home: Path | None) -> tuple[analysis._Evidence, dict[str, dict[str, Any]], list[dict[str, Any]]]:
    ev = analysis._Evidence(run_id, home)
    questions = {c: await analysis.question(ev, c) for c in sorted(ev.side)}
    rows = [q for q in questions.values() if q["profile"] == "open" and q["complete"]]
    if not rows:
        raise ArtifactError(f"{run_id}: no question is fully graded yet")
    return ev, questions, rows


async def write(run_id: str, home: Path | None = None, *, matched: str | None = None) -> dict[str, Any]:
    ev, questions, rows = await _read(run_id, home)
    if not ev.uncut or {a.arm_id for a in SHIPPABLE} - set(ev.arms):
        raise ArtifactError(f"{run_id} does not hold the final study's uncut lists: build it with --final")
    asks = sorted(asked(ev.arms), key=lambda c: MAIN.index(c[:2]) if c[:2] in MAIN else len(MAIN))
    level = 1 - 0.05 / max(len(COMPARISONS), len(asks))
    frozen = {c: ev.frozen_for(c) for c in questions}
    make_up = lists.composition(list(questions.values()), ev.arms, frozen)
    data = weights.rows(list(questions.values()))
    out: dict[str, Any] = {
        "run_id": run_id, "matched_run": matched, "questions": len(rows), "quota": sorted({f.quota for f in frozen.values()}),
        "arms": [{"arm_id": a.arm_id, "letter": a.letter, "label": a.label, "plain": a.plain, "ranking": a.ranking,
                  "source_cap": a.policy.source_cap, "guarantee": a.policy.guarantee, "quota": a.policy.quota,
                  "shippable": a in SHIPPABLE, "here": a.arm_id in ev.arms} for a in EVERY],
        "averages": {a: {m: analysis._average(rows, a)[m]["mean"] for m in analysis.MEASURES} for a in ev.arms},
        "comparisons": [compare(rows, a, b, why, level, make_up["per_question"]) for a, b, why in asks],
        "factorials": {k: {**f, "measures": {m: factorial(rows, f["cells"], m) for m in (*SCORES, "exceptional", "weak")}}
                       for k, f in FINAL_FACTORIALS.items()},
        "guaranteed": {a: rescued(rows, a) for a in (B, C1, F)},
        "composition": make_up, "fulfilment": lists.fulfilment(list(questions.values()), ev.arms, frozen),
        "weights": weights.robustness(data, ev.arms), "repeats": await repeats(ev, questions, home), "matched": None,
        "special": [{"case_id": q["case_id"], "question": q["question"], "profile": q["profile"],
                     "lengths": {a: len(q["setups"][a]["shown"]) for a in ev.arms}, "result": q.get("special")}
                    for q in questions.values() if q["profile"] != "open"],
    }
    if matched:
        cut, _, same = await _read(matched, home)
        if cut.uncut or not {B, C6, F, G} <= set(cut.arms):
            raise ArtifactError(f"{matched} is not the final study at production's length: build it with --final-matched")
        out["matched"] = {
            "averages": {a: {m: analysis._average(same, a)[m]["mean"] for m in analysis.MEASURES} for a in cut.arms},
            "comparisons": [compare(same, a, b, why, level) for a, b, why in asks]}
    atomic_write_text(RunDir.open(run_id, home).path / "derived" / analysis.FOLDER / f"{NAME}.json",
                      json.dumps(out, ensure_ascii=False, sort_keys=True) + "\n")
    return out
