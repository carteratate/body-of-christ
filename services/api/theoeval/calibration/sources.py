"""Captured runs that calibration draws its questions, passages and sets from (read-only).

A source is a run directory a traced run wrote (``artifacts.RunDir``) plus its text store,
``texts.jsonl`` beside the records: one ``{"content_sha256", "content"}`` object per line,
the format the fixtures use. Text is checked against its hash on load, so a substituted
text fails loudly instead of being judged under an old hash.
"""

from __future__ import annotations

import json
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path

from theoeval.artifacts import ArtifactError, RunDir, latest_attempts
from theoeval.hashing import sha256
from theoeval.records import Attempt, Manifest, Passage, StageEvent, corpus_doubtful

TEXTS = "texts.jsonl"

# Stages that can cut a passage before a live run records it: only their events name it.
EARLY_STAGES = frozenset({"retrieve:fts", "retrieve:query", "retrieve:hyde", "fuse"})

# Stages after which a cut counts as "late": the passage survived retrieval and fusion and
# was lost in reranking, trimming or display.
LATE_STAGES = frozenset({
    "cohere", "seat_trim", "quota_cap", "listwise", "dedup", "source_cap", "collection_guarantee",
    "min_floor", "display",
})


class JsonlTextStore:
    """Passage text by content hash, from a ``texts.jsonl`` file, each line hash-checked."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self.texts: dict[str, str] = {}
        if not path.exists():
            return
        lines = path.read_text("utf-8").split("\n")
        # Split on newline only: str.splitlines() also breaks on U+2028, U+2029 and NEL,
        # which passage text may hold. The last piece has no newline: empty, or a line a
        # crash left half-written, which is skipped as artifacts.py's readers skip one.
        for n, line in enumerate(lines[:-1], start=1):
            if not line:
                continue
            row = json.loads(line)
            if sha256(row["content"]) != row["content_sha256"]:
                raise ArtifactError(f"{path}:{n}: text does not match its hash")
            self.texts[row["content_sha256"]] = row["content"]

    def get(self, content_sha256: str) -> str | None:
        return self.texts.get(content_sha256)


def write_texts(path: Path, texts: dict[str, str]) -> None:
    from theoeval.artifacts import atomic_write_text

    atomic_write_text(path, "".join(
        json.dumps({"content_sha256": h, "content": t}, ensure_ascii=False) + "\n" for h, t in sorted(texts.items())
    ))


@dataclass(frozen=True)
class Sighting:
    """Everything one source saw of one passage for one case."""

    passage: Passage
    displayed: bool
    best_rank: int | None  # best rank any stage gave it (1 is best)
    display_position: int | None  # best position it was shown at, 1-based
    late_cut: bool  # cut by a stage after fusion
    attempts: tuple[str, ...] = ()


@dataclass
class Source:
    run_id: str
    manifest: Manifest
    attempts: list[Attempt]
    events: dict[str, list[StageEvent]]
    passages: dict[str, Passage]
    texts: JsonlTextStore
    _sightings: dict[str, dict[str, Sighting]] = field(default_factory=dict, repr=False)

    @classmethod
    def load(cls, run_id: str, home: Path | None = None) -> Source:
        run = RunDir.open(run_id, home)
        events: dict[str, list[StageEvent]] = defaultdict(list)
        for e in run.iter(StageEvent):
            events[e.attempt_id].append(e)
        for evs in events.values():
            evs.sort(key=lambda e: e.stage_seq)
        passages = {p.passage_id: p for p in run.iter(Passage)}
        if not (run.path / TEXTS).exists():
            raise ArtifactError(f"run {run_id} has no {TEXTS}: calibration cannot show the judge its passages")
        return cls(run_id=run_id, manifest=run.manifest(), 
                   attempts=[a for a in latest_attempts(run.iter(Attempt)) if not corpus_doubtful(a)],
                  
                   events=dict(events), passages=passages, texts=JsonlTextStore(run.path / TEXTS))

    def arm_of(self, attempt_id: str) -> str:
        return next(a.arm_id for a in self.attempts if a.attempt_id == attempt_id)

    def case_attempts(self, case_id: str) -> list[Attempt]:
        """Completed attempts of one case that displayed something, in run order."""
        return [a for a in self.attempts if a.case_id == case_id and a.completion in ("completed", "degraded")
                and self.displayed(a.attempt_id)]

    def has_text(self, p: Passage) -> bool:
        return self.texts.get(p.content_sha256) is not None and (
            p.context_sha256 is None or self.texts.get(p.context_sha256) is not None)

    def displayed(self, attempt_id: str) -> list[Passage]:
        shown = [e for e in self.events.get(attempt_id, ()) if e.stage == "display" and e.decision in ("kept", "added")]
        return [self.passages[e.passage_id] for e in sorted(shown, key=lambda e: e.output_rank or 0)]

    def sightings(self, case_id: str) -> dict[str, Sighting]:
        """Every passage any attempt of the case saw (attached context excluded)."""
        if case_id in self._sightings:
            return self._sightings[case_id]
        acc: dict[str, dict] = {}
        for a in self.attempts:
            if a.case_id != case_id:
                continue
            shown = {p.passage_id: n + 1 for n, p in enumerate(self.displayed(a.attempt_id))}
            for e in self.events.get(a.attempt_id, ()):
                if e.decision == "attached" or (e.passage_id not in self.passages and e.stage in EARLY_STAGES):
                    continue  # context, or a passage the merge cut (a live run records no more of it)
                row = acc.setdefault(e.passage_id, {"displayed": False, "best": None, "pos": None, "late": False, "att": []})
                if a.attempt_id not in row["att"]:
                    row["att"].append(a.attempt_id)
                rank = e.output_rank or e.input_rank
                if rank is not None and (row["best"] is None or rank < row["best"]):
                    row["best"] = rank
                if e.passage_id in shown:
                    row["displayed"] = True
                    pos = shown[e.passage_id]
                    row["pos"] = pos if row["pos"] is None else min(row["pos"], pos)
                elif e.decision in ("dropped", "not_selected", "merged") and e.stage in LATE_STAGES:
                    row["late"] = True
        out = {
            pid: Sighting(self.passages[pid], r["displayed"], r["best"], r["pos"], r["late"] and not r["displayed"],
                          tuple(r["att"]))
            for pid, r in acc.items() if pid in self.passages
        }
        self._sightings[case_id] = out
        return out
