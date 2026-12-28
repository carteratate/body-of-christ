"""Parse stage: build a published collection's Documents as a publish would, through
`publication.build` (its adapters, removals, document facts and checks)."""
from __future__ import annotations

import publication
from model import Document

# The publish's own table, so a source added there is covered here too.
BUILDERS = publication.SOURCE_ADAPTERS


def parse(collection: str) -> list[Document]:
    return publication.build(collection, source_adapters=BUILDERS)
