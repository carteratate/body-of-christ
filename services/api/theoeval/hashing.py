"""The hash recipes every workstream must agree on.

A judgment names what it judged only by hash (the judge never sees identities), so the
runner that displays a set, the judge queue that grades it (2C) and the scorer that joins
grades back to arms (2D) must build the same hash from the same facts. These functions
are that agreement; build a hash anywhere else and the joins break silently.

``RECIPE_VERSION`` goes into every hash. Change a recipe and you must bump it, so hashes
built under the old recipe can never match new ones by accident: an old judgment is then
simply not reused, never mis-joined.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Sequence

from theoeval.records import Passage

RECIPE_VERSION = 1

# What the judge sees about a passage besides its text. A republish that corrects any of
# these (an attribution, a voice) changes the subject, so the old grade is not reused.
JUDGE_VISIBLE_FACTS = ("reference", "document_title", "author", "speaker", "role", "voice", "date", "genre", "issuer")


def sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _h(*parts: object) -> str:
    return sha256(json.dumps([RECIPE_VERSION, *parts]))


def passage_subject_hash(passage: Passage, context_sha256: str | None = None) -> str:
    """A passage as the judge read it: text, judge-visible facts, and attached context."""
    facts = {k: getattr(passage, k) for k in JUDGE_VISIBLE_FACTS}
    return _h("passage", passage.content_sha256, facts, context_sha256)


def set_hash(case_id: str, subject_hashes: Sequence[str]) -> str:
    """An ordered displayed set, built from each card's subject hash (not its ID), so a
    card whose text or attribution changed makes a different set."""
    return _h("set", case_id, list(subject_hashes))


def request_hash(
    case_id: str,
    task: str,
    subject_hash: str,
    rubric_version: str,
    *,
    model: str | None,
    effort: str | None,
    context_variant: str | None = None,
    subject_hash_b: str | None = None,
) -> str:
    """One judge request. Equal hashes mean a cached judgment may be reused: same question,
    subject, context variant, rubric, model and effort. A fresh repetition is still drawn
    again; this key never stands in for a new draw.

    It hashes ``case_id``, not the question text: a case's question never changes under its
    ID (a reworded question is a new case), which is what makes this "identical question"."""
    if task == "passage" and context_variant is None:
        raise ValueError("a passage request names its context variant (raw or displayed)")
    return _h("request", case_id, task, subject_hash, subject_hash_b, context_variant, rubric_version, model, effort)
