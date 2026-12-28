"""Reconcile Qdrant chunk payloads against Postgres without re-embedding.

    cd datapipeline
    python3 scripts/reconcile_qdrant_payloads.py --collection summa           # dry run
    python3 scripts/reconcile_qdrant_payloads.py --collection all             # dry run, every collection
    QDRANT_WRITE_COLLECTION=<collection> python3 scripts/reconcile_qdrant_payloads.py \\
        --collection summa --apply --release <name>                           # write

Uses `set_payload`, which rewrites payload only — vectors, point ids and the
collection schema are untouched, so nothing is re-embedded and no chunk id changes.
That is the whole reason this narrow repair exists instead of a publish, which stages
every Passage of a collection into a new Qdrant collection.

DRY RUN IS THE DEFAULT. `--apply` is required to write, and it requires
QDRANT_WRITE_COLLECTION. A dry run reads that collection if set, otherwise the live alias.

`--fields content` needs `--allow-content-sync` to apply. `set_payload` cannot change a
vector, so syncing content over a text that changed materially leaves a passage found by
words it no longer shows, with a stale `embed_sha256`: that needs a publish, whose stage
embeds every changed passage again.

`--fields structural` (the default: `unit_label` + `chapter_key`) overwrites a point's
values where Postgres holds others: read the dry run before applying. It does not change
search results on the healthy path, where `fetch_positions` takes `chapter_key` from
Postgres; it helps the degraded path, where that backfill is skipped.
"""
from __future__ import annotations

import argparse
import asyncio
import os
import sys

import asyncpg

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from reconcile import (  # noqa: E402
    RECONCILED_FIELDS, STRUCTURAL_FIELDS, ReconcileReport, build_report,
)

# `config` and `writers.qdrant` are imported lazily inside the functions that need
# them. Both read required environment variables at import time and raise without a
# populated .env, which would make importing this module for `resolve_args` — and so
# testing the safety gates — impossible in an environment without production
# credentials. The gates are exactly what must stay covered.

FIELD_SETS: dict[str, tuple[str, ...]] = {
    "structural": STRUCTURAL_FIELDS,
    "content": ("content",),
    "all": RECONCILED_FIELDS,
}

# Derived from RECONCILED_FIELDS rather than written out, so a field added there
# cannot silently go unselected — `row.get` would return None for it and the diff
# would report "nothing to do" for a genuinely drifting field.
_SQL = f"""
    SELECT c.id::text AS id, {', '.join('c.' + f for f in RECONCILED_FIELDS)}
    FROM chunks c JOIN documents d ON d.id = c.document_id
    WHERE d.collection = $1 AND c.retired_at IS NULL
"""


async def _apply(client, report: ReconcileReport, batch_size: int) -> int:
    """Write each diff's changed fields, `batch_size` points per HTTP round trip.

    Uses `batch_update_points` with one SetPayloadOperation per point rather than
    `set_payload(points=[...])` with a shared payload: every field being written here
    is per-point unique (each chunk has its own content and chapter_key), so grouping
    points by identical payload would degenerate to one request per point — ~26,750
    round trips for the Summa alone.

    SetPayload MERGES, so keys not listed (author, reference, document_title,
    anchor, chapter_label, collection, document_id) are preserved untouched.
    """
    from qdrant_client.models import SetPayload, SetPayloadOperation

    from writers.qdrant import write_collection

    written = 0
    for start in range(0, len(report.diffs), batch_size):
        window = report.diffs[start:start + batch_size]
        operations = [
            SetPayloadOperation(
                set_payload=SetPayload(payload=diff.changes, points=[diff.point_id])
            )
            for diff in window
        ]
        # Retry transient failures with backoff, matching writers/qdrant.upsert_points
        # — a summa run is ~54 sequential calls and one blip would otherwise abort it.
        # Qdrant rejects a malformed batch atomically (no partial application), and a
        # re-run recomputes the diff from scratch, so retrying is safe and the whole
        # script is resumable after any failure.
        for attempt in range(4):
            try:
                await client.batch_update_points(
                    collection_name=write_collection(),
                    update_operations=operations,
                    wait=True,
                )
                break
            except Exception:
                if attempt == 3:
                    raise
                await asyncio.sleep(2 ** attempt)
        written += len(window)
        print(f"      … {written}/{len(report.diffs)}", flush=True)
    return written


async def reconcile_collection(client, conn, collection: str,
                               fields: tuple[str, ...]) -> ReconcileReport:
    from writers.qdrant import collection_payloads, scan_collection

    rows = [dict(r) for r in await conn.fetch(_SQL, collection)]
    payloads = await collection_payloads(client, scan_collection(), collection,
                                         list(RECONCILED_FIELDS))
    return build_report(collection, payloads, rows, fields)


