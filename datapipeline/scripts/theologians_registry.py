"""Register 5.6b's theologians and spiritual writers (corpus-cleanup 5.6b, #207) in the
work registry.

    cd datapipeline
    python3 scripts/theologians_registry.py [--today YYYY-MM-DD]

For each work in `ingest.theologians.WORKS`, adds the works.json entry that freezes its
document ID under its source key (`theologians/<file>`), and marks its rights-inventory
row built: the document ID filled in, `planned_for` cleared, and the collection set to the
one it is built under (`ingest.theologians.COLLECTION`). The row is found by its source
path and title. Idempotent: a registered work and a built row are left as they are. Then,
as for any adapter change:

    python3 scripts/reconcile_registry.py --item 5.6b --collection medieval
    python3 scripts/document_facts_registry.py
"""
from __future__ import annotations

import argparse
import os
import sys
from datetime import date

DATAPIPELINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if DATAPIPELINE not in sys.path:
    sys.path.insert(0, DATAPIPELINE)

from ingest import theologians  # noqa: E402
from scripts.scanned_books_registry import run  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--today", default=date.today().isoformat())
    args = ap.parse_args(argv)
    return run([(d, d.metadata["source_key"], True) for d in theologians.build_documents()],
               args.today)


if __name__ == "__main__":
    raise SystemExit(main())
