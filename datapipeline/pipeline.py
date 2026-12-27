"""V5 ingestion entry point: stage engine, gates, dry-run/cost, status, sample, import-backup.

Usage examples:
    python pipeline.py --collection church-fathers --stage enrich
    python pipeline.py --collection summa --stages parse,enrich,embed
    python pipeline.py --collection all --stages all --yes
    python pipeline.py --collection church-fathers --stage enrich --sample 10
    python pipeline.py --status
    python pipeline.py --import-backup enrichments/church-fathers.jsonl
"""
from __future__ import annotations

import argparse
import asyncio
import os
import sys

from config import settings

CACHE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "cache.db")
ENRICH_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "enrichments")
SAMPLE_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "samples")

# per-chunk token priors from the spec's cost estimate
_GEN_IN, _GEN_OUT = 350, 250
_CLS_IN, _CLS_OUT = 250, 80
_ANN_IN, _ANN_OUT = 300, 150


class PipelineError(Exception):
    pass


class RunStopped(Exception):
    """The run ends with exit code 1 and this message."""


class RunDeclined(RunStopped):
    """The operator answered no at the cost prompt: nothing later in the run may start."""


# Retired by 2.2w: it cleared and rewrote a live collection, which D2 forbids.
_RETIRED_STAGES = {"reader": "the reader stage is retired; publish with "
                             "`publish.py stage` (2.2w), which writes only staging"}


def resolve_stages(requested: list[str]) -> list[str]:
    if requested == ["all"]:
        return list(_ALL_ORDER)
    for s in requested:
        if s in _RETIRED_STAGES:
            raise PipelineError(_RETIRED_STAGES[s])
        if s not in _ALL_ORDER:
            raise PipelineError(f"unknown stage '{s}'. valid: {sorted(_ALL_ORDER)}")
    return sorted(requested, key=_ALL_ORDER.index)


_ALL_ORDER = ["parse", "enrich", "embed"]


def execution_plan(stages: list[str], collections: list[str]) -> list[tuple[str, str]]:
    """Expands the requested stages across the requested collections into the
    concrete (stage, collection) sequence to execute: every stage of one
    collection, then the next collection."""
    return [(s, c) for c in collections for s in _ALL_ORDER if s in stages]


def validate_dependencies(collection, stage, cache) -> None:
    if stage == "embed":
        st = cache.get_collection_status(collection)
        if st is None or not st.get("complete"):
            raise PipelineError(
                f"cannot run 'embed' for {collection}: enrich is not complete. Run enrich first.")


def estimate_enrich_cost(chunk_count: int) -> dict:
    # Pass 1 (generation) runs on Opus; Pass 2 (classification) + Pass 3 (annotation
    # assembly) both run on Sonnet.
    gen_input = chunk_count * _GEN_IN
    gen_output = chunk_count * _GEN_OUT
    sonnet_input = chunk_count * (_CLS_IN + _ANN_IN)
    sonnet_output = chunk_count * (_CLS_OUT + _ANN_OUT)
    usd = (gen_input / 1_000_000) * settings.OPUS_INPUT_COST_PER_M + \
          (gen_output / 1_000_000) * settings.OPUS_OUTPUT_COST_PER_M + \
          (sonnet_input / 1_000_000) * settings.SONNET_INPUT_COST_PER_M + \
          (sonnet_output / 1_000_000) * settings.SONNET_OUTPUT_COST_PER_M
    return {"input_tokens": gen_input + sonnet_input, "output_tokens": gen_output + sonnet_output,
            "usd": round(usd, 2)}


def describe_enrich(collection: str, docs) -> str:
    """What enriching `docs` covers and would cost with nothing cached."""
    total = sum(len(d.passages) for d in docs)
    est = estimate_enrich_cost(total)
    return (f"enrich {collection}: {total} chunks in {len(docs)} documents — est ${est['usd']} "
            f"({est['input_tokens']:,} in / {est['output_tokens']:,} out tokens)")


# ---- runtime wiring (integration; exercised by the Task 19 smoke run) ----


