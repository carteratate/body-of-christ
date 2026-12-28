"""Part 1: which reranker passes on the best passages?

``fresh-30``'s wide searches, from their stored retrieval before the cut. Each new model scores every
candidate; today's scores are the saved ones. From the same scores two ways of choosing pick as many
passages as today's setup passed on for that question, and the judge grades every pick that has no grade.

``choose_setup`` is the rule for going on. It was committed, with every seed, before anything was bought.
"""

from __future__ import annotations

import asyncio
import dataclasses
import json
import random
import time
from collections import Counter
from collections.abc import Awaitable, Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from statistics import mean, median
from typing import Any
from unittest import mock

from app.rag.steps import rerank_cohere
from app.rag.steps.rerank_docs import cohere_document
from app.rag.steps.types import ChunkCandidate, RankedChunk

from theoeval.artifacts import ArtifactError, RunDir, atomic_write_text
from theoeval.final_selection import build as runs
from theoeval.final_selection import judging
from theoeval.final_selection.arms import LISTED, Arm, declare
from theoeval.final_selection.freeze import Frozen, card_order, read
from theoeval.final_selection.weights import paired
from theoeval.hashing import passage_subject_hash, request_hash, sha256
from theoeval.judge.rubrics import RUBRICS
from theoeval.model_comparison.answers import Store
from theoeval.policy import BudgetExhausted, PolicyRefused, SpendPolicy
from theoeval.rerankers import EXPERIMENT
from theoeval.rerankers.providers import ALL, NEW, TODAY, VOYAGE, Call, Client, Reranker, cost, worst_case
from theoeval.suites.partitions import families, refuse_holdout
from theoeval.suites.suite import load_suite

SUITE = "fresh-30"
CANDIDATES = "exp010-searches"
CAP = Decimal("5")               # both parts
JUDGE_TOKENS, JUDGE_PART_1 = 12_000_000, 8_000_000
JUDGE_EACH = 2_450               # what one passage grade took in Experiment 010
FEWEST = 20                      # questions, if the grading must be cut down
AGAIN, CHECKED = 10, 60          # searches bought again from Today; graded passages graded once more
TRIES = 3
# Voyage allows two million tokens a minute and a wide search takes about 290,000. Searches are started
# this far apart; the calls of one search are never held back, and the wait is not counted as its time.
VOYAGE_EVERY = 10.0
BY_COLLECTION, OVERALL = "by collection", "best overall"
WAYS = (BY_COLLECTION, OVERALL)
RUN, CHECK_RUN = f"{EXPERIMENT}-part-1", f"{EXPERIMENT}-check-judge"

# The rule's numbers.
NEAR_BEST, LEVEL_EXCEPTIONAL, LEVEL_GOOD, FASTER = 0.3, -0.5, -1.5, 0.5


# --- the searches -----------------------------------------------------------------------------


@dataclass(frozen=True)
class Search:
    """One search before the cut, and what today's setup made of it."""

    key: str
    frozen: Frozen
    candidates: dict[str, list[ChunkCandidate]]  # by collection, in the order retrieval left them

    @property
    def question(self) -> str:
        return self.frozen.question

    @property
    def sent_today(self) -> set[str]:
        return {c["chunk_id"] for c in self.frozen.scored}

    @property
    def places(self) -> dict[str, int]:
        """How many passages of each collection today's setup passed on."""
        return dict(Counter(self.frozen.chunk(i).collection for i in self.frozen.pool))

    def by_id(self) -> dict[str, ChunkCandidate]:
        return {c.chunk_id: c for cs in self.candidates.values() for c in cs}

    def documents(self, r: Reranker) -> dict[str, list[str]]:
        cs = self.candidates if r is not TODAY else {c: [x for x in v if x.chunk_id in self.sent_today] for c, v in self.candidates.items()}
        return {c: [cohere_document(x) for x in v] for c, v in cs.items() if v}

    def ids(self, r: Reranker) -> dict[str, list[str]]:
        return {c: [x.chunk_id for x in v if r is not TODAY or x.chunk_id in self.sent_today] for c, v in self.candidates.items() if v}


