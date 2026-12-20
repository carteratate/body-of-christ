"""The hash recipes every workstream must agree on.

A judgment names what it judged only by hash (the judge never sees identities), so the
runner that displays a set, the judge queue that grades it (2C) and the scorer that joins
grades back to arms (2D) must build the same hash from the same facts. These functions
are that agreement; build a hash anywhere else and the joins break silently.
"""

from __future__ import annotations

import hashlib
import json


def sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def passage_subject_hash(content_sha256: str, context_sha256: str | None = None) -> str:
    """A passage as the judge read it: its text alone, or its text with attached context."""
    if context_sha256 is None:
        return content_sha256
    return sha256(json.dumps(["passage+context", content_sha256, context_sha256]))


def set_hash(case_id: str, passage_ids: list[str]) -> str:
    """An ordered displayed set, as the set and preference judges read it."""
    return sha256(json.dumps([case_id, list(passage_ids)]))


def request_hash(case_id: str, task: str, subject_hash: str, rubric_version: str, subject_hash_b: str | None = None) -> str:
    """One judge request. Equal hashes mean a cached judgment may be reused (same question,
    text, context and rubric); a fresh repetition must still be drawn again.

    It hashes ``case_id``, not the question text: a case's question never changes under its
    ID (a reworded question is a new case), which is what makes this "identical question"."""
    return sha256(json.dumps([case_id, task, subject_hash, subject_hash_b, rubric_version]))
