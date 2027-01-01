"""Question pages: public pages of chosen passages for one question (/questions/<slug>).

`curated_examples.json` beside this file is the one definition, and adding a question is
a change to that file alone. Each entry has a short permanent `id`, the `slug` in its
address, the question, a description for search engines and shared links, and its passages
in order, named by chunk ID and document ID with the reference, a SHA-256 of the approved
text and the reason shown under it. `scripts/question_page.py` fills in everything about a
passage but its chunk ID. No passage text is stored here: `GET /v1/examples/{name}`
(`routes/examples.py`) reads it from the corpus, so a card always shows the exact stored
wording, and drops a passage, with its reason, whose live row no longer matches.

The definition is also the whole of the guest reader exception: a visitor without an
account may open the reader for a document named here, and only while it is
`reader_access = 'full'` (`routes/documents.require_document_access`). An excerpt-only
document may be named here for its passage; that never opens it.
"""
from __future__ import annotations

import json
import re
import uuid
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from app.rag.constants import VALID_COLLECTIONS

# In a history entry's `filters`: the ID of the question page it opens.
HISTORY_KEY = "question"

DEFINITION_PATH = Path(__file__).with_name("curated_examples.json")

_SLUG = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
_SHA256 = re.compile(r"^[0-9a-f]{64}$")


@dataclass(frozen=True)
class ExamplePassage:
    chunk_id: str
    document_id: str
    collection: str
    reference: str
    content_sha256: str
    reason: str
    expanded: bool = False


@dataclass(frozen=True)
class Example:
    # Permanent: history entries, visitor numbers and pages open since before the
    # question had an address of its own name it by this.
    id: str
    slug: str
    question: str
    description: str
    passages: tuple[ExamplePassage, ...]


class DefinitionError(ValueError):
    pass


def _uuid(value, where: str) -> str:
    try:
        return str(uuid.UUID(str(value)))
    except ValueError as exc:
        raise DefinitionError(f"{where}: not a UUID: {value!r}") from exc


def _text(item: dict, key: str, where: str) -> str:
    value = item.get(key)
    if not isinstance(value, str) or not value.strip():
        raise DefinitionError(f"{where}: {key} is required")
    return value.strip()


def _name(item: dict, key: str, longest: int, taken: set[str]) -> str:
    value = item.get(key)
    if not isinstance(value, str) or not _SLUG.match(value) or len(value) > longest:
        raise DefinitionError(f"bad {key}: {value!r}")
    if value in taken:
        raise DefinitionError(f"duplicate name: {value}")
    return value


def parse(raw: dict) -> dict[str, Example]:
    """The questions by ID, checked. Raises DefinitionError on any malformed entry."""
    examples: dict[str, Example] = {}
    taken: set[str] = set()
    for item in raw.get("examples", []):
        example_id = _name(item, "id", 40, taken)
        slug = _name(item, "slug", 100, taken)
        taken |= {example_id, slug}
        question = _text(item, "question", slug)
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
            if not (isinstance(sha, str) and _SHA256.match(sha)):
                raise DefinitionError(f"{where}: content_sha256 must be 64 hex digits")
            passages.append(ExamplePassage(
                chunk_id=_uuid(p.get("chunk_id"), where),
                document_id=_uuid(p.get("document_id"), where),
                collection=collection, reference=reference, content_sha256=sha,
                reason=_text(p, "reason", where),
                expanded=bool(p.get("expanded", False)),
            ))
        if len(passages) < 2:
            raise DefinitionError(f"{slug}: needs at least two passages")
        if len({p.chunk_id for p in passages}) != len(passages):
            raise DefinitionError(f"{slug}: a passage is listed twice")
        if sum(p.expanded for p in passages) > 1:
            raise DefinitionError(f"{slug}: at most one passage starts expanded")
        examples[example_id] = Example(
            example_id, slug, question, _text(item, "description", slug), tuple(passages))
    return examples


@lru_cache(maxsize=1)
def examples() -> dict[str, Example]:
    return parse(json.loads(DEFINITION_PATH.read_text(encoding="utf-8")))


def get(name: str) -> Example | None:
    """A question by its ID or its address."""
    known = examples()
    return known.get(name) or next((e for e in known.values() if e.slug == name), None)


@lru_cache(maxsize=1)
def document_ids() -> frozenset[str]:
    """Every document a question names: the only documents the guest reader exception
    covers."""
    return frozenset(p.document_id for e in examples().values() for p in e.passages)


@lru_cache(maxsize=1)
def passage_ids() -> frozenset[uuid.UUID]:
    """Every passage a question page names."""
    return frozenset(uuid.UUID(p.chunk_id) for e in examples().values() for p in e.passages)
