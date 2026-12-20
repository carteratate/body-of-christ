"""Load a committed fixture and check that it holds together.

A fixture is one directory under ``theoeval/fixtures/``: the hand-written ``spec.json``,
``passages.jsonl`` and ``texts.jsonl`` (public-domain passage text keyed by hash), and the
records ``fixture_build`` generates from the spec. :func:`load_fixture` validates every
record against its schema and the links between them, so every workstream reads the same
thing or fails loudly. A fixture never needs credentials or the network.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from theoeval.artifacts import latest_attempts, read_jsonl
from theoeval.fixture_build import FIXTURES
from theoeval.hashing import sha256
from theoeval.records import (
    ArmConfig,
    Attempt,
    Case,
    Judgment,
    Manifest,
    Passage,
    ProviderSpan,
    StageEvent,
)


class FixtureError(ValueError):
    pass


_CUTS = frozenset({"dropped", "merged", "not_selected"})


@dataclass(frozen=True)
class Loss:
    """A passage that reached an attempt but was not displayed, and the stage that cut it."""

    passage: Passage
    event: StageEvent


@dataclass(frozen=True)
class Fixture:
    name: str
    spec: dict
    case: Case
    manifest: Manifest
    passages: dict[str, Passage]
    texts: dict[str, str]
    attempts: list[Attempt]
    stage_events: list[StageEvent]
    provider_spans: list[ProviderSpan]
    judgments: list[Judgment]

    @property
    def arms(self) -> tuple[ArmConfig, ...]:
        return self.manifest.arms

    def attempt_for(self, arm_id: str, repetition: int = 0) -> Attempt:
        for a in latest_attempts(self.attempts):
            if a.arm_id == arm_id and a.repetition == repetition:
                return a
        raise KeyError(arm_id)

    def events(self, attempt_id: str) -> list[StageEvent]:
        return sorted((e for e in self.stage_events if e.attempt_id == attempt_id), key=lambda e: e.stage_seq)

    def displayed(self, attempt_id: str) -> list[Passage]:
        shown = [e for e in self.events(attempt_id) if e.stage == "display" and e.decision == "kept"]
        return [self.passages[e.passage_id] for e in sorted(shown, key=lambda e: e.output_rank or 0)]

    def losses(self, attempt_id: str) -> list[Loss]:
        """Every passage the attempt saw but did not display, with its first cutting event.

        Only ``dropped``, ``merged`` and ``not_selected`` cut. A passage ``added`` by a later
        stage was not lost there, and ``attached`` context shown with a card was never a
        candidate to lose.
        """
        shown = {p.passage_id for p in self.displayed(attempt_id)}
        out: dict[str, Loss] = {}
        for e in self.events(attempt_id):
            if e.passage_id in shown or e.passage_id in out:
                continue
            if e.decision in _CUTS:
                out[e.passage_id] = Loss(self.passages[e.passage_id], e)
        return list(out.values())

    def text(self, passage_id: str) -> str:
        return self.texts[self.passages[passage_id].content_sha256]

    def passage_grade(self, passage_id: str) -> int | None:
        """The fixture's one synthetic raw-context grade. Not a pool lookup: a real pool holds
        repetitions and both context variants, which 2D aggregates."""
        for j in self.judgments:
            if (j.task == "passage" and j.passage_id == passage_id and j.status == "valid"
                    and j.context_variant == "raw" and j.repetition == 0):
                return j.grade
        return None


def _jsonl(path: Path, kind):
    result = read_jsonl(path, kind)
    if result.torn_tail:
        raise FixtureError(f"{path} ends in a torn line")
    return result.records


def load_fixture(name: str, root: Path = FIXTURES) -> Fixture:
    d = root / name
    if not (d / "spec.json").exists():
        raise FixtureError(f"no fixture {name!r} under {root}")
    spec = json.loads((d / "spec.json").read_text("utf-8"))

    case = Case.model_validate(spec["case"])
    manifest = Manifest.model_validate({**spec["manifest"], "arms": spec["arms"]})
    passages = {p.passage_id: p for p in _jsonl(d / "passages.jsonl", Passage)}
    texts: dict[str, str] = {}
    for line in (d / "texts.jsonl").read_text("utf-8").splitlines():
        if line:
            row = json.loads(line)
            if sha256(row["content"]) != row["content_sha256"]:
                raise FixtureError(f"text {row['content_sha256'][:12]} does not match its hash")
            texts[row["content_sha256"]] = row["content"]

    fx = Fixture(
        name=name,
        spec=spec,
        case=case,
        manifest=manifest,
        passages=passages,
        texts=texts,
        attempts=_jsonl(d / "attempts.jsonl", Attempt),
        stage_events=_jsonl(d / "stage_events.jsonl", StageEvent),
        provider_spans=_jsonl(d / "provider_spans.jsonl", ProviderSpan),
        judgments=_jsonl(d / "judgments.jsonl", Judgment),
    )
    _check_links(fx)
    return fx


def _check_links(fx: Fixture) -> None:
    arm_ids = {a.arm_id for a in fx.arms}
    attempt_ids = {a.attempt_id for a in fx.attempts}
    for p in fx.passages.values():
        if p.content_sha256 not in fx.texts:
            raise FixtureError(f"passage {p.passage_id} has no text")
        if p.access != "full":
            raise FixtureError(f"passage {p.passage_id} is {p.access}; a committed fixture holds only full-access text")
    for a in fx.attempts:
        if a.arm_id not in arm_ids:
            raise FixtureError(f"attempt {a.attempt_id} names unknown arm {a.arm_id}")
        if a.case_id != fx.case.case_id or a.run_id != fx.manifest.run_id:
            raise FixtureError(f"attempt {a.attempt_id} belongs to another case or run")
        if a.source != "fixture":
            raise FixtureError(f"attempt {a.attempt_id} is {a.source}, not fixture")
    for e in fx.stage_events:
        if e.attempt_id not in attempt_ids:
            raise FixtureError(f"stage event for unknown attempt {e.attempt_id}")
        if e.passage_id not in fx.passages:
            raise FixtureError(f"stage event for unknown passage {e.passage_id}")
    for s in fx.provider_spans:
        if s.billing != "fake":
            raise FixtureError(f"span {s.span_id} bills as {s.billing}; a fixture holds only fake spans")
    for j in fx.judgments:
        if j.backend != "synthetic":
            raise FixtureError(f"judgment {j.judgment_id} is {j.backend}; fixture grades must be marked synthetic")
        if j.passage_id is not None and j.passage_id not in fx.passages:
            raise FixtureError(f"judgment for unknown passage {j.passage_id}")
