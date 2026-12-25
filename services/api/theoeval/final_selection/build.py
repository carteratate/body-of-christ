"""Write a run directory holding every setup's list for a set of questions.

The run is an ordinary one: its trace starts at the frozen pool (``seat_trim``), so the
judging pool is exactly the candidates every setup chose from, and the judge queue, the
scores and the dashboard read it like any other. What an ordinary run has no place for
goes beside it, one ``selection/<case>.json`` per question: each setup's list before it
was held to the matched count, who had the place a cut passage wanted, and what the saved
model answers cost.
"""

from __future__ import annotations

import json
import subprocess
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from unittest import mock

from app.config import settings
from app.rag.pipelines import runner
from app.rag.steps.types import RankedChunk

from theoeval.artifacts import ArtifactError, RunDir, atomic_write_text
from theoeval.calibration.sources import TEXTS, write_texts
from theoeval.final_selection import EXPERIMENT
from theoeval.final_selection import prompts as prompt_module
from theoeval.final_selection.arms import ARMS, B, BY_ID, COHERE, Arm, Design
from theoeval.final_selection.freeze import Frozen
from theoeval.final_selection.responses import Answer, chosen, ranking, saved
from theoeval.final_selection.select import Selection, _FrozenVectors, select
from theoeval.hashing import passage_subject_hash, set_hash, sha256
from theoeval.records import ArmConfig, Attempt, Case, Manifest, ModelSnapshot, Passage, StageEvent
from theoeval.scoring import PROFILES  # noqa: F401  (imported so a run's profiles exist)
from theoeval.suites.fingerprints import code_hashes
from theoeval.suites.partitions import families, refuse_holdout
from theoeval.suites.suite import load_cases, load_suite
from theoeval.trace_adapter import stage_events

SIDECAR = "selection"


def cohere_ranking(frozen: Frozen) -> list[RankedChunk]:
    """Setup A's ranking of the shared pool: the Cohere scores, as they reached it."""
    return frozen.pool_chunks()


async def cohere_only_product(frozen: Frozen) -> list[RankedChunk]:
    """What production's code gives when the final AI step is switched off altogether. It
    then reads every candidate Cohere scored, not only the seated ones, so it can show a
    passage outside the shared pool. Setup A stays inside the pool; this says how much that
    matters."""
    from app.rag.steps import collection_guarantee, dedup, min_floor, quota_cap

    scored = frozen.scored_chunks()
    vectors = _FrozenVectors(frozen)
    with (mock.patch("app.rag.dedup.get_qdrant_client", lambda: vectors),
          mock.patch("app.rag.dedup.read_collection", lambda: "frozen")):
        kept = await dedup.run(scored)
    if vectors.missing:
        raise ArtifactError(f"{frozen.case_id}: no frozen vector for {len(vectors.missing)} candidates")
    out = quota_cap.run(collection_guarantee.run(kept, scored, list(frozen.collections)), frozen.quota)
    return out or min_floor.run(scored, frozen.quota)


async def saved_rankings(frozen: Frozen, home: Path | None, draw: int = 0) -> tuple[dict[str, list[RankedChunk]], dict[str, Answer]]:
    """Every ranking the setups need, from the saved answers."""
    ranked = {COHERE: cohere_ranking(frozen)}
    answers = {}
    for prompt in prompt_module.PROMPTS:
        if (a := chosen(frozen.case_id, prompt, draw, home)) is not None:
            ranked[prompt], answers[prompt] = await ranking(frozen, a), a
    return ranked, answers


async def lists(frozen: Frozen, ranked: Mapping[str, Sequence[RankedChunk]], arms: Sequence[Arm] = ARMS,
                *, uncut: bool = False, base: Arm = BY_ID[B]) -> dict[str, Selection]:
    """Each setup's selection. The list of ``base`` (production) sets the matched count, unless ``uncut``."""
    count = None if uncut else len((await select(frozen, base, ranked[base.ranking], budget=None)).shown)
    return {a.arm_id: await select(frozen, a, ranked[a.ranking], budget=count) for a in arms}


def _passages(frozen: Frozen, picked: Mapping[str, Selection]) -> tuple[dict[str, Passage], dict[str, str]]:
    from theoeval.live import _passages as facts_of

    chunks = {c.chunk_id: c for c in frozen.pool_chunks()}
    for s in picked.values():
        for ctx in s.context.values():
            chunks.update({p.chunk_id: p for p in ctx.parts if p.chunk_id not in chunks})
    access: dict[str, Any] = dict(frozen.access)
    return facts_of(chunks.values(), access, frozen.corpus["publication"]), {sha256(c.content): c.content for c in chunks.values()}


