"""Passage rows for the citation resolver (``app.citations``), from local sources only.

- ``from_snapshot_dirs``: the datapipeline's release snapshots (``releases/snapshots/<name>``:
  either ``passages.jsonl.gz`` + ``documents.jsonl``, or ``chunks.jsonl.gz`` +
  ``documents.jsonl.gz``). Later directories replace earlier ones document by document,
  so a full snapshot followed by later batch snapshots gives each document's newest rows.
  Text is never kept.
  A tombstone (``superseded_by``) counts as retired. Genre and issuer come from documents
  that carry them (the batch snapshots); a document known only from the full snapshot has
  ``scope_fields_known=False``.
- ``from_passages``: a run's or fixture's ``Passage`` records.

Nothing here reads the database; a read-only live loader can sit beside these later.
"""
from __future__ import annotations

import gzip
import json
from collections.abc import Iterable, Iterator
from pathlib import Path

from app.citations import PassageRow
from theoeval.records import Passage


def _jsonl(path: Path) -> Iterator[dict]:
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt", encoding="utf-8") as f:  # type: ignore[operator]
        for line in f:
            if line.strip():
                yield json.loads(line)


def _bool(v, default: bool) -> bool:
    if v is None or v == "None":
        return default
    if isinstance(v, str):
        return v.lower() in ("true", "t", "1")
    return bool(v)


def _set(x: dict, key: str) -> bool:
    return x.get(key) not in (None, "None", "")


def _snapshot(d: Path) -> dict[str, list[PassageRow]]:
    docs_path = d / "documents.jsonl.gz" if (d / "documents.jsonl.gz").exists() else d / "documents.jsonl"
    docs = {x["id"]: x for x in _jsonl(docs_path)}
    rows_path = d / "chunks.jsonl.gz" if (d / "chunks.jsonl.gz").exists() else d / "passages.jsonl.gz"
    out: dict[str, list[PassageRow]] = {}
    for c in _jsonl(rows_path):
        doc = docs.get(c["document_id"])
        if doc is None:
            continue
        out.setdefault(c["document_id"], []).append(PassageRow(
            passage_id=c["id"], document_id=c["document_id"], collection=c.get("collection") or doc["collection"],
            title=doc["title"], author=None if doc.get("author") in (None, "None") else doc["author"],
            reference=c.get("reference") or "", position=int(c.get("position") or 0),
            chapter_label=c.get("chapter_label"), unit_label=None if c.get("unit_label") in (None, "None") else c["unit_label"],
            searchable=_bool(c.get("searchable"), True), retired=_set(c, "retired_at") or _set(c, "superseded_by"),
            document_retired=_set(doc, "retired_at") or _set(doc, "superseded_by"),
            access=doc.get("reader_access") or "full",
            genre=doc.get("genre") if _set(doc, "genre") else None,
            issuer=doc.get("issuer") if _set(doc, "issuer") else None,
            scope_fields_known="genre" in doc and "issuer" in doc))
    return out


def from_snapshot_dirs(dirs: Iterable[Path]) -> list[PassageRow]:
    by_doc: dict[str, list[PassageRow]] = {}
    for d in dirs:
        by_doc.update(_snapshot(Path(d)))
    return [r for doc in sorted(by_doc) for r in by_doc[doc]]


def from_passages(passages: Iterable[Passage]) -> list[PassageRow]:
    return [PassageRow(passage_id=p.passage_id, document_id=p.document_id, collection=p.collection,
                       title=p.document_title, author=p.author, reference=p.reference or "", position=i,
                       searchable=True, retired=p.lifecycle in ("retired", "removed", "moved"),
                       genre=p.genre, issuer=p.issuer, scope_fields_known=False)
            for i, p in enumerate(passages)]
