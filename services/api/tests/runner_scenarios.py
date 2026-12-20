"""Fixed provider outputs for the real runner: healthy runs, ties, failures, partial results.

Shared by the tracing-equivalence tests and the golden file they compare against
(`tests/fixtures/runner_trace_golden.json`, written by `python -m tests.runner_scenarios`
from master's runner before any observer existed). A scenario is a :class:`PortScript`,
a pipeline, and a search; `snapshot` reduces a run to everything it decided, leaving out
only wall-clock durations.
"""
from __future__ import annotations

import dataclasses
import json
import random
from pathlib import Path
from typing import Any, Callable

from theoeval.ports import FakePassage as P
from theoeval.ports import PortScript, fake_ports

GOLDEN = Path(__file__).parent / "fixtures" / "runner_trace_golden.json"


@dataclasses.dataclass(frozen=True)
class Scenario:
    name: str
    script: Callable[[], PortScript]
    pipeline: str
    collections: tuple[str, ...]
    quota: int


def _summa(i: int, label: str, key: str = "ST.I.Q1.A1", **kw) -> P:
    return P(f"s{i}", "summa", "doc-summa", "Summa Theologiae", f"summa passage {i}",
             reference=f"ST I q.1 a.1 {label}", author="Thomas Aquinas", position=i,
             chapter_key=key, unit_label=label, **kw)


def _fathers(i: int, doc: str = "conf", **kw) -> P:
    return P(f"f{i}", "church-fathers", f"doc-{doc}", f"Work {doc}", f"fathers passage {i}",
             author="Augustine", position=10 * i, chapter_key=f"{doc}.{i}", **kw)


def _bible(i: int, **kw) -> P:
    return P(f"b{i}", "bible", "doc-psalms", "Psalms", f"bible passage {i}",
             reference=f"Ps {i}", position=100 + 10 * i, chapter_key=f"psalms-{i}", **kw)


def healthy() -> PortScript:
    """Three collections. Ties in RRF, Cohere and listwise scores; a cosine duplicate
    (f1/f2, adjacent, same vector); a third passage of one work over the source cap
    (f1, f3, f4 share `conf`, which church-fathers keys per title); a Summa objection
    that gets its answer attached; a passage only keyword search found."""
    passages = [
        _summa(1, "Objection 1"), _summa(2, "Objection 2"), _summa(3, "I answer that"),
        _summa(4, "Reply to Objection 1"), _summa(5, "On the contrary"),
        _fathers(1, vector=[1.0, 0.0, 0.0, 0.0]),
        _fathers(2, vector=[1.0, 0.0, 0.0, 0.0]),
        _fathers(3), _fathers(4), _fathers(5, doc="city"), _fathers(6, doc="trin"),
        _bible(1), _bible(2), _bible(3), _bible(4),
    ]
    # f1 and f2 adjacent in one document so dedup compares their vectors.
    passages[6] = dataclasses.replace(passages[6], position=passages[5].position + 1)
    return PortScript.of(
        passages,
        hyde={"summa": 1, "church-fathers": 1, "bible": 2},
        vector={
            ("summa", "hyde"): ["s3", "s1", "s2"],
            ("summa", "query"): ["s1", "s3", "s4"],
            ("church-fathers", "hyde"): ["f1", "f2", "f3", "f5"],
            ("church-fathers", "query"): ["f2", "f1", "f4", "f6"],
            ("bible", "hyde"): ["b1", "b2"],
            ("bible", "hyde_1"): ["b2", "b3"],
            ("bible", "query"): ["b3", "b1"],
        },
        fts={"summa": ["s5", "s1"], "church-fathers": ["f3"], "bible": ["b4", "b1"]},
        cohere={
            "summa": {"s1": 0.81, "s2": 0.40, "s3": 0.81, "s4": 0.55, "s5": 0.20},
            "church-fathers": {"f1": 0.77, "f2": 0.76, "f3": 0.70, "f4": 0.66,
                               "f5": 0.35, "f6": 0.10},
            "bible": {"b1": 0.60, "b2": 0.60, "b3": 0.31, "b4": 0.29},
        },
        listwise={"s1": 0.9, "s2": 0.2, "s3": 0.9, "s4": 0.5, "s5": 0.1,
                  "f1": 0.85, "f2": 0.84, "f3": 0.7, "f4": 0.7, "f5": 0.4, "f6": 0.05,
                  "b1": 0.6, "b2": 0.6, "b3": 0.31, "b4": 0.2},
        articles={("doc-summa", "ST.I.Q1.A1"): ["s1", "s2", "s5", "s3", "s4"]},
    )


