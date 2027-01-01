"""Step 1: what Cohere would read, what would gain or lose a place, and how good those passages are.

Today's saved search is the start. The made-up answers it used were not saved, only the 50 passages each found: those stay
first, and Experiment 018's rewritten answer of the same kind continues the list. Cohere's score for a passage does not
depend on what else is in the call, so only passages it has not scored for that question are sent.
"""

from __future__ import annotations

import json
import time
from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

import numpy as np
from app.rag.steps.types import ChunkCandidate

from theoeval.artifacts import ArtifactError, atomic_write_text
from theoeval.fathers_room import DEPTH, EXCEPTIONAL, EXPERIMENT, FATHERS, LAW, PASS, PLACES, STRONG, SUMMA, TODAY_PLACES, UNITS
from theoeval.live import CallBudget, PaidSession, _metered_transport
from theoeval.model_comparison.answers import Store
from theoeval.more_ways import ANGLES, STRAIGHT, library, naming
from theoeval.more_ways import reach as exp017
from theoeval.never_find import library as frozen
from theoeval.never_find import sweep
from theoeval.policy import PolicyRefused, SpendPolicy
from theoeval.suites.partitions import refuse_holdout
from theoeval.two_calls.confirm import FRESH, keys

CAP = Decimal("0.35")            # Carter's limit at Cohere for both steps; step 1 kept to $0.25
UNIT = Decimal("0.0025")


def store(home: Path | None = None) -> Store:
    return Store(EXPERIMENT, home)


def path_of(kind: str, key: str, home: Path | None = None) -> Path:
    return store(home).folder / kind / f"{key}.json"


def _read(kind: str, key: str, home: Path | None = None) -> dict[str, Any]:
    path = path_of(kind, key, home)
    if not path.exists():
        raise ArtifactError(f"{key}: no saved {kind}")
    return json.loads(path.read_text("utf-8"))


def today(key: str, home: Path | None = None) -> dict[str, Any]:
    refuse_holdout([key])
    run = exp017.saved(STRAIGHT, key, True, home)
    if run is None:
        raise ArtifactError(f"{key}: the site's own search is not saved")
    return run


# --- what search finds --------------------------------------------------------------------------


def is_objection(collection: str, unit_label: str | None) -> bool:
    """A view Aquinas states in order to answer it."""
    return collection == SUMMA and (unit_label or "").lower().startswith("objection")


def continued(first: Sequence[str], then: Sequence[str], depth: int, out: set[str]) -> list[str]:
    """The saved results, then what the exact ranking adds, without the passages left ``out``."""
    return [i for i in dict.fromkeys([*first, *then]) if i not in out][:depth]


def reading(docs: Sequence[str], question: str, units: int) -> list[int]:
    """How many passages from the top fill each Cohere call, by the site's own rule."""
    from app.rag.steps import budget

    sizes, q, out, at = [budget.estimate_tokens(d) for d in docs], budget.estimate_tokens(question), [], 0
    for _ in range(units):
        if n := budget.cohere_pool(sizes[at:], q):
            out.append(n)
        at += n
    return out


class Library:
    """The library of 28 Dec 2026, with its vectors."""

    def __init__(self, home: Path | None = None) -> None:
        with (frozen.folder(home) / "catalogue.jsonl").open(encoding="utf-8") as f:
            rows = [{k: r[k] for k in ("id", "collection", "unit_label")} for r in map(json.loads, f)]
        self.ids = np.asarray([r["id"] for r in rows])
        self.objections = {r["id"] for r in rows if is_objection(r["collection"], r["unit_label"])}
        self.at = {c: np.flatnonzero(np.asarray([r["collection"] == c for r in rows])) for c in DEPTH}
        self.vectors = {c: np.asarray(frozen.vectors(frozen.OURS, home)[at]) for c, at in self.at.items()}

    def closest(self, collection: str, vector: np.ndarray, n: int) -> list[str]:
        s = self.vectors[collection] @ (vector / np.linalg.norm(vector)).astype(np.float32)
        return [str(i) for i in self.ids[self.at[collection][np.argsort(-s, kind="stable")[:n]]]]


def vectors_of(key: str, home: Path | None = None) -> dict[str, dict[str, np.ndarray]]:
    """Collection -> the question and the rewritten made-up answer, embedded: Experiment 018's, or step 2's own (``searches.write``)."""
    if path_of("written", key, home).exists():
        got = _read("written", key, home)
        return {c: {"query": np.asarray(got["question"]), "hyde": np.asarray(got["vectors"][c])} for c in DEPTH}
    angles = exp017.saved(ANGLES, key, False, home)
    if angles is None:
        raise ArtifactError(f"{key}: its made-up answers are not written yet")
    made_up = json.loads(sweep.path_of("made-up", key, home).read_text("utf-8"))
    _, plan = sweep.searches(today(key, home), made_up, angles["extra"]["texts"])
    with np.load(sweep.path_of("vectors", key, home, "npz")) as f:
        vectors = f[frozen.OURS]
    return {c: {"query": vectors[0], "hyde": vectors[next(s for f, s in plan[c] if f == "hyde")]} for c in DEPTH}


