#!/usr/bin/env python
"""Batch evaluation: run N pipelines over a query suite and judge each query.

Runs in-process (no HTTP server) so a run is one command. Appends one JSON line
per query as it completes, and skips already-completed queries on restart — a
throttled Cohere key makes these runs long, and losing a partial run wastes quota
that cannot be recovered.

Usage:
    python scripts/run_eval_suite.py --out /tmp/eval.jsonl
    python scripts/run_eval_suite.py --queries 0 1 2 --out /tmp/smoke.jsonl
"""
from __future__ import annotations

import argparse
import asyncio
import dataclasses
import hashlib
import json
import logging
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(name)s: %(message)s")
for _n in ("app.rag.steps.rerank_cohere", "app.rag.steps.rerank",
           "app.rag.steps.llm_rerank.listwise", "app.rag.compare.judge"):
    logging.getLogger(_n).setLevel(logging.INFO)

# Production and its noise floor (the same pipeline with its own HyDE draw). A
# challenger has to beat production by more than the gap between these two. Any
# other registry pipeline can be added with ``--pipelines``.
PIPELINES = [
    "hyde_cohere_luna_seats10t80_ftsminmatch",             # production
    "hyde_cohere_luna_seats10t80_ftsminmatch_hydesample",  # noise floor
]

# The legacy benchmark's five collections, before the suite searched what a fresh visitor
# gets. `--collections legacy-5 --quota 4` reproduces a report made before the migration
# (#689) and reuses its retrieval captures (`--artifacts-dir`); its results file cannot be
# resumed, because the fingerprint hashes this script, so write a new `--out`.
LEGACY_COLLECTIONS = ["bible", "catechism", "summa", "papal", "church-fathers"]

# The 80 questions, by index, from the suite they now live in
# (theoeval/suites/cases.jsonl, legacy-000 to legacy-079: text, index, category and
# rationale unchanged, so query_manifest_sha256 is the same as before the migration).
# Each targets a different retrieval behaviour, not just a different topic.
from theoeval.suites.partitions import HoldoutRefused, holdout_ids, refuse_holdout  # noqa: E402
from theoeval.suites.suite import legacy_queries  # noqa: E402

QUERIES: list[tuple[str, str, str]] = legacy_queries()


def resolve_collections(choice: list[str] | None) -> list[str]:
    """The collections a run searches, in order.

    None (the default) is what a fresh visitor's first search sends, checked against the
    API (`theoeval.suites.defaults.fresh_visitor`); it fails loudly when a collection
    has appeared since it was recorded. `legacy-5` is the old five; anything else is a
    list of collection keys, searched in the order given."""
    if not choice:
        from theoeval.suites.defaults import fresh_visitor

        return list(fresh_visitor().collections)
    if choice == ["legacy-5"]:
        return list(LEGACY_COLLECTIONS)
    from app.rag.constants import VALID_COLLECTIONS

    unknown = [c for c in choice if c not in VALID_COLLECTIONS]
    if unknown or len(set(choice)) != len(choice):
        raise SystemExit(f"--collections: unknown or repeated collections {unknown or choice}")
    return list(choice)


def default_quota() -> int:
    from theoeval.suites.defaults import fresh_visitor

    return fresh_visitor().quota


# Failures no amount of retrying will clear. Everything else (timeouts, 429s, DNS)
# is transient and worth a retry.
_FATAL_MARKERS = (
    "credit balance is too low",
    "authentication_error",
    "invalid x-api-key",
    "permission_error",
    "account is not authorized",
)


