"""Questions-index cosine audit (Pass 1 takeaway redesign).

Runs Pass 1 (generation) for a small, explicit list of chunks (via
--chunks-csv, columns: collection,anchor — same format as
scripts/enrichment_sample_run.py), embeds each facet's `question` and its
`takeaway` with the production embedding model, and reports the cosine
similarity distribution (median, p10, p90) — overall and per collection.

This audit answers one question only: now that questions are retargeted at
the takeaway (rather than the old, richer facet text), how close is each
question's embedding to its takeaway's embedding? It does NOT decide whether
the `questions` Qdrant collection should stay, be dropped, or be regenerated —
that decision belongs to a human reading these numbers. This script never
touches the `questions` collection itself, only produces the numbers.

Does NOT run against anything until you supply real chunk IDs via
--chunks-csv; there is no bundled default chunk list.

    cd datapipeline && python3 scripts/pass1_questions_cosine_audit.py \\
        --chunks-csv chunks.csv
"""
from __future__ import annotations

import math
import os
import sys
from collections import defaultdict
from dataclasses import dataclass

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from config import settings
from scripts.enrichment_sample_run import main, read_grouped_chunks, write_report
from scripts.pass1_pilot_diff_report import pass1_generations


def cosine_similarity(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    norm_a = math.sqrt(sum(x * x for x in a))
    norm_b = math.sqrt(sum(y * y for y in b))
    if norm_a == 0 or norm_b == 0:
        return 0.0
    return dot / (norm_a * norm_b)


def percentile(values: list[float], p: float) -> float:
    if not values:
        return float("nan")
    sv = sorted(values)
    idx = min(len(sv) - 1, int(p * len(sv)))
    return sv[idx]


@dataclass
class QuestionTakeawayPair:
    collection: str
    anchor: str
    question: str
    takeaway: str
    cosine: float | None = None


async def embed_all(embed_client, texts: list[str], batch_size: int) -> list[list[float]]:
    vectors: list[list[float]] = []
    for i in range(0, len(texts), batch_size):
        vectors.extend(await embed_client.embed(texts[i:i + batch_size]))
    return vectors


def build_report(pairs: list[QuestionTakeawayPair]) -> str:
    lines = ["=" * 78, "QUESTIONS-INDEX COSINE AUDIT (Pass 1 takeaway redesign)", "=" * 78, ""]
    lines.append(
        "This does not decide whether the `questions` Qdrant collection stays, "
        "dies, or gets regenerated — that decision is for a human reading these "
        "numbers. Produces numbers only.\n"
    )

    cosines = [p.cosine for p in pairs if p.cosine is not None]
    lines.append(f"OVERALL (n={len(cosines)}): "
                 f"median={percentile(cosines, 0.5):.4f}  "
                 f"p10={percentile(cosines, 0.10):.4f}  "
                 f"p90={percentile(cosines, 0.90):.4f}" if cosines else "OVERALL: no pairs")
    lines.append("")

    by_collection: dict[str, list[float]] = defaultdict(list)
    for p in pairs:
        if p.cosine is not None:
            by_collection[p.collection].append(p.cosine)

    lines.append("--- Per collection ---")
    for collection in sorted(by_collection):
        vals = by_collection[collection]
        lines.append(f"{collection:26s} n={len(vals):>4d}  "
                     f"median={percentile(vals, 0.5):.4f}  "
                     f"p10={percentile(vals, 0.10):.4f}  "
                     f"p90={percentile(vals, 0.90):.4f}")

    return "\n".join(lines)


async def run(chunks_csv: str, out_path: str | None) -> str:
    from enrichment.client import EnrichmentClient
    from embeddings import EmbeddingClient

    grouped = read_grouped_chunks(chunks_csv)

    api_key = settings.require_anthropic()
    gen_client = EnrichmentClient(api_key, settings.ANTHROPIC_ENRICH_MODEL, settings.OPUS_CONCURRENCY)
    embed_client = EmbeddingClient(settings.OPENAI_API_KEY, settings.EMBEDDING_MODEL)

    pairs: list[QuestionTakeawayPair] = []

    try:
        async for collection, anchor, (final, *_) in pass1_generations(gen_client, grouped):
            if final is None:
                continue  # hard-failed generation; excluded from the audit
            for f in final.facets:
                pairs.append(QuestionTakeawayPair(
                    collection=collection, anchor=anchor,
                    question=f.question, takeaway=f.takeaway))

        if pairs:
            questions = [p.question for p in pairs]
            takeaways = [p.takeaway for p in pairs]
            q_vectors = await embed_all(embed_client, questions, settings.EMBEDDING_BATCH_SIZE)
            t_vectors = await embed_all(embed_client, takeaways, settings.EMBEDDING_BATCH_SIZE)
            for pair, qv, tv in zip(pairs, q_vectors, t_vectors):
                pair.cosine = cosine_similarity(qv, tv)
    finally:
        await gen_client.close()
        await embed_client.close()

    report = build_report(pairs)

    return write_report("pass1_questions_cosine_audit", report, out_path)


if __name__ == "__main__":
    main(__doc__, run, "pass1_questions_cosine_audit", "report")
