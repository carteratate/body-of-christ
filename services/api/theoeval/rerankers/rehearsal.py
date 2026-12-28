"""Both parts of Experiment 012 on invented questions: no network, no subscription, no money.

The rerankers sit behind a stand-in transport, so the real requests are built and the real answers
parsed. It fails now and then, and can refuse Voyage for its rate limit. The numbers mean nothing."""

from __future__ import annotations

import dataclasses
import json
import math
from collections import Counter
from collections.abc import Sequence
from pathlib import Path
from typing import Any
from unittest import mock

import httpx

from app.rag.steps.types import ChunkCandidate

from theoeval.final_selection.freeze import Frozen, write
from theoeval.final_selection.rehearsal import frozen_question, judge_with_stand_in, merit
from theoeval.hashing import sha256
from theoeval.rerankers import lists, study
from theoeval.rerankers.providers import COHERE_URL, NEW, TODAY, VOYAGE_URL, Client, Reranker
from theoeval.suites.scenarios import scenario
from theoeval.two_calls import confirm
from theoeval.two_calls.rehearsal import Arranger, narrowed

UNREAD = 3  # invented candidates a collection that today's cut never sends


def before_the_cut(f: Frozen, _home: Path | None = None) -> dict[str, list[ChunkCandidate]]:
    fields = [x.name for x in dataclasses.fields(ChunkCandidate) if x.name != "rrf_score"]
    out: dict[str, list[ChunkCandidate]] = {}
    for c in f.scored:
        out.setdefault(c["collection"], []).append(ChunkCandidate(**{k: c[k] for k in fields}, rrf_score=0.1))
    for col, cs in out.items():
        for n in range(UNREAD):
            text = f"Invented passage {100 + n} of {col} for rehearsing {f.case_id}. It was cut before it was read."
            cs.append(dataclasses.replace(cs[0], chunk_id=f"{f.case_id}-{col}-cut-{n}", content=text, reference=f"{col} cut {n}",
                                          position=1000 + 50 * n, unit_label=None, anchor=None))
    return out


class Providers:
    """The three services' answers, in their own shapes. Every 40th request fails once."""

    def __init__(self, voyage_limited: bool = False) -> None:
        self.voyage_limited, self.asked = voyage_limited, Counter[str]()

    def __call__(self, request: httpx.Request) -> httpx.Response:
        sent, url = json.loads(request.content), str(request.url)
        assert request.headers["authorization"] == f"Bearer key-for-{url}"
        self.asked[url] += 1
        key = sha256(request.content.decode())
        self.asked[key] += 1
        if url == VOYAGE_URL and self.voyage_limited:
            return httpx.Response(429, json={"detail": "rate limited"})
        if int(key[:4], 16) % 40 == 0 and self.asked[key] == 1:
            return httpx.Response(500, json={"message": "try again"})
        docs, model = sent["documents"], sent["model"]
        # Today's model sees less of a passage's worth than the new ones do.
        worth = {i: merit(d[d.index("Invented passage"):].strip()) for i, d in enumerate(docs)}
        sharp = 0.05 if model == TODAY.model else 0.18
        scored = sorted(({"index": i, "relevance_score": round(0.1 + sharp * w + int(sha256(model + docs[i])[:4], 16) / 65536 * 0.1, 5)}
                         for i, w in worth.items()), key=lambda x: -x["relevance_score"])
        tokens = sum(len(d) + len(sent["query"]) for d in docs) // 4
        if url == VOYAGE_URL:
            return httpx.Response(200, json={"object": "list", "data": scored, "model": model, "usage": {"total_tokens": tokens}})
        billed = {"search_units": math.ceil(len(docs) / 100)} if model == TODAY.model else {"input_tokens": tokens}
        return httpx.Response(200, json={"id": "rehearsal", "results": scored, "meta": {"billed_units": billed}})


def client(providers: Providers) -> Client:
    return Client(httpx.MockTransport(providers), {u: f"key-for-{u}" for u in (COHERE_URL, VOYAGE_URL)})


async def no_wait(_: float) -> None: ...


