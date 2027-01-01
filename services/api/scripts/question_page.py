"""Fill in a question page's passages in app/curated_examples.json.

To add a question, add an entry with its `id`, `slug`, `question` and `description`, and
its passages in order as `{"chunk_id": "…"}` alone. This script then writes the rest of
each passage: its document, collection and reference, the fingerprint of its text, and
its reason ("why this is relevant"), written by live search's own prompt and model
(`rag/steps/explain.py`) over the card a reader sees, attached Summa passages included.
A passage that already has everything is left alone; to have a reason written again,
delete it from the file and run this again. Read every reason before committing.

Mark one passage `"expanded": true`: the one that starts open. Choose one that a modern
reader curious about theology can follow easily, near the top but not always first; never
one in archaic English.

It reads the database in DATABASE_URL on read-only sessions and writes only the file. Each
reason is a paid OpenAI call (about $0.0002); the total is printed.

    cd services/api && .venv/bin/python scripts/question_page.py why-pray
"""
from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import sys
import uuid
from pathlib import Path

import asyncpg

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import corpus_schema, curated_examples, db  # noqa: E402
from app.config import settings  # noqa: E402
from app.rag.steps import explain, fetch_context, stitch  # noqa: E402
from app.rag.steps.cost_tracker import CostTracker  # noqa: E402
from app.rag.steps.types import RankedChunk  # noqa: E402

_PASSAGES = """
    SELECT c.id::text AS chunk_id, c.content, c.reference, c.position, c.anchor, c.chapter_key,
           c.unit_label, c.voice, d.collection, d.title AS document_title, d.author,
           d.id::text AS document_id
    FROM chunks c JOIN documents d ON d.id = c.document_id
    WHERE c.id = ANY($1::uuid[]) AND c.retired_at IS NULL AND d.retired_at IS NULL AND c.searchable
"""
_FACTS = ("chunk_id", "document_id", "collection", "reference", "content_sha256", "expanded", "reason")


async def _read_only(conn: asyncpg.Connection) -> None:
    await conn.fetchval("SELECT set_config('default_transaction_read_only', 'on', false)")


async def _reason(question: str, card: stitch.Stitched, cost: CostTracker) -> str:
    chunk = stitch.with_stitched_content(card)
    parts = [delta async for delta in explain.stream(
        chunk.content, chunk.reference, chunk.collection, question,
        unit_label=card.chunk.unit_label, cost_tracker=cost, voice=card.chunk.voice)]
    text = "".join(parts).strip()
    if not text or text.startswith("Explanation unavailable"):
        raise SystemExit(f"no reason was written for {chunk.reference}; run this again")
    return text


async def fill(question_id: str) -> None:
    raw = json.loads(curated_examples.DEFINITION_PATH.read_text(encoding="utf-8"))
    entry = next((e for e in raw["examples"] if e["id"] == question_id), None)
    if entry is None:
        raise SystemExit(f"no question {question_id!r} in {curated_examples.DEFINITION_PATH.name}")
    db._pool = pool = await asyncpg.create_pool(
        settings.database_url, min_size=1, max_size=1, statement_cache_size=0,
        init=db._init_connection, setup=_read_only)
    explain.init_explain()
    cost = CostTracker()
    try:
        await corpus_schema.current()
        ids = [p["chunk_id"] for p in entry["passages"]]
        rows = {r["chunk_id"]: r for r in await pool.fetch(_PASSAGES, [uuid.UUID(i) for i in ids])}
        if missing := [i for i in ids if i not in rows]:
            raise SystemExit(f"not in the live corpus, or not searchable: {', '.join(missing)}")
        chunks = [RankedChunk(
            chunk_id=r["chunk_id"], content=r["content"], reference=r["reference"],
            collection=r["collection"], document_id=r["document_id"],
            document_title=r["document_title"], author=r["author"], reranker_score=0.0,
            anchor=r["anchor"], chapter_key=r["chapter_key"], position=r["position"],
            unit_label=r["unit_label"], voice=r["voice"],
        ) for r in (rows[i] for i in ids)]
        cards = stitch.assemble(chunks, await fetch_context.articles(stitch.articles_needed(chunks)))
        for passage, card in zip(entry["passages"], cards, strict=True):
            row = rows[passage["chunk_id"]]
            sha = hashlib.sha256(row["content"].encode("utf-8")).hexdigest()
            if passage.get("content_sha256") not in (None, sha):
                # The text changed since it was approved, so its reason may be wrong too.
                passage.pop("reason", None)
            passage.update(document_id=row["document_id"], collection=row["collection"],
                           reference=row["reference"], content_sha256=sha)
            if row["voice"]:
                print(f"CHECK: {row['reference']} is marked {row['voice']}: not the author's own view")
            if "reason" not in passage:
                passage["reason"] = await _reason(entry["question"], card, cost)
                print(f"\n{row['reference']}\n  {passage['reason']}")
        entry["passages"] = [{k: p[k] for k in _FACTS if k in p} for p in entry["passages"]]
    finally:
        await explain.close_explain()
        await db.close_pool()
    # This entry alone: others may still be waiting for their own run.
    curated_examples.parse({"examples": [entry]})
    curated_examples.DEFINITION_PATH.write_text(
        json.dumps(raw, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"\ncost: ${cost.total_cost():.6f}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("question_id", help="the entry's `id`")
    asyncio.run(fill(parser.parse_args().question_id))
