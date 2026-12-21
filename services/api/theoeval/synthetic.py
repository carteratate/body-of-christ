"""A seeded, entirely synthetic multi-question run of all eight architecture arms (#692).

The prayer fixture has one question and two arms; the dashboard's six views need more to show
anything: several questions in families, all eight arms (000-111), a failure and its retry,
a degraded attempt, an exact-lookup and a gap case, a misleading attribution, and usage
priced at pinned fixture rates. This module invents all of it from a seed, runs it through
the same ``fixture_build.trace`` and fakes as the prayer sample, scores and exports it.

    cd services/api && .venv/bin/python -m theoeval sample --synthetic

**Nothing here is a measurement or a real passage.** Passages are named "Synthetic passage";
they hold no text. Grades, lists, scores, timings, usage and prices are random draws. Every
attempt is ``source="fixture"``, every judgment ``backend="synthetic"``, every span bills
``fake``; the dashboard labels all of it.
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from collections.abc import Callable
from pathlib import Path
from typing import Any

from theoeval.artifacts import RunDir
from theoeval.export import export_run
from theoeval.fakes import FakeJudge
from theoeval.fixture import Fixture
from theoeval.fixture_build import RUBRIC_VERSION, trace
from theoeval.hashing import passage_subject_hash, request_hash, sha256
from theoeval.policy import SpendPolicy
from theoeval.records import (
    ArmConfig,
    Assertion,
    Attempt,
    Case,
    CardContribution,
    Judgment,
    Manifest,
    Passage,
    ProviderSpan,
    StageEvent,
)
from theoeval.sample import FakeProviders, _git_sha
from theoeval.scoring import PROFILES
from theoeval.scoring_run import score_run

COLLECTIONS = ("bible", "summa", "church-fathers", "theologians")
AUTHORS = {"bible": ("Matthew", "Paul", "John"), "summa": ("Thomas Aquinas",),
           "church-fathers": ("Augustine", "John Chrysostom", "Origen", "Cyprian"),
           "theologians": ("Alphonsus Liguori", "Francis de Sales", "John Henry Newman")}
# Pinned fixture unit prices, dollars. Estimates for the cost view's arithmetic only.
PRICES = {
    "hyde": {"input_tokens": Decimal("1.00") / 1_000_000, "output_tokens": Decimal("5.00") / 1_000_000},
    "embed": {"input_tokens": Decimal("0.02") / 1_000_000},
    "cohere": {"search_units": Decimal("0.002")},
    "listwise": {"input_tokens": Decimal("3.00") / 1_000_000, "output_tokens": Decimal("15.00") / 1_000_000},
    # The citation proposer of the citations sample (citation_synthetic), at Luna-like rates.
    "citations": {"input_tokens": Decimal("0.20") / 1_000_000, "output_tokens": Decimal("1.20") / 1_000_000},
}
PRICING_DATE = "fixture-2026-12-20"
QUESTIONS = (
    ("Why do I need to pray if God already knows what I need?", "prayer"),
    ("Does God hear the prayers of sinners?", "prayer"),
    ("What did the early Church teach about fasting?", "fasting"),
    ("Why did the Fathers fast on Wednesdays and Fridays?", "fasting"),
    ("How can a good God allow suffering?", "suffering"),
    ("Is suffering ever a gift?", "suffering"),
    ("What is grace, and can it be lost?", "grace"),
    ("How do faith and works relate in salvation?", "grace"),
    ("What does Scripture say about anxiety?", "anxiety"),
    ("How should a Christian face the fear of death?", "death"),
)


def arms() -> tuple[ArmConfig, ...]:
    """The plan's eight arms, in its order: 000, 100, 010, 001, 110, 101, 011, 111."""
    names = {"hyde": "HyDE", "dedicated_rerank": "Cohere", "listwise_rerank": "listwise"}
    out = []
    for code in ("000", "100", "010", "001", "110", "101", "011", "111"):
        flags = dict(zip(("hyde", "dedicated_rerank", "listwise_rerank"), (c == "1" for c in code)))
        on = [names[k] for k, v in flags.items() if v]
        out.append(ArmConfig(arm_id=f"a{code}", label=", ".join(on) if on else "keyword + vector only", **flags))
    return tuple(out)


