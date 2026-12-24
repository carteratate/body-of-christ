"""The offline acceptance run: the eight Fastlane arms and the production control,
through the REAL runner, on a committed fixture (#693 step 3, from #690's parts).

    cd services/api && .venv/bin/python -m theoeval run --fixture prayer --fastlane

(the command is eval2a's step 3 CLI, which calls :func:`run_fastlane`)

``theoeval.sample`` replays a fixture's hand-written stages; this runs ``runner.run``
itself. Every provider is a runner-port fake (``theoeval.ports``) answering from the
fixture, every narrowing is traced (``app.rag.pipelines.trace``) and written as
StageEvents (``theoeval.trace_adapter``), every fake call is a ProviderSpan on a fake
clock, and the fixture's synthetic passage grades are the judgments. Then both scoring
profiles are scored into ``derived/`` and the run is exported for the read API and the
dashboard, like any other run.

The acceptance checks run before anything is written (:func:`check_acceptance`): every
arm completes, a disabled stage made no call, and arm ``111`` decided exactly what the
pinned production control decided.

What the fixture does not record, this module derives, and says so here:

- The fixture's retrieval lists are global; each collection gets its own passages from
  them, in the same order, as production retrieves per collection.
- Cohere: the fixture scores ten of twelve passages. The other two are sent to Cohere
  here, and this module scores them 0.0, an invented value that puts each last in its
  collection on the Cohere arms. Without a score the fake call would fail, and the arm
  would fall back to RRF, which the acceptance check refuses as a degradation.
- Listwise: the fixture records a selection, not scores. The selected passages score
  0.95, 0.90, ... in selection order; the rest 0.10, under the include floor, which is
  how the real runner drops what the model did not choose.
- No set judgments: the fixture graded only its own two arms' displayed sets. The scorer
  needs one to score an attempt at all, so this run carries no scores (every arm that
  displayed something is excluded with "no set judgment"; one that displayed nothing scores
  zero); it is for traces, losses and calls, not a ranking.
- Time is a fake clock: each provider call takes 1 ms, so an attempt's duration is its call
  count in milliseconds. Attempts are marked not latency-eligible. Spans of the embedding,
  HyDE, keyword and lookup calls name no stage instance, since one call serves several.
"""

from __future__ import annotations

import asyncio
import random
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from unittest import mock

from theoeval.artifacts import RunDir
from theoeval.export import export_run
from theoeval.fixture import Fixture, load_fixture
from theoeval.hashing import passage_subject_hash, set_hash
from theoeval.ports import FakePassage, PortScript, fake_ports
from theoeval.records import ArmConfig, Attempt, Judgment, Manifest, ProviderSpan, StageEvent
from theoeval.scoring import PROFILES
from theoeval.scoring_run import score_run
from theoeval.trace_adapter import stage_events

CONTROL = "control"
ARM_CODES = ("000", "001", "010", "011", "100", "101", "110", "111")
# A seeded listwise shuffle: the same for every arm, so 111 and the control see one order.
LISTWISE_SEED = 1234
# The ports' call names, as StageEvent / ProviderSpan stage names.
_SPAN_STAGE = {
    "embed": "embed", "hyde": "hyde", "fts": "retrieve:fts", "positions": "fetch_positions",
    "cohere": "cohere", "listwise": "listwise", "dedup_vectors": "dedup", "context": "fetch_context",
}
# Which port each toggle switches off. Retrieval by HyDE vectors is a `vector` call with a
# hyde label, so it is checked apart.
_TOGGLED_PORTS = {"hyde": "hyde", "dedicated_rerank": "cohere", "listwise_rerank": "listwise"}


class AcceptanceError(RuntimeError):
    """An arm failed, called a stage it disables, or 111 drifted from the control."""


@dataclass
class ArmRun:
    arm: ArmConfig
    pipeline: Any                      # PipelineConfig
    result: Any | None                 # PipelineResult, or None when the run raised
    error: str | None
    calls: list[tuple]
    trace: Any                         # StageTrace


