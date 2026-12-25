"""The frozen input of one question: everything the final selection can see, saved once.

A :class:`Frozen` holds the candidates exactly as they reached the final ranking step
(after Cohere and seat allocation) with their full text and card facts, every Cohere
score behind them, the one shuffled card order both prompts are shown, and what the later
steps look up while they run: the vectors of possible near-duplicates, the Summa articles
that complete a passage, and each document's reader access. With it every setup replays
offline, from the same bytes.

Files are written once (``experiments/exp006/frozen/<case>.json`` under the evaluation
home) and carry the hash of their own content.
"""

from __future__ import annotations

import dataclasses
import json
import random
from dataclasses import dataclass, field
from functools import cached_property
from pathlib import Path
from typing import Any

from app.rag.steps.types import RankedChunk

from theoeval.artifacts import ArtifactError, _inside_git, atomic_write_text, default_home
from theoeval.final_selection import EXPERIMENT
from theoeval.hashing import sha256

FORMAT = 1


def experiment_dir(home: Path | None = None, *parts: str, experiment: str | None = None) -> Path:
    root = (home or default_home()).resolve()
    if (repo := _inside_git(root)) is not None:
        raise ArtifactError(f"experiment inputs stay outside Git; {root} is inside {repo}")
    return root.joinpath("experiments", experiment or EXPERIMENT, *parts)


def canonical(value: Any) -> str:
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def card_order(case_id: str, pool: list[str]) -> list[str]:
    """The order the model reads the cards in. Production shuffles them afresh each time and
    does not record how; here one seeded shuffle is saved, so both prompts read the same."""
    order = list(pool)
    random.Random(f"{EXPERIMENT}:{case_id}").shuffle(order)
    return order


@dataclass(frozen=True)
class Frozen:
    case_id: str
    question: str
    collections: tuple[str, ...]
    quota: int
    corpus: dict[str, str]
    pipeline: str
    source: dict[str, Any]          # the run, attempt and stored retrieval it was rebuilt from
    code: dict[str, str]            # hashes of the production code that seated the candidates
    scored: list[dict[str, Any]]    # every Cohere-scored candidate, best score first
    pool: list[str]                 # the seated ones, in the order the final step received them
    order: list[str]                # the same, as the model's cards are laid out
    vectors: dict[str, list[float]] = field(default_factory=dict)
    prefixed: list[str] = field(default_factory=list)
    summa: list[dict[str, Any]] = field(default_factory=list)
    access: dict[str, str] = field(default_factory=dict)
    format: int = FORMAT

    def body(self) -> dict[str, Any]:
        return {f.name: getattr(self, f.name) for f in dataclasses.fields(self)}

    @cached_property
    def digest(self) -> str:
        return sha256(canonical(self.body()))

    @cached_property
    def _by_id(self) -> dict[str, dict[str, Any]]:
        return {c["chunk_id"]: c for c in self.scored}

    def chunk(self, chunk_id: str) -> RankedChunk:
        return RankedChunk(**self._by_id[chunk_id])

    def pool_chunks(self) -> list[RankedChunk]:
        """Fresh copies, so no setup can change what another one reads."""
        return [self.chunk(i) for i in self.pool]

    def scored_chunks(self) -> list[RankedChunk]:
        return [RankedChunk(**c) for c in self.scored]

    def articles(self) -> dict[tuple[str, str], list[RankedChunk]]:
        return {(a["document_id"], a["chapter_key"]): [RankedChunk(**p) for p in a["parts"]] for a in self.summa}

    def check(self) -> None:
        """Refuse an input that is not one whole pool."""
        if len(self._by_id) != len(self.scored):
            raise ArtifactError(f"{self.case_id}: a candidate is scored twice")
        if not self.pool or len(set(self.pool)) != len(self.pool) or set(self.pool) - set(self._by_id):
            raise ArtifactError(f"{self.case_id}: the pool is empty, repeats a passage or holds an unscored one")
        if sorted(self.order) != sorted(self.pool) or self.order != card_order(self.case_id, self.pool):
            raise ArtifactError(f"{self.case_id}: the card order is not the recorded shuffle of the pool")
        if any(c["score_source"] != "cohere" for c in self.scored):
            raise ArtifactError(f"{self.case_id}: a candidate has a stand-in score, not Cohere's")
        if missing := {c["document_id"] for c in self.scored} - set(self.access):
            raise ArtifactError(f"{self.case_id}: no reader access for {len(missing)} documents")


def path_for(case_id: str, home: Path | None = None, folder: str = "frozen", *, experiment: str | None = None) -> Path:
    return experiment_dir(home, folder, experiment=experiment) / f"{case_id}.json"


def write(frozen: Frozen, home: Path | None = None, folder: str = "frozen", *, experiment: str | None = None) -> Path:
    """Save once. The same content again is fine; different content is refused."""
    frozen.check()
    path = path_for(frozen.case_id, home, folder, experiment=experiment)
    if path.exists():
        if read(frozen.case_id, home, folder, experiment=experiment).digest != frozen.digest:
            raise ArtifactError(f"{frozen.case_id} is already frozen with other content; frozen inputs never change")
        return path
    # Through JSON first: a tuple saved is a list read, and the digest must survive that.
    atomic_write_text(path, canonical({"digest": frozen.digest, "frozen": frozen.body()}) + "\n")
    read(frozen.case_id, home, folder, experiment=experiment)
    return path


def read(case_id: str, home: Path | None = None, folder: str = "frozen", *, experiment: str | None = None) -> Frozen:
    raw = json.loads((experiment_dir(home, folder, experiment=experiment) / f"{case_id}.json").read_text("utf-8"))
    body = raw["frozen"]
    if body.get("format") != FORMAT:
        raise ArtifactError(f"{case_id}: frozen format {body.get('format')}; this code reads {FORMAT}")
    frozen = Frozen(**{**body, "collections": tuple(body["collections"])})
    if frozen.digest != raw["digest"]:
        raise ArtifactError(f"{case_id}: the frozen input was changed after it was saved")
    frozen.check()
    return frozen


def frozen_ids(home: Path | None = None, folder: str = "frozen", *, experiment: str | None = None) -> list[str]:
    return sorted(p.stem for p in experiment_dir(home, folder, experiment=experiment).glob("*.json"))