@dataclass
class _Case:
    case: Case
    spec: dict
    passages: dict[str, Passage]
    flags: dict[str, list[str]]


def _grade(rng: random.Random, gap: bool) -> int:
    if gap:
        return rng.choice((0, 0, 1, 1, 1))
    return rng.choices((0, 1, 2, 3, 4), weights=(25, 20, 20, 20, 15))[0]


def _case(rng: random.Random, i: int, run_id: str, n_cases: int,
          arm_list: tuple[ArmConfig, ...] | None = None) -> _Case:
    arm_list = arm_list or arms()
    question, family = QUESTIONS[i % len(QUESTIONS)]
    kind = "exact_lookup" if i == 1 else "gap" if i == n_cases - 1 else "open"
    case_id = f"synthetic-{i:02d}"
    if kind == "gap":
        question = "What did Pope Gregory XX teach about printing presses?"
    if kind == "exact_lookup":
        question = "Where does Paul say to have no anxiety about anything?"
    n = rng.randint(14, 20)
    aliases = {f"P{j + 1}": f"syn-{i:02d}-{j + 1:02d}" for j in range(n)}
    passages, grades = {}, {}
    for j, (a, pid) in enumerate(aliases.items()):
        coll = COLLECTIONS[rng.randrange(len(COLLECTIONS))]
        author = rng.choice(AUTHORS[coll])
        ref = f"Synthetic {coll} §{i}.{j + 1}"
        g = _grade(rng, kind == "gap")
        if kind == "exact_lookup" and j == 4:
            coll, author, ref, g = "bible", "Paul", "Philippians 4:6–7", 4
        passages[pid] = Passage(
            passage_id=pid, document_id=f"syn-doc-{coll}-{author.split()[-1].lower()}", corpus_version="synthetic",
            reference=ref, content_sha256=sha256(f"synthetic passage {pid}"), collection=coll,
            document_title=f"Synthetic work of {author}", author=author, access="full",
        )
        grades[a] = g

    def ranked(noise: float, coverage: float, length: int) -> list[str]:
        cand = [a for a in aliases if rng.random() < coverage]
        cand.sort(key=lambda a: -(grades[a] + rng.gauss(0, noise)))
        return cand[:length]

    paths = {"fts": ranked(1.6, 0.55, rng.randint(5, 8)), "query": ranked(1.0, 0.65, rng.randint(6, 9)),
             "hyde": ranked(0.9, 0.7, rng.randint(7, 10))}
    cohere = {a: round(min(1.0, max(0.0, grades[a] / 4 + rng.gauss(0, 0.18))), 3) for a in aliases}
    listwise = sorted(aliases, key=lambda a: -(grades[a] + rng.gauss(0, 0.6)))[:7]

    def timings(arm: ArmConfig) -> dict[str, list[int]]:
        t: dict[str, list[int]] = {"retrieve:fts": [0, rng.randint(180, 420)]}
        start = 0
        if arm.hyde:
            h = int(rng.lognormvariate(math.log(850), 0.25))
            t["hyde"] = [0, h]
            start = h
        e = start + rng.randint(90, 200)
        t["embed"] = [start, e]
        t["retrieve:query"] = [e, e + rng.randint(120, 300)]
        end = max(v[1] for v in t.values())
        if arm.hyde:
            t["retrieve:hyde"] = [e, e + rng.randint(140, 320)]
            end = max(end, t["retrieve:hyde"][1])
        if arm.dedicated_rerank:
            c = end + int(rng.lognormvariate(math.log(380), 0.3))
            t["cohere"] = [end, c]
            end = c
        if arm.listwise_rerank:
            t["listwise"] = [end, end + int(rng.lognormvariate(math.log(2300), 0.35))]
        return t

    assertions: tuple[Assertion, ...] = ()
    if kind == "exact_lookup":
        assertions = (Assertion(kind="cites_reference", value="Philippians 4:6"),
                      Assertion(kind="attributed_to", value="Paul"))
    case = Case(case_id=case_id, question=question, intent=f"Synthetic intent for {family}.", tags=("synthetic", family),
                profile=kind, collections=COLLECTIONS, split="fixture", family_id=family, assertions=assertions,
                category=family)
    spec = {
        "fixture_id": case_id, "aliases": aliases, "case": case.model_dump(mode="json"),
        "manifest": {"run_id": run_id, "collection_order": list(COLLECTIONS),
                     "created_at": "2026-12-20T00:00:00Z"},
        "retrieval": {"rrf_k": 20, "paths": paths, "collection_trim": 3},
        "cohere": {"scores": cohere, "seats_per_collection": 2},
        "listwise": {"selected": listwise},
        "timings_ms": {arm.arm_id: timings(arm) for arm in arm_list},
        "grades": grades,
        "arms": [a.model_dump(mode="json") for a in arm_list],
        "set_grades": {},  # trace builds no judgments here; the synthetic judge below does
    }
    flags = {}
    if kind == "open" and i == 2:
        strong = [a for a, g in grades.items() if g >= 3]
        if strong:
            flags[aliases[strong[0]]] = ["misleading attribution"]
    return _Case(case, spec, passages, flags)