def stored_retrieval(frozen: Frozen, home: Path | None) -> dict[str, list[ChunkCandidate]]:
    from app.rag.pipelines import runner
    from theoeval.suites.cache import StageCache

    found = list((StageCache(home).root / "retrieval").glob(f"*/{frozen.source['capture_key']}.json"))
    if len(found) != 1:
        raise ArtifactError(f"{frozen.case_id}: {len(found)} stored retrievals")
    return runner.Retrieved.from_json(json.loads(found[0].read_text("utf-8"))["value"]).merged


def load(key: str, home: Path | None = None, *, experiment: str = CANDIDATES) -> Search:
    f = read(key.removesuffix(".narrow"), home, experiment=experiment)
    s = Search(key, f, stored_retrieval(f, home))
    have = s.by_id()
    for c in f.scored:
        if c["chunk_id"] not in have or have[c["chunk_id"]].content != c["content"]:
            raise ArtifactError(f"{key}: a passage scored today is not in the stored retrieval, or reads otherwise")
    for col, cs in s.candidates.items():  # what Cohere was sent is the front of each collection
        sent = [c.chunk_id in s.sent_today for c in cs]
        if sent != sorted(sent, reverse=True):
            raise ArtifactError(f"{key}: what was sent today is not the front of {col}")
    return s


def again() -> list[str]:
    return sorted(random.Random(f"{EXPERIMENT}:today again").sample(sorted(load_suite(SUITE).case_ids), AGAIN))


def order(keys: Sequence[str], rerankers: Sequence[Reranker], today: Sequence[str]) -> list[tuple[str, Reranker]]:
    """The searches in a seeded order; within each, the rerankers take turns at going first."""
    out, asked = [], sorted(keys)
    random.Random(f"{EXPERIMENT}:order").shuffle(asked)
    for n, k in enumerate(asked):
        row = [*((TODAY,) if k in today else ()), *rerankers]
        n %= len(row)
        out += [(k, r) for r in (*row[n:], *row[:n])]
    return out


# --- buying -----------------------------------------------------------------------------------


def _folder(home: Path | None) -> Path:
    return Store(EXPERIMENT, home).folder / "scores"


@dataclass(frozen=True)
class Scored:
    key: str
    reranker: str
    seconds: float
    usd: Decimal
    calls: tuple[Call, ...]
    documents: str   # hash of what was sent
    order: int
    failed_tries: int
    at: str

    def scores(self, s: Search) -> dict[str, list[tuple[str, float]]]:
        """Collection -> (passage, score), best first; equal scores keep retrieval's order."""
        ids = s.ids(ALL[self.reranker])
        return {c.collection: sorted(zip(ids[c.collection], c.scores, strict=True), key=lambda x: -x[1]) for c in self.calls}


def _hash(s: Search, r: Reranker) -> str:
    return sha256(json.dumps([r.model, r.max_tokens_per_doc, s.question, s.documents(r)], sort_keys=True, ensure_ascii=False))


def saved(s: Search, r: Reranker, home: Path | None) -> Scored | None:
    path = _folder(home) / s.key / f"{r.name}.json"
    if not path.exists():
        return None
    raw = json.loads(path.read_text("utf-8"))
    got = Scored(**{**raw, "usd": Decimal(raw["usd"]), "calls": tuple(Call(**c) for c in raw["calls"])})
    if got.documents != _hash(s, r):
        raise ArtifactError(f"{path}: saved for other passages")
    return got


def today_scores(s: Search) -> dict[str, list[tuple[str, float]]]:
    out: dict[str, list[tuple[str, float]]] = {}
    for c in s.frozen.scored:
        out.setdefault(c["collection"], []).append((c["chunk_id"], c["reranker_score"]))
    return out