def failures() -> PortScript:
    """Partial results: one HyDE vector path and one collection's Cohere call fail,
    one passage is orphaned and one hidden in Postgres, and the listwise output is
    malformed, so the upstream order stands."""
    s = healthy()
    s.vector[("bible", "hyde_1")] = TimeoutError("qdrant timed out")
    s.cohere["church-fathers"] = RuntimeError("cohere 500")
    s.passages["b2"] = dataclasses.replace(s.passages["b2"], orphan=True)
    s.passages["s2"] = dataclasses.replace(s.passages["s2"], hidden=True)
    s.listwise = "malformed"
    return s


def listwise_down() -> PortScript:
    s = healthy()
    s.listwise = "not_ready"
    return s


def listwise_raises() -> PortScript:
    s = healthy()
    s.listwise = ConnectionError("listwise unreachable")
    return s


def keyword_fails() -> PortScript:
    s = healthy()
    s.fts_error = RuntimeError("database unavailable")
    return s


def embed_fails() -> PortScript:
    s = healthy()
    s.embed_error = RuntimeError("embedding API down")
    return s


def lookup_fails() -> PortScript:
    s = healthy()
    s.positions_error = OSError("pool exhausted")
    return s


def nothing_passes() -> PortScript:
    """Listwise scores every card below its include floor: dedup keeps nothing, and the
    minimum floor surfaces best-effort results."""
    s = healthy()
    s.listwise = {k: 0.1 for k in s.listwise}  # type: ignore[union-attr]
    return s


def one_collection_below() -> PortScript:
    """Bible's cards all fall under the listwise include floor but above the guarantee
    score, so the collection guarantee brings its best one back."""
    s = healthy()
    s.listwise = dict(s.listwise, b1=0.28, b2=0.27, b3=0.26, b4=0.1)  # type: ignore[arg-type]
    return s


def long_documents() -> PortScript:
    """Thirty 6,000-character Fathers passages: Cohere's one-unit packing sends only a
    prefix, and the rest never reach a reranker."""
    passages = [P(f"L{i}", "church-fathers", f"doc-l{i}", f"Long {i}", "x" * 6000,
                  position=i, chapter_key=f"l.{i}") for i in range(30)]
    ids = [p.chunk_id for p in passages]
    return PortScript.of(
        passages,
        hyde={"church-fathers": 1},
        vector={("church-fathers", "hyde"): ids, ("church-fathers", "query"): ids[::-1]},
        fts={"church-fathers": ids[:5]},
        cohere={"church-fathers": {i: round(0.9 - n * 0.02, 2) for n, i in enumerate(ids)}},
        listwise={i: round(0.95 - n * 0.03, 2) for n, i in enumerate(ids)},
    )


SCENARIOS: tuple[Scenario, ...] = (
    Scenario("healthy", healthy, "hyde_cohere_luna_seats10t80_ftsminmatch",
             ("summa", "church-fathers", "bible"), 3),
    Scenario("healthy_quota_seats", healthy, "hyde_cohere_luna",
             ("summa", "church-fathers", "bible"), 3),
    Scenario("healthy_cohere_only", healthy, "hyde_cohere",
             ("summa", "church-fathers", "bible"), 3),
    Scenario("healthy_nohyde", healthy, "nohyde_cohere_haiku",
             ("summa", "church-fathers", "bible"), 4),
    Scenario("failures", failures, "hyde_cohere_luna_seats10t80_ftsminmatch",
             ("summa", "church-fathers", "bible"), 3),
    Scenario("listwise_down", listwise_down, "hyde_cohere_luna_seats10t80_ftsminmatch",
             ("summa", "church-fathers", "bible"), 3),
    Scenario("listwise_raises", listwise_raises, "hyde_cohere_luna_seats10t80_ftsminmatch",
             ("summa", "church-fathers", "bible"), 5),
    Scenario("keyword_fails", keyword_fails, "hyde_cohere_luna_seats10t80_ftsminmatch",
             ("summa", "church-fathers", "bible"), 3),
    Scenario("embed_fails", embed_fails, "hyde_cohere_luna_seats10t80_ftsminmatch",
             ("summa", "bible"), 3),
    Scenario("lookup_fails", lookup_fails, "hyde_cohere_luna_seats10t80_ftsminmatch",
             ("summa", "church-fathers", "bible"), 3),
    Scenario("nothing_passes", nothing_passes, "hyde_cohere_luna_seats10t80_ftsminmatch",
             ("summa", "church-fathers", "bible"), 3),
    Scenario("one_collection_below", one_collection_below,
             "hyde_cohere_luna_seats10t80_ftsminmatch", ("summa", "church-fathers", "bible"), 3),
    Scenario("long_documents", long_documents, "hyde_cohere_luna_seats10t80_ftsminmatch",
             ("church-fathers",), 5),
    Scenario("focused", healthy, "hyde_cohere_luna_seats10t80_ftsminmatch",
             ("church-fathers",), 10),
    Scenario("focused_bible", healthy, "hyde_cohere_luna_seats10t80_ftsminmatch",
             ("bible",), 10),
)