def _abort_if_fatal(message: str, where: str) -> None:
    """Stop the whole suite on an error that retrying cannot fix.

    Skipping the query and continuing is right for a transient blip, but wrong for a
    dead API key: each subsequent query still pays Cohere and OpenAI in full to
    produce results that cannot be judged. Raises rather than returning so no caller
    can accidentally swallow it.
    """
    low = (message or "").lower()
    hit = next((m for m in _FATAL_MARKERS if m in low), None)
    if hit:
        raise SystemExit(
            f"\nFATAL at {where}: {hit!r}\n"
            f"  {message[:300]}\n"
            f"  Aborting the suite — retrying cannot fix this, and continuing would\n"
            f"  keep paying Cohere/OpenAI for queries the judge cannot score.\n"
            f"  Completed queries are already written; fix the credential and re-run\n"
            f"  the same command to resume."
        )


def _preflight(model: str) -> None:
    """One minimal Anthropic call before any billable work begins.

    The suite spends on Cohere and OpenAI before it ever reaches the judge, so a dead
    Anthropic key would otherwise be discovered only after a full query's worth of
    spend. This costs a few tokens and turns that into an immediate, clear failure.
    """
    import anthropic

    from app.config import settings

    try:
        anthropic.Anthropic(api_key=settings.anthropic_api_key).messages.create(
            model=model, max_tokens=4, messages=[{"role": "user", "content": "ok"}],
        )
    except Exception as exc:  # noqa: BLE001 - surfaced immediately below
        _abort_if_fatal(str(exc), "preflight")
        raise SystemExit(f"\nFATAL: preflight Anthropic call failed: {exc}") from exc
    print("preflight : Anthropic OK", flush=True)


async def _preflight_dependencies() -> None:
    """Verify every paid/data dependency before starting a resumable batch."""
    from app.db import get_pool
    from app.rag.qdrant_client import get_qdrant_client
    from app.rag.steps import embed, rerank_cohere
    from app.rag.steps.cost_tracker import CostTracker
    from app.rag.steps.llm_rerank.openai_provider import PROVIDER as luna
    from app.rag.steps.rerank_haiku import PROVIDER as haiku

    checks = {
        "Postgres": lambda: get_pool().fetchval("SELECT 1"),
        "Qdrant": lambda: get_qdrant_client().get_collections(),
        "OpenAI embedding": lambda: embed.run("evaluation preflight", CostTracker()),
        "Anthropic reranker": lambda: haiku.score(
            "Return only [].", "Return [].", 16,
        ),
        "OpenAI reranker": lambda: luna.score(
            "Return only [].", "Return [].", 16,
        ),
        "Cohere": lambda: rerank_cohere._client.rerank(
            model=rerank_cohere.COHERE_RERANK_MODEL,
            query="evaluation preflight",
            documents=["evaluation preflight"],
            top_n=1,
        ),
    }
    for label, make_call in checks.items():
        try:
            await make_call()
        except Exception as exc:
            message = f"{type(exc).__name__}: {exc}"
            _abort_if_fatal(message, f"preflight/{label}")
            raise SystemExit(
                f"\nFATAL: {label} preflight failed before batch spend: {message}"
            ) from exc
        print(f"preflight : {label} OK", flush=True)


def _hash_files(paths: list[Path]) -> str:
    return hashlib.sha256(b"".join(path.read_bytes() for path in paths)).hexdigest()