@dataclass
class Bought:
    searches: int = 0
    stopped: str | None = None
    limited: set[str] = dataclasses.field(default_factory=set)  # rerankers refused for their rate limit


async def buy(wanted: Sequence[tuple[Search, Reranker]], client: Client, *, cap_usd: Decimal, authorized_by: str, home: Path | None = None,
              say: Callable[[str], None] = lambda _: None, sleep: Callable[[float], Awaitable[None]] = asyncio.sleep) -> Bought:
    """Score every wanted search not saved yet, one search at a time. ``cap_usd`` covers the whole experiment."""
    if cap_usd > CAP:
        raise PolicyRefused(f"Experiment 012 may spend ${CAP}; ${cap_usd} is more")
    refuse_holdout([s.frozen.case_id for s, _ in wanted])
    store, out, last = Store(EXPERIMENT, home), Bought(), 0.0
    with store.alone():
        policy = SpendPolicy("paid", cap_usd, authorized_by)
        policy._spent = store.spent()
        for s, r in wanted:
            if r.name in out.limited or saved(s, r, home) is not None:
                continue
            docs, tries = s.documents(r), 0
            while True:
                if r is VOYAGE and (wait := last + VOYAGE_EVERY - time.monotonic()) > 0:
                    await sleep(wait)
                try:
                    held = policy.reserve(worst_case(r, s.question, docs))
                except BudgetExhausted as exc:
                    out.stopped = str(exc)
                    return out
                key = f"{s.key}:{r.name}:{time.time_ns()}"
                store.log(id=key, state="reserved", usd=str(held))
                last = time.monotonic() if r is VOYAGE else last
                calls, seconds = await client.search(r, s.question, docs)
                bad = [c for c in calls if c.problem]
                costs = [Decimal(0) if c.status and c.status >= 400 else cost(r, c) for c in calls]
                # A call that says nothing of its cost is held at the search's worst case.
                usd = held if any(x is None for x in costs) else sum((x for x in costs if x is not None), Decimal(0))
                store.log(id=key, state="settled", usd=str(usd), known=usd != held)
                policy.settle(held, usd)
                tries += 1
                say(f"{s.key} {r.name}: {'ok' if not bad else bad[0].problem}, {seconds:.2f}s, ${usd:.4f}")
                if not bad:
                    if any(x is None for x in costs):
                        out.stopped = f"{r.title} did not say what it billed: {calls[0].billing}"
                    got = Scored(s.key, r.name, seconds, usd, tuple(calls), _hash(s, r), sum(1 for _ in _folder(home).glob("*/*.json")) + 1,
                                 tries - 1, datetime.now(UTC).isoformat())
                    atomic_write_text(_folder(home) / s.key / f"{r.name}.json",
                                      json.dumps({**dataclasses.asdict(got), "usd": str(usd)}, ensure_ascii=False) + "\n")
                    out.searches += 1
                    if out.stopped:
                        return out
                    break
                if any(c.limited for c in bad):  # never slowed down or cut to fit: left for later
                    out.limited.add(r.name)
                    break
                if tries == TRIES:
                    out.stopped = f"{s.key}: {r.title} failed {TRIES} times: {bad[0].problem}"
                    return out
                await sleep(2.0 ** tries)
    return out


# --- choosing ---------------------------------------------------------------------------------

Scores = Mapping[str, Sequence[tuple[str, float]]]


def by_collection(scores: Scores, places: Mapping[str, int]) -> list[str]:
    return [i for c, rows in scores.items() for i, _ in rows[:places.get(c, 0)]]


def best_overall(scores: Scores, total: int) -> list[str]:
    """Each collection's best, then the highest scores of the rest."""
    first = [rows[0] for rows in scores.values() if rows]
    rest = sorted((x for rows in scores.values() for x in rows[1:]), key=lambda x: -x[1])
    return [i for i, _ in sorted([*first, *rest[:max(0, total - len(first))]], key=lambda x: -x[1])]