class _Resources:
    """Lazily-created shared clients, closed once when the run ends.

    Stages are dispatched as a loop over (stage, collection) pairs, so a runner
    that opened its own pool/client would reconnect for every collection and
    every stage. Everything here is built on first use and reused for the rest
    of the run; nothing is created for a run that never asks for it (a
    parse-only run opens no sockets at all).
    """

    def __init__(self) -> None:
        self._cache = None
        self._pool = None
        self._qdrant = None
        self._embed_client = None

    def cache(self):
        if self._cache is None:
            from cache import Cache
            self._cache = Cache(CACHE_PATH)
            self._cache.init_schema()
        return self._cache

    async def pool(self):
        if self._pool is None:
            import asyncpg
            self._pool = await asyncpg.create_pool(
                dsn=settings.DATABASE_URL, min_size=1, max_size=5, statement_cache_size=0)
        return self._pool

    def qdrant(self):
        if self._qdrant is None:
            from writers.qdrant import get_client
            self._qdrant = get_client()
        return self._qdrant

    def embed_client(self):
        if self._embed_client is None:
            from embeddings import EmbeddingClient
            self._embed_client = EmbeddingClient(settings.OPENAI_API_KEY, settings.EMBEDDING_MODEL,
                                                 settings.EMBEDDING_DIMS)
        return self._embed_client

    async def aclose(self) -> None:
        if self._embed_client is not None:
            await self._embed_client.close()
        if self._qdrant is not None:
            await self._qdrant.close()
        if self._pool is not None:
            await self._pool.close()
        if self._cache is not None:
            self._cache.close()


async def _run_embed(collection: str, docs, res: _Resources) -> None:
    from qdrant_schema import ensure_facets, ensure_questions
    from stages.embed import embed_collection
    from writers.qdrant import check_vectors, write_collection

    qdrant = res.qdrant()
    await check_vectors(qdrant, write_collection())
    # Idempotent: each only creates the Qdrant collection if it is missing.
    await ensure_facets(qdrant)
    await ensure_questions(qdrant)

    await embed_collection(docs, res.cache(), res.embed_client(), qdrant)
    print(f"embed {collection}: {sum(len(d.passages) for d in docs)} passage(s) processed")


async def _run_enrich(collection: str, docs, res: _Resources, *,
                      sample: int | None, yes: bool) -> bool:
    """Enrich the collection; whether every passage was enriched."""
    from enrichment.backup import Backup
    from enrichment.client import EnrichmentClient
    from stages.enrich import EnrichDeps, enrich_collection, enrich_one
    from stages.enrich_io import make_annotation_writer
    from samples import SampleWriter

    api_key = settings.require_anthropic()
    gen_client = EnrichmentClient(api_key, settings.ANTHROPIC_ENRICH_MODEL, settings.OPUS_CONCURRENCY)
    classify_client = EnrichmentClient(api_key, settings.ANTHROPIC_CLASSIFY_MODEL,
                                       settings.CLASSIFY_CONCURRENCY)

    if sample is not None:
        writer = SampleWriter(collection, SAMPLE_DIR)
        deps = EnrichDeps(cache=None, gen_client=gen_client, classify_client=classify_client,
                          backup=None, annotation_writer=None)
        chosen = [(d, p) for d in docs for p in d.passages][:sample]
        try:
            for d, p in chosen:
                merged, usage = await enrich_one(d, p, deps, sample=True)
                rec = {"chunk_id": p.anchor, "reference": p.reference,
                       "content": p.content, "merged": merged.model_dump()}
                writer.write(rec)
                print(writer.preview(merged, p))
        finally:
            await gen_client.close(); await classify_client.close()
        print(f"\nSample written to {writer.path}")
        return True

    print(describe_enrich(collection, docs))
    if not yes:
        if input("Proceed? [y/N] ").strip().lower() != "y":
            await gen_client.close(); await classify_client.close()
            raise RunDeclined(f"declined at {collection}; the run stops here")

    # cache/pool belong to _Resources and stay open for later stages in the
    # same run — only the two Anthropic clients are this runner's to close.
    pool = await res.pool()
    deps = EnrichDeps(cache=res.cache(), gen_client=gen_client, classify_client=classify_client,
                      backup=Backup(ENRICH_DIR), annotation_writer=make_annotation_writer(pool))
    try:
        stats = await enrich_collection(docs, collection, deps, sample=False)
        gen_cost = stats.usage.cost(settings.OPUS_INPUT_COST_PER_M, settings.OPUS_OUTPUT_COST_PER_M)
        print(f"enrich {collection}: {stats.processed} processed, {stats.from_cache} from cache, "
              f"~${gen_cost:.2f} (approximate — mixed Opus/Sonnet usage)")
        if stats.failed:
            shown = "; ".join(f"{reference} ({cid})" for cid, reference in stats.failed[:10])
            print(f"enrich {collection}: {len(stats.failed)} failed, first: {shown}")
        return not stats.failed
    finally:
        await gen_client.close(); await classify_client.close()


