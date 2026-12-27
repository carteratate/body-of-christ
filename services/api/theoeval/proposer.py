"""The citation proposer (#728): a model reads the catalogue and names passages to look up.

The system prompt is the instructions plus the catalogue (``app.citations.catalogue``) and
carries nothing about the question, so a provider can cache it across questions; the
question is the only user message. The answer is JSON, ``{"citations": [...]}``, and an
empty list is a good answer: nothing here asks for a minimum.

Calls go through a ``ProposerPort``. ``FakeProposer`` answers from a script keyed by question
and is all the tests use; a live port (Luna through OpenAI, Haiku or a frontier model
through Anthropic) waits for Carter's approval to spend.
"""
from __future__ import annotations

import hashlib
import json
import re
import time
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any, Protocol

from app.citations import Citation, CitationIndex
from app.citations.catalogue import Catalogue, Level, build, estimate_tokens

PROMPT_VERSION = "proposer-v1"
# Output cap: MAX_CITATIONS short JSON objects fit well inside it. A reasoning model (Luna)
# spends reasoning tokens from the same cap: settle the cap and effort with its live port.
PROPOSER_MAX_TOKENS = 800
MAX_CITATIONS = 8
QUESTION_MAX_TOKENS = 300       # the longest question budgeted for in worst_case_tokens
# Model aliases. A frontier model is named by its id; there is no default to spend on.
# Production's: Luna for HyDE, Haiku as config.py's hyde/rerank default (priced in cost_tracker).
PROPOSER_MODELS: dict[str, str] = {"luna": "gpt-5.6-luna", "haiku": "claude-haiku-4-5"}

INSTRUCTIONS = f"""You help a search engine over a Catholic theology library. Given a question, name the \
passages of this library most worth reading to answer it: places a theologian would cite.

Answer with JSON only, in this form:
{{"citations": [{{"work": "...", "locator": "...", "author": "..."}}]}}

- "work": when the catalogue below lists works, the title as listed, or the key in work="..." where the \
line starts with one; otherwise the work's usual title.
- "locator": the place in the work, as the catalogue or the conventions show it; "" for a short work.
- "author": the author as listed, else "".
- Order the citations from most to least useful. At most {MAX_CITATIONS}.
- Cite only what you expect this library to hold. If nothing fits, answer {{"citations": []}}: \
an empty list is better than a guess.
"""


@dataclass(frozen=True)
class Completion:
    text: str
    usage: dict[str, int]       # input, output, cache_read, cache_write
    latency_ms: float


class ProposerPort(Protocol):
    def complete(self, *, model: str, system: str, user: str, max_tokens: int) -> Completion: ...


class PortError(RuntimeError):
    """A port's call failed (network, refusal, limit). ``propose`` records it as the error."""


class NotScripted(PortError):
    """The fake holds no answer for this question."""


@dataclass
class FakeProposer:
    """Answers from ``script``: question -> a list of citation dicts, or raw text (to test
    parsing). Every call is kept in ``calls``. Usage is estimated from the prompt, with the
    system prompt counted as a cache read after the first call that sent it."""

    script: Mapping[str, list[dict[str, Any]] | str]
    calls: list[dict[str, Any]] = field(default_factory=list)
    _seen: set[str] = field(default_factory=set)

    def complete(self, *, model: str, system: str, user: str, max_tokens: int) -> Completion:
        self.calls.append({"model": model, "system": system, "user": user, "max_tokens": max_tokens})
        if user not in self.script:
            raise NotScripted(f"no scripted answer for {user!r}")
        answer = self.script[user]
        text = answer if isinstance(answer, str) else json.dumps({"citations": answer})
        sys_tokens = estimate_tokens(system)
        cached = system in self._seen
        self._seen.add(system)
        usage = {"input": estimate_tokens(user), "output": estimate_tokens(text),
                 "cache_read": sys_tokens if cached else 0, "cache_write": 0 if cached else sys_tokens}
        return Completion(text, usage, 0.0)


@dataclass(frozen=True)
class Proposal:
    citations: tuple[Citation, ...]
    usage: dict[str, int]
    model: str
    latency_ms: float
    prompt_hash: str            # hash of the system prompt and the question
    catalogue_version: str
    level: Level
    error: str | None = None    # why there are no citations: the call failed or the answer was unreadable
    dropped: int = 0            # citations past MAX_CITATIONS or without a work
    text: str = ""              # the model's answer as given, to diagnose a parse error
    system_hash: str = ""       # hash of the system prompt alone: calls sharing a prompt cache entry