def _git() -> str:
    try:
        return subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True, check=True,
                              cwd=Path(__file__).parent).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return "unknown"


def _manifest(run_id: str, suite: str, frozen: Sequence[Frozen], arms: Sequence[Arm], at: datetime,
              models: dict[str, ModelSnapshot], note: str | None, uncut: bool,
              design: Design | None, scope: Mapping[str, Any]) -> Manifest:
    corpora = {json.dumps(f.corpus, sort_keys=True) for f in frozen}
    if len(corpora) != 1:
        raise ArtifactError("the frozen questions come from different versions of the library; they cannot share a run")
    corpus = frozen[0].corpus
    s = load_suite(suite)
    experiment, base = (design.experiment, design.baseline) if design else (EXPERIMENT, B)
    return Manifest(
        run_id=run_id, created_at=at, mode="offline", git_sha=_git(), suite=suite, dataset_hash=s.dataset_hash,
        subset_hash=s.subset_hash, corpus_publication=corpus["publication"], vector_index=corpus["vector_index"],
        embedding_version=corpus["embedding_version"], collection_order=frozen[0].collections,
        scope={"scenario": "fresh-visitor", "experiment": experiment, "matched_count": None if uncut else base, "note": note,
               **({"length": "natural"} if uncut else {}),
               **({"design": design.scope()} if design else {}), **scope,
               "frozen": {f.case_id: f.digest for f in frozen}},
        arms=tuple(ArmConfig(
            arm_id=a.arm_id, label=a.label, hyde=True, dedicated_rerank=True, listwise_rerank=a.ranking != COHERE,
            settings={"experiment": experiment, "letter": a.letter, "plain": a.plain, "ranking": a.ranking,
                      "source_cap": a.policy.source_cap, "guarantee": a.policy.guarantee, "quota": a.policy.quota,
                      **({} if a.policy.floor is None else {"floor": a.policy.floor})},
        ) for a in arms),
        models=models, prompt_hashes={n: v["sha256"] for n, v in prompt_module.versions().items()},
        code_hashes={**code_hashes("listwise"), **code_hashes("postprocess")}, seeds={},
    )


async def build_run(run_id: str, suite: str, frozen: Sequence[Frozen], *, home: Path | None = None,
                    rankings: Any = None, arms: Sequence[Arm] = ARMS, at: datetime | None = None,
                    note: str | None = None, holdout: bool = False, uncut: bool = False, design: Design | None = None,
                    models: Mapping[str, ModelSnapshot] | None = None, scope: Mapping[str, Any] | None = None) -> RunDir:
    """Write run ``run_id``. ``rankings(frozen)`` gives (rankings by source, saved answers);
    the default reads the experiment's saved answers. Refuses a question any setup has no
    ranking for, so no comparison quietly loses one. ``uncut`` shows every setup's list as its
    own rules leave it, which is what a reader would get, instead of at production's length.
    ``design`` describes a later experiment's setups in place of ``arms``; ``models`` and
    ``scope`` go into its manifest."""
    arms = design.arms if design else arms
    base = design.by_id[design.baseline] if design else BY_ID[B]
    refuse_holdout([f.case_id for f in frozen], deliberate=holdout)
    if outside := {f.case_id for f in frozen} - set(load_suite(suite).case_ids):
        raise ArtifactError(f"not in {suite}: {sorted(outside)}")
    at = at or datetime.now(UTC)
    ready = []
    for f in sorted(frozen, key=lambda f: f.case_id):
        ranked, answers = await (rankings(f) if rankings else saved_rankings(f, home))
        if lacking := sorted({a.ranking for a in arms} - set(ranked)):
            raise ArtifactError(f"{f.case_id}: no ranking from {', '.join(lacking)}")
        picked = await lists(f, ranked, arms, uncut=uncut, base=base)
        ready.append((f, ranked, answers, picked, await cohere_only_product(f)))
    used: dict[str, ModelSnapshot] = dict(models or {})
    for _, _, answers, _, _ in ready if models is None else ():
        for a in answers.values():
            used.setdefault("listwise", ModelSnapshot(provider="openai", model=a.model, settings={"effort": a.effort}))
    rd = RunDir.create(_manifest(run_id, suite, frozen, arms, at, used, note, uncut, design, scope or {}), home)
    family = families()
    cases = {c.case_id: c for c in load_cases()}
    texts: dict[str, str] = {}
    known: set[str] = set()
    for f, ranked, answers, picked, product in ready:
        # The run's copy carries the experiment's question families, so every interval
        # computed from it treats a family as one unit.
        rd.append(cases[f.case_id].model_copy(update={"family_id": family[f.case_id]}))
        facts, words = _passages(f, picked)
        texts.update(words)
        rd.append_all([p for i, p in facts.items() if i not in known])
        known |= set(facts)
        for arm in arms:
            _write_attempt(rd, run_id, f, cases[f.case_id], picked[arm.arm_id], facts, at)
        atomic_write_text(rd.path / SIDECAR / f"{f.case_id}.json", json.dumps(
            _sidecar(f, ranked, answers, picked, product, home, base.arm_id), ensure_ascii=False, sort_keys=True) + "\n")
    write_texts(rd.path / TEXTS, texts)
    return rd