def _positive(text: str) -> int:
    value = int(text)
    if value < 1:
        raise argparse.ArgumentTypeError("must be 1 or more")
    return value


def _parse_args(argv=None) -> argparse.Namespace:
    ap = argparse.ArgumentParser(description="TheoCorpus V5 ingestion pipeline.")
    ap.add_argument("--collection")
    ap.add_argument("--stage")
    ap.add_argument("--stages")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--status", action="store_true")
    ap.add_argument("--yes", action="store_true")
    ap.add_argument("--sample", type=_positive, help="enrich only the first N passages")
    ap.add_argument("--import-backup")
    ap.add_argument("--release", help="release named by the PUBLISH_LOCK.json entry that "
                    "approves a live embed or enrich run")
    return ap.parse_args(argv)


# --import-backup: each stage's cache method, the record field holding its output, and the
# fields the enrich stage checks before it reuses the row.
_BACKUP_STAGES = {
    "generation": ("put_generation", "raw_facets",
                   ("temperature", "schema_version", "thinking", "effort")),
    "classification": ("put_classification", "labels",
                       ("temperature", "schema_version", "generation_hash")),
    "annotation": ("put_annotation", "annotation",
                   ("temperature", "schema_version", "generation_hash", "classification_hash")),
}

# Stages that write to Qdrant or Postgres (stages/enrich_io.py writes annotations to
# Postgres). A --sample enrich writes only under samples/.
_LIVE_WRITE_STAGES = frozenset({"embed", "enrich"})


def _health_gated(args: argparse.Namespace, stages: list[str]) -> bool:
    """Whether every collection must parse, which runs the health block rules (item 0.1b),
    before any stage starts: embed writes parsed passages, and a full enrich pays for
    annotating them."""
    return "embed" in stages or ("enrich" in stages and args.sample is None)


def _guard_live_writes(args: argparse.Namespace, stages: list[str]) -> None:
    """Refuse a live-writing run unless PUBLISH_LOCK.json approves it (item 0.4)."""
    live = [s for s in stages if s in _LIVE_WRITE_STAGES]
    if args.sample is not None and stages == ["enrich"]:
        return
    if live:
        from publish_lock import assert_live_write_allowed

        assert_live_write_allowed(
            f"run pipeline stage(s) {', '.join(live)}",
            args.collection or "", args.release, "repair")
    if "embed" in stages:
        from writers.qdrant import write_collection

        write_collection()


