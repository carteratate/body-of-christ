"""Register the Douay-Rheims's 73 books in the work registry and the rights inventory.

    cd datapipeline
    python3 scripts/douay_registry.py [--today YYYY-MM-DD]

Adds each book's rights row and the works.json entry that freezes its document ID under
its source key (`bible/DRA/<USFM code>`). Idempotent. Then, as for any adapter change:

    python3 scripts/reconcile_registry.py --item douay-rheims --collection bible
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
import rights_inventory  # noqa: E402
from ingest import douay_rheims  # noqa: E402
from scripts.scanned_books_registry import register, save  # noqa: E402

SOURCE_PATH = "bible/engDRA_usfm/"
ROW = {
    "edition": "Douay-Rheims Bible, Bishop Challoner's revision, American edition of 1899 "
               "(John Murphy, Baltimore; engDRA), eBible.org, which marks it public domain. "
               "Its misreadings are corrected against Project Gutenberg eBook 1581 and "
               "Internet Archive scans of the printed editions "
               "(bible_douay_corrections.csv).",
    "translator": "English College at Douay and Rheims, revised by Richard Challoner",
    "first_published": 1899,
    "source_url": "https://ebible.org/Scriptures/engDRA_usfm.zip",
    "status": "pd-us-pre-1931",
    "rights_holder": None,
    "renewal_search": None,
    "credit_line": "Douay-Rheims Bible, Challoner's revision (American edition of 1899). Public "
                   "domain. Sourced via eBible.org",
    "checked_by": None,
    "checked_on": None,
    "planned_for": None,
}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--today", default=date.today().isoformat())
    args = ap.parse_args(argv)
    reg, rows = registry.load_registry(), rights_inventory.load()
    known = {r["document_id"] for r in rows}
    for d in douay_rheims.build_documents():
        register(reg, d, args.today)
        if d.id not in known:
            rows.append({"work": d.title, "author": d.author, "collection": d.collection,
                         "source_path": SOURCE_PATH, "document_id": d.id, **ROW})
    return save(reg, rows)


if __name__ == "__main__":
    raise SystemExit(main())