def picks(s: Search, scores: Scores, way: str) -> list[str]:
    return by_collection(scores, s.places) if way == BY_COLLECTION else best_overall(scores, len(s.frozen.pool))


def only(scores: Scores, ids: set[str]) -> dict[str, list[tuple[str, float]]]:
    return {c: [x for x in rows if x[0] in ids] for c, rows in scores.items()}


def setup(r: Reranker, way: str) -> str:
    return f"{r.name}, {way}"


def every_pick(s: Search, rerankers: Sequence[Reranker], home: Path | None) -> dict[str, list[str]]:
    """Setup -> what it passes on. ``(as sent today)``: the same model choosing only among what Cohere is sent today."""
    out = {TODAY.name: list(s.frozen.pool)}
    for r in rerankers:
        if (got := saved(s, r, home)) is None:
            raise ArtifactError(f"{s.key}: {r.title} has not scored it")
        scores = got.scores(s)
        for way in WAYS:
            out[setup(r, way)] = picks(s, scores, way)
            out[setup(r, way) + " (as sent today)"] = picks(s, only(scores, s.sent_today), way)
    return out


# --- grading ----------------------------------------------------------------------------------


def grades_of(chunks: Mapping[str, Mapping[str, Any]], earlier: Mapping[str, judging.Earlier] | None = None,
              home: Path | None = None) -> dict[str, dict[str, int]]:
    """Question -> passage -> the first grade the judge gave it, alone, with the grades' own model and instructions."""
    from theoeval.live import _passages

    earlier = judging.earlier_grades(home) if earlier is None else earlier
    rubric, out = RUBRICS["passage"].version, {}
    for case, by in chunks.items():
        out[case] = {}
        for i, p in _passages(by.values(), {}, "").items():
            rh = request_hash(case, "passage", passage_subject_hash(p), rubric, model=judging.MODEL, effort=judging.EFFORT, context_variant="raw")
            if (e := earlier.get(rh)) is not None and e.judgment.grade is not None:
                out[case][i] = e.judgment.grade
    return out


def as_ranked(c: ChunkCandidate, score: float) -> RankedChunk:
    return dataclasses.replace(rerank_cohere._as_ranked(c, score), include=True)


async def grading_run(run_id: str, wanted: Mapping[str, tuple[Search, Sequence[str]]], home: Path | None = None) -> RunDir:
    """A run whose only list is the passages to be graded, so the ordinary queue grades them. It names no reranker."""
    inputs = []
    for case, (s, ids) in sorted(wanted.items()):
        have = s.by_id()
        ids = sorted(set(ids))
        inputs.append(dataclasses.replace(s.frozen, scored=[dataclasses.asdict(as_ranked(have[i], 0.0)) for i in ids], pool=ids,
                                          order=card_order(case, ids), vectors={}, prefixed=[], summa=[]))
    arm = Arm("to-grade", "G", "To grade", "Passages waiting for a grade.", "to-grade", LISTED)

    async def rankings(f: Frozen) -> Any:
        return {"to-grade": f.pool_chunks(), "cohere": f.pool_chunks()}, {}

    async def nothing(_: Frozen) -> list[Any]:
        return []

    with mock.patch.object(runs, "cohere_only_product", nothing):  # needs vectors, and no list is shown here
        return await runs.build_run(run_id, SUITE, inputs, home=home, rankings=rankings, uncut=True, models={}, note="passages to grade",
                                    design=declare(EXPERIMENT, [arm], "to-grade", []), scope={"candidates": CANDIDATES})


def plan_grading(run_id: str, home: Path | None = None) -> judging.PreparedJudging:
    judging.reuse(run_id, home)
    return judging.plan(run_id, home, pairs=(), sets=False)


def checked(graded: Mapping[str, Mapping[str, int]]) -> list[tuple[str, str]]:
    """The already graded passages that are graded once more, by seed."""
    every = sorted((c, i) for c, by in graded.items() for i in by)
    return sorted(random.Random(f"{EXPERIMENT}:check").sample(every, min(CHECKED, len(every))))


