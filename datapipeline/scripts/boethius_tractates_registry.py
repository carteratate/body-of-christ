"""Register Boethius's Theological Tractates (Stewart and Rand, 1918; corpus-cleanup 5.6a)
in the work registry.

    cd datapipeline
    python3 scripts/boethius_tractates_registry.py [--today YYYY-MM-DD]

Adds the works.json entry that freezes each document's ID under its source key
(`church-fathers/boethius-tractates-pg13316.txt#<slug>`), as
`scripts/damascene_allies_registry.py` does. Idempotent. Then:

    python3 scripts/reconcile_registry.py --item 5.6a --collection church-fathers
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

import registry  # noqa: E402
from ingest import boethius_tractates  # noqa: E402
from scripts.cyril_scans_registry import register  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--today", default=date.today().isoformat())
    args = ap.parse_args(argv)
    reg = registry.load_registry()
    changed = False
    for document in boethius_tractates.build_documents():
        if register(reg, document, args.today):
            changed = True
            print(f"registered {document.title} as {document.id}")
    if changed:
        problems = registry.validate(reg)
        if problems:
            print("\n".join(problems))
            return 1
        registry.write_registry(reg)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