def _artifact_fingerprint(pipelines: list[str], quota: int, collections: list[str] | None = None) -> dict:
    """Identity of inputs that can change captured retrieval candidates."""
    collections = resolve_collections(None) if collections is None else collections
    from app.config import settings
    from app.rag.pipelines.registry import PIPELINES as REGISTRY

    root = Path(__file__).parents[1]
    capture_files = [
        root / "app/rag/compare/shared_runner.py",
        root / "app/rag/pipelines/runner.py",
        root / "app/rag/steps/embed.py",
        root / "app/rag/steps/hyde_s25.py",
        root / "app/rag/steps/hyde_luna.py",
        root / "app/rag/steps/retrieve_fts.py",
        root / "app/rag/steps/retrieve_vector.py",
        root / "app/rag/steps/rrf.py",
        root / "app/rag/steps/fetch_positions.py",
    ]
    query_hash = hashlib.sha256(
        json.dumps(QUERIES, ensure_ascii=False, separators=(",", ":")).encode()
    ).hexdigest()
    fingerprint = {
        "collections": sorted(collections),
        "quota": quota,
        "query_manifest_sha256": query_hash,
        "capture_implementation_sha256": _hash_files(capture_files),
        "retrieval_configs": {
            name: dataclasses.asdict(REGISTRY[name].retrieval)
            for name in sorted(pipelines)
        },
        "models": {
            "hyde": (
                settings.hyde_luna_model
                if settings.hyde_passage_provider == "luna"
                else settings.hyde_model
            ),
            "hyde_passage_provider": settings.hyde_passage_provider,
            "hyde_genre_selector": (
                settings.hyde_genre_luna_model
                if settings.hyde_genre_provider == "luna"
                else settings.hyde_model
            ),
            "hyde_genre_provider": settings.hyde_genre_provider,
            "embedding": "text-embedding-3-large",
        },
        "thresholds": {
            "candidate_multiplier": settings.candidate_multiplier,
            "hyde_luna_concurrency": settings.hyde_luna_concurrency,
            "cohere_max_pool": settings.cohere_max_pool,
            "retrieval_k_min": settings.retrieval_k_min,
            "retrieval_k_max": settings.retrieval_k_max,
            # The default every pipeline that does not pin `rrf_k` merges with.
            "rrf_k": settings.rrf_k,
            # The quantized-search defaults every pipeline that does not pin its own uses.
            "qdrant_oversampling": settings.qdrant_oversampling,
            "qdrant_rescore": settings.qdrant_rescore,
        },
    }
    # The order sent, which the legacy five never varied: leaving it out for them keeps
    # captures made before #689 reusable from their --artifacts-dir.
    if collections != LEGACY_COLLECTIONS:
        fingerprint["collection_order"] = list(collections)
    return fingerprint


def _fingerprint(pipelines: list[str], quota: int, collections: list[str] | None = None) -> dict:
    """Identity of the experiment, so a resumed run cannot silently mix configs.

    Resumability keys on query_idx alone, so without this, resuming after editing
    the pipeline list, quota, collections, judge model, or any scoring threshold
    would append new-shape records to the same file. Every aggregate would then
    average each pipeline over whichever query subset happened to include it.
    """
    from app.config import settings
    from app.rag.compare.judge import WEIGHTS, _JUDGE_MODEL

    collections = resolve_collections(None) if collections is None else collections
    from app.rag.pipelines.registry import PIPELINES as REGISTRY
    from app.rag.steps import rerank_cohere
    from app.rag.steps.cost_tracker import pricing_snapshot

    implementation_files = [
        Path(__file__),
        Path(__file__).parents[1] / "app/rag/pipelines/runner.py",
        Path(__file__).parents[1] / "app/rag/compare/shared_runner.py",
        Path(__file__).parents[1] / "app/rag/steps/rerank.py",
        Path(__file__).parents[1] / "app/rag/steps/retrieve_fts.py",
        Path(__file__).parents[1] / "app/rag/steps/retrieve_vector.py",
        Path(__file__).parents[1] / "app/rag/dedup.py",
        Path(__file__).parents[1] / "app/rag/steps/llm_rerank/listwise.py",
        Path(__file__).parents[1] / "app/rag/compare/judge.py",
        Path(__file__).parents[1] / "app/rag/steps/cost_tracker.py",
    ]
    implementation_hash = _hash_files(implementation_files)
    query_hash = hashlib.sha256(
        json.dumps(QUERIES, ensure_ascii=False, separators=(",", ":")).encode()
    ).hexdigest()

    return {
        "pipelines": sorted(pipelines),
        "collections": sorted(collections),
        "quota": quota,
        "judge_model": _JUDGE_MODEL,
        "judge_weights": WEIGHTS,
        "query_manifest_sha256": query_hash,
        "implementation_sha256": implementation_hash,
        "artifact_fingerprint": _artifact_fingerprint(pipelines, quota, collections),
        "pipeline_configs": {
            name: dataclasses.asdict(REGISTRY[name]) for name in sorted(pipelines)
        },
        "models": {
            "hyde": (
                settings.hyde_luna_model
                if settings.hyde_passage_provider == "luna"
                else settings.hyde_model
            ),
            "hyde_passage_provider": settings.hyde_passage_provider,
            "hyde_genre_selector": (
                settings.hyde_genre_luna_model
                if settings.hyde_genre_provider == "luna"
                else settings.hyde_model
            ),
            "hyde_genre_provider": settings.hyde_genre_provider,
            "rerank_cohere": rerank_cohere.COHERE_RERANK_MODEL,
            "rerank_luna": settings.rerank_luna_model,
        },
        "pricing": pricing_snapshot(),
        "thresholds": {
            "cohere_keep_score_floor": settings.cohere_keep_score_floor,
            "hyde_luna_concurrency": settings.hyde_luna_concurrency,
            "listwise_include_floor": settings.listwise_include_floor,
            "guarantee_min_score": settings.guarantee_min_score,
            "llm_pool_global_cap": settings.llm_pool_global_cap,
            "cohere_max_pool": settings.cohere_max_pool,
            "cohere_max_tokens_per_doc": settings.cohere_max_tokens_per_doc,
            "retrieval_k_min": settings.retrieval_k_min,
            "retrieval_k_max": settings.retrieval_k_max,
            "llm_rerank_max_tokens": settings.llm_rerank_max_tokens,
            "rrf_k": settings.rrf_k,
        },
    }


