"""What the judge may see, and the check that nothing else got through.

A :class:`JudgeItem` is built from a :class:`~theoeval.records.Passage` by whitelist: its
text, the judge-visible facts in ``hashing.JUDGE_VISIBLE_FACTS`` (the same facts the subject
hash covers) and, for the displayed variant, the reader-visible attached context. Nothing
else is copied: no pipeline or arm name, score, rank, cost, survival, overlap, collection,
passage or document ID, hash or filename. The anonymous ID is assigned per job, and the map
back to the real passage stays in the job record, which never reaches the judge.

Before a prompt is sent, :func:`assert_no_leaks` scans it for every identity the runner
holds (passage and document IDs, text and context hashes, the run ID, arm and pipeline
names, anything shaped like a file name) as a second line of defence. Attempt and case IDs
are never rendered into a prompt, so they are not scanned for.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from typing import Protocol

from theoeval.hashing import JUDGE_VISIBLE_FACTS, sha256
from theoeval.records import ContextVariant, Passage


class LeakError(RuntimeError):
    """A judge prompt contained an identity the judge must never see."""


class Ineligible(ValueError):
    """A passage may not be sent to a judge (retired, held, unavailable text)."""


class TextStore(Protocol):
    def get(self, content_sha256: str) -> str | None: ...


@dataclass(frozen=True)
class DictTextStore:
    texts: dict[str, str]

    def get(self, content_sha256: str) -> str | None:
        return self.texts.get(content_sha256)


@dataclass(frozen=True)
class JudgeItem:
    """One passage as the judge reads it. ``facts`` holds only judge-visible facts."""

    anon_id: str
    text: str
    facts: dict[str, str | None]
    context: str | None = None


# Lifecycles whose text may still be shown. A retired, moved, removed or held passage is
# never sent: the plan forbids exposing it beyond current policy.
_SENDABLE = frozenset({"live"})


def judge_item(
    passage: Passage,
    anon_id: str,
    texts: TextStore,
    variant: ContextVariant,
    recheck: Callable[[Passage], bool] | None = None,
) -> JudgeItem:
    """Build what the judge sees of one passage, or raise :class:`Ineligible`.

    An excerpt-only passage is allowed: excerpt means the whole stored passage, never the
    surrounding document, and the passage is exactly what is stored. ``recheck`` is the
    caller's access check at transmission time (the corpus may have changed since the run).
    """
    if passage.lifecycle not in _SENDABLE:
        raise Ineligible(f"{passage.lifecycle} passage is never sent to a judge")
    if recheck is not None and not recheck(passage):
        raise Ineligible("access recheck refused the passage")
    text = texts.get(passage.content_sha256)
    if text is None:
        raise Ineligible("passage text is unavailable at this hash")
    if sha256(text) != passage.content_sha256:
        raise Ineligible("the stored text does not match the passage's hash")
    context = None
    if variant == "displayed" and passage.context_sha256 is not None:
        context = texts.get(passage.context_sha256)
        if context is None:
            raise Ineligible("attached context is unavailable at this hash")
        if sha256(context) != passage.context_sha256:
            raise Ineligible("the stored context does not match its hash")
    facts = {k: getattr(passage, k) for k in JUDGE_VISIBLE_FACTS}
    return JudgeItem(anon_id=anon_id, text=text, facts=facts, context=context)


def identities(passages: Iterable[Passage], extra: Iterable[str | None] = ()) -> set[str]:
    """Every identity string a prompt about these passages must not contain."""
    out: set[str] = set()
    for p in passages:
        # IDs and hashes only. Anchors, chapter keys and work IDs are often plain citation
        # text ("viii", "iv.ix") that the passage itself may contain, and they reveal nothing
        # the judge-visible reference does not.
        for v in (p.passage_id, p.document_id, p.content_sha256, p.context_sha256):
            if v:
                out.add(v)
    out.update(v for v in extra if v)
    return out


_FILENAME = re.compile(r"[\w.-]+\.(?:jsonl|json|parquet|duckdb|py)\b")


def assert_no_leaks(prompt: str, forbidden: Iterable[str]) -> None:
    """Refuse a prompt that contains any forbidden identity, or anything shaped like a
    file name. Matches whole tokens, so a short arm ID does not match inside a word."""
    hits = []
    for token in forbidden:
        if len(token) < 3:
            continue  # too short to test meaningfully; IDs this short are not used
        if token in prompt and re.search(rf"(?<![\w-]){re.escape(token)}(?![\w-])", prompt):
            hits.append(token)
    m = _FILENAME.search(prompt)
    if m:
        hits.append(m.group(0))
    if hits:
        # Name how many, never the tokens themselves: the message may be logged.
        raise LeakError(f"judge prompt contains {len(hits)} forbidden identit{'y' if len(hits) == 1 else 'ies'}")
