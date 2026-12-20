"""Generate a fixture's records from its hand-written ``spec.json``.

The spec says what each stage kept, in the fewest facts that determine it (path lists,
Cohere scores, the listwise choice, cut-offs). This module expands that into the records a
real traced run writes (StageEvent, Attempt, ProviderSpan, Judgment), so the fixture
exercises the same schemas 2B's tracer and 2C's judge will write, and the two cannot
drift: ``tests/test_theoeval_contracts.py`` rebuilds and compares with the committed files.

Rebuild after editing a spec:

    cd services/api && .venv/bin/python -m theoeval.fixture_build prayer
"""

from __future__ import annotations

import json
import sys
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Protocol

from theoeval.artifacts import read_jsonl, write_jsonl_lines
from theoeval.hashing import passage_subject_hash, request_hash, set_hash
from theoeval.records import (
    ArmConfig,
    Attempt,
    Judgment,
    Passage,
    ProviderSpan,
    StageEvent,
)

FIXTURES = Path(__file__).parent / "fixtures"
RUBRIC_VERSION = "synthetic-0"

_SPAN_PROVIDERS = {
    "retrieve:fts": "fake-fts",
    "hyde": "fake-hyde",
    "embed": "fake-embed",
    "retrieve:query": "fake-qdrant",
    "retrieve:hyde": "fake-qdrant",
    "cohere": "fake-cohere",
    "listwise": "fake-listwise",
}


def attempt_id(run_id: str, arm_id: str, repetition: int = 0, case_key: str | None = None) -> str:
    """``case_key`` keeps attempt ids unique when one run holds several cases."""
    return f"{run_id}:{arm_id}:{repetition}" if case_key is None else f"{run_id}:{case_key}:{arm_id}:{repetition}"


def rrf(paths: dict[str, list[str]], k: int) -> list[tuple[str, float]]:
    """Reciprocal-rank fusion, ties broken by first appearance across the paths."""
    scores: dict[str, float] = {}
    first: dict[str, int] = {}
    n = 0
    for ids in paths.values():
        for rank, pid in enumerate(ids, start=1):
            scores[pid] = scores.get(pid, 0.0) + 1.0 / (k + rank)
            if pid not in first:
                first[pid] = n
                n += 1
    return sorted(scores.items(), key=lambda kv: (-kv[1], first[kv[0]]))


class Providers(Protocol):
    """Where a trace gets each provider's answer, in the spec's aliases (P1, P2, ...).

    :class:`SpecProviders` reads the spec directly (the committed fixture);
    ``theoeval.sample`` answers through the fakes, so a run exercises the spend policy and
    a stage an arm disables is never called."""

    def paths(self, arm: ArmConfig, attempt_id: str) -> dict[str, list[str]]: ...
    def cohere(self, aliases: list[str], attempt_id: str) -> dict[str, float]: ...
    def listwise(self, aliases: list[str], attempt_id: str) -> list[str]: ...


@dataclass
class SpecProviders:
    spec: dict

    def paths(self, arm: ArmConfig, attempt_id: str) -> dict[str, list[str]]:
        return {p: ids for p, ids in self.spec["retrieval"]["paths"].items() if p != "hyde" or arm.hyde}

    def cohere(self, aliases: list[str], attempt_id: str) -> dict[str, float]:
        return {a: self.spec["cohere"]["scores"][a] for a in aliases}

    def listwise(self, aliases: list[str], attempt_id: str) -> list[str]:
        return [a for a in self.spec["listwise"]["selected"] if a in aliases]


def load_spec(name: str) -> tuple[dict, dict[str, Passage]]:
    d = FIXTURES / name
    spec = json.loads((d / "spec.json").read_text("utf-8"))
    passages = {p.passage_id: p for p in read_jsonl(d / "passages.jsonl", Passage).records}
    return spec, passages


def build(name: str) -> dict[str, list]:
    spec, passages = load_spec(name)
    return trace(spec, passages, spec["manifest"]["run_id"], SpecProviders(spec))


