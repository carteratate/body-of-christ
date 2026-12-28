"""Before anything is bought: both sides run what they should, and the only differences are PR #882's.

``made_up`` stands in for the three provider calls, so production's own code runs the 75 searches for nothing
and what it would send can be read. The library is read live, as it will be for the real answers.
"""

from __future__ import annotations

import contextlib
import json
import random
import subprocess
from collections.abc import Iterator, Mapping
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest import mock

from theoeval.artifacts import ArtifactError, atomic_write_text
from theoeval.hashing import sha256
from theoeval.model_comparison.answers import Store
from theoeval.rerank_ab import EXPERIMENT, live
from theoeval.rerank_ab.sheet import differences, overridden, sheet

BEFORE, SWITCH = "8e38d1ce", "4ec4cb75"  # master just before PR #882, and its merge


@contextlib.contextmanager
def made_up(seed: str, score: Any = None) -> Iterator[None]:
    """Invented answers in the shape production expects. ``score(document)`` overrides the reranker's."""
    from app.rag.steps import arrange, rerank_cohere
    from app.rag.steps.llm_rerank import listwise, openai_provider
    from app.rag.steps.llm_rerank.base import ScoreResult

    rng = random.Random(seed)

    class Reranker:
        async def rerank(self, *, documents: list[str], **_: Any) -> Any:
            rows = [SimpleNamespace(index=i, relevance_score=score(d) if score else rng.random() ** 4) for i, d in enumerate(documents)]
            return SimpleNamespace(results=rows, meta=SimpleNamespace(billed_units=SimpleNamespace(input_tokens=1)))

    async def rate(provider: Any, system: str, user: str, limit: int, schema: Any) -> Any:
        n = len(user.split("Passages:\n", 1)[1].splitlines())
        return ScoreResult(json.dumps({"results": [{"position": i, "score": round(rng.random(), 2)} for i in range(n)]}), 1, 1)

    async def pick(provider: Any, system: str, user: str, limit: int, schema: Any) -> Any:
        n = len(user.split("Passages:\n", 1)[1].splitlines())
        return ScoreResult(json.dumps({"positions": rng.sample(range(n), min(n, 12))}), 1, 1)

    with (mock.patch.object(rerank_cohere, "_client", Reranker()), mock.patch.object(listwise, "call_provider", rate),
          mock.patch.object(arrange, "call_provider", pick), mock.patch.object(openai_provider, "_client", object())):
        yield


def problems(got: Mapping[str, Any], old: Mapping[str, Any] | None = None) -> list[str]:
    """What one new-side search, real or made up, did other than the live site should. Read off what was sent, not off the code."""
    from app.config import settings
    from app.rag.steps import arrange
    from app.rag.steps.types import RankedChunk

    out, places = [], live_places(len(got["cohere"]))
    for c in got["cohere"]:
        ids, col = got["candidates"][c["collection"]], c["collection"]
        if (c["model"], c["max_tokens_per_doc"], c["documents"], c["top_n"]) != ("rerank-v5.0-pro", 4096, len(ids), len(ids)):
            out.append(f"{col}: the reranker was asked otherwise: {c['model']}, {c['documents']} of {len(ids)} passages")
        if "scores" not in c:
            continue  # the call failed and production fell back: recorded with the search
        scored = dict(zip(ids, c["scores"], strict=True))
        fit = sorted((i for i in ids if scored[i] >= settings.cohere_keep_score_floor), key=lambda i: -scored[i])
        kept = got["seats"][col]["kept"]
        want = fit[:places] or [max(ids, key=lambda i: scored[i])]
        if kept != want:
            out.append(f"{col}: passed on {len(kept)} passages, not the best {len(want)} at or above {settings.cohere_keep_score_floor}")
    pool = [RankedChunk(**c) for c in got["pool"]]
    if {c.chunk_id for c in pool} != {i for s in got["seats"].values() for i in s["kept"]}:
        out.append("the first call read other passages than the ones passed on")
    if not got["calls"] or got["calls"][0]["system"] != sha256(arrange.rating_prompt(pool)):
        out.append("the first call's instructions are not production's")
    asked = {(c["model"], c["reasoning"], c["max_output_tokens"]) for c in got["calls"]}
    if not asked <= {("gpt-6-luna", "none", 8192), ("gpt-6.1-terra", "low", 8192)}:
        out.append(f"other model calls: {sorted(asked)}")
    if old and (extra := {(c["model"], c["schema"]) for c in got["calls"][1:]} - {(c["model"], c["schema"]) for c in old["calls"]}):
        out.append(f"the second call differs from the old side's: {sorted(extra)}")
    return out


def live_places(collections: int) -> int:
    """The seat rule in plain numbers, to hold production's code against: 80 shared out, never under 10 or over 25."""
    return max(10, min(25, 80 // collections))


def _git(*a: str) -> str:
    return subprocess.run(["git", *a], cwd=Path(__file__).parents[4], capture_output=True, text=True, check=True).stdout


def sides(old: Mapping[str, Any]) -> dict[str, Any]:
    """The two sheets against each other and against the repository."""
    new = json.loads(json.dumps(sheet(), default=str))
    if changed := _git("diff", "--name-only", "origin/master", "--", "services/api/app").split():
        raise ArtifactError(f"the live code here is not origin/master's: {changed}")
    diff = differences(old["sheet"], new)
    files = {k.removeprefix("files > ") for k in diff if k.startswith("files > ")}
    of_882 = {f.removeprefix("services/api/app/") for f in _git("diff", "--name-only", BEFORE, SWITCH, "--", "services/api/app").split()}
    since = _git("diff", "--name-only", SWITCH, "origin/master", "--", "services/api/app").split()
    return {"new": new, "differences": {k: v for k, v in diff.items() if not k.startswith("files > ")}, "files": sorted(files), "files of #882": sorted(of_882),
            "changed on master since #882": since, "overridden here": overridden(), "overridden on the old side": old["overridden"]}


async def rehearse(home: Path | None, old: Mapping[str, Any], only: list[str] | None = None) -> dict[str, list[str]]:
    """The 75 searches on invented answers. Search -> what was wrong."""
    wrong = {}
    for k in sorted(live.searches()) if only is None else only:
        f = live.frozen_of(k, home)
        with made_up(k):
            got = await live.run_search(f.question, f.collections, live.capture_of(f, home))
        found = problems(got, old["searches"].get(k))
        if got["degradations"]:
            found.append(f"fell back on made-up answers: {got['degradations']}")
        if found:
            wrong[k] = found
    return wrong


def save(home: Path | None, value: Any) -> Path:
    path = Store(EXPERIMENT, home).folder / "proof.json"
    atomic_write_text(path, json.dumps(value, indent=1, ensure_ascii=False, default=str) + "\n")
    return path
