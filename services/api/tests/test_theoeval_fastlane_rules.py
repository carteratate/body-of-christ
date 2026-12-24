"""The Fastlane arms keep production's access, voice, role, dedup and display rules (G27).

`test_theoeval_fastlane.py` runs the eight arms on the prayer fixture, whose passages are
all full-access and live, and `test_theoeval_tracing.py` tests eligibility only under
production's configuration. This runs every arm, the routes without Cohere included, over
the runner scenarios' partial-failure script, where Postgres hides one passage (not
searchable: retired, tombstoned or held back) and lacks another (not in the corpus), and
checks the rules a reader relies on whichever reranking an arm uses:

- a passage Postgres hides or lacks is never displayed or attached, and the trace says why;
- a displayed passage keeps its voice and its role (`unit_label`) as the corpus gives them;
- a displayed objection carries its answer;
- the per-source cap and the cosine-duplicate check hold, and no arm shows more than its quota.

Fakes only (the runner-port fakes); no network. The voice comes from the vector payload,
the path every arm shares. Postgres's fill-in for a payload without one is skipped under the
fakes' legacy schema, as it is for every arm alike.
"""
from __future__ import annotations

import dataclasses
import random
from collections import Counter

import pytest

from app.rag import dedup
from app.rag.pipelines import runner
from app.rag.pipelines.registry import FASTLANE_ARMS, FASTLANE_CONTROL
from app.rag.pipelines.trace import StageTrace
from app.rag.search_plan import FOCUSED_MAX_PASSAGES_PER_SOURCE, resolve_search_plan
from tests.runner_scenarios import failures, healthy
from theoeval.ports import FakePassage, PortScript, fake_ports

ARMS = {**{f"f{code}": cfg for code, cfg in FASTLANE_ARMS.items()}, "control": FASTLANE_CONTROL}
HIDDEN, ORPHAN = "s2", "b2"  # failures(): not searchable, not in the corpus
VOICES = {"s1": "objector", "f3": "quoted"}


def _crowd(s: PortScript, ids: list[str], doc: str, chapter: str | None, score: float) -> None:
    """Strong church-fathers passages, on every path, so the caps have something to cut."""
    for n, pid in enumerate(ids):
        s.passages[pid] = FakePassage(pid, "church-fathers", f"doc-{doc}", f"Work {doc}", f"fathers {pid}",
                                      author="Augustine", position=1000 + 50 * len(s.passages) + n,
                                      chapter_key=chapter or f"{doc}.{pid}")
    for path in ("query", "hyde"):
        s.vector[("church-fathers", path)] = [*ids, *s.vector[("church-fathers", path)]]
    s.fts["church-fathers"] = [*ids, *s.fts.get("church-fathers", [])]
    if isinstance(s.cohere.get("church-fathers"), dict):
        s.cohere["church-fathers"].update({pid: score for pid in ids})
    if isinstance(s.listwise, dict):
        s.listwise.update({pid: score for pid in ids})


def script(base=failures) -> PortScript:
    s = base()
    # Five more strong passages of one work, each in its own chapter, and three of another:
    # church-fathers then holds more than any cap allows.
    _crowd(s, [f"w{i}" for i in range(5)], "conf", None, 0.95)
    _crowd(s, [f"v{i}" for i in range(3)], "city", None, 0.93)
    # Every arm must meet them: on the query path too, not only HyDE's.
    s.vector[("summa", "query")] = [*s.vector[("summa", "query")], HIDDEN]
    s.vector[("bible", "query")] = [*s.vector[("bible", "query")], ORPHAN]
    for pid, voice in VOICES.items():
        s.passages[pid] = dataclasses.replace(s.passages[pid], voice=voice)
    return s


async def run_arm(config, s: PortScript, collections, quota):
    plan = resolve_search_plan(collections, quota)
    trace = StageTrace()
    random.seed(1234)  # the listwise shuffle
    with fake_ports(s):
        result = await runner.run(config, "why pray if God knows everything", list(plan.collections),
                                  plan.quota, search_plan=plan, trace=trace)
    return plan, result, trace