def _plain(value: Any) -> Any:
    if dataclasses.is_dataclass(value) and not isinstance(value, type):
        return {k: _plain(v) for k, v in dataclasses.asdict(value).items()}
    if isinstance(value, dict):
        return {str(k): _plain(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_plain(v) for v in value]
    return value


def snapshot(result: Any, calls: list[tuple]) -> dict[str, Any]:
    """Everything a run decided, minus wall-clock durations."""
    out = _plain(result)
    if isinstance(out, dict):
        out["step_timings"] = [t["step"] for t in out["step_timings"]]
        out.pop("total_duration_s", None)
    return {"result": out, "calls": _plain(calls)}


async def run_scenario(scenario: Scenario, pipeline=None, **run_kwargs) -> dict[str, Any]:
    """Run one scenario on the fakes; a pipeline failure is part of the snapshot."""
    from app.rag.pipelines import runner
    from app.rag.pipelines.registry import PIPELINES
    from app.rag.search_plan import resolve_search_plan

    config = pipeline if pipeline is not None else PIPELINES[scenario.pipeline]
    plan = resolve_search_plan(scenario.collections, scenario.quota)
    random.seed(1234)  # the listwise shuffle
    with fake_ports(scenario.script()) as ports:
        try:
            result = await runner.run(
                config, "why pray if God knows everything", list(plan.collections),
                plan.quota, search_plan=plan, **run_kwargs,
            )
        except runner.PipelineExecutionError as exc:
            return {"error": {"stage": exc.stage, "cost_breakdown": exc.cost_breakdown,
                              "cost_eligible": exc.cost_eligible},
                    "calls": _plain(ports.calls)}
    return snapshot(result, ports.calls)


async def _write_golden() -> None:
    golden = {s.name: await run_scenario(s) for s in SCENARIOS}
    GOLDEN.write_text(json.dumps(golden, indent=1, sort_keys=True) + "\n")
    print(f"wrote {GOLDEN} ({len(golden)} scenarios)")


async def _check_golden() -> list[str]:
    """Every scenario, traced and untraced, against the golden file: the mismatches."""
    from app.rag.pipelines.trace import StageTrace

    golden = json.loads(GOLDEN.read_text())
    mismatches = []
    for s in SCENARIOS:
        for label, kwargs in (("off", {}), ("on", {"trace": StageTrace()})):
            got = json.loads(json.dumps(await run_scenario(s, **kwargs), sort_keys=True))
            if got != golden[s.name]:
                mismatches.append(f"{s.name} (tracing {label})")
    return mismatches


if __name__ == "__main__":
    # Run with PYTHONHASHSEED=0, from a directory without an .env (settings read one
    # from the working directory), and conftest's stub environment variables: the
    # golden file was recorded that way, because RRF orders score ties and collections
    # by Python's per-process string hash (see the test module).
    import asyncio
    import sys

    if sys.argv[1:] == ["--check"]:
        bad = asyncio.run(_check_golden())
        print("\n".join(bad) or "all scenarios match the golden runs")
        if bad:
            print("If master's ranking changed on purpose, rewrite the golden file from "
                  "master's runner with the environment above: python -m tests.runner_scenarios")
        sys.exit(1 if bad else 0)
    asyncio.run(_write_golden())