def model_id(model: str) -> str:
    return PROPOSER_MODELS.get(model, model)


def system_prompt(catalogue: Catalogue) -> str:
    return f"{INSTRUCTIONS}\n{catalogue.text}"


def parse(text: str) -> tuple[list[Citation], str | None, int]:
    """The citations in a model's answer, with an error when it cannot be read. Tolerates a
    code fence or text around the JSON object; never invents a citation."""
    body = re.sub(r"^\s*```(?:json)?\s*|\s*```\s*$", "", text.strip())
    start, end = body.find("{"), body.rfind("}")
    if start < 0 or end < start:
        return [], "no JSON object in the answer", 0
    try:
        data = json.loads(body[start:end + 1])
    except json.JSONDecodeError as e:
        return [], f"the answer is not valid JSON ({e.msg})", 0
    items = data.get("citations") if isinstance(data, dict) else None
    if not isinstance(items, list):
        return [], "the answer has no citations list", 0
    out: list[Citation] = []
    dropped = 0
    for item in items:
        work = item.get("work") if isinstance(item, dict) else None
        if not isinstance(work, str) or not work.strip() or len(out) >= MAX_CITATIONS:
            dropped += 1
            continue
        def text_of(key: str) -> str | None:
            v = item.get(key)
            if isinstance(v, (int, float)) and not isinstance(v, bool):  # a bare 2559 is "2559"
                v = str(v)
            return v.strip() or None if isinstance(v, str) else None
        out.append(Citation(rank=len(out) + 1, work=work.strip(), locator=text_of("locator"),
                            author=text_of("author"), raw=json.dumps(item, ensure_ascii=False, sort_keys=True)))
    return out, None, dropped


class Proposer:
    """Proposes citations for a question over the catalogue of ``index``."""

    def __init__(self, port: ProposerPort, index: CitationIndex):
        self.port = port
        self.index = index
        self._catalogues: dict[tuple[Level, tuple[str, ...]], Catalogue] = {}

    def catalogue(self, level: Level, collections) -> Catalogue:
        key = (level, tuple(sorted(set(collections))))
        if key not in self._catalogues:
            self._catalogues[key] = build(self.index, level, key[1])
        return self._catalogues[key]

    def catalogue_tokens(self, level: Level, collections) -> int:
        return self.catalogue(level, collections).tokens

    def worst_case_tokens(self, level: Level, collections) -> tuple[int, int]:
        """(input, output) tokens a call can use at most, for spending caps: the whole system
        prompt uncached plus the budgeted question (QUESTION_MAX_TOKENS), and the output cap. For
        a longer question, add ``question_tokens(question) - QUESTION_MAX_TOKENS``."""
        return estimate_tokens(system_prompt(self.catalogue(level, collections))) + QUESTION_MAX_TOKENS, \
            PROPOSER_MAX_TOKENS

    @staticmethod
    def question_tokens(question: str) -> int:
        """The input a question adds to ``worst_case_tokens``: the budget, or more for a longer one."""
        return max(QUESTION_MAX_TOKENS, estimate_tokens(question))

    def propose(self, question: str, *, collections, level: Level, model: str) -> Proposal:
        cat = self.catalogue(level, collections)
        system = system_prompt(cat)
        mid = model_id(model)
        digest = hashlib.sha256(f"{PROMPT_VERSION}\n{system}\n{question}".encode()).hexdigest()[:16]
        sys_digest = hashlib.sha256(f"{PROMPT_VERSION}\n{system}".encode()).hexdigest()[:16]
        hashes = {"prompt_hash": f"{PROMPT_VERSION}:{digest}", "system_hash": f"{PROMPT_VERSION}:{sys_digest}"}
        started = time.perf_counter()
        try:
            done = self.port.complete(model=mid, system=system, user=question, max_tokens=PROPOSER_MAX_TOKENS)
        except PortError as e:
            return Proposal((), {}, mid, (time.perf_counter() - started) * 1000, catalogue_version=cat.version,
                            level=level, error=f"the call failed: {e}", **hashes)
        latency = done.latency_ms or (time.perf_counter() - started) * 1000
        citations, error, dropped = parse(done.text)
        return Proposal(tuple(citations), dict(done.usage), mid, latency, catalogue_version=cat.version,
                        level=level, error=error, dropped=dropped, text=done.text, **hashes)
