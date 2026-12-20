"""Citation-directed retrieval (#728): a passage only a citation stage found is judged like
every other passage: pooled, batched with the rest, and prompted without any sign of the
path that found it. Offline."""

from __future__ import annotations

from datetime import UTC, datetime

from theoeval.fixture import load_fixture
from theoeval.hashing import sha256
from theoeval.judge.anonymity import DictTextStore, judge_item
from theoeval.judge.jobs import plan_passage_jobs
from theoeval.judge.pools import build_pool, candidates_from_run
from theoeval.judge.rubrics import render
from theoeval.judge.splitting import Budget
from theoeval.records import StageEvent

# eval2b names the stage when it adds the citation path to records.STAGES; nothing below
# depends on its name, which is the point. The events are built with model_construct only
# because the stage is not in records.STAGES yet: switch to a validated StageEvent then.
CITATION_STAGE = "retrieve:citation"
TEXT = "Whoever asks receives, and whoever seeks finds, and to the one who knocks it is opened."


def test_a_passage_only_a_citation_found_is_judged_like_the_rest():
    fx = load_fixture("prayer")
    attempt = fx.attempts[0]
    base = next(iter(fx.passages.values()))
    cited = base.model_copy(update={"passage_id": "cited-1", "content_sha256": sha256(TEXT),
                                    "reference": "Matthew 7:8"})
    passages = {**fx.passages, cited.passage_id: cited}
    ev = StageEvent.model_construct(run_id=fx.manifest.run_id, attempt_id=attempt.attempt_id, passage_id="cited-1",
                                    stage=CITATION_STAGE, stage_seq=1, decision="kept", input_rank=None, output_rank=1)
    cands = candidates_from_run(fx.manifest.run_id, {attempt.attempt_id: attempt.case_id},
                                {attempt.attempt_id: attempt.arm_id}, [*fx.stage_events, ev], passages)
    pool = build_pool("cite-test", cands, created_at=datetime(2026, 12, 21, tzinfo=UTC))
    texts = DictTextStore({**fx.texts, cited.content_sha256: TEXT})
    jobs = plan_passage_jobs(run_id="cite-run", case=fx.case, pool=pool, texts=texts, model="m", effort=None,
                             budget=Budget(max_batch=100), variants=("raw",))
    entry = next(e for e in pool.entries if e.passage.passage_id == "cited-1")
    assert [pv.stage for pv in entry.provenance] == [CITATION_STAGE]  # the sighting is recorded
    (job,) = [j for j in jobs if any(it.passage_id == "cited-1" for it in j.items)]
    assert len(job.items) > 1  # batched with the passages every other path found
    items = [judge_item(passages[it.passage_id], it.anon_id, texts, "raw") for it in job.items]
    prompt = render("passage", fx.case.question, items)
    assert TEXT in prompt and "Matthew 7:8" in prompt  # its text and attribution, like any passage
    for leak in (CITATION_STAGE, "citation", "retrieve", attempt.arm_id, fx.manifest.run_id, "cited-1"):
        assert leak not in prompt


def test_a_cited_passage_normal_search_also_found_is_one_pool_entry():
    fx = load_fixture("prayer")
    attempt = fx.attempts[0]
    seen = next(e for e in fx.stage_events if e.attempt_id == attempt.attempt_id and e.decision != "attached")
    ev = StageEvent.model_construct(run_id=fx.manifest.run_id, attempt_id=attempt.attempt_id,
                                    passage_id=seen.passage_id, stage=CITATION_STAGE, stage_seq=1, decision="kept",
                                    input_rank=None, output_rank=1)
    cands = candidates_from_run(fx.manifest.run_id, {attempt.attempt_id: attempt.case_id},
                                {attempt.attempt_id: attempt.arm_id}, [*fx.stage_events, ev], fx.passages)
    pool = build_pool("cite-merge", cands, created_at=datetime(2026, 12, 21, tzinfo=UTC))
    same = [e for e in pool.entries if any(pv.passage_id == seen.passage_id for pv in e.provenance)]
    assert len(same) == 1  # one entry, judged once
    assert CITATION_STAGE in {pv.stage for pv in same[0].provenance} and len(same[0].provenance) > 1
