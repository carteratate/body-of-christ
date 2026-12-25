"""The whole experiment on invented material: no network, no subscription, no money.

Invented questions go through every step a paid stage takes: frozen, asked of a stand-in
model (which breaks the answer contract now and then, as the real one does), built into a
run, judged by a stand-in for the ``claude`` command through the real queue, scored and
analysed. Its grades are made up from the text, so its numbers mean nothing.
"""

from __future__ import annotations

import dataclasses
import json
import os
import random
import tempfile
from collections.abc import Sequence
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any
from unittest import mock

from app.rag.steps.llm_rerank.base import ScoreResult
from app.rag.steps.types import RankedChunk

from theoeval.artifacts import RunDir
from theoeval.final_selection import analysis, build, judging, responses, stability
from theoeval.final_selection.freeze import Frozen, card_order, write
from theoeval.final_selection.prompts import PROMPTS
from theoeval.hashing import sha256
from theoeval.judge.rehearsal import _ITEM, RehearsalCli, _answer
from theoeval.suites.defaults import fresh_visitor
from theoeval.suites.suite import load_cases, load_suite

CORPUS = {"publication": "rehearsal", "vector_index": "rehearsal@1", "embedding_version": "none@2"}


def merit(text: str) -> int:
    """The invented passage's made-up worth, 0 to 4, fixed by its text."""
    return [0, 1, 1, 2, 2, 3, 3, 4][int(sha256(text)[:8], 16) % 8]


def frozen_question(case_id: str, *, per_collection: int = 8) -> Frozen:
    """An invented pool: a few works a collection, neighbours that repeat each other, one
    collection with nothing good enough, and Summa objections with their answers."""
    case = next(c for c in load_cases() if c.case_id == case_id)
    rng = random.Random(f"rehearsal:{case_id}")
    collections = fresh_visitor().collections
    scored: list[RankedChunk] = []
    vectors: dict[str, list[float]] = {}
    summa: dict[tuple[str, str], list[RankedChunk]] = {}
    for col in collections:
        weak = col == collections[-1]
        for n in range(per_collection):
            work = n // 4
            pid, doc, chapter = f"{case_id}-{col}-{n}", f"{col}-work-{work}", f"{col}-{work}-chapter"
            text = f"Invented passage {n} of {col} for rehearsing {case_id}. " + "It says something. " * 4
            unit = "Objection 1" if col == "summa" and n == 0 else None
            scored.append(RankedChunk(
                chunk_id=pid, content=text, reference=f"{col} {work}.{n}", collection=col, document_id=doc,
                document_title=f"Work {work} of {col}", author="Invented Author",
                reranker_score=round(rng.uniform(0.05, 0.2) if weak else 0.35 + 0.12 * merit(text) + rng.uniform(0, 0.1), 4),
                include=True, anchor=pid, chapter_key=chapter, position=n if n < 4 else n * 10, unit_label=unit,
                score_source="cohere"))
            scored[-1].include = scored[-1].reranker_score >= 0.25
            vectors[pid] = [1.0, 0.0] if n in (1, 2) else [float(n % 3), 1.0]
            if col == "summa":
                summa.setdefault((doc, chapter), []).append(dataclasses.replace(
                    scored[-1], reranker_score=0.0, include=True, score_source="stitched",
                    unit_label=unit or ("I answer that" if n == 2 else None)))
    scored.sort(key=lambda c: c.reranker_score, reverse=True)
    seated: dict[str, int] = {}
    pool = []
    for c in scored:
        first = c.collection not in seated
        if first or c.reranker_score >= 0.30:
            seated[c.collection] = seated.get(c.collection, 0) + 1
            pool.append(c.chunk_id)
    return Frozen(
        case_id=case_id, question=case.question, collections=collections, quota=3, corpus=CORPUS,
        pipeline="rehearsal", source={"run_id": "rehearsal"}, code={}, scored=[dataclasses.asdict(c) for c in scored],
        pool=pool, order=card_order(case_id, pool), vectors=vectors, prefixed=[],
        summa=[{"document_id": d, "chapter_key": k, "parts": [dataclasses.asdict(p) for p in ps]}
               for (d, k), ps in sorted(summa.items())],
        access={c.document_id: "full" for c in scored})


