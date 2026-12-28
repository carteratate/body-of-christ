"""Register the Compendium of the Catechism (corpus-cleanup 5.5) in the work registry.

    cd datapipeline
    python3 scripts/compendium_registry.py [--today YYYY-MM-DD]

Adds the works.json entry that freezes the Compendium's document ID under its source key
(`catechism/compendium`), and marks its rights-inventory row built: the document ID filled
in and `planned_for` cleared. Idempotent: a registered work and a built row are left as
they are. Then, as for any adapter change:

    python3 scripts/reconcile_registry.py --item 5.5 --collection catechism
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

from ingest import catechism_compendium  # noqa: E402
from scripts.scanned_books_registry import run  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--today", default=date.today().isoformat())
    args = ap.parse_args(argv)
    document = catechism_compendium.build_document()
    return run([(document, f"catechism/{catechism_compendium.SOURCE_FILE}", True)], args.today)


if __name__ == "__main__":
    raise SystemExit(main())
