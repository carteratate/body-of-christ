"""One saved Bible search per question, scored whole by both rerankers, and how many expected passages each passes on."""

from __future__ import annotations

import dataclasses
import json
from collections.abc import Callable, Mapping, Sequence
from decimal import Decimal
from pathlib import Path
from statistics import mean
from typing import Any

from theoeval.artifacts import ArtifactError, atomic_write_text
from theoeval.model_comparison.answers import Store
from theoeval.policy import PolicyRefused, SpendPolicy
from theoeval.rerankers.providers import PRO, TODAY, Client, Reranker, cost, worst_case
from theoeval.two_calls.confirm import sign_flip

EXPERIMENT = "exp014"
CAP = Decimal("1")
SEARCH_HOLD = Decimal("0.03")  # held for one search's embedding and imagined passages, which cost about a tenth of it
CUTS = {TODAY.name: 0.30, PRO.name: 0.02}  # each model's own cut-off on the site
PLACES = (10, 25)  # what the Bible gets in a nine-collection search (the rule reads this one), and alone
RERANKERS: tuple[Reranker, ...] = (TODAY, PRO)


def questions() -> list[dict[str, Any]]:
    return json.loads(Path(__file__).with_name("questions.json").read_text("utf-8"))


def passed_on(scores: Mapping[str, float], cut: float, places: int) -> list[str]:
    """Production's rule for one collection (``rerank._llm_pool_from``): the best over the cut-off, or the single best."""
    order = sorted(scores, key=lambda i: -scores[i])
    return [i for i in order if scores[i] >= cut][:places] or order[:1]


def path_of(n: int, home: Path | None = None) -> Path:
    return Store(EXPERIMENT, home).folder / "searches" / f"{n:02d}.json"


async def buy(client: Client, *, cap_usd: Decimal, authorized_by: str, home: Path | None = None, say: Callable[[str], None] = print) -> None:
    """Every question not saved yet. ``cap_usd`` covers the whole experiment; safe to start again."""
    from app.rag.compare import shared_runner
    from app.rag.pipeline import _PRODUCTION_PIPELINE
    from app.rag.pipelines.registry import PIPELINES
    from app.rag.search_plan import resolve_search_plan
    from app.rag.steps.rerank_docs import cohere_document

    if cap_usd > CAP:
        raise PolicyRefused(f"Experiment 014 may spend ${CAP}; ${cap_usd} is more")
    store, plan = Store(EXPERIMENT, home), resolve_search_plan(["bible"], None)
    with store.alone():
        policy = SpendPolicy("paid", cap_usd, authorized_by)
        policy._spent = store.spent()
        for n, q in enumerate(questions(), 1):
            if path_of(n, home).exists():
                continue
            held = policy.reserve(SEARCH_HOLD)
            store.log(id=f"{n}:search", state="reserved", usd=str(held))
            got = await shared_runner.capture(q["question"], ["bible"], plan.quota, [PIPELINES[_PRODUCTION_PIPELINE]])
            usd = Decimal(str(got.total_cost))
            store.log(id=f"{n}:search", state="settled", usd=str(usd), known=True)
            policy.settle(held, usd)
            if got.degradations:
                raise ArtifactError(f"question {n}: the search was degraded: {got.degradations}")
            found = got.candidate_pools[_PRODUCTION_PIPELINE]["bible"]
            docs, scores = {"bible": [cohere_document(c) for c in found]}, {}
            for r in RERANKERS:
                held = policy.reserve(worst_case(r, q["question"], docs))
                store.log(id=f"{n}:{r.name}", state="reserved", usd=str(held))
                (call,), _ = await client.search(r, q["question"], docs)
                usd = cost(r, call) or held
                store.log(id=f"{n}:{r.name}", state="settled", usd=str(usd), known=usd != held)
                policy.settle(held, usd)
                if call.problem:
                    raise ArtifactError(f"question {n}: {r.title}: {call.problem}")
                scores[r.name] = {c.chunk_id: x for c, x in zip(found, call.scores, strict=True)}
            atomic_write_text(path_of(n, home), json.dumps({"question": q["question"], "found": [dataclasses.asdict(c) for c in found], "scores": scores},
                                                          ensure_ascii=False, default=str) + "\n")
            say(f"{n}: {len(found)} passages, ${policy._spent:.4f} so far")


def read(home: Path | None = None) -> dict[str, Any]:
    saved = [json.loads(path_of(n, home).read_text("utf-8")) for n in range(1, len(questions()) + 1)]
    return compare(questions(), saved) | {"spent": float(Store(EXPERIMENT, home).spent())}


def compare(asked: Sequence[Mapping[str, Any]], saved: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    rows: list[dict[str, Any]] = []
    for n, (q, s) in enumerate(zip(asked, saved, strict=True), 1):
        if q["question"] != s["question"]:
            raise ArtifactError(f"question {n} changed after it was bought")
        for e in q["expected"]:
            ids = [p["id"] for p in e["passages"]]
            row: dict[str, Any] = {"n": n, "question": q["question"], "wanted": e["wanted"], "why": e["why"], "found": any(i in s["scores"][TODAY.name] for i in ids)}
            for r in RERANKERS:
                sc = s["scores"][r.name]
                order = sorted(sc, key=lambda i: -sc[i])
                here = [i for i in ids if i in sc]
                row[r.name] = {"rank": min((order.index(i) + 1 for i in here), default=None), "score": max((sc[i] for i in here), default=None),
                               "on": {p: any(i in passed_on(sc, CUTS[r.name], p) for i in ids) for p in PLACES}}
            rows.append(row)
    out: dict[str, Any] = {"rows": rows, "expected": len(rows), "found": sum(r["found"] for r in rows)}
    for p in PLACES:
        lean = [sum(r[TODAY.name]["on"][p] - r[PRO.name]["on"][p] for r in rows if r["n"] == n) for n in range(1, len(asked) + 1)]
        out[f"{p} places"] = {
            **{r.name: sum(x[r.name]["on"][p] for x in rows) for r in RERANKERS},
            "only": {TODAY.name: sum(x[TODAY.name]["on"][p] > x[PRO.name]["on"][p] for x in rows), PRO.name: sum(x[TODAY.name]["on"][p] < x[PRO.name]["on"][p] for x in rows)},
            "questions": {"4 Pro ahead": sum(v > 0 for v in lean), "5 Pro ahead": sum(v < 0 for v in lean), "level": sum(v == 0 for v in lean)},
            "passages a question": {r.name: mean(len(passed_on(s["scores"][r.name], CUTS[r.name], p)) for s in saved) for r in RERANKERS},
            "chance": sign_flip(lean), "lean": sum(lean)}
    first = out[f"{PLACES[0]} places"]
    out["verdict"] = "Rerank 4 Pro for the Bible" if first["lean"] > 0 and first["chance"] < 0.05 else "keep Rerank 5 Pro"
    return out