class StandInModel:
    """Scores cards roughly by their made-up worth. The first answer to every fourth
    request leaves a card out, which production's contract refuses."""

    def __init__(self, salt: str = "") -> None:
        self.salt = salt
        self.asked: dict[str, int] = {}

    async def __call__(self, r: responses.Request) -> ScoreResult:
        key = sha256(r.system + r.user)
        self.asked[key] = self.asked.get(key, 0) + 1
        cards = [json.loads(x) for x in r.user.split("Passages:\n", 1)[1].splitlines() if x]
        rng = random.Random(key + self.salt * self.asked[key])
        rows = []
        for c in cards:
            body = c["source_material"]
            text = body[body.index("Invented passage"):].strip()
            rows.append({"position": c["position"],
                         "score": round(min(1.0, max(0.0, 0.12 + 0.2 * merit(text) + rng.uniform(-0.15, 0.15))), 2)})
        if int(key[:4], 16) % 4 == 0 and self.asked[key] == 1:
            rows.pop()
        return ScoreResult(json.dumps({"results": rows}), 900 * len(cards) // 2, 700)


class StandInJudge(RehearsalCli):
    """The rehearsal command line, giving each passage its made-up worth."""

    def run(self, argv: Sequence[str], *, env: Any, cwd: Any, stdin: str, timeout_s: Any) -> Any:
        result = super().run(argv, env=env, cwd=cwd, stdin=stdin, timeout_s=timeout_s)
        if "\nPassages:\n" not in stdin:
            return result
        answer = _answer(stdin)
        texts = dict(_ITEM.findall(stdin))
        for row in answer["judgments"]:
            row["grade"] = merit(texts[row["id"]].strip())
            row["voice_risk"] = row["grade"] == 0
        out = []
        for line in result.stdout.splitlines():
            event = json.loads(line)
            if event["type"] == "result":
                event["result"] = json.dumps(answer)
            out.append(json.dumps(event))
        return dataclasses.replace(result, stdout="\n".join(out) + "\n")


def judge_with_stand_in(run: Any, home: Path) -> None:
    """Judge everything ``run`` plans, through the real queue, with the stand-in judge."""
    from theoeval.calibration.sources import TEXTS, JsonlTextStore
    from theoeval.judge.queue import Limits
    from theoeval.judge.session import judge_session
    from theoeval.records import Case

    said: list[str] = []
    account = home / "operator" / ".claude-a"
    account.mkdir(parents=True, exist_ok=True)
    keep = {k: v for k, v in os.environ.items() if not k.startswith(("ANTHROPIC_", "CLAUDE_", "AWS_"))}
    named = {**keep, "HOME": str(account.parent), "CLAUDE_CONFIG_DIR": str(account)}
    with (mock.patch.dict(os.environ, named, clear=True),
          mock.patch("theoeval.judge.preflight.MANAGED_SETTINGS", ()),
          tempfile.TemporaryDirectory(prefix="theoeval-rehearsal-") as empty):
        code = judge_session(
            run, cases={c.case_id: c for c in run.iter(Case)}, texts=JsonlTextStore(run.path / TEXTS),
            extra_usage_off_confirmed=date.today(), limits=Limits(concurrency=4), port=StandInJudge(),
            workdir=Path(empty), out=said.append)
    if code:
        raise RuntimeError("the rehearsal's judging did not finish: " + "; ".join([x for x in said if x[:3] != "ok "]))


def judge_and_score(rd: RunDir, home: Path, *, judge: bool = True) -> judging.PreparedJudging:
    """What follows a built run: reuse earlier grades, plan the rest, judge and score."""
    from theoeval.cli_ops import score_against_pool
    from theoeval.export import export_run

    run_id = rd.path.name
    judging.reuse(run_id, home)
    prepared = judging.plan(run_id, home)
    if judge:
        judge_with_stand_in(prepared.run, home)
        score_against_pool(run_id, home, pool=judging.POOL, version=judging.pool_version(run_id, home))
    else:
        export_run(rd)
    return prepared


async def rehearse(home: Path, case_ids: Sequence[str], run_id: str = "exp006-rehearsal", suite: str = "smoke-5",
                   judge: bool = True, repeats: bool = False) -> dict[str, Any]:
    """Every step of a stage, under ``home``, and with ``repeats`` the stability substudy for
    those of its ten questions it holds all of. Returns the analysis."""
    frozen = {c: frozen_question(c) for c in case_ids}
    for f in frozen.values():
        write(f, home)
    wants = [responses.Want(c, p) for c in case_ids for p in PROMPTS]
    bought = await responses.buy(wants, frozen, cap_usd=Decimal("5"), authorized_by="rehearsal", send=StandInModel(), home=home)
    if bought["still_missing"]:
        raise RuntimeError(f"the rehearsal's model left {bought['still_missing']} answers missing: {bought}")
    rd = await build.build_run(run_id, suite, list(frozen.values()), home=home, note="rehearsal: invented passages and grades")
    judge_and_score(rd, home, judge=judge)
    if repeats:
        ids = [c for c in case_ids if c in load_suite(stability.SUITE).case_ids]
        wants = [responses.Want(c, p, d) for d in stability.REPEATS for c in ids for p in PROMPTS]
        await responses.buy(wants, frozen, cap_usd=Decimal("5"), authorized_by="rehearsal", send=StandInModel("repeat"), home=home)
        for d in stability.REPEATS:
            again = stability.run_of(run_id, d)
            await build.build_run(again, stability.SUITE, [frozen[c] for c in ids], home=home, note="rehearsal: a repeat",
                                  rankings=lambda f, d=d: build.saved_rankings(f, home, d))
            judging.reuse(again, home)
            judge_with_stand_in(judging.plan(again, home).run, home)
        await stability.write(run_id, home, ids)
    return await analysis.write(run_id, home)