def _per_source(shown, plan) -> Counter:
    """Counted by the key dedup itself uses: per work in a standard search, per chapter for
    church-fathers in a focused one (rag/dedup.py)."""
    cap = FOCUSED_MAX_PASSAGES_PER_SOURCE if plan.focused else dedup._PER_SOURCE_CAP
    grain = dedup.chapter_grain_collections(shown, cap, focused=plan.focused)
    return Counter(dedup.source_key(c, grain) for c in shown)


@pytest.mark.parametrize("arm", sorted(ARMS))
async def test_every_arm_keeps_the_readers_rules(arm):
    s = script()
    plan, result, trace = await run_arm(ARMS[arm], s, ["summa", "church-fathers", "bible"], 3)
    shown = list(result.chunks)
    attached = [p for ctx in result.context.values() for p in ctx.parts]
    assert shown, arm

    # Access: nothing Postgres hides or lacks reaches the reader, displayed or attached.
    for c in shown + attached:
        assert c.chunk_id not in (HIDDEN, ORPHAN), (arm, c.chunk_id)
    eligibility = {d.passage_id: d for st in trace.stages if st.stage == "eligibility" for d in st.decisions}
    assert (eligibility[HIDDEN].decision, eligibility[HIDDEN].reason) == ("dropped", "not_searchable"), arm
    assert (eligibility[ORPHAN].decision, eligibility[ORPHAN].reason) == ("dropped", "not_in_corpus"), arm

    # Voice and role: as the corpus gives them, never dropped or swapped by a reranker.
    assert any(c.voice for c in shown) and any((c.unit_label or "").startswith("Objection") for c in shown), arm
    for c in shown:
        p = s.passages[c.chunk_id]
        assert (c.voice, c.unit_label) == (p.voice, p.unit_label), (arm, c.chunk_id)

    # A displayed objection carries its answer ("I answer that"), never shown alone.
    for c in shown:
        if (c.unit_label or "").startswith("Objection"):
            answers = [p for p in result.context.get(c.chunk_id).parts] if c.chunk_id in result.context else []
            assert any(s.passages[p.chunk_id].unit_label == "I answer that" for p in answers), (arm, c.chunk_id)

    # Display: the source cap and the quota both bind here, and hold.
    per_source = _per_source(shown, plan)
    assert max(per_source.values()) == 2, (arm, per_source)
    per_collection = Counter(c.collection for c in shown)
    assert max(per_collection.values()) <= plan.quota and per_collection["church-fathers"] == plan.quota, (
        arm, per_collection)
    assert not {"f1", "f2"} <= {c.chunk_id for c in shown}, arm
    assert len({c.chunk_id for c in shown}) == len(shown), arm


@pytest.mark.parametrize("arm", sorted(ARMS))
async def test_every_arm_keeps_the_focused_rules(arm):
    """Quota 10 on one collection: four per source instead of two, nothing from elsewhere."""
    s = script(healthy)
    _crowd(s, [f"c{i}" for i in range(6)], "conf", "conf.ch9", 0.97)  # six in one chapter
    plan, result, _ = await run_arm(ARMS[arm], s, ["church-fathers"], 10)
    assert plan.focused
    shown = list(result.chunks)
    assert shown and {c.collection for c in shown} == {"church-fathers"}, arm
    per_source = _per_source(shown, plan)
    crowded = [n for key, n in per_source.items() if key[-1] == "conf.ch9"]
    assert crowded == [4], (arm, per_source)  # six ranked in one chapter, four shown
    assert max(per_source.values()) == 4 and len(shown) == plan.quota, (arm, per_source, len(shown))
    assert not {"f1", "f2"} <= {c.chunk_id for c in shown}, arm
    for c in shown:
        assert c.voice == s.passages[c.chunk_id].voice, (arm, c.chunk_id)