def arms() -> list[ArmConfig]:
    """The run's arms: ``f000``-``f111`` and the pinned production control."""
    from app.rag.pipelines.registry import FASTLANE_CONTROL

    out = [ArmConfig(
        arm_id=f"f{code}", label=f"Fastlane {code} (HyDE, Cohere, listwise)",
        hyde=code[0] == "1", dedicated_rerank=code[1] == "1", listwise_rerank=code[2] == "1",
        pipeline=f"fastlane_{code}",
    ) for code in ARM_CODES]
    out.append(ArmConfig(
        arm_id=CONTROL, label="Production, pinned", hyde=True, dedicated_rerank=True,
        listwise_rerank=True, pipeline=FASTLANE_CONTROL.name,
    ))
    return out


def _pipeline(arm: ArmConfig):
    from app.rag.pipelines.registry import fastlane_arm

    return fastlane_arm(CONTROL if arm.arm_id == CONTROL else arm.code)


def _collections(fx: Fixture) -> tuple[str, ...]:
    """The case's collections, or the fresh visitor's when the case leaves them open."""
    from theoeval.suites.defaults import recorded

    return tuple(fx.case.collections or recorded()["collections"])


def search_quota(fx: Fixture) -> int:
    from theoeval.suites.defaults import recorded

    return fx.case.quota or int(recorded()["quota"])


# --- the fixture as a port script --------------------------------------------------------


def port_script(fx: Fixture) -> PortScript:
    spec = fx.spec
    alias = spec["aliases"]
    order = {a: n for n, a in enumerate(alias)}
    passages: list[FakePassage] = []
    for a, pid in alias.items():
        p = fx.passages[pid]
        passages.append(FakePassage(
            chunk_id=pid, collection=p.collection, document_id=p.document_id,
            document_title=p.document_title, text=fx.text(pid), reference=p.reference,
            author=p.author, anchor=p.anchor, position=order[a] * 10,
            chapter_key=p.chapter_key, voice=p.voice,
        ))
    by_id = {p.chunk_id: p for p in passages}
    collections = list(_collections(fx))
    paths = spec["retrieval"]["paths"]

    def per_collection(path: str) -> dict[str, list[str]]:
        out: dict[str, list[str]] = {c: [] for c in collections}
        for a in paths[path]:
            out[by_id[alias[a]].collection].append(alias[a])
        return out

    vector: dict[tuple[str, str], list[str] | BaseException] = {}
    for path in ("query", "hyde"):
        for col, ids in per_collection(path).items():
            vector[(col, path)] = ids
    scores = spec["cohere"]["scores"]
    cohere: dict[str, dict[str, float] | BaseException] = {c: {} for c in collections}
    for a, pid in alias.items():
        cohere[by_id[pid].collection][pid] = float(scores.get(a, 0.0))
    selected = [alias[a] for a in spec["listwise"]["selected"]]
    listwise = {pid: 0.10 for pid in alias.values()}
    listwise.update({pid: round(0.95 - 0.05 * n, 2) for n, pid in enumerate(selected)})
    return PortScript.of(
        passages, vector=vector, fts=per_collection("fts"),
        hyde={c: 1 for c in collections}, cohere=cohere, listwise=listwise,
    )


# --- running ------------------------------------------------------------------------------


async def _run_arm(arm: ArmConfig, fx: Fixture, quota: int) -> ArmRun:
    from app.rag.pipelines import runner
    from app.rag.pipelines.trace import StageTrace
    from app.rag.search_plan import resolve_search_plan

    pipeline = _pipeline(arm)
    plan = resolve_search_plan(list(_collections(fx)), quota)
    trace = StageTrace()
    # The listwise shuffle, seeded on a private generator: the process's `random` is
    # left as it was.
    shuffle = mock.patch("app.rag.steps.llm_rerank.listwise.random", random.Random(LISTWISE_SEED))
    with shuffle, fake_ports(port_script(fx)) as ports:
        try:
            result = await runner.run(pipeline, fx.case.question, list(plan.collections),
                                      plan.quota, search_plan=plan, trace=trace)
            error = None
        except runner.PipelineExecutionError as exc:
            result, error = None, f"pipeline stage failed: {exc.stage}"
    return ArmRun(arm, pipeline, result, error, list(ports.calls), trace)


def run_arms(fx: Fixture, quota: int) -> list[ArmRun]:
    async def all_arms() -> list[ArmRun]:
        return [await _run_arm(a, fx, quota) for a in arms()]  # one at a time: seeded shuffle
    return asyncio.run(all_arms())


def _ports_called(run: ArmRun) -> set[str]:
    ports = {c[0] for c in run.calls}
    if any(c[0] == "vector" and c[2] != "query" for c in run.calls):
        ports.add("vector:hyde")
    return ports


