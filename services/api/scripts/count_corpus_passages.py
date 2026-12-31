#!/usr/bin/env python3
"""Count the live corpus's searchable passages per collection, for the eval dashboard's funnel.

"Searchable" is the search's own rule (services/api/app/corpus_schema.py ``searchable_sql``): a
searchable, live passage of a live document. A search reads one Bible, so only the default one
counts. One query, in a read-only transaction; it needs
services/api/.env. Refresh after a publish:

    cd services/api && .venv/bin/python scripts/count_corpus_passages.py --write
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from datetime import UTC, datetime
from pathlib import Path

API = Path(__file__).resolve().parents[1]
OUT = API / "theoeval" / "suites" / "corpus_counts.json"

SQL = """
    SELECT d.collection, count(*) AS n
    FROM public.chunks c JOIN public.documents d ON d.id = c.document_id
    WHERE c.searchable AND c.retired_at IS NULL AND d.retired_at IS NULL
      AND NOT (d.collection = 'bible' AND coalesce(d.translation, '') = 'DRA')
    GROUP BY d.collection ORDER BY d.collection
"""


async def count() -> dict[str, int]:
    sys.path.insert(0, str(API))
    import asyncpg

    from app.config import settings

    conn = await asyncpg.connect(settings.database_url, statement_cache_size=0, timeout=30)
    try:
        async with conn.transaction(readonly=True):
            return {r["collection"]: r["n"] for r in await conn.fetch(SQL)}
    finally:
        await conn.close()


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--write", action="store_true", help=f"save the counts to {OUT.name}")
    args = p.parse_args()
    found = {"as_of": datetime.now(UTC).date().isoformat(), "source": "live corpus", "counts": asyncio.run(count())}
    text = json.dumps(found, indent=2) + "\n"
    print(text, end="")
    if args.write:
        OUT.write_text(text, "utf-8")


if __name__ == "__main__":
    main()