def _completed(path: Path, fingerprint: dict) -> set[int]:
    """Query indices already recorded, refusing to resume an incompatible file."""
    if not path.exists():
        return set()
    done: set[int] = set()
    for n, line in enumerate(path.read_text().splitlines(), 1):
        line = line.strip()
        if not line:
            continue
        try:
            rec = json.loads(line)
        except json.JSONDecodeError:
            # A crash mid-write leaves a truncated line. Refuse rather than skip:
            # skipping silently drops the query AND the record it ran into.
            raise SystemExit(
                f"{path} line {n} is corrupt (truncated write?). Inspect and remove "
                f"the bad line before resuming."
            )
        if not rec.get("fingerprint"):
            raise SystemExit(
                f"{path} line {n} has no experiment fingerprint; resume into a new file."
            )
        if rec["fingerprint"] != fingerprint:
            raise SystemExit(
                f"{path} was produced with a different configuration.\n"
                f"  existing: {json.dumps(rec['fingerprint'], sort_keys=True)}\n"
                f"  current : {json.dumps(fingerprint, sort_keys=True)}\n"
                f"Scores are not comparable across configurations — write to a new "
                f"--out file."
            )
        if "query_idx" in rec:
            if rec["query_idx"] in done:
                raise SystemExit(
                    f"{path} contains duplicate query_idx={rec['query_idx']} at line {n}."
                )
            done.add(rec["query_idx"])
    return done


def _append_jsonl(path: Path, record: dict) -> None:
    """Durably append one complete record before advancing to the next query."""
    with path.open("a") as handle:
        handle.write(json.dumps(record) + "\n")
        handle.flush()
        os.fsync(handle.fileno())


def _write_json_atomic(path: Path, value: dict) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(value))
    os.replace(tmp, path)


def question_indexes(asked: list[int] | None, *, holdout: bool = False) -> list[int]:
    """The legacy questions to run: those asked for, or every development one (with
    ``holdout``, all 80). A holdout question asked for without ``holdout`` is refused."""
    if asked is None:
        held = frozenset() if holdout else holdout_ids()
        return [i for i in range(len(QUERIES)) if f"legacy-{i:03d}" not in held]
    refuse_holdout((f"legacy-{i:03d}" for i in asked), deliberate=holdout)
    return asked