async def find(key: str, lib: Library, home: Path | None = None) -> dict[str, Any]:
    """Free. The Summa's and the Fathers' merged lists under the idea, and how far down Cohere reads."""
    from app.rag.pipelines import runner
    from app.rag.steps import retrieve_fts, rrf
    from app.rag.steps.rerank_docs import cohere_document
    from app.rag.steps.types import RetrievalPath

    run, side, asked = today(key, home), naming.today(key, home), vectors_of(key, home)
    config = exp017._config()
    keyword = await retrieve_fts.run(run["question"], list(DEPTH), 5, k=max(DEPTH.values()) * 2, mode=config.retrieval.fts_mode)
    out: dict[str, Any] = {"key": key}
    for c, depth in DEPTH.items():
        words = keyword.get(c, [])
        plain = {n: side["lists"][f"{c}/{n}"] for n in ("hyde", "query")}
        drop = lib.objections if c == SUMMA else set()
        lists = {n: continued([i for i, _ in plain[n]], lib.closest(c, asked[c][n], depth * 4), depth, drop) for n in plain}
        have = await library.passages({i for v in (*lists.values(), [r["id"] for r in words], [i for v in plain.values() for i, _ in v]) for i in v})
        # The library gained passages since; the idea is not to be credited with them.
        known = set(lib.ids[lib.at[c]].tolist())
        words = [r for r in words if r["id"] in known]

        def merge(paths: Mapping[str, Sequence[str]], rows: list[dict[str, Any]], top: int, c: str = c, have: Any = have) -> list[ChunkCandidate]:
            got = [RetrievalPath(family=n, rows=[exp017._row(have[i]) for i in paths[n]]) for n in ("hyde", "query")]
            return rrf.run({c: got}, {c: rows} if rows else {}, 5, top_n=top, k=config.retrieval.rrf_k)[c]

        before = run["candidates"][c]
        rebuilt = merge({n: [i for i, _ in v] for n, v in plain.items()}, words[: runner._pool_sizes(config, 5)[0]], runner._pool_sizes(config, 5)[1])
        new = exp017.ties_as_today(merge(lists, [r for r in words if r["id"] not in drop][:depth], 100 * UNITS[c]), before)
        reads = reading([cohere_document(x) for x in new], run["question"], UNITS[c])
        out[c] = {"today's merge rebuilt": exp017.same_merge(rebuilt, before), "ids": [x.chunk_id for x in new], "reads": reads,
                  "from the rewritten answer only": sum(i not in set(lists["query"]) | {r["id"] for r in words} | {i for i, _ in plain["hyde"]} for i in [x.chunk_id for x in new][: sum(reads)])}
    atomic_write_text(path_of("found", key, home), json.dumps(out) + "\n")
    return out


# --- Cohere -------------------------------------------------------------------------------------


def scores(key: str, collection: str, home: Path | None = None) -> dict[str, float]:
    """Every score Cohere has given this question's passages: today's search first, then this experiment's."""
    run = today(key, home)
    old = next(c for c in run["cohere"] if c["collection"] == collection)
    out = dict(zip(run["candidates"][collection], old["scores"]))
    path = path_of("cohere", key, home)
    return out | (json.loads(path.read_text("utf-8"))["scores"].get(collection, {}) if path.exists() else {})


def unscored(key: str, home: Path | None = None) -> dict[str, list[str]]:
    found = _read("found", key, home)
    return {c: [i for i in found[c]["ids"][: sum(found[c]["reads"])] if i not in scores(key, c, home)] for c in DEPTH}