def _write_attempt(rd: RunDir, run_id: str, f: Frozen, case: Case, s: Selection, facts: Mapping[str, Passage],
                   at: datetime) -> None:
    attempt = f"{f.case_id}:{s.arm_id}:r0:t1"
    events: list[StageEvent] = stage_events(s.trace, attempt)
    rd.append_all(events)
    shown = {c.collection for c in s.shown}
    rd.append(Attempt(
        attempt_id=attempt, run_id=run_id, case_id=case.case_id, arm_id=s.arm_id, source="replay", started_at=at,
        finished_at=at, completion="completed", reason="chosen offline from the frozen candidates",
        outcome="success" if s.shown else "no_candidates", used_minimum_floor=s.used_minimum_floor,
        collection_outcomes={c: "results" if c in shown else "below_threshold" for c in f.collections},
        delivery_outcome="minimum_floor" if s.used_minimum_floor else "complete",
        # Nothing was searched or bought here: neither time nor cost of these attempts means anything.
        latency_eligible=False, cost_eligible=False, quota=f.quota, collections=f.collections,
        displayed_set_hash=set_hash(case.case_id, [passage_subject_hash(facts[c.chunk_id]) for c in s.shown]),
    ))


def _sidecar(f: Frozen, ranked: Mapping[str, Sequence[RankedChunk]], answers: Mapping[str, Answer | Mapping[str, Any]],
             picked: Mapping[str, Selection], product: Sequence[RankedChunk], home: Path | None, base: str) -> dict[str, Any]:
    pool = set(f.pool)
    shown_a = [c.chunk_id for c in product]
    own = {p: a for p, a in answers.items() if isinstance(a, Answer)}
    tries = saved(f.case_id, home) if own else []
    return {
        "case_id": f.case_id, "frozen": f.digest, "source": f.source, "pool": f.pool,
        "matched_count": len(picked[base].natural) if base in picked else next(iter(picked.values())).budget,
        "floors": {COHERE: settings.cohere_include_floor, "listwise": settings.listwise_include_floor},
        "rankings": {name: [[c.chunk_id, c.reranker_score, c.include] for c in cs] for name, cs in ranked.items()},
        "natural": {a: [c.chunk_id for c in s.natural] for a, s in picked.items()},
        "shown": {a: [c.chunk_id for c in s.shown] for a, s in picked.items()},
        "held_slots": {a: s.held_slots for a, s in picked.items()},
        "answers": {p: {"seconds": a.seconds, "input_tokens": a.input_tokens, "output_tokens": a.output_tokens,
                        "cost_usd": a.cost_usd, "model": a.model, "effort": a.effort, "try_no": a.try_no, "draw": a.draw,
                        "refused_tries": [t.problem for t in tries if (t.prompt, t.draw) == (p, a.draw) and not t.valid]}
                    for p, a in own.items()} | {p: dict(a) for p, a in answers.items() if not isinstance(a, Answer)},
        # Passages readers see with an objection or an answer attached; the judge graded them alone.
        "attached": _attached(f),
        # Production's code with the final AI step off reads every scored candidate.
        "cohere_only_product": {"shown": shown_a, "outside_pool": [i for i in shown_a if i not in pool]},
    }


def _attached(f: Frozen) -> dict[str, str]:
    """Candidate -> how it is shown with more than its own text: ``answered_by`` (an
    objection, with the article's answer) or ``answers`` (a reply, with its objection)."""
    return {i: c.relation for i, c in runner._apply_stitching(f.pool_chunks(), f.articles()).items()}


def sidecar(rd: RunDir, case_id: str) -> dict[str, Any]:
    return json.loads((rd.path / SIDECAR / f"{case_id}.json").read_text("utf-8"))


def sidecars(rd: RunDir) -> dict[str, dict[str, Any]]:
    return {p.stem: json.loads(p.read_text("utf-8")) for p in sorted((rd.path / SIDECAR).glob("*.json"))}
