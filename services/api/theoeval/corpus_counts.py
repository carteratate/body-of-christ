"""How many passages each collection holds: the top of the question page's funnel.

A run records what its searches found, not the size of what they searched, so the dashboard
reads a dated count of the live corpus kept in ``suites/corpus_counts.json``. This module only
reads that file; ``services/api/scripts/count_corpus_passages.py`` makes it (theoeval never imports a
database client).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

PATH = Path(__file__).parent / "suites" / "corpus_counts.json"


def load(path: Path = PATH) -> dict[str, Any]:
    return json.loads(path.read_text("utf-8"))