async def rehearse(home: Path, case_ids: Sequence[str], *, voyage_limited: bool = False) -> dict[str, Any]:
    """Part 1 from the searches to the rule."""
    for c in case_ids:
        write(frozen_question(c), home, experiment=study.CANDIDATES)
    providers, today, got = Providers(voyage_limited), list(case_ids)[:2], study.Bought()
    web = client(providers)
    with mock.patch.object(study, "stored_retrieval", before_the_cut), mock.patch.object(study, "again", lambda: today):
        for _ in range(2):  # twice, as a stopped session is started again
            wanted = [(study.load(k, home), r) for k, r in study.order(case_ids, NEW, today)]
            got = await study.buy(wanted, web, cap_usd=study.CAP, authorized_by="rehearsal", home=home, sleep=no_wait)
        await web.close()
        if got.stopped:
            raise RuntimeError(got.stopped)
        rerankers = study.rerankers_scored(home, case_ids)
        searches = {c: study.load(c, home) for c in case_ids}
        # Today's picks are graded before the experiment starts, as they really are.
        first = await study.grading_run("exp010-rehearsal", {c: (s, s.frozen.pool) for c, s in searches.items()}, home)
        judge_with_stand_in(study.plan_grading(first.path.name, home).run, home)
        before = study.grades_of({c: s.by_id() for c, s in searches.items()}, home=home)
        wanted_grades = {c: (s, sorted({i for p in study.every_pick(s, rerankers, home).values() for i in p})) for c, s in searches.items()}
        run = await study.grading_run(study.RUN, wanted_grades, home)
        prepared = study.plan_grading(run.path.name, home)
        judge_with_stand_in(prepared.run, home)
        judge_with_stand_in(study.plan_check(study.RUN, study.checked(before), home), home)
        out = study.write_part_1(rerankers, home, case_ids)
    return {**out, "asked": providers.asked, "graded_before": sum(map(len, before.values())), "graded_now": prepared.added, "limited": got.limited}


async def _library(s: study.Search, chosen: list[Any]) -> lists.Live:
    return lists.Live({c.chunk_id: [1.0, 0.0] if (c.position or 0) in (1, 2) else [float((c.position or 0) % 3), 1.0] for c in chosen}, [],
                      list(s.frozen.summa), {c.document_id: "full" for c in chosen}, [])


async def rehearse_part_2(home: Path, reranker: Reranker, way: str) -> dict[str, Any]:
    """Part 2 on a few searches of each set, after part 1 chose ``reranker`` and ``way``."""
    pairs = scenario(confirm.NARROW).cases
    some = {confirm.FRESH: confirm.keys(confirm.FRESH)[:3], confirm.NEW: confirm.keys(confirm.NEW)[:2],
            confirm.NARROWED: [f"{c}.narrow" for c in ("legacy-028", "legacy-064", "legacy-044")]}
    only = [k for ks in some.values() for k in ks]
    for g, ks in some.items():
        for k in ks:
            c = k.removesuffix(".narrow")
            write(narrowed(c, pairs[c]["collections"]) if g == confirm.NARROWED else frozen_question(c), home, experiment=confirm.SETS[g])
    web, send = client(Providers()), Arranger(stubborn=f"rehearsing {some[confirm.NEW][0]}.")
    steps = {c.removesuffix(".narrow"): {"rerank_seconds": 0.9, "rerank_usd": 0.02, "seconds": 5.0, "usd": 0.01} for c in only}
    with (mock.patch.object(study, "stored_retrieval", before_the_cut), mock.patch.object(lists, "chosen_setup", lambda _h: (reranker, way)),
          mock.patch.object(lists, "other_steps", lambda _g, _h: steps), mock.patch.object(lists, "PLACES", {9: 60, 3: 20, 1: 7})):
        wanted = lists.wanted_scores(home, only)
        got = await study.buy(wanted, web, cap_usd=study.CAP, authorized_by="rehearsal", home=home, sleep=no_wait)
        await web.close()
        if got.stopped:
            raise RuntimeError(got.stopped)
        for g, ks in some.items():
            for k in ks:
                s = study.load(k, home, experiment=confirm.SETS[g])
                scored = study.saved(s, reranker, home)
                assert scored is not None
                await lists.freeze_new(s, scored, way, _library, g, home)
        plan = lists.Plan(home, only)
        for _ in range(2):
            await lists.ask_all(plan, cap_usd=study.CAP, authorized_by="rehearsal", send=send, sleep=no_wait)
        for g in confirm.SETS:
            await lists.build(plan, g)
        if missing := lists.ungraded(home):
            run = await study.grading_run(lists.SHOWN_RUN, missing, home)
            judge_with_stand_in(study.plan_grading(run.path.name, home).run, home)
        for g in confirm.SETS:
            judge_with_stand_in(lists.judge_plan(g, home).run, home)
        return await lists.read_part_2(plan, reranker)
