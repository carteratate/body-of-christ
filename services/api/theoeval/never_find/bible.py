"""The Bible check: how many of Experiment 014's expected passages each model puts near the top for the question alone."""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

import numpy as np

from theoeval.artifacts import atomic_write_text
from theoeval.landmarks.study import questions
from theoeval.never_find import embedders, library
from theoeval.two_calls.confirm import sign_flip

DEPTHS = (10, 50, 100)
RULE_DEPTH, LUCK = 50, 0.10


async def ask(buyer: embedders.Buyer, home: Path | None = None) -> dict[str, np.ndarray]:
    """The 30 questions as each model reads them; saved, so they are bought once."""
    from app.rag.steps import embed

    path = library.folder(home) / "bible-questions.npz"
    if not path.exists():
        texts = [q["question"] for q in questions()]
        got = {e.name: await buyer.embed(e, texts, e.query, f"{e.name}:bible-questions") for e in embedders.ALL.values()}
        got[library.OURS] = np.asarray([await embed.run(t) for t in texts], dtype=np.float32)
        np.savez(path, allow_pickle=False, **got)
    with np.load(path) as f:
        return {k: f[k] for k in f.files}


def places(ids: Sequence[str], vectors: np.ndarray, asked: np.ndarray, wanted: Sequence[Mapping[str, Any]]) -> list[list[int | None]]:
    """For each question, the best place each expected passage takes among the whole Bible."""
    at, unit = {i: n for n, i in enumerate(ids)}, vectors / np.linalg.norm(vectors, axis=1, keepdims=True)
    out = []
    for q, v in zip(wanted, asked, strict=True):
        scores = unit @ (v / np.linalg.norm(v))
        rank = np.empty(len(ids), dtype=int)
        rank[np.argsort(-scores, kind="stable")] = np.arange(1, len(ids) + 1)
        out.append([min((int(rank[at[p["id"]]]) for p in e["passages"] if p["id"] in at), default=None) for e in q["expected"]])
    return out


def compare(ranks: Mapping[str, Sequence[Sequence[int | None]]]) -> dict[str, Any]:
    def held(model: str, depth: int) -> list[int]:
        return [sum(r is not None and r <= depth for r in q) for q in ranks[model]]

    out: dict[str, Any] = {"expected": sum(len(q) for q in ranks[library.OURS]), "found": {m: {d: sum(held(m, d)) for d in DEPTHS} for m in ranks}, "against ours": {}}
    for m in ranks:
        if m == library.OURS:
            continue
        lean = [a - b for a, b in zip(held(m, RULE_DEPTH), held(library.OURS, RULE_DEPTH), strict=True)]
        chance = sign_flip(lean)
        out["against ours"][m] = {"difference": sum(lean), "questions better": sum(x > 0 for x in lean), "questions worse": sum(x < 0 for x in lean),
                                  "chance": chance, "clearly worse": sum(lean) < 0 and chance < LUCK}
    return out


async def run(buyer: embedders.Buyer, home: Path | None = None) -> dict[str, Any]:
    rows = library.passages(home)
    mine = [n for n, r in enumerate(rows) if r["collection"] == "bible"]
    asked, ranks = await ask(buyer, home), {}
    ranks[library.OURS] = places([rows[n]["id"] for n in mine], np.asarray(library.vectors(library.OURS, home)[mine]), asked[library.OURS], questions())
    for e in embedders.ALL.values():
        ids, got = embedders.gather(e, home, ["bible"])
        ranks[e.name] = places(ids, got, asked[e.name], questions())
    out = compare(ranks) | {"ranks": ranks}
    atomic_write_text(library.folder(home).parent / "bible-check.json", json.dumps(out, indent=1) + "\n")
    return out
