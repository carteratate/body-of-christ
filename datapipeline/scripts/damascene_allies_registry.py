"""Register John Damascene in Allies's translation (corpus-cleanup 5.6a) in the work registry.

    cd datapipeline
    python3 scripts/damascene_allies_registry.py [--today YYYY-MM-DD]

For each document `ingest.damascene_allies.BOOKS` builds, adds the works.json entry that
freezes its document ID under its source key (`church-fathers/<scan>/<slug>`) and marks
its rights-inventory row built, as `scripts/scanned_books_registry.py` does for 5.6c's scans.
It also writes the documents' testimony works (D6): each document's `works` in works.json
and each passage row's `work_key`, as `scripts/fathers_registry.py` does; until the
passage rows exist, `works` stays empty so the registry validates. Idempotent. So:

    python3 scripts/damascene_allies_registry.py
    python3 scripts/reconcile_registry.py --item 5.6a --collection church-fathers
    python3 scripts/damascene_allies_registry.py
    python3 scripts/document_facts_registry.py
"""
from __future__ import annotations

import argparse
import dataclasses
import os
import sys
from datetime import date

DATAPIPELINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if DATAPIPELINE not in sys.path:
    sys.path.insert(0, DATAPIPELINE)

import registry  # noqa: E402
import rights_inventory  # noqa: E402
from ingest import damascene_allies  # noqa: E402
from scripts.fathers_registry import sync_works  # noqa: E402
from scripts.scanned_books_registry import (  # noqa: E402
    mark_built,
    register,
    save,
    scan_path,
)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--today", default=date.today().isoformat())
    args = ap.parse_args(argv)
    reg = registry.load_registry()
    rows = rights_inventory.load()
    changed_reg = changed_rows = False
    documents = [damascene_allies.build_document(b) for b in damascene_allies.BOOKS]
    for document in documents:
        changed_reg |= register(reg, document, args.today)
        changed_rows |= mark_built(rows, document, scan_path(document))
    # The works and the rows' work keys, once reconcile has written the rows.
    have_rows = {r["document_id"] for r in reg.passages}
    works, passages = sync_works(reg, list(reg.passages), documents)
    works = [{**w, "works": []} if w["document_id"] in {d.id for d in documents}
             and w["document_id"] not in have_rows else w for w in works]
    if works != reg.works or passages != reg.passages:
        reg = dataclasses.replace(reg, works=works, passages=passages)
        changed_reg = True
    return save(reg if changed_reg else None, rows if changed_rows else None)


if __name__ == "__main__":
    raise SystemExit(main())
