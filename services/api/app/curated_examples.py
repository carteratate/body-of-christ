"""Curated example searches for first-time visitors (pre-outreach sprint WS5).

`curated_examples.json` beside this file is the one definition: each example's slug,
question and label, and its passages in order, named by chunk ID and document ID with
the reference and a SHA-256 of the text Carter approved. No passage text is stored
here: `GET /v1/examples/{slug}` (`routes/examples.py`) reads it from the corpus, so a
card always shows the exact stored wording, and drops a passage whose live row no
longer matches the definition.

The definition is also the whole of the guest reader exception: a visitor without an
account may open the reader for a document named here, and only while it is
`reader_access = 'full'` (`routes/documents.require_document_access`).
"""
from __future__ import annotations

import json
import re
import uuid
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from app.rag.constants import VALID_COLLECTIONS

DEFINITION_PATH = Path(__file__).with_name("curated_examples.json")

_SLUG = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
_SHA256 = re.compile(r"^[0-9a-f]{64}$")


@dataclass(frozen=True)
class ExamplePassage:
    chunk_id: str
    document_id: str
    collection: str
    reference: str
    content_sha256: str | None = None
    expanded: bool = False
    # A passage that moved (a `corpus_redirects` row) is shown at its new place only
    # when this is set, and only within the same document.
    follow_moves: bool = False


@dataclass(frozen=True)
class Example:
    slug: str
    question: str
    label: str
    passages: tuple[ExamplePassage, ...]


class DefinitionError(ValueError):
    pass


def _uuid(value, where: str) -> str:
    try:
        return str(uuid.UUID(str(value)))
    except ValueError as exc:
        raise DefinitionError(f"{where}: not a UUID: {value!r}") from exc


def parse(raw: dict) -> dict[str, Example]:
    """The examples by slug, checked. Raises DefinitionError on any malformed entry."""
    examples: dict[str, Example] = {}
    for item in raw.get("examples", []):
        slug = item.get("slug")
        if not isinstance(slug, str) or not _SLUG.match(slug) or len(slug) > 60:
            raise DefinitionError(f"bad slug: {slug!r}")
        if slug in examples:
            raise DefinitionError(f"duplicate slug: {slug}")
        question, label = item.get("question"), item.get("label", "Example")
        if not isinstance(question, str) or not question.strip():
            raise DefinitionError(f"{slug}: question is required")
        passages = []
        for i, p in enumerate(item.get("passages", [])):
            where = f"{slug} passage {i + 1}"
            collection = p.get("collection")
            if collection not in VALID_COLLECTIONS:
                raise DefinitionError(f"{where}: unknown collection {collection!r}")
            reference = p.get("reference")
            if not isinstance(reference, str) or not reference:
                raise DefinitionError(f"{where}: reference is required")
            sha = p.get("content_sha256")
            if sha is not None and not (isinstance(sha, str) and _SHA256.match(sha)):
                raise DefinitionError(f"{where}: content_sha256 must be 64 hex digits")
            passages.append(ExamplePassage(
                chunk_id=_uuid(p.get("chunk_id"), where),
                document_id=_uuid(p.get("document_id"), where),
                collection=collection, reference=reference, content_sha256=sha,
                expanded=bool(p.get("expanded", False)),
                follow_moves=bool(p.get("follow_moves", False)),
            ))
        if len(passages) < 2:
            raise DefinitionError(f"{slug}: needs at least two passages")
        if len({p.chunk_id for p in passages}) != len(passages):
            raise DefinitionError(f"{slug}: a passage is listed twice")
        if sum(p.expanded for p in passages) > 1:
            raise DefinitionError(f"{slug}: at most one passage starts expanded")
        examples[slug] = Example(slug, question.strip(), label, tuple(passages))
    return examples


@lru_cache(maxsize=1)
def examples() -> dict[str, Example]:
    return parse(json.loads(DEFINITION_PATH.read_text(encoding="utf-8")))


def get(slug: str) -> Example | None:
    return examples().get(slug)


@lru_cache(maxsize=1)
def document_ids() -> frozenset[str]:
    """Every document an example names: the only documents the guest reader exception
    covers."""
    return frozenset(p.document_id for e in examples().values() for p in e.passages)
