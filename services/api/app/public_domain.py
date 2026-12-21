"""Public-domain documents a visitor without an account may read in full.

`public_domain_documents.json` beside this file lists the document IDs whose English
edition the rights inventory (`datapipeline/rights_inventory.json`) classifies as public
domain: a `pd-*` status. It is generated from the inventory, never edited by hand, and
`tests/test_public_domain.py` holds it equal to the inventory, so a rights change fails
CI until the list is regenerated:

    python -m app.public_domain --write    (from services/api)

Being listed is not enough on its own: the reader also requires the live row's
`reader_access = 'full'` (`routes/documents.require_document_access`), so an
excerpt-only, retired or held document stays protected whatever this list says. A
document with `full` access for another reason (a permission or licence) is not listed,
and keeps the guest-session rule.
"""
from __future__ import annotations

import json
import sys
from functools import lru_cache
from pathlib import Path

LIST_PATH = Path(__file__).with_name("public_domain_documents.json")


def inventory_path() -> Path:
    """The rights inventory, in a repo checkout only. Never resolved at import: the API
    image holds this file at /app/app/, with no datapipeline/ above it."""
    return Path(__file__).resolve().parents[3] / "datapipeline" / "rights_inventory.json"


def from_inventory(rows: list[dict]) -> list[str]:
    """The sorted document IDs whose inventory status is a public-domain (`pd-*`) one."""
    return sorted({r["document_id"] for r in rows
                   if str(r.get("status", "")).startswith("pd-") and r.get("document_id")})


@lru_cache(maxsize=1)
def document_ids() -> frozenset[str]:
    return frozenset(json.loads(LIST_PATH.read_text()))


def is_public_domain(doc_id: str) -> bool:
    return doc_id in document_ids()


if __name__ == "__main__" and sys.argv[1:] == ["--write"]:
    ids = from_inventory(json.loads(inventory_path().read_text()))
    LIST_PATH.write_text(json.dumps(ids, indent=0) + "\n")
    print(f"wrote {len(ids)} public-domain document IDs to {LIST_PATH.name}")
