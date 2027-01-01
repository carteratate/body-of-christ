"""Register the Baltimore Catechism No. 3 in the work registry.

    cd datapipeline
    python3 scripts/baltimore_catechism_registry.py [--today YYYY-MM-DD]

Adds the works.json entry that freezes the document's ID under its source key
(`catechism/baltimore-catechism-3`), and marks its rights-inventory row built. Idempotent: a
registered work and a built row are left as they are. Then, as for any adapter change:

    python3 scripts/reconcile_registry.py --item 5.6c --collection catechism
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

from ingest import baltimore_catechism  # noqa: E402
from scripts.scanned_books_registry import run  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--today", default=date.today().isoformat())
    args = ap.parse_args(argv)
    document = baltimore_catechism.build_document()
    return run([(document, f"catechism/{baltimore_catechism.SCAN}/", True)], args.today)


if __name__ == "__main__":
    raise SystemExit(main())