def _decided(run: ArmRun) -> dict[str, Any]:
    """What a run decided, minus its name and wall-clock durations: its results, flags,
    context, every provider call and every traced decision."""
    r = run.result
    return {
        "chunks": [(c.chunk_id, c.reranker_score, c.score_source, c.include) for c in r.chunks],
        "outcome": r.outcome, "collection_outcomes": r.collection_outcomes,
        "delivery_outcome": r.delivery_outcome, "used_minimum_floor": r.used_minimum_floor,
        "degradations": r.degradations, "eligible": (r.quality_eligible, r.latency_eligible,
                                                     r.cost_eligible),
        "context": r.context, "contract": r.rerank_contract_version,
        "steps": [t.step for t in r.step_timings], "calls": run.calls,
        # `info` holds counts and fallback labels; a step that ever records wall-clock
        # values there must be left out of this comparison, or 111 and the control differ.
        "trace": [(s.stage, s.stage_id, s.parent_ids, s.info, s.decisions)
                  for s in run.trace.stages],
    }


# A toggle's trace stages: a disabled one may not appear even without a port call.
_TOGGLED_STAGES = {"hyde": {"hyde", "retrieve:hyde"}, "dedicated_rerank": {"collection_trim", "cohere"},
                   "listwise_rerank": {"seat_trim", "listwise"}}


def check_acceptance(runs: list[ArmRun]) -> list[str]:
    """Every failure of the exit test, or [] when it holds."""
    problems: list[str] = []
    by_id = {r.arm.arm_id: r for r in runs}
    for r in runs:
        if r.result is None:
            problems.append(f"{r.arm.arm_id}: {r.error}")
            continue
        if not r.result.chunks:
            problems.append(f"{r.arm.arm_id}: displayed nothing")
        if r.result.degradations or r.result.outcome != "success":
            # A failed stage falls back and still "ran": that is not an acceptance.
            problems.append(f"{r.arm.arm_id}: degraded ({r.result.outcome}): "
                            f"{list(r.result.degradations)}")
        if r.trace.errors:
            problems.append(f"{r.arm.arm_id}: trace hooks failed: {r.trace.errors}")
        called = _ports_called(r)
        for toggle, port in _TOGGLED_PORTS.items():
            on = getattr(r.arm, toggle)
            if (port in called) is not on:
                problems.append(f"{r.arm.arm_id}: {port} {'never called' if on else 'called while disabled'}")
        traced = {s.stage for s in r.trace.stages}
        for toggle, stages in _TOGGLED_STAGES.items():
            if not getattr(r.arm, toggle) and traced & stages:
                problems.append(f"{r.arm.arm_id}: traced {sorted(traced & stages)} while disabled")
        if ("vector:hyde" in called) is not r.arm.hyde:
            problems.append(f"{r.arm.arm_id}: HyDE vector search does not match its HyDE toggle")
    a111, control = by_id.get("f111"), by_id.get(CONTROL)
    if a111 is None or control is None:
        problems.append("the run lacks arm f111 or the control")
    elif a111.result is not None and control.result is not None and _decided(a111) != _decided(control):
        problems.append("f111 decided differently from the production control")
    return problems


# --- records ------------------------------------------------------------------------------


def _spans(run: ArmRun, attempt_id: str, clock: list[int]) -> list[ProviderSpan]:
    """One fake span per port call, joined to the stage instance it served where the trace
    names one (Cohere and vector searches per collection and path)."""
    spans = []
    for n, call in enumerate(run.calls):
        port = call[0]
        stage_id = None
        if port == "vector":
            col, label = call[1], call[2]
            stage = "retrieve:query" if label == "query" else "retrieve:hyde"
            stage_id = next((s.stage_id for s in run.trace.stages if s.stage == stage
                             and s.collection == col and s.path_label == label), None)
        else:
            stage = _SPAN_STAGE[port]
            if port == "cohere":
                stage_id = next((s.stage_id for s in run.trace.stages
                                 if s.stage == "cohere" and s.collection == call[1]), None)
            elif port in ("listwise", "dedup_vectors"):
                stage_id = next((s.stage_id for s in run.trace.stages if s.stage == stage), None)
        start = clock[0]
        clock[0] += 1_000_000
        spans.append(ProviderSpan(
            span_id=f"{attempt_id}:span-{n}", attempt_id=attempt_id, stage=stage, stage_id=stage_id,
            provider=f"fake-{port}", billing="fake", start_ns=start, end_ns=clock[0],
        ))
    return spans