def plan_check(source_run: str, chosen: Sequence[tuple[str, str]], home: Path | None = None) -> RunDir:
    """Second grades, in a run and a pool of their own so they never change an earlier experiment's grades."""
    from theoeval.calibration.sources import TEXTS, Source, write_texts
    from theoeval.judge.captured import create_judging_run
    from theoeval.judge.jobs import plan_passage_jobs
    from theoeval.judge.pools import Candidate, PoolStore, Provenance, build_pool
    from theoeval.judge.queue import add_jobs
    from theoeval.records import Case

    source, at = Source.load(source_run, home), datetime.now(UTC)
    run = create_judging_run(source, CHECK_RUN, at, home)
    cases = {c.case_id: c for c in RunDir.open(source_run, home).iter(Case)}
    pool = build_pool(f"{EXPERIMENT}-check-pool", [
        Candidate(c, source.passages[i], Provenance(run_id=source_run, attempt_id=f"{c}:check", stage="check", passage_id=i)) for c, i in chosen],
        created_at=at)
    PoolStore(home).write(pool)
    used = {i for _, i in chosen}
    run.append_all([cases[c] for c in sorted({c for c, _ in chosen})])
    run.append_all([source.passages[i] for i in sorted(used)])
    write_texts(run.path / TEXTS, {h: t for i in used if (t := source.texts.get(h := source.passages[i].content_sha256)) is not None})
    for c in sorted({c for c, _ in chosen}):
        add_jobs(run, plan_passage_jobs(run_id=CHECK_RUN, case=cases[c], pool=pool, texts=source.texts, model=judging.MODEL, effort=judging.EFFORT,
                                        budget=judging.ALONE, variants=("raw",), first_repetition=1, plan_tag=":check"))
    return run


def agreement(graded: Mapping[str, Mapping[str, int]], home: Path | None = None) -> dict[str, Any]:
    from theoeval.records import Judgment

    pairs = [(graded[j.case_id][j.passage_id or ""], j.grade) for j in RunDir.open(CHECK_RUN, home).iter(Judgment)
             if j.status == "valid" and j.grade is not None]
    return {"n": len(pairs), "same": sum(a == b for a, b in pairs), "within_one": sum(abs(a - b) <= 1 for a, b in pairs),
            "higher": sum(b > a for a, b in pairs), "lower": sum(b < a for a, b in pairs),
            "exceptional_kept": sum(a == b == 4 for a, b in pairs), "exceptional_before": sum(a == 4 for a, _ in pairs),
            "exceptional_after": sum(b == 4 for _, b in pairs)}


# --- the rule for going on, committed before anything was bought ------------------------------


def choose_setup(rows: Mapping[str, Mapping[str, Any]], today_usd: float, today_seconds: float) -> dict[str, Any]:
    """``rows``: setup -> its average ``exceptional``, the 95% ranges of its difference from Today in ``exceptional``
    (``range``) and in strong and exceptional together (``range_good``), and a search's ``usd`` and ``seconds``.

    Two ways of choosing cost the same for one model; between them, and wherever the price is equal, more
    exceptional passages wins, then the setup's name."""
    def cheapest(names: Sequence[str]) -> str:
        return min(names, key=lambda n: (round(rows[n]["usd"], 6), -rows[n]["exceptional"], n))

    better = [n for n, r in rows.items() if r["range"][0] > 0]
    if better:
        most = max(rows[n]["exceptional"] for n in better)
        near = [n for n in better if rows[n]["exceptional"] >= most - NEAR_BEST - 1e-9]
        return {"go_on": True, "why": "better", "setup": cheapest(near), "better": better, "near": near}
    level = [n for n, r in rows.items() if r["range"][0] >= LEVEL_EXCEPTIONAL and r["range_good"][0] >= LEVEL_GOOD
             and (r["usd"] < today_usd or r["seconds"] <= today_seconds - FASTER)]
    if level:
        return {"go_on": True, "why": "level", "setup": cheapest(level), "better": [], "near": level}
    return {"go_on": False, "why": "none", "setup": None, "better": [], "near": []}