def trace(spec: dict, passages: dict[str, Passage], run_id: str, providers: Providers,
          case_key: str | None = None) -> dict[str, list]:
    """Expand one spec into a run's records, asking ``providers`` for each answer."""
    alias = spec["aliases"]
    collection = {a: passages[alias[a]].collection for a in alias}
    order = spec["manifest"]["collection_order"]
    case_id = spec["case"]["case_id"]
    started = datetime.fromisoformat(spec["manifest"]["created_at"].replace("Z", "+00:00"))

    events: list[StageEvent] = []
    attempts: list[Attempt] = []
    spans: list[ProviderSpan] = []
    displayed: dict[str, list[str]] = {}

    for arm_raw in spec["arms"]:
        arm = ArmConfig.model_validate(arm_raw)
        att = attempt_id(run_id, arm.arm_id, case_key=case_key)
        seq = 0
        parents: tuple[str, ...] = ()

        def sid(stage: str) -> str:
            return f"{att}:{stage}"

        def emit(stage: str, **kw) -> None:
            pid = kw.pop("alias")
            events.append(StageEvent(attempt_id=att, stage=stage, stage_seq=seq, stage_id=sid(stage),
                                     parent_stage_ids=parents, passage_id=alias[pid], **kw))

        def follows(previous: str) -> None:
            nonlocal seq, parents
            seq += 1
            parents = (sid(previous),)

        # 1. Retrieval paths. HyDE's path exists only when the arm runs HyDE.
        paths = providers.paths(arm, att)
        for path, ids in paths.items():
            seq += 1
            for r, a in enumerate(ids, start=1):
                emit(f"retrieve:{path}", alias=a, path=path, path_label=path, collection=collection[a],
                     output_rank=r, decision="kept")

        # 2. Fusion reads every path.
        parents = tuple(sid(f"retrieve:{p}") for p in paths)
        seq += 1
        fused = rrf(paths, spec["retrieval"]["rrf_k"])
        for r, (a, score) in enumerate(fused, start=1):
            emit("fuse", alias=a, collection=collection[a], input_rank=None, output_rank=r, raw_score=round(score, 6), decision="kept")

        # 3. Per-collection trim by fused rank.
        follows("fuse")
        cut = spec["retrieval"]["collection_trim"]
        survivors: dict[str, list[str]] = {c: [] for c in order}
        for c in order:
            in_c = [a for a, _ in fused if collection[a] == c]
            for r, a in enumerate(in_c, start=1):
                if r <= cut:
                    survivors[c].append(a)
                    emit("collection_trim", alias=a, collection=c, input_rank=r, output_rank=r, cutoff=cut, decision="kept")
                else:
                    emit("collection_trim", alias=a, collection=c, input_rank=r, cutoff=cut, decision="dropped",
                         reason=f"rank {r} in {c} is past the collection trim of {cut}")

        # 4. Cohere, per collection, then its seat cut (listwise arm) or the quota cap.
        last = "collection_trim"
        if arm.dedicated_rerank:
            follows(last)
            scores = providers.cohere([a for c in order for a in survivors[c]], att)
            ranked: dict[str, list[str]] = {}
            for c in order:
                ranked[c] = sorted(survivors[c], key=lambda a: -scores[a])
                for r, a in enumerate(ranked[c], start=1):
                    emit("cohere", alias=a, collection=c, input_rank=survivors[c].index(a) + 1, output_rank=r,
                         raw_score=scores[a], decision="kept")
            seats = spec["cohere"]["seats_per_collection"]
            stage = "seat_trim" if arm.listwise_rerank else "quota_cap"
            follows("cohere")
            for c in order:
                kept = []
                for r, a in enumerate(ranked[c], start=1):
                    if r <= seats:
                        kept.append(a)
                        emit(stage, alias=a, collection=c, input_rank=r, output_rank=r, cutoff=seats, decision="kept")
                    else:
                        emit(stage, alias=a, collection=c, input_rank=r, cutoff=seats, decision="dropped",
                             reason=f"Cohere rank {r} in {c} is past the {stage.replace('_', ' ')} of {seats}")
                survivors[c] = kept
            last = stage

        # 5. Listwise selection over the pooled seats. Omissions carry no invented reason.
        if arm.listwise_rerank:
            follows(last)
            pool = [a for c in order for a in survivors[c]]
            selected = providers.listwise(pool, att)
            for i, a in enumerate(pool, start=1):
                if a in selected:
                    emit("listwise", alias=a, collection=collection[a], input_rank=i,
                         output_rank=selected.index(a) + 1, decision="kept")
                else:
                    emit("listwise", alias=a, collection=collection[a], input_rank=i, decision="not_selected")
            for c in order:
                survivors[c] = sorted((a for a in survivors[c] if a in selected), key=selected.index)
            last = "listwise"

        # 6. Display: collection order, then the last stage's order within each.
        follows(last)
        shown = [a for c in order for a in survivors[c]]
        for r, a in enumerate(shown, start=1):
            emit("display", alias=a, collection=collection[a], output_rank=r, decision="kept")
        displayed[arm.arm_id] = [alias[a] for a in shown]

        traced = {e.stage for e in events if e.attempt_id == att}
        timings = spec["timings_ms"][arm.arm_id]
        for stage, (s, e) in timings.items():
            spans.append(ProviderSpan(
                span_id=f"{att}:{stage}", attempt_id=att, stage=stage, stage_id=sid(stage) if stage in traced else None,
                provider=_SPAN_PROVIDERS[stage],
                billing="fake", start_ns=s * 1_000_000, end_ns=e * 1_000_000,
            ))
        attempts.append(Attempt(
            attempt_id=att, run_id=run_id, case_id=case_id, arm_id=arm.arm_id, source="fixture",
            started_at=started, finished_at=started + timedelta(milliseconds=max(e for _, e in timings.values())),
            completion="completed", outcome="success", collection_outcomes={c: "results" for c in order},
            displayed_set_hash=set_hash(case_id, [passage_subject_hash(passages[p]) for p in displayed[arm.arm_id]]),
            collections=tuple(order),
        ))

    # Judgments: one per pooled passage (arm-independent), one set judgment per display.
    judgments: list[Judgment] = []
    for a, grade in spec["grades"].items():
        p = passages[alias[a]]
        judgments.append(Judgment(
            judgment_id=f"synthetic:passage:{p.passage_id}",
            request_hash=request_hash(case_id, "passage", passage_subject_hash(p), RUBRIC_VERSION,
                                      model=None, effort=None, context_variant="raw"),
            case_id=case_id, task="passage", subject_hash=passage_subject_hash(p), passage_id=p.passage_id,
            context_variant="raw",
            rubric_version=RUBRIC_VERSION, backend="synthetic", grade=grade,
            justification="Synthetic fixture grade; no model produced it.",
        ))
    for arm_id, g in spec["set_grades"].items():
        h = set_hash(case_id, [passage_subject_hash(passages[p]) for p in displayed[arm_id]])
        judgments.append(Judgment(
            judgment_id=f"synthetic:set:{h[:16]}",
            request_hash=request_hash(case_id, "set", h, RUBRIC_VERSION, model=None, effort=None),
            case_id=case_id, task="set", subject_hash=h, rubric_version=RUBRIC_VERSION, backend="synthetic",
            complementarity=g["complementarity"], holistic=g["holistic"],
            justification="Synthetic fixture grade; no model produced it.",
        ))

    return {
        "stage_events.jsonl": events,
        "attempts.jsonl": attempts,
        "provider_spans.jsonl": spans,
        "judgments.jsonl": judgments,
    }


def write(name: str) -> None:
    for fname, records in build(name).items():
        write_jsonl_lines(FIXTURES / name / fname, records)


if __name__ == "__main__":
    for n in sys.argv[1:] or ["prayer"]:
        write(n)
        print(f"rebuilt fixtures/{n}")
