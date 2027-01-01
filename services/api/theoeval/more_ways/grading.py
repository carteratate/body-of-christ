"""Grades for passages no judge has read with their question. The run names no method, so the judge cannot tell who found what."""

from __future__ import annotations

import dataclasses
from collections.abc import Iterable, Mapping
from pathlib import Path
from unittest import mock

from app.rag.steps.types import ChunkCandidate
from theoeval.artifacts import ArtifactError
from theoeval.final_selection import judging
from theoeval.more_ways import EXPERIMENT, library
from theoeval.rerank_ab.live import frozen_of
from theoeval.rerankers import lists as exp012
from theoeval.rerankers import study
from theoeval.two_calls import confirm


def run_of(name: str, experiment: str = EXPERIMENT) -> str:
    return f"{experiment}-{name}"


async def queue(name: str, wanted: Mapping[str, Iterable[str]], home: Path | None = None, experiment: str = EXPERIMENT) -> int:
    """Prepare the grades still missing. Sends nothing."""
    have, earlier = await library.passages({i for v in wanted.values() for i in v}), judging.earlier_grades(home)
    todo = {}
    for k, ids in wanted.items():
        mine: dict[str, ChunkCandidate] = {i: have[i] for i in ids}
        graded = study.grades_of({k: mine}, earlier)[k]
        if left := sorted(set(mine) - set(graded)):
            by: dict[str, list[ChunkCandidate]] = {}
            for i in left:
                by.setdefault(mine[i].collection, []).append(mine[i])
            base = dataclasses.replace(frozen_of(k, home), vectors={}, prefixed=[], summa=[], access={})
            s = study.Search(k, base, by)
            look = await exp012.from_the_library(s, [mine[i] for i in left])
            if look.gone:
                raise ArtifactError(f"{k}: {len(look.gone)} passages changed in the library")
            todo[k] = (dataclasses.replace(s, frozen=dataclasses.replace(base, access=dict(sorted(look.access.items())))), left)
    n = sum(len(i) for _, i in todo.values())
    if todo:
        with mock.patch.object(study, "SUITE", confirm.SUITE):  # fresh-30 alone there; the questions asked here may be others
            run = await study.grading_run(run_of(name, experiment), todo)
        print(f"{study.plan_grading(run.path.name, home).run.path.name}: {n} grades, about {n * study.JUDGE_EACH / 1e6:.2f}M tokens")
    else:
        print("every passage has a grade")
    return 0
