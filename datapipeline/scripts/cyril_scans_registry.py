"""Register the scanned Fathers (corpus-cleanup 5.6c: Cyril on S. John and vol. 47; 5.6a:
Chrysostom's Four Discourses on Lazarus; Salvian's On the Government of God;
Palladius's Lausiac History;
Gregory's Morals on the Book of Job) in the work
registry.

    cd datapipeline
    python3 scripts/cyril_scans_registry.py [--today YYYY-MM-DD]

For each work `ingest.cyril_scans.WORKS` builds, adds the works.json entry
that freezes its document ID under its source key
(`church-fathers/<first scan>/<slug>`), and marks its rights-inventory row built: the
document ID filled in and `planned_for` cleared. Idempotent. Then, as for any adapter
change:

    python3 scripts/reconcile_registry.py --item 5.6c --collection church-fathers
    python3 scripts/document_facts_registry.py
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import date

DATAPIPELINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if DATAPIPELINE not in sys.path:
    sys.path.insert(0, DATAPIPELINE)

import registry  # noqa: E402
import rights_inventory  # noqa: E402
from ingest import chrysostom_lazarus, cyril_scans, cyril_vol47, gregory_moralia, palladius_lausiac, salvian_government  # noqa: E402


def register(reg: registry.WorkRegistry, document, today: str) -> bool:
    """Register the document's work unless it is; True when the registry changed."""
    if (document.collection, document.metadata["source_key"]) in reg.document_by_key:
        return False
    registry.register_new_work(reg, document, today)
    return True


def mark_built(rows: list[dict], document, scan: str) -> bool:
    """Fill the document ID into its rights row (found by source path and title) and clear
    `planned_for`; True when the row changed. Raises when the row names another
    document."""
    path = f"church-fathers/{scan}/"
    row = next((r for r in rows if r["source_path"] == path and r["work"] == document.title), None)
    if row is None:
        raise ValueError(f"{path}: no rights-inventory row for {document.title!r}")
    if row["document_id"] not in (None, document.id):
        raise ValueError(f"{path}: its row names document {row['document_id']}")
    if (row["document_id"], row["planned_for"], row["collection"]) == (document.id, None,
                                                                    document.collection):
        return False
    # The row is filed under the source key the work is built and registered by.
    row["document_id"], row["planned_for"] = document.id, None
    row["collection"] = document.collection
    return True


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--today", default=date.today().isoformat())
    args = ap.parse_args(argv)
    reg = registry.load_registry()
    rows = rights_inventory.load()
    changed_reg = changed_rows = False
    builds = [(cyril_scans.build_document(w), w.scans[0]) for w in cyril_scans.WORKS] + [
        (cyril_vol47.build_document(t), cyril_vol47.SCAN) for t in cyril_vol47.TREATISES] + [
        (chrysostom_lazarus.build_document(), chrysostom_lazarus.SCAN),
        (salvian_government.build_document(), salvian_government.SCAN),
        (palladius_lausiac.build_document(), palladius_lausiac.SCAN),
        (gregory_moralia.build_document(), gregory_moralia.SCAN)]
    for document, scan in builds:
        if register(reg, document, args.today):
            changed_reg = True
            print(f"registered {document.title} as {document.id}")
        if mark_built(rows, document, scan):
            changed_rows = True
            print(f"marked the rights-inventory row of {document.title} built")
    if changed_reg:
        problems = registry.validate(reg)
        if problems:
            print("\n".join(problems))
            return 1
        registry.write_registry(reg)
    if changed_rows:
        rows.sort(key=rights_inventory.key)   # a row's collection is part of its key
        rights_inventory.INVENTORY_PATH.write_text(
            json.dumps(rows, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