def _attempt(run: ArmRun, run_id: str, fx: Fixture, quota: int, started: datetime,
             events: list[StageEvent]) -> Attempt:
    attempt_id = f"{run_id}:{run.arm.arm_id}:0"
    common: dict[str, Any] = dict(
        attempt_id=attempt_id, run_id=run_id, case_id=fx.case.case_id, arm_id=run.arm.arm_id,
        source="fixture", started_at=started, quota=quota, collections=_collections(fx),
    )
    r = run.result
    if r is None:
        return Attempt(**common, completion="failed", finished_at=started, reason=run.error,
                       quality_eligible=False, latency_eligible=False)
    shown = sorted((e for e in events if e.stage == "display" and e.decision == "kept"),
                   key=lambda e: e.output_rank or 0)
    degraded = bool(r.degradations)
    return Attempt(
        **common, completion="degraded" if degraded else "completed",
        finished_at=started + timedelta(milliseconds=len(run.calls)),
        degradations=tuple(r.degradations), outcome=r.outcome,
        collection_outcomes=dict(r.collection_outcomes), delivery_outcome=r.delivery_outcome,
        used_minimum_floor=r.used_minimum_floor, quality_eligible=r.quality_eligible,
        # The fake clock measures calls, not time (module docstring).
        latency_eligible=False, cost_eligible=r.cost_eligible,
        displayed_set_hash=set_hash(fx.case.case_id,
                                    [passage_subject_hash(fx.passages[e.passage_id]) for e in shown]),
    )


def default_run_id(fixture: str, now: datetime) -> str:
    return f"fastlane-{fixture}-{now.strftime('%Y%m%dT%H%M%S%fZ')}"


def run_fastlane(fixture: str = "prayer", home: Path | None = None, run_id: str | None = None) -> RunDir:
    """Run, check and write the acceptance run; AcceptanceError before writing if it fails."""
    from theoeval.sample import _git_sha

    fx = load_fixture(fixture)
    quota = search_quota(fx)
    runs = run_arms(fx, quota)
    problems = check_acceptance(runs)
    if problems:
        raise AcceptanceError("; ".join(problems))

    now = datetime.now(UTC)
    run_id = run_id or default_run_id(fixture, now)
    manifest = Manifest.model_validate({
        **fx.manifest.model_dump(), "run_id": run_id, "created_at": now, "git_sha": _git_sha(),
        "suite": f"fastlane-{fixture}", "arms": [a.model_dump() for a in arms()],
        "metric_version": "scoring-v1", "judge_version": "synthetic",
        "seeds": {"listwise_shuffle": LISTWISE_SEED},
    })
    rd = RunDir.create(manifest, home)
    rd.append(fx.case)
    for p in fx.passages.values():
        rd.append(p)
    attempts: list[Attempt] = []
    all_events: list[StageEvent] = []
    clock = [0]
    for r in runs:
        attempt_id = f"{run_id}:{r.arm.arm_id}:0"
        events = stage_events(r.trace, attempt_id)
        unknown = {e.passage_id for e in events} - set(fx.passages)
        if unknown:
            raise AcceptanceError(f"{r.arm.arm_id} traced passages the fixture lacks: {sorted(unknown)}")
        attempt = _attempt(r, run_id, fx, quota, now, events)
        rd.append(attempt.model_copy(update={
            "completion": "running", "finished_at": None, "outcome": None,
            "collection_outcomes": {}, "displayed_set_hash": None}))
        for e in events:
            rd.append(e)
        for s in _spans(r, attempt_id, clock):
            rd.append(s)
        attempts.append(attempt)
        all_events.extend(events)

    seen = set(dict.fromkeys(e.passage_id for e in all_events))
    judgments: list[Judgment] = [j for j in fx.judgments if j.task == "passage" and j.passage_id in seen]
    for j in judgments:
        rd.append(j)
    for a in attempts:
        rd.append(a)
    for profile in PROFILES.values():
        rd.write_derived(f"scores-{profile.name}",
                         score_run(manifest, attempts, all_events, judgments, profile, fx.passages,
                                   {fx.case.case_id: fx.case}))
    export_run(rd)
    return rd