def slow(values: Sequence[float]) -> float:
    v = sorted(values)
    return v[max(0, -(-95 * len(v) // 100) - 1)]


def questions(home: Path | None = None) -> list[str]:
    """The questions part 1 grades: all thirty, unless the plan had to be cut down before grading."""
    path = Store(EXPERIMENT, home).folder / "questions.json"
    return json.loads(path.read_text("utf-8")) if path.exists() else sorted(load_suite(SUITE).case_ids)


def fewer(n: int) -> list[str]:
    if n < FEWEST:
        raise PolicyRefused(f"at least {FEWEST} questions; {n} is fewer")
    return sorted(random.Random(f"{EXPERIMENT}:fewer questions").sample(sorted(load_suite(SUITE).case_ids), n))


def read_part_1(rerankers: Sequence[Reranker], home: Path | None = None, keys: Sequence[str] | None = None) -> dict[str, Any]:
    searches = {k: load(k, home) for k in keys or questions(home)}
    chosen = {k: every_pick(s, rerankers, home) for k, s in searches.items()}
    grades = grades_of({k: {i: s.by_id()[i] for i in {i for p in chosen[k].values() for i in p}} for k, s in searches.items()}, home=home)
    names = [setup(r, w) for r in rerankers for w in WAYS]
    family = families()

    def count(k: str, name: str, least: int, most: int = 4) -> int:
        got = [grades[k].get(i) for i in chosen[k][name]]
        if None in got:
            raise ArtifactError(f"{k}: {got.count(None)} picks of {name} have no grade")
        return sum(least <= g <= most for g in got if g is not None)

    def measured(name: str, against: str | None) -> dict[str, Any]:
        table = {m: {k: count(k, name, lo, hi) for k in searches} for m, (lo, hi) in
                 {"exceptional": (4, 4), "good": (3, 4), "weak": (0, 1)}.items()}
        out: dict[str, Any] = {m: mean(v.values()) for m, v in table.items()}
        out["by_question"] = table["exceptional"]
        if against:
            for m, (lo, hi) in {"exceptional": (4, 4), "good": (3, 4)}.items():
                got = paired({k: table[m][k] - count(k, against, lo, hi) for k in searches}, family)
                out["difference" if m == "exceptional" else "difference_good"] = got["mean"]
                out["range" if m == "exceptional" else "range_good"] = got["ranges"][0]
        return out

    took: dict[str, dict[str, Any]] = {}
    ten = [k for k in again() if saved(load(k, home), TODAY, home)] if keys is None else [k for k in keys if saved(searches[k], TODAY, home)]
    for r in (TODAY, *rerankers):
        got = {k: x for k, s in searches.items() if (x := saved(s, r, home))}
        same = [saved(load(k, home), r, home) for k in ten]
        took[r.name] = {"searches": len(got), "seconds": median(x.seconds for x in got.values()), "slow": slow([x.seconds for x in got.values()]),
                        "usd": mean(float(x.usd) for x in got.values()), "failed_tries": sum(x.failed_tries for x in got.values()),
                        "seconds_ten": median(x.seconds for x in same if x), "tokens": mean(sum(c.tokens or 0 for c in x.calls) for x in got.values()),
                        "units": mean(sum(c.units or 0 for c in x.calls) for x in got.values())}
    today = measured(TODAY.name, None)
    rows = {n: measured(n, TODAY.name) for n in names}
    for r in rerankers:
        for w in WAYS:
            # Speed is compared on the ten searches every reranker was timed on in the same sitting.
            rows[setup(r, w)] |= {"usd": took[r.name]["usd"], "seconds": took[r.name]["seconds_ten"],
                                  "as_sent_today": measured(setup(r, w) + " (as sent today)", TODAY.name)}
    out: dict[str, Any] = {"questions": sorted(searches), "today": today, "setups": rows, "took": took,
                           "rule": choose_setup(rows, took[TODAY.name]["usd"], took[TODAY.name]["seconds_ten"])}
    out["collections"] = {n: _per_collection(searches, chosen, grades, n) for n in (TODAY.name, *names)}
    out["moved"] = {n: _moved(searches, chosen, grades, n) for n in names}
    out["today_again"] = _repeat(searches, home)
    if (RunDir._root(home, CHECK_RUN) / "runs" / CHECK_RUN).exists():
        out["check"] = agreement(grades_of({k: s.by_id() for k, s in searches.items()}, home=home), home)
    return out


def _per_collection(searches: Mapping[str, Search], chosen: Any, grades: Any, name: str) -> dict[str, dict[str, float]]:
    out: dict[str, dict[str, float]] = {}
    for c in next(iter(searches.values())).frozen.collections:
        per = [[grades[k][i] for i in chosen[k][name] if s.by_id()[i].collection == c] for k, s in searches.items()]
        out[c] = {"places": mean(len(p) for p in per), "good": mean(sum(g >= 3 for g in p) for p in per),
                  "exceptional": mean(sum(g == 4 for g in p) for p in per), "one_or_two": sum(1 <= len(p) <= 2 for p in per),
                  "available": mean(len(s.candidates.get(c, [])) for s in searches.values())}
    return out


def _moved(searches: Mapping[str, Search], chosen: Any, grades: Any, name: str) -> dict[str, Any]:
    out: dict[str, Any] = {"found": Counter(), "lost": Counter(), "never_read": 0, "ranked_too_low": 0, "exceptional_found": [], "exceptional_lost": []}
    for k, s in searches.items():
        a, b, have = set(chosen[k][TODAY.name]), set(chosen[k][name]), s.by_id()
        for word, ids in (("found", b - a), ("lost", a - b)):
            for i in sorted(ids):
                g = grades[k][i]
                out[word][g] += 1
                if g == 4:
                    out[f"exceptional_{word}"].append({"question": s.question, "key": k, "reference": have[i].reference, "work": have[i].document_title,
                                                       "collection": have[i].collection, "read_today": i in s.sent_today})
        good = [i for i in b - a if grades[k][i] >= 3]
        out["never_read"] += sum(i not in s.sent_today for i in good)
        out["ranked_too_low"] += sum(i in s.sent_today for i in good)
    return out


def _repeat(searches: Mapping[str, Search], home: Path | None) -> dict[str, Any]:
    """Whether today's scores come out the same when asked again."""
    gaps, kept, total, exact = [], 0, 0, 0
    for s in searches.values():
        if (got := saved(s, TODAY, home)) is None:
            continue
        now, then = got.scores(s), today_scores(s)
        old = {i: v for rows in then.values() for i, v in rows}
        for rows in now.values():
            gaps += [abs(v - old[i]) for i, v in rows]
        places = by_collection(now, s.places)
        kept, total = kept + len(set(places) & set(s.frozen.pool)), total + len(s.frozen.pool)
        exact += set(places) == set(s.frozen.pool)
    return {"passages": len(gaps), "largest_gap": max(gaps, default=None), "average_gap": mean(gaps) if gaps else None,
            "same_picks": kept, "picks": total, "searches_with_the_same_picks": exact}


def rerankers_scored(home: Path | None, keys: Sequence[str]) -> list[Reranker]:
    """The new models that have scored every one of these searches."""
    searches = [load(k, home) for k in keys]
    return [r for r in NEW if all(saved(s, r, home) for s in searches)]


def write_part_1(rerankers: Sequence[Reranker], home: Path | None = None, keys: Sequence[str] | None = None) -> dict[str, Any]:
    """Read part 1 and save it: part 2 takes the chosen setup from the file."""
    got = read_part_1(rerankers, home, keys)
    atomic_write_text(Store(EXPERIMENT, home).folder / "part-1.json", json.dumps(got, ensure_ascii=False, indent=1) + "\n")
    return got