async def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="/tmp/eval.jsonl")
    ap.add_argument("--queries", nargs="+", type=int, default=None,
                    help="legacy question numbers; default: the 60 in the development partition")
    ap.add_argument("--holdout", action="store_true",
                    help="allow holdout questions (theoeval/suites/partitions.py); they are refused otherwise")
    ap.add_argument("--pipelines", nargs="+", default=PIPELINES)
    ap.add_argument("--quota", type=int, default=None,
                    help="default: the fresh visitor's quota (4 reproduces pre-#689 reports)")
    ap.add_argument("--collections", nargs="+", default=None,
                    help="default: every collection a fresh visitor searches; "
                         "`legacy-5` for the old five-collection benchmark")
    ap.add_argument("--artifacts-dir", default=None)
    ap.add_argument("--max-consecutive-ineligible", type=int, default=3)
    args = ap.parse_args()
    try:
        idxs = question_indexes(args.queries, holdout=args.holdout)
    except HoldoutRefused as exc:
        raise SystemExit(f"--queries: {exc}") from None
    collections = resolve_collections(args.collections)
    if args.quota is None:
        args.quota = default_quota()
    if args.quota not in (3, 4, 5):
        raise SystemExit("--quota: this runner compares standard searches (3, 4 or 5)")

    from app.db import close_pool, init_pool
    from app.rag.api_keys import close_api_keys, init_api_keys
    from app.rag.compare import judge, overlap
    from app.rag.compare import shared_runner
    from app.rag.pipelines.registry import PIPELINES as REGISTRY
    from app.rag.qdrant_client import close_qdrant, init_qdrant
    from app.rag.steps.embed import close_embed, init_embed
    from app.rag.steps.hyde_luna import close as close_hyde_luna
    from app.rag.steps.hyde_luna import init as init_hyde_luna
    from app.rag.steps.llm_rerank.openai_provider import close as close_luna
    from app.rag.steps.llm_rerank.openai_provider import init as init_luna
    from app.rag.steps.rerank_cohere import close_cohere, init_cohere
    from app.rag.steps.rerank_haiku import close_rerank, init_rerank

    await init_pool()
    init_embed(); init_qdrant(); init_api_keys(); init_hyde_luna()
    init_rerank(); init_cohere(); init_luna(); judge.init_judge()

    out = Path(args.out)
    artifacts_dir = (
        Path(args.artifacts_dir)
        if args.artifacts_dir else out.with_suffix("").with_name(out.stem + "-artifacts")
    )
    artifacts_dir.mkdir(parents=True, exist_ok=True)
    attempts_out = out.with_suffix(".attempts.jsonl")
    fingerprint = _fingerprint(args.pipelines, args.quota, collections)
    artifact_fingerprint = fingerprint["artifact_fingerprint"]
    done = _completed(out, fingerprint)
    todo = [i for i in idxs if i not in done]
    configs = [REGISTRY[name] for name in args.pipelines]
    prior_attempts: dict[int, int] = {}
    if attempts_out.exists():
        for line in attempts_out.read_text().splitlines():
            if line.strip():
                attempt = json.loads(line)
                qi = attempt.get("query_idx")
                prior_attempts[qi] = prior_attempts.get(qi, 0) + 1

    def append_attempt(record: dict) -> None:
        _append_jsonl(attempts_out, record)

    print(f"pipelines : {len(args.pipelines)} -> {', '.join(args.pipelines)}")
    print(f"queries   : {len(todo)} to run ({len(done)} already complete)")
    print(f"search    : {len(collections)} collections ({', '.join(collections)}), quota {args.quota}")
    print(f"cohere    : ~{sum(1 for p in args.pipelines if 'cohere' in p) * len(collections)}"
          f" calls/query = ~{sum(1 for p in args.pipelines if 'cohere' in p) * len(collections) * len(todo)} total")
    print(f"output    : {out}", flush=True)
    print(f"artifacts : {artifacts_dir}", flush=True)
    print(f"attempts  : {attempts_out}", flush=True)

    from app.rag.compare.judge import _JUDGE_MODEL  # noqa: PLC0415
    _preflight(_JUDGE_MODEL)
    await _preflight_dependencies()
    print(flush=True)

    t_suite = time.perf_counter()
    consecutive_ineligible = 0

    def note_ineligible(qi: int) -> None:
        nonlocal consecutive_ineligible
        consecutive_ineligible += 1
        if consecutive_ineligible >= args.max_consecutive_ineligible:
            raise SystemExit(
                f"\nCIRCUIT BREAKER: {consecutive_ineligible} consecutive queries "
                f"were ineligible (latest q{qi}). Stopping before more provider "
                f"spend. Inspect the attempts ledger, fix the systemic cause, and "
                f"resume the same query set."
            )

    try:
        for n, qi in enumerate(todo, 1):
            query, category, rationale = QUERIES[qi]
            print(f"\n{'='*80}\n[{n}/{len(todo)}] q{qi} ({category}): {query[:66]}...\n{'='*80}",
                  flush=True)
            t0 = time.perf_counter()
            attempt_number = prior_attempts.get(qi, 0) + 1
            try:
                artifact_path = artifacts_dir / f"q{qi:03d}.json"
                if artifact_path.exists():
                    stored = json.loads(artifact_path.read_text())
                    if stored.get("artifact_fingerprint") != artifact_fingerprint:
                        raise RuntimeError(f"{artifact_path} fingerprint mismatch")
                    artifacts = shared_runner.SharedArtifacts.from_dict(stored["shared"])
                    if artifacts.query != query:
                        raise RuntimeError(f"{artifact_path} query mismatch")
                    print("  shared retrieval: replaying cached artifact", flush=True)
                else:
                    artifacts = await shared_runner.capture(
                        query, collections, args.quota, configs,
                    )
                    if artifacts.quality_eligible:
                        _write_json_atomic(artifact_path, {
                            "artifact_fingerprint": artifact_fingerprint,
                            "query_idx": qi,
                            "shared": artifacts.to_dict(),
                        })

                if not artifacts.quality_eligible:
                    append_attempt({
                        "fingerprint": fingerprint,
                        "query_idx": qi,
                        "attempt": attempt_number,
                        "stage": "shared_capture",
                        "eligible": False,
                        "elapsed_s": round(time.perf_counter() - t0, 2),
                        "shared": artifacts.to_dict(),
                    })
                    print(
                        f"  QUARANTINED q{qi}: shared retrieval degraded "
                        f"{artifacts.degradations}; judge not called",
                        flush=True,
                    )
                    note_ineligible(qi)
                    continue

                results = await shared_runner.replay(artifacts, configs)

                by_pipe = {}
                for r in results:
                    # The stage reports its own degradation. Inferring it from the
                    # cost breakdown misses partial failures: cost is recorded per
                    # SUCCESSFUL Cohere collection, so 4-of-5 succeeding still leaves
                    # the step present, and listwise cost is recorded before parsing.
                    degraded = bool(r.degradations)
                    by_pipe[r.pipeline] = {
                        "wall_s": round(r.total_duration_s, 3),
                        "throttle_wait_s": round(r.throttle_wait_s, 3),
                        "wall_s_ex_throttle": round(
                            r.total_duration_s - r.throttle_wait_s, 3),
                        "degraded": degraded,
                        "degradations": r.degradations,
                        "degradation_events": r.degradation_events,
                        "quality_eligible": r.quality_eligible,
                        "latency_eligible": r.latency_eligible,
                        "total_cost": r.total_cost,
                        "cost_breakdown": r.cost_breakdown,
                        "n_results": len(r.chunks),
                        "collections": sorted({c.collection for c in r.chunks}),
                        "top": [
                            {"rank": i + 1, "collection": c.collection,
                             "reference": c.reference, "score": round(c.reranker_score, 4)}
                            for i, c in enumerate(r.chunks[:5])
                        ],
                    }

                ineligible = [p for p, value in by_pipe.items() if not value["quality_eligible"]]
                if ineligible:
                    append_attempt({
                        "fingerprint": fingerprint,
                        "query_idx": qi,
                        "attempt": attempt_number,
                        "stage": "pipeline_replay",
                        "eligible": False,
                        "elapsed_s": round(time.perf_counter() - t0, 2),
                        "shared": {
                            "cost_breakdown": artifacts.cost_breakdown,
                            "total_cost": artifacts.total_cost,
                            "duration_s": artifacts.duration_s,
                        },
                        "pipelines": by_pipe,
                    })
                    print(
                        f"  QUARANTINED q{qi}: ineligible pipelines={ineligible}; "
                        "judge not called",
                        flush=True,
                    )
                    note_ineligible(qi)
                    continue

                ov = overlap.run(results)
                jr = await judge.run(query, results, ov)
                _abort_if_fatal(jr.comparative_analysis, f"q{qi}")

                scored = {sc.pipeline for sc in jr.scores}
                if (
                    not jr.valid
                    or all(sc.weighted_total == 0.0 for sc in jr.scores)
                    or scored != set(args.pipelines)
                ):
                    append_attempt({
                        "fingerprint": fingerprint,
                        "query_idx": qi,
                        "attempt": attempt_number,
                        "stage": "judge",
                        "eligible": False,
                        "elapsed_s": round(time.perf_counter() - t0, 2),
                        "pipelines": by_pipe,
                        "judge": dataclasses.asdict(jr),
                    })
                    print(f"  QUARANTINED q{qi}: judge output invalid; re-run to retry")
                    note_ineligible(qi)
                    continue

                rec = {
                    "fingerprint": fingerprint,
                    "query_idx": qi, "query": query, "category": category,
                    "rationale": rationale,
                    "elapsed_s": round(time.perf_counter() - t0, 2),
                    "attempt": attempt_number,
                    "shared": {
                        "wall_s": round(artifacts.duration_s, 3),
                        "total_cost": artifacts.total_cost,
                        "cost_breakdown": artifacts.cost_breakdown,
                    },
                    "pipelines": by_pipe,
                    "judge": dataclasses.asdict(jr),
                    "overlap_shared": len(ov.shared),
                }
                _append_jsonl(out, rec)
                consecutive_ineligible = 0

                ranked = sorted(jr.scores, key=lambda s: s.weighted_total, reverse=True)
                degraded_n = sum(1 for v in by_pipe.values() if v["degraded"])
                print(f"  judge order: {' > '.join(f'{s.pipeline}={s.weighted_total:.3f}' for s in ranked)}")
                print(f"  presented  : {' , '.join(jr.presentation_order)}")
                print(f"  elapsed {rec['elapsed_s']}s | judge ${jr.cost:.4f}"
                      + (f" | {degraded_n} DEGRADED" if degraded_n else ""), flush=True)
            except Exception as exc:
                _abort_if_fatal(str(exc), f"q{qi}/pipeline")
                logging.exception("query %d failed", qi)
                append_attempt({
                    "fingerprint": fingerprint,
                    "query_idx": qi,
                    "attempt": attempt_number,
                    "stage": "unexpected_exception",
                    "eligible": False,
                    "elapsed_s": round(time.perf_counter() - t0, 2),
                    "error_type": type(exc).__name__,
                    "error": str(exc)[:1000],
                })
                print(f"  FAILED: {type(exc).__name__}: {exc}", flush=True)
                note_ineligible(qi)
    finally:
        await judge.close_judge()
        await close_luna(); await close_hyde_luna(); await close_cohere(); await close_rerank()
        await close_api_keys(); await close_embed(); await close_qdrant()
        await close_pool()

    print(f"\nsuite done in {time.perf_counter() - t_suite:.0f}s -> {out}")


if __name__ == "__main__":
    asyncio.run(main())