def _usage(stage: str, rng: random.Random, n_docs: int) -> dict[str, float]:
    if stage == "hyde":
        return {"input_tokens": rng.randint(250, 350), "output_tokens": rng.randint(300, 520)}
    if stage == "embed":
        return {"input_tokens": rng.randint(40, 600)}
    if stage == "cohere":
        return {"search_units": max(1, math.ceil(n_docs / 100))}
    if stage == "listwise":
        return {"input_tokens": 500 * n_docs + rng.randint(200, 400), "output_tokens": rng.randint(80, 160)}
    if stage == "citations":
        return {"input_tokens": rng.randint(20_000, 80_000), "output_tokens": rng.randint(200, 2000)}
    return {"requests": 1}


def _price(stage: str, usage: dict[str, float]) -> Decimal | None:
    units = PRICES.get(stage)
    if units is None:
        return None
    return sum((Decimal(str(usage.get(k, 0))) * v for k, v in units.items()), Decimal("0")).quantize(Decimal("1e-12"))


def _set_judgment(case_id: str, set_hash: str, shown: list[str], grades: dict[str, int],
                  passages: dict[str, Passage], rng: random.Random) -> Judgment:
    labels = []
    seen_docs: set[str] = set()
    for p in shown:
        g, doc = grades[p], passages[p].document_id
        if g <= 1:
            label = "none"
        elif doc in seen_docs:
            label = "repetition" if g < 4 else "corroboration"
        elif g == 2:
            label = "elaboration"
        else:
            label = "distinct"
        seen_docs.add(doc)
        labels.append(CardContribution(passage_id=p, label=label, reason="Synthetic label."))
    distinct = sum(1 for c in labels if c.label in ("distinct", "corroboration"))
    comp = max(0, min(4, round(distinct * 4 / max(3, len(shown) * 0.6)) - (1 if rng.random() < 0.2 else 0)))
    strong = sum(1 for p in shown if grades[p] >= 3)
    hol = max(0, min(4, 1 + strong // 2 + (1 if rng.random() < 0.3 else 0)))
    return Judgment(
        judgment_id=f"synthetic:set:{set_hash[:16]}",
        request_hash=request_hash(case_id, "set", set_hash, RUBRIC_VERSION, model=None, effort=None),
        case_id=case_id, task="set", subject_hash=set_hash, rubric_version=RUBRIC_VERSION, backend="synthetic",
        complementarity=comp, holistic=hol, contributions=tuple(labels),
        justification="Synthetic set grade; no model produced it.",
    )


# A hook a derived sample (``citation_synthetic``) uses to change one question's traced records
# before the judge grades the pool: (case, records by file name, rng) -> extra records to append.
Extend = Callable[["_Case", dict[str, Any], random.Random], list[Any]]


def run_synthetic(home: Path | None = None, run_id: str | None = None, n_cases: int = 10, seed: int = 0, *,
                  arm_list: tuple[ArmConfig, ...] | None = None, extend: Extend | None = None,
                  suite: str | None = None) -> RunDir:
    if not 3 <= n_cases <= len(QUESTIONS):
        raise ValueError(f"n_cases must be 3-{len(QUESTIONS)}")
    rng = random.Random(seed)
    now = datetime.now(UTC)
    run_id = run_id or f"synthetic-{now.strftime('%Y%m%dT%H%M%S%fZ')}"
    manifest = Manifest(
        run_id=run_id, created_at=now, mode="offline", git_sha=_git_sha(),
        suite=suite or f"synthetic-{n_cases}-seed{seed}",
        dataset_hash="synthetic", subset_hash="synthetic", corpus_publication="synthetic", vector_index="synthetic",
        embedding_version="synthetic", collection_order=COLLECTIONS, arms=arm_list or arms(),
        pricing_date=PRICING_DATE,
        judge_version="synthetic", metric_version="scoring-v1", seeds={"synthetic": seed},
    )
    policy = SpendPolicy.from_manifest(manifest)
    rd = RunDir.create(manifest, home)
    all_attempts: list[Attempt] = []
    all_events: list[StageEvent] = []
    all_judgments: list[Judgment] = []
    all_passages: dict[str, Passage] = {}
    all_cases: dict[str, Case] = {}
    started = now
    for i in range(n_cases):
        c = _case(rng, i, run_id, n_cases, arm_list)
        fx = Fixture(name=c.case.case_id, spec=c.spec, case=c.case, manifest=manifest, passages=c.passages, texts={},
                     attempts=[], stage_events=[], provider_spans=[], judgments=[])
        providers = FakeProviders(fx, policy)
        records = trace(c.spec, c.passages, run_id, providers, case_key=c.case.case_id)
        extra = extend(c, records, rng) if extend is not None else []
        alias = c.spec["aliases"]
        grades = {alias[a]: g for a, g in c.spec["grades"].items()}
        # The judge: one grade per pooled passage, one set grade per display.
        events: list[StageEvent] = records["stage_events.jsonl"]
        pool = list(dict.fromkeys(e.passage_id for e in events))
        judgments = []
        for p in pool:
            fl = c.flags.get(p, [])
            judgments.append(Judgment(
                judgment_id=f"synthetic:passage:{p}", case_id=c.case.case_id, task="passage",
                request_hash=request_hash(c.case.case_id, "passage", passage_subject_hash(c.passages[p]), RUBRIC_VERSION,
                                          model=None, effort=None, context_variant="raw"),
                subject_hash=passage_subject_hash(c.passages[p]), passage_id=p, context_variant="raw",
                rubric_version=RUBRIC_VERSION, backend="synthetic", grade=grades[p],
                misleading_attribution=True if "misleading attribution" in fl else None,
                justification="Synthetic grade; no model produced it.",
            ))
        for a in records["attempts.jsonl"]:
            shown = [e.passage_id for e in sorted((e for e in events if e.attempt_id == a.attempt_id
                                                   and e.stage == "display"), key=lambda e: e.output_rank or 0)]
            j = _set_judgment(c.case.case_id, a.displayed_set_hash or "", shown, grades, c.passages, rng)
            if j.judgment_id not in {x.judgment_id for x in judgments}:
                judgments.append(j)
        fx_j = Fixture(**{**fx.__dict__, "judgments": judgments})
        judge = FakeJudge(fixture=fx_j, policy=policy, sink=providers.sink)
        for j in judgments:
            if j.task == "passage":
                judge.grade_passage(c.case.question, j.passage_id or "")
            else:
                judge.grade_set(c.case.question, j.subject_hash)

        # G6: a third of the displayed cards are also graded as shown, with an attached context
        # (invented here); about half of those read a grade differently. No rng draw and no judge
        # call (added after the judge above), so no score, time or cost moves; the grade counts by
        # outcome include them, and the judge cost leaves them out.
        displayed_judgments: list[Judgment] = []
        displayed = sorted({e.passage_id for e in events if e.stage == "display"})
        for p in (p for p in displayed if int(sha256(p)[:8], 16) % 3 == 0):
            subject = passage_subject_hash(c.passages[p], sha256(f"synthetic context of {p}"))
            shift = 0 if int(sha256(p)[8:16], 16) % 2 else (-1 if grades[p] >= 2 else 1)
            displayed_judgments.append(Judgment(
                judgment_id=f"synthetic:passage-displayed:{p}", case_id=c.case.case_id, task="passage",
                request_hash=request_hash(c.case.case_id, "passage", subject, RUBRIC_VERSION, model=None, effort=None,
                                          context_variant="displayed"),
                subject_hash=subject, passage_id=p, context_variant="displayed", rubric_version=RUBRIC_VERSION,
                backend="synthetic", grade=grades[p] + shift,
                justification="Synthetic grade with an invented attached context; no model produced it.",
            ))
        judgments += displayed_judgments

        # Usage on every span, priced at the pinned fixture rates (an estimate, never spend).
        spans: list[ProviderSpan] = []
        for s in records["provider_spans.jsonl"]:
            n_docs = sum(1 for e in events if e.attempt_id == s.attempt_id and e.stage == s.stage)
            usage = _usage(s.stage, rng, n_docs)
            spans.append(s.model_copy(update={"usage": usage, "usage_known": True,
                                              "standalone_cost_usd": _price(s.stage, usage)}))
        for s in providers.sink.spans:
            if s.stage == "judge":
                spans.append(s.model_copy(update={"span_id": f"{run_id}:{c.case.case_id}:{s.span_id}",
                                                  "usage": {"input_tokens": rng.randint(400, 1600),
                                                            "output_tokens": rng.randint(60, 200)},
                                                  "usage_known": True}))

        # Reliability: one failure and its retry, one degraded attempt.
        attempts = []
        offset = timedelta(seconds=30 * i)
        for a in records["attempts.jsonl"]:
            a = a.model_copy(update={"started_at": started + offset})
            took = max(s.end_ns for s in spans if s.attempt_id == a.attempt_id) // 1_000_000
            a = a.model_copy(update={"finished_at": a.started_at + timedelta(milliseconds=took),
                                     "case_id": c.case.case_id})
            if i == 2 and a.arm_id == "a001":
                failed = a.model_copy(update={
                    "attempt_id": a.attempt_id + ":first", "completion": "failed", "outcome": None,
                    "displayed_set_hash": None, "reason": "listwise timed out (synthetic)", "collection_outcomes": {},
                    "finished_at": a.started_at + timedelta(milliseconds=took + 30_000)})
                attempts.append(failed)
                spans += [s.model_copy(update={"span_id": s.span_id + ":first", "attempt_id": failed.attempt_id,
                                               "stage_id": None})
                          for s in spans if s.attempt_id == a.attempt_id and s.stage.startswith("retrieve:")]
                a = a.model_copy(update={"parent_attempt_id": failed.attempt_id,
                                         "started_at": failed.finished_at,
                                         "finished_at": failed.finished_at + timedelta(milliseconds=took)})
            if i == 3 and a.arm_id == "a100":
                a = a.model_copy(update={"completion": "degraded", "outcome": "degraded_success",
                                         "degradations": ("hyde_partial",), "reason": "one HyDE draw failed (synthetic)"})
            attempts.append(a)

        rd.append(c.case)
        for p in c.passages.values():
            rd.append(p)
        for r in (*events, *spans, *judgments, *attempts, *extra):
            rd.append(r)
        all_attempts += attempts
        all_events += events
        all_judgments += judgments
        all_passages.update(c.passages)
        all_cases[c.case.case_id] = c.case

    for profile in PROFILES.values():
        rd.write_derived(f"scores-{profile.name}",
                         score_run(manifest, all_attempts, all_events, all_judgments, profile, all_passages,
                                   all_cases))
    export_run(rd)
    return rd