async def _main(args: argparse.Namespace) -> None:
    from stages.parse import parse

    if args.import_backup:
        from enrichment.backup import import_backup
        from cache import Cache
        cache = Cache(CACHE_PATH); cache.init_schema()
        n = skipped = 0
        for rec in import_backup(args.import_backup):
            if rec.get("stage") not in _BACKUP_STAGES or "schema_version" not in rec:
                skipped += 1
                continue
            put, artifact, identity = _BACKUP_STAGES[rec["stage"]]
            getattr(cache, put)(rec["chunk_id"], rec["content_hash"], rec[artifact],
                                rec["prompt_hash"], rec["model"],
                                **{k: rec[k] for k in identity})
            n += 1
        cache.close()
        print(f"imported {n} backup records into {CACHE_PATH}")
        if skipped:
            print(f"skipped {skipped} records without the settings they were made with: "
                  "the enrich stage could never reuse them")
        return

    if args.status:
        from cache import Cache
        cache = Cache(CACHE_PATH); cache.init_schema()
        from stages.parse import BUILDERS
        for col in BUILDERS:
            st = cache.get_collection_status(col)
            if st:
                print(f"{col:26s} enrich {st['enriched']}/{st['total_chunks']} "
                      f"{'complete' if st['complete'] else 'partial'}")
            else:
                print(f"{col:26s} enrich —")
        cache.close()
        return

    requested = [args.stage] if args.stage else (args.stages.split(",") if args.stages else [])
    stages = resolve_stages(requested)

    if args.dry_run:
        estimates: list[str] = []
        if args.collection and (_health_gated(args, stages) or "enrich" in stages):
            from stages.parse import BUILDERS
            if args.collection != "all" and args.collection not in BUILDERS:
                raise PipelineError(
                    f"unknown collection '{args.collection}'. valid: {sorted(BUILDERS)}")
            for col in (list(BUILDERS) if args.collection == "all" else [args.collection]):
                estimates.append(describe_enrich(col, parse(col)))
        for s in stages:
            if s == "enrich" and estimates:
                for line in estimates:
                    print(f"[dry-run] {line}")
            else:
                print(f"[dry-run] {s}")
        return

    _guard_live_writes(args, stages)

    from stages.parse import BUILDERS

    if not stages:
        raise PipelineError("nothing to run: pass --stage, --stages, or --stages all")

    if args.collection == "all":
        collections = list(BUILDERS)
    elif args.collection:
        if args.collection not in BUILDERS:
            raise PipelineError(
                f"unknown collection '{args.collection}'. valid: {sorted(BUILDERS)}")
        collections = [args.collection]
    else:
        raise PipelineError(
            f"stage(s) {stages} are per-collection: "
            "pass --collection <name> or --collection all")

    if args.sample is not None and stages != ["enrich"]:
        raise PipelineError("--sample only applies to a lone '--stage enrich' run")

    plan = execution_plan(stages, collections)
    res = _Resources()
    docs_by_collection: dict[str, list] = {}
    gated = _health_gated(args, stages)

    def _docs(collection: str) -> list:
        # parse() re-reads and re-chunks source files, which is the slowest
        # non-network step; several stages in one run need the same result.
        if collection not in docs_by_collection:
            docs_by_collection[collection] = parse(collection)
        return docs_by_collection[collection]

    if gated:
        # Every collection passes before any stage writes, so --collection all cannot
        # publish some collections and then refuse a later one.
        for collection in collections:
            _docs(collection)

    incomplete: list[str] = []
    try:
        for stage, collection in plan:
            # Only 'embed' consults the cache to gate on enrich completeness.
            # Everything else must not touch it: res.cache() calls init_schema(),
            # which would create cache.db and break the guarantee that a
            # --sample run writes nothing outside samples/.
            gate_cache = res.cache() if stage == "embed" else None
            validate_dependencies(collection, stage, gate_cache)
            if stage == "parse":
                docs = _docs(collection)
                print(f"parse {collection}: {len(docs)} document(s), "
                      f"{sum(len(d.passages) for d in docs)} passage(s)")
            elif stage == "enrich":
                if await _run_enrich(collection, _docs(collection), res,
                                     sample=args.sample, yes=args.yes) is False:
                    incomplete.append(collection)
            elif stage == "embed":
                await _run_embed(collection, _docs(collection), res)
            else:  # pragma: no cover — resolve_stages already rejects unknowns
                raise PipelineError(f"no runner wired for stage '{stage}'")
    finally:
        await res.aclose()
    if incomplete:
        raise RunStopped(f"passages failed in {', '.join(incomplete)}; rerun to retry them")


def main(argv=None) -> None:
    from publish_lock import PublishLocked

    args = _parse_args(argv)
    try:
        asyncio.run(_main(args))
    except PublishLocked as exc:
        print(f"pipeline: {exc}", file=sys.stderr)
        raise SystemExit(2) from None
    except RunStopped as exc:
        print(f"pipeline: {exc}", file=sys.stderr)
        raise SystemExit(1) from None
    except ValueError as exc:
        if not str(exc).startswith("REFUSING"):
            raise
        print(f"pipeline: {exc}", file=sys.stderr)
        raise SystemExit(2) from None


if __name__ == "__main__":
    main()