async def buy(*, cap_usd: Decimal, authorized_by: str, group: str = FRESH, home: Path | None = None, say: Callable[[str], None] = lambda _: None) -> None:
    """The scores still missing, one question at a time. Safe to start again."""
    from app.config import settings
    from app.rag.steps import rerank_cohere
    from app.rag.steps.rerank_docs import cohere_document

    if cap_usd > CAP:
        raise PolicyRefused(f"Experiment 020 may spend ${CAP} at Cohere; ${cap_usd} is more")
    ledger = store(home)
    with ledger.alone(), _metered_transport():
        policy = SpendPolicy("paid", cap_usd, authorized_by)
        policy._spent = ledger.spent()
        for key in keys(group):
            if path_of("cohere", key, home).exists():
                continue
            question, todo = today(key, home)["question"], unscored(key, home)
            have = await library.passages({i for v in todo.values() for i in v})
            session, got = PaidSession(policy), {c: {} for c in DEPTH}
            session.begin(key, CallBudget(requests={"cohere": 1}))
            for c, ids in todo.items():
                while ids:
                    (n,) = reading([cohere_document(have[i]) for i in ids], question, 1)
                    docs, ids = ids[:n], ids[n:]

                    async def ask(t: Any, docs: list[str] = docs) -> Any:
                        r = await rerank_cohere._rerank_with_retry(model=rerank_cohere.COHERE_RERANK_MODEL, query=question, documents=[cohere_document(have[i]) for i in docs],  # noqa: B023
                                                                   top_n=len(docs), max_tokens_per_doc=settings.cohere_max_tokens_per_doc)
                        t.record_cohere("rerank_cohere", rerank_cohere._billed_units(r)[0])
                        return r

                    mark = f"{key}:{c}:{time.time_ns()}"
                    ledger.log(id=mark, state="reserved", usd=str(UNIT * 2))
                    before = session.spent
                    try:
                        r = await session.call("cohere", UNIT * 2, None, ask, lambda e: False)
                    finally:
                        ledger.log(id=mark, state="settled", usd=str(session.spent - before))
                    if len(r.results) != len(docs):
                        raise ArtifactError(f"{key}, {c}: Cohere scored {len(r.results)} of {len(docs)}")
                    got[c] |= {docs[x.index]: x.relevance_score for x in r.results}
            atomic_write_text(path_of("cohere", key, home), json.dumps({"scores": got, "usd": str(session.spent), "at": datetime.now(UTC).isoformat()}) + "\n")
            say(f"{key}: scored { {c: len(v) for c, v in got.items()} }, ${session.spent}")


# --- who gains and who loses a place --------------------------------------------------------------


def seats(ids: Sequence[str], score: Mapping[str, float], places: int, floor: float) -> list[str]:
    """The best ``places`` over the cut-off; the single best when none is over it, as on the site."""
    order = sorted(ids, key=lambda i: -score[i])
    return [i for i in order if score[i] >= floor][:places] or order[:1]


def moves(key: str, home: Path | None = None) -> dict[str, dict[str, list[str]]]:
    """Collection -> the passages that reach the first ranking call only with the idea, and only without it."""
    from app.config import settings

    run, found, floor = today(key, home), _read("found", key, home), settings.cohere_keep_score_floor
    named, out = set(run["extra"]["straight"]), {}
    reaches = {c["chunk_id"] for c in run["pool"]}
    for c in (SUMMA, FATHERS, LAW):
        read = run["candidates"][c][: next(x["documents"] for x in run["cohere"] if x["collection"] == c)]
        score = scores(key, c, home)
        old = seats(read, score, TODAY_PLACES, floor)
        if not set(old) <= reaches:
            raise ArtifactError(f"{key}, {c}: today's places do not rebuild")
        now = seats(found[c]["ids"][: sum(found[c]["reads"])] if c in DEPTH else read, score, PLACES.get(c, TODAY_PLACES), floor)
        out[c] = {"came": [i for i in now if i not in old and i not in named], "left": [i for i in old if i not in now and i not in named]}
    return out


def passes(net_exceptional: int) -> bool:
    """Carter's rule for step 2, fixed before anything was bought."""
    return net_exceptional >= PASS


async def results(home: Path | None = None) -> dict[str, Any]:
    from theoeval.final_selection import judging
    from theoeval.rerank_ab.live import frozen_of
    from theoeval.rerankers import study

    earlier, rows, total = judging.earlier_grades(home), {}, {}
    for key in keys(FRESH):
        mine, shown = moves(key, home), {c["chunk_id"] for c in today(key, home)["shown"]}
        have = await library.passages({i for m in mine.values() for v in m.values() for i in v})
        case = frozen_of(key, home).case_id
        grades = study.grades_of({case: have}, earlier)[case]
        if missing := set(have) - set(grades):
            raise ArtifactError(f"{key}: {len(missing)} passages have no grade")
        rows[key] = {c: {w: {i: grades[i] for i in ids} for w, ids in m.items()} for c, m in mine.items()}
        for c, m in rows[key].items():
            for w, g in m.items():
                t = total.setdefault(c, {}).setdefault(w, Counter())
                t.update(g.values())
                t["shown today"] += sum(i in shown for i in g)

    def net(cs: Sequence[str], grade: int, row: Mapping[str, Any]) -> int:
        return sum(sum(g >= grade for g in row[c]["came"].values()) - sum(g >= grade for g in row[c]["left"].values()) for c in cs)

    every = (SUMMA, FATHERS, LAW)
    exceptional = {k: net(every, EXCEPTIONAL, r) for k, r in rows.items()}
    return {"net exceptional": sum(exceptional.values()), "passes": passes(sum(exceptional.values())), "by question": exceptional,
            "net strong or better": sum(net(every, STRONG, r) for r in rows.values()), "by collection": total,
            "net exceptional by collection": {c: sum(net((c,), EXCEPTIONAL, r) for r in rows.values()) for c in every}, "spent": float(store(home).spent()), "rows": rows}