async def main(collections: list[str], fields: tuple[str, ...],
               apply: bool, batch_size: int) -> int:
    """Returns a process exit code: 0 unless a WRITE failed.

    Orphaned/unvectorised/blank rows are reported but do not fail the run — they are
    pre-existing corpus conditions (280 unvectorised rows live today), so failing on
    them would make `--collection all` exit non-zero forever and make a genuine write
    failure indistinguishable from routine drift in CI or a `&&` chain.
    """
    from config import settings
    from writers.qdrant import get_client

    # Nested try/finally rather than one block acquiring both: whichever resource is
    # opened second can raise, and a single block would then never close the first.
    # Nesting also guarantees the client is closed even if conn.close() itself raises.
    conn = await asyncpg.connect(settings.DATABASE_URL, statement_cache_size=0)
    exit_code = 0
    try:
        client = get_client()
        try:
            for collection in collections:
                report = await reconcile_collection(client, conn, collection, fields)
                print(report.summary())
                if report.orphaned:
                    print(f"    ⚠️  {len(report.orphaned)} orphaned point(s) in Qdrant with no "
                          f"unretired chunks row — NOT written. They need a targeted delete BY POINT ID. "
                          f"First ids: {report.orphaned[:5]}")
                if report.unvectorised:
                    print(f"    ⚠️  {len(report.unvectorised)} row(s) with no Qdrant point — "
                          f"NOT written; these are reachable only by FTS until a publish embeds them")
                for name, ids in sorted(report.blank_in_source.items()):
                    print(f"    ⚠️  {len(ids)} row(s) hold a blank {name!r} in Postgres while "
                          f"Qdrant holds text — never written, whatever --fields is set to, "
                          f"since writing a blank would produce empty results. This is an "
                          f"ingest defect. First ids: {ids[:5]}")
                if not report.diffs:
                    print("    nothing to do")
                    continue
                if not apply:
                    print(f"    DRY RUN — {len(report.diffs)} point(s) would be updated "
                          f"(fields: {', '.join(fields)}). Re-run with --apply to write.")
                    continue
                try:
                    written = await _apply(client, report, batch_size)
                except Exception as exc:
                    print(f"    ✗ WRITE FAILED after retries: {exc}")
                    print("      Re-run to resume — the diff is recomputed from scratch, "
                          "so already-written points are skipped.")
                    exit_code = 1
                    continue
                print(f"    wrote {written} point(s)")
        finally:
            await client.close()
    finally:
        await conn.close()
    return exit_code


class ArgError(ValueError):
    """A rejected argument combination. Raised by `resolve_args` so the validation
    is testable without argparse's SystemExit, then converted by the CLI."""


CONTENT_HAZARD = (
    "includes `content`: set_payload cannot change a vector, so text that changed "
    "materially needs a publish, not a payload sync. Pass --allow-content-sync only where "
    "the drifted points hold the same passage as their rows."
)


def resolve_args(fields_name: str, collection: str, apply: bool,
                 allow_content_sync: bool, batch_size: int,
                 valid_collections: set[str]) -> tuple[list[str], tuple[str, ...]]:
    """Validate an argument combination; return (collection names, fields).

    Extracted from `__main__` so the safety gates are reachable from tests. They
    previously lived inline under `if __name__ == "__main__":`, where no test could
    execute them — the same gap that let the D3 invariant go unverified.
    """
    # Collection is validated FIRST: a typo is the likeliest mistake, and reporting a
    # batch-size or content-gate error instead would send the operator chasing the
    # wrong thing while the real problem (nothing would be reconciled) goes unmentioned.
    if collection == "all":
        names = sorted(valid_collections)
    elif collection in valid_collections:
        names = [collection]
    else:
        # Without this a typo reports "nothing to do" and exits 0, so an operator
        # believes a collection was reconciled when nothing was read or written.
        raise ArgError(f"unknown collection {collection!r}. "
                       f"Valid: {', '.join(sorted(valid_collections))}, or 'all'")

    if batch_size < 1:
        raise ArgError(f"--batch-size must be >= 1 (got {batch_size}); a non-positive "
                       f"value silently writes nothing and reports success")

    # argparse `choices` covers the CLI, but this function is public and tested, so a
    # bad name must raise ArgError like every other rejection rather than KeyError.
    if fields_name not in FIELD_SETS:
        raise ArgError(f"unknown field set {fields_name!r}. "
                       f"Valid: {', '.join(sorted(FIELD_SETS))}")
    fields = FIELD_SETS[fields_name]

    if "content" in fields and apply and not allow_content_sync:
        raise ArgError(f"--fields {fields_name} {CONTENT_HAZARD}")

    return names, fields


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--collection", required=True,
                    help="collection name, or 'all'")
    ap.add_argument("--fields", choices=["structural", "content", "all"],
                    default="structural",
                    help="structural = unit_label + chapter_key; "
                         "content = content only (needs --allow-content-sync to apply); "
                         "all = both")
    ap.add_argument("--apply", action="store_true",
                    help="actually write; omit for a dry run")
    ap.add_argument("--allow-content-sync", action="store_true",
                    help="REQUIRED to apply a field set containing `content`: a payload sync "
                         "cannot change a vector, so text that changed materially needs a "
                         "publish instead.")
    ap.add_argument("--batch-size", type=int, default=500)
    ap.add_argument("--release", metavar="RELEASE_ID",
                    help="release named by the PUBLISH_LOCK.json entry that approves --apply")
    args = ap.parse_args()

    # The collections a Qdrant payload can carry: the published ones, and the old keys
    # live payloads keep until 5.1b.3's publish (`collection_keys`). Imported here so
    # importing this module for its helpers does not pull in publication dependencies.
    from collection_keys import RENAMES  # noqa: E402
    from publication import SOURCE_ADAPTERS  # noqa: E402

    try:
        names, fields = resolve_args(
            args.fields, args.collection, args.apply,
            args.allow_content_sync, args.batch_size, set(SOURCE_ADAPTERS) | set(RENAMES),
        )
    except ArgError as exc:
        ap.error(str(exc))

    if args.apply:
        from publish_lock import PublishLocked, assert_live_write_allowed  # noqa: E402
        from writers.qdrant import write_collection  # noqa: E402

        try:
            assert_live_write_allowed(
                "reconcile_qdrant_payloads.py --apply", args.collection, args.release, "repair")
        except PublishLocked as exc:
            ap.error(str(exc))
        write_collection()

    if "content" in fields:
        print("⚠️  field set includes `content` — see --help before applying.\n")

    raise SystemExit(asyncio.run(main(names, fields, args.apply, args.batch_size)))
