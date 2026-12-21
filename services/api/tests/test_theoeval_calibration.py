"""Step 4a of the evaluation platform (#694): calibration tooling, on synthetic data only.

Source runs are built here from synthetic passages; the judge is a fake backend whose
biases are known, so the agreement report's numbers can be checked exactly. The network
is blocked and starting a process is refused: nothing here judges for real.
"""

from __future__ import annotations

import json
import os
import re
import socket
import subprocess
from datetime import UTC, datetime
from pathlib import Path

import pytest

from theoeval.artifacts import RunDir
from theoeval.calibration.agreement import PairStats, agreement, render_report, run_agreement, weighted_kappa, write_report
from theoeval.calibration.manifest import build_manifest, render_markdown, select_questions
from theoeval.calibration.plan import (
    forecast,
    load_plan,
    pilot_usage,
    prepare_calibration_run,
    render_forecast,
)
from theoeval.calibration.sources import TEXTS, JsonlTextStore, Source, write_texts
from theoeval.fixture import load_fixture
from theoeval.hashing import passage_subject_hash, set_hash, sha256
from theoeval.judge.backend import CallResult, Invocation
from theoeval.judge.jobs import displayed_subjects
from theoeval.judge.preflight import PreflightReport
from theoeval.judge.queue import JobBook, JudgeQueue, Limits
from theoeval.records import Attempt, Judgment, Passage, StageEvent
from theoeval.suites.suite import load_cases

MODEL = "claude-opus-5-5"
AT = datetime(2026, 12, 21, tzinfo=UTC)


@pytest.fixture(autouse=True)
def offline(monkeypatch, tmp_path):
    for key in ("ANTHROPIC_API_KEY", "OPENAI_API_KEY", "COHERE_API_KEY", "DATABASE_URL"):
        monkeypatch.delenv(key, raising=False)

    def refuse(*_a, **_k):
        raise AssertionError("calibration tests must not touch the network or start a process")

    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket, "getaddrinfo", refuse)
    monkeypatch.setattr(subprocess, "Popen", refuse)
    monkeypatch.setattr(subprocess, "run", refuse)
    monkeypatch.setenv("THEOEVAL_HOME", str(tmp_path / "home"))


# --- Synthetic source runs ----------------------------------------------------------------

AUTHORS = ["Augustine", "John Chrysostom", "Thomas Aquinas", "Alphonsus Liguori", "Blaise Pascal", None]
DATES = ["c. 393", "c. 391", "1265 to 1274", "1759", "1662", None]


def _passage(case_id: str, i: int) -> tuple[Passage, str]:
    grade = i % 5
    # Passages 0 and 1 share a reference: two translations of one witness.
    ref = f"{case_id} reference {0 if i < 2 else i}"
    text = f"Synthetic passage {i} for {case_id}. [g{grade}] " + "Words of the witness on the question. " * (3 + i % 4)
    p = Passage(
        passage_id=f"{case_id}-p{i:02d}", document_id=f"doc-{case_id}-{i % 7}", corpus_version="syn-1",
        reference=ref, content_sha256=sha256(text), collection="church-fathers",
        document_title=f"Work {i % 7}", author=AUTHORS[i % len(AUTHORS)], date=DATES[i % len(DATES)],
        role="Objection 2" if i % 9 == 4 else None, access="full",
    )
    return p, text


def make_source(run_id: str, case_ids: list[str], *, n_passages: int = 30) -> Source:
    fx = load_fixture("prayer")
    manifest = fx.manifest.model_copy(update={"run_id": run_id, "created_at": AT})
    run = RunDir.create(manifest)
    texts: dict[str, str] = {}
    for case_id in case_ids:
        ps = []
        for i in range(n_passages):
            p, t = _passage(case_id, i)
            texts[p.content_sha256] = t
            run.append(p)
            ps.append(p)
        for arm, shown_ids in (("a111", list(range(0, 8))), ("a110", [0, 2, 3, 5, 9, 11, 12, 14])):
            aid = f"{run_id}:{case_id}:{arm}"
            shown = [ps[i] for i in shown_ids if i < len(ps)]
            seq = 0
            for r, p in enumerate(ps, start=1):
                run.append(StageEvent(attempt_id=aid, stage="fuse", stage_seq=seq, stage_id="fuse#0",
                                      passage_id=p.passage_id, output_rank=r, decision="kept"))
                seq += 1
            for r, p in enumerate(ps, start=1):
                if p in shown:
                    continue
                late = r <= 20
                run.append(StageEvent(attempt_id=aid, stage="cohere" if late else "collection_trim", stage_seq=seq,
                                      stage_id="cut#0", passage_id=p.passage_id, decision="dropped", reason="cutoff"))
                seq += 1
            for r, p in enumerate(shown, start=1):
                run.append(StageEvent(attempt_id=aid, stage="display", stage_seq=seq, stage_id="display#0",
                                      passage_id=p.passage_id, output_rank=r, decision="kept"))
                seq += 1
            run.append(Attempt(attempt_id=aid, run_id=run_id, case_id=case_id, arm_id=arm, source="replay",
                               started_at=AT, finished_at=AT, completion="completed", outcome="success",
                               displayed_set_hash=set_hash(case_id, displayed_subjects(shown))))
    write_texts(run.path / TEXTS, texts)
    return Source.load(run_id)


@pytest.fixture
def cases():
    return {c.case_id: c for c in load_cases("cases")}


@pytest.fixture
def chosen(cases):
    return select_questions(list(cases.values()), n=10, seed=1)


@pytest.fixture
def source(chosen):
    return make_source("src-1", [c.case_id for c, _ in chosen])


@pytest.fixture
def manifest(chosen, source):
    return build_manifest("cal-test", chosen, [source], created_at=AT, seed=1)


# --- A fake judge with known biases --------------------------------------------------------


class FakeJudge:
    """A backend that grades from the ``[gN]`` marker in each passage's text.

    ``noisy_every``: every n-th passage answer is one grade higher (judge variance).
    ``position_bias``: preferences always pick the side shown first.
    ``first_card_holistic``: a set's holistic grade is its first card's grade (order effect).
    """

    name = "claude-subscription"
    billing = "subscription"
    model = MODEL
    effort = "high"
    fingerprint = Invocation().fingerprint

    def __init__(self, *, noisy_every: int = 0, position_bias: bool = False, first_card_holistic: bool = False,
                 limit_after: int | None = None):
        self.noisy_every = noisy_every
        self.position_bias = position_bias
        self.first_card_holistic = first_card_holistic
        self.limit_after = limit_after
        self.calls = 0
        self.answers = 0

    def call(self, prompt: str) -> CallResult:
        self.calls += 1
        if self.limit_after is not None and self.calls > self.limit_after:
            return CallResult("limit", detail="subscription limit reached (five_hour)")
        cards = re.findall(r'<(?:item|card) id="(\w+)">\n(?:attribution: [^\n]*\n)?<passage>\n(.*?)\n</passage>', prompt, re.S)
        grade = {i: int(re.search(r"\[g(\d)\]", t).group(1)) for i, t in cards}
        if "\nPassages:\n" in prompt:
            rows = []
            for i, t in cards:
                self.answers += 1
                g = grade[i]
                if self.noisy_every and self.answers % self.noisy_every == 0:
                    g = min(4, g + 1)
                rows.append({"id": i, "status": "graded", "grade": g, "justification": "j",
                             "supporting_quote": t[:30] if g >= 2 else None, "span_location": None,
                             "context_sufficient": True, "historical_authority_fit": "n/a", "voice_risk": False,
                             "misleading_attribution": False})
            body = {"judgments": rows}
        elif "Set A, in display order" in prompt:
            a = sum(g for i, g in grade.items() if i.startswith("A"))
            b = sum(g for i, g in grade.items() if i.startswith("B"))
            pref = "A" if self.position_bias or a > b else "B" if b > a else "tie"
            body = {"status": "graded", "preference": pref, "decisive": [], "justification": "j"}
        else:
            ids = [i for i, _ in cards]
            hol = grade[ids[0]] if self.first_card_holistic else 3
            body = {"cards": [{"id": i, "label": "distinct" if n == 0 else "elaboration", "reason": "r", "insight": None}
                              for n, i in enumerate(ids)], "status": "graded", "complementarity": 3, "holistic": hol,
                    "justification": "j"}
        return CallResult("ok", text=json.dumps(body), usage={"input_tokens": 1000.0, "output_tokens": 200.0},
                          usage_known=True, resolved_model=MODEL)


def _report():
    return PreflightReport(ok=True, at=datetime.now(UTC).isoformat(), fingerprint=FakeJudge.fingerprint,
                           model=MODEL, effort="high")


def _prepare(manifest, source, cases, run_id="cal-run", **kw):
    return prepare_calibration_run(manifest, [source], cases, run_id=run_id, home=None, model=MODEL, effort="high",
                                   created_at=AT, **kw)


def _judge(run, cases, backend, **kw):
    q = JudgeQueue(run=run, backend=backend, cases=cases, passages={p.passage_id: p for p in run.iter(Passage)},
                   texts=JsonlTextStore(run.path / TEXTS), preflight=_report(), **kw)
    return q.run_queue()


# --- Selection -----------------------------------------------------------------------------


def test_ten_varied_questions(cases, chosen):
    assert len(chosen) == 10 and len({c.case_id for c, _ in chosen}) == 10
    families = [(c.category or "").split("_")[0] for c, _ in chosen]
    assert len(set(families)) == 10  # no family repeats while others are unused
    assert select_questions(list(cases.values()), n=10, seed=1) == chosen  # deterministic
    req = select_questions(list(cases.values()), n=10, seed=1, require=["legacy-000"])
    assert req[0][0].case_id == "legacy-000" and len(req) == 10


def test_manifest_meets_its_targets_with_reasons(manifest):
    assert (len(manifest.questions), len(manifest.pairs), len(manifest.sets), len(manifest.comparisons)) == (10, 100, 20, 10)
    assert not manifest.shortfalls
    strata = {s for p in manifest.pairs for s in p.strata}
    for wanted in ("late", "archaic", "rejected_voice", "duplicate_translation", "independent_testimony", "displayed", "cut"):
        assert wanted in strata, wanted
    assert sum(s.reversed_probe for s in manifest.sets) == 10
    for c in manifest.comparisons:
        assert c.first.set_hash != c.second.set_hash and c.first.arm_id != c.second.arm_id


def test_manifest_page_is_readable_without_hashes(manifest):
    md = render_markdown(manifest)
    assert "| Target | 10 | 100 | 20 | 10 |" in md and "| Chosen | 10 | 100 | 20 | 10 |" in md
    for q in manifest.questions:
        assert q.question in md
    for p in manifest.pairs[:5]:
        assert p.subject_hash not in md and p.passage_id not in md


def test_shortfalls_are_reported_not_hidden(chosen):
    thin = make_source("src-thin", [chosen[0][0].case_id], n_passages=6)
    m = build_manifest("thin", chosen, [thin], created_at=AT)
    assert any("no source run holds it" in s for s in m.shortfalls)
    assert any("6 of 10 pairs" in s for s in m.shortfalls)


# --- Plan and forecast -----------------------------------------------------------------------


def test_plan_covers_every_condition_without_mixing_questions(manifest, source, cases):
    run, plan = _prepare(manifest, source, cases)
    by_cond: dict[str, list] = {}
    for j in plan.jobs:
        by_cond.setdefault(plan.conditions[j.job_id], []).append(j)
    assert set(by_cond) == {"passage:b1", "passage:b5", "passage:b10", "passage:b25", "set", "set:reversed",
                            "preference:ab", "preference:ba"}
    assert len(by_cond["passage:b1"]) == 100 * 3 and all(len(j.items) == 1 for j in by_cond["passage:b1"])
    assert all(len(j.items) == 5 for j in by_cond["passage:b5"]) and len(by_cond["passage:b5"]) == 20 * 3
    assert all(len(j.items) == 10 for j in by_cond["passage:b10"])
    assert all(len(j.items) == 25 for j in by_cond["passage:b25"])  # pairs plus same-question fillers
    assert len(by_cond["set"]) == 20 * 3 and len(by_cond["set:reversed"]) == 10 * 3
    assert len(by_cond["preference:ab"]) == len(by_cond["preference:ba"]) == 10 * 3
    assert all(not j.swapped for j in by_cond["preference:ab"]) and all(j.swapped for j in by_cond["preference:ba"])
    assert {j.repetition for j in plan.jobs} == {0, 1, 2}
    for j in plan.jobs:
        assert all(it.passage_id.startswith(j.case_id) for it in (*j.items, *j.items_b))
    # Every b25 batch holds all ten of its question's pairs.
    for j in by_cond["passage:b25"]:
        assert sum(it.subject_hash in plan.pair_subjects for it in j.items) == 10
    stored = load_plan(run)
    assert stored["conditions"] == plan.conditions and len(JobBook.load(run).jobs) == len(plan.jobs)
    assert (run.path / "calibration.md").exists() and run.manifest().mode == "subscription"


def test_forecast_before_any_pilot_and_after_one(manifest, source, cases):
    run, plan = _prepare(manifest, source, cases)
    f = forecast(plan.jobs, plan.conditions)
    assert f.total_jobs == len(plan.jobs) and f.expected_tokens is None and f.windows is None
    md = render_forecast(f)
    assert "No usable pilot measurement" in md and "no token allowance" in md and f"{f.total_reserved:,}" in md

    pilot_run, _ = _prepare(manifest, source, cases, run_id="pilot", batch_sizes=(1,), repeats=1)
    _judge(pilot_run, cases, FakeJudge(), limits=Limits(max_jobs=6))
    usage = pilot_usage(pilot_run)
    assert usage.tries == 6 and usage.unknown == 0 and usage.model("passage") is not None
    f2 = forecast(plan.jobs, plan.conditions, pilot=usage, tokens_per_window=2_000_000)
    lo, mid, hi = f2.expected_tokens or (0, 0, 0)
    assert 0 < lo <= mid <= hi < f2.total_reserved and f2.windows is not None
    assert "from pilot `pilot`" in render_forecast(f2)


# --- Agreement -------------------------------------------------------------------------------


def test_weighted_kappa_known_values():
    assert weighted_kappa([(0, 0), (1, 1), (2, 2), (3, 3), (4, 4)]) == pytest.approx(1.0)
    assert weighted_kappa([]) is None
    assert weighted_kappa([(2, 2), (2, 2)]) is None  # one category: chance disagreement is zero
    # Hand-computed: pairs (0,1),(1,0),(2,2),(4,4), quadratic weights /16.
    k = weighted_kappa([(0, 1), (1, 0), (2, 2), (4, 4)])
    observed = (1 / 16 + 1 / 16) / 4
    rows = cols = [1, 1, 1, 0, 1]
    expected = sum(((i - j) ** 2 / 16) * rows[i] * cols[j] for i in range(5) for j in range(5)) / 16
    assert k == pytest.approx(1 - observed / expected)
    assert weighted_kappa([(0, 4), (4, 0)]) < 0
    s = PairStats.of([(0, 0), (1, 2), (3, 1)])
    assert (s.n, s.exact, s.within_one, s.severe) == (3, 1 / 3, 2 / 3, 1)


def test_perfectly_consistent_judge(manifest, source, cases):
    run, plan = _prepare(manifest, source, cases)
    r0 = _judge(run, cases, FakeJudge())
    assert r0.complete
    r = run_agreement(run)
    for cond in ("passage:b1", "passage:b5", "passage:b10", "passage:b25"):
        s = r.passage_repeat[cond]
        assert s.exact == 1 and s.severe == 0 and s.kappa == pytest.approx(1.0)
    b1 = r.passage_repeat["passage:b1"]
    assert b1.n == 100 * 3  # three repetitions give three pairs per passage
    for cond in ("passage:b5", "passage:b10", "passage:b25"):
        assert r.passage_vs_single[cond].n == 100 and r.passage_vs_single[cond].exact == 1
    assert r.side_reversals == 0 and r.side_pairs == 30
    assert r.set_order["holistic"].exact == 1
    assert sum(r.histograms["passage:b1"].values()) == 300


def test_biased_judge_shows_up_in_every_figure(manifest, source, cases):
    run, _ = _prepare(manifest, source, cases)
    _judge(run, cases, FakeJudge(noisy_every=4, position_bias=True, first_card_holistic=True))
    r = run_agreement(run)
    b1 = r.passage_repeat["passage:b1"]
    assert b1.exact is not None and b1.exact < 1 and b1.within_one == 1 and b1.severe == 0
    assert r.side_reversals == r.side_pairs == 30  # always picks the first side shown: every pair reverses
    assert r.reversal_rate == 1
    assert r.set_order["holistic"].exact is not None and r.set_order["holistic"].exact < 1
    md = render_report(r)
    assert "Side reversals: 30 of 30" in md and "Weighted κ" in md and "undefined" not in md.split("## Set")[0]


def test_only_completed_tries_count(manifest, source, cases):
    run, plan = _prepare(manifest, source, cases)
    _judge(run, cases, FakeJudge())
    plan_file = load_plan(run)
    judgments = list(run.iter(Judgment))
    complete = JobBook.load(run).complete_batches()
    some = next(iter(complete))
    partial = {k: v for k, v in complete.items() if k != some}
    full = agreement(judgments, plan_file["conditions"], complete, set(plan_file["pair_subjects"]),
                     set_origin=plan_file["set_origin"])
    cut = agreement(judgments, plan_file["conditions"], partial, set(plan_file["pair_subjects"]),
                    set_origin=plan_file["set_origin"])
    total = sum(s.n for s in full.passage_repeat.values()) + sum(s.n for s in full.set_repeat.values())
    assert sum(s.n for s in cut.passage_repeat.values()) + sum(s.n for s in cut.set_repeat.values()) < total \
        or cut.side_pairs < full.side_pairs


def test_a_limit_pauses_and_resume_finishes(manifest, source, cases):
    run, plan = _prepare(manifest, source, cases)
    first = _judge(run, cases, FakeJudge(limit_after=40))
    assert first.stopped == "subscription_limit" and first.remaining
    second = _judge(run, cases, FakeJudge())
    assert second.complete and second.dispatched == len(first.remaining)
    r = run_agreement(run)
    assert r.passage_repeat["passage:b1"].n == 300


def test_texts_are_hash_checked(tmp_path):
    path = tmp_path / "texts.jsonl"
    path.write_text(json.dumps({"content_sha256": "0" * 64, "content": "changed"}) + "\n")
    with pytest.raises(Exception, match="does not match"):
        JsonlTextStore(path)


def test_subject_hashes_line_up_with_pools(manifest, source):
    p = source.passages[manifest.pairs[0].passage_id]
    assert manifest.pairs[0].subject_hash == passage_subject_hash(p)
    assert os.environ["THEOEVAL_HOME"] and not Path(os.environ["THEOEVAL_HOME"]).joinpath(".git").exists()


@pytest.fixture(autouse=True)
def _no_fsync(monkeypatch):
    # Durability is the artifacts tests' concern; here it only slows hundreds of appends.
    monkeypatch.setattr(os, "fsync", lambda _fd: None)


# --- Review round 1 regressions ---------------------------------------------------------------


def test_forecast_models_a_fixed_cost_per_call(manifest, source, cases):
    from theoeval.calibration.plan import PilotUsage

    run, plan = _prepare(manifest, source, cases)
    # Every call costs 1200 tokens whatever its size: a ratio fitted on big batches would
    # forecast single-passage jobs far below that.
    pilot = PilotUsage(run_id="p", points={"passage": [(5_000, 1200.0), (20_000, 1200.0)],
                                           "set": [(9_000, 1200.0)], "preference": [(9_000, 1200.0), (12_000, 1200.0)]},
                       tries=5, jobs=5, unknown=0)
    f = forecast(plan.jobs, plan.conditions, pilot=pilot)
    assert f.expected_tokens is not None
    lo, mid, hi = f.expected_tokens
    assert mid == pytest.approx(1200 * f.total_jobs, rel=0.01)
    assert "one job size only" in f.bases["set"]


def test_forecast_counts_retries_and_flags_unmeasured_tasks(manifest, source, cases):
    from theoeval.calibration.plan import PilotUsage

    run, plan = _prepare(manifest, source, cases)
    base = forecast(plan.jobs, plan.conditions)
    assert f"at most {base.total_jobs * 3:,} requests" in render_forecast(base)
    assert f"--max-tokens {base.total_reserved * 3}" in render_forecast(base)
    pilot = PilotUsage(run_id="p", points={"passage": [(5_000, 1000.0), (10_000, 1500.0)]}, tries=6, jobs=3, unknown=0)
    f = forecast(plan.jobs, plan.conditions, pilot=pilot)
    assert f.tries_per_job == 2
    assert "no pilot measurement" in f.bases["set"] and "no pilot measurement" in f.bases["preference"]
    one_try = forecast(plan.jobs, plan.conditions, pilot=PilotUsage(run_id="p", points=pilot.points, tries=3, jobs=3,
                                                                     unknown=0))
    assert f.expected_tokens and one_try.expected_tokens
    assert f.expected_tokens[1] == pytest.approx(2 * one_try.expected_tokens[1], rel=0.01)


def test_pilot_usage_ignores_limited_tries(manifest, source, cases):
    pilot_run, _ = _prepare(manifest, source, cases, run_id="pilot-lim", batch_sizes=(1,), repeats=1)
    _judge(pilot_run, cases, FakeJudge(limit_after=3))
    u = pilot_usage(pilot_run)
    assert u.tries == 3 and u.jobs == 3  # the limited fourth try is not a measurement


def test_calibration_judges_passages_raw_only(manifest, source, cases):
    run, plan = _prepare(manifest, source, cases)
    assert {j.context_variant for j in plan.jobs if j.task == "passage"} == {"raw"}


def test_a_tie_on_one_side_is_not_a_reversal():
    def pref(rep, swapped, choice, n):
        return Judgment(judgment_id=f"j{n}", request_hash="r", case_id="c", task="preference", subject_hash="x",
                        subject_hash_b="y", swapped=swapped, rubric_version="p", backend="claude-subscription",
                        repetition=rep, preference=choice, batch_id=f"job{n}#1")
    js = [pref(0, False, "A", 1), pref(0, True, "tie", 2), pref(1, False, "A", 3), pref(1, True, "A", 4)]
    cond = {"job1": "preference:ab", "job2": "preference:ba", "job3": "preference:ab", "job4": "preference:ba"}
    r = agreement(js, cond, {f"job{n}#1": 1 for n in range(1, 5)}, set())
    assert (r.side_reversals, r.side_pairs, r.tie_mismatches) == (1, 1, 1)


def test_the_page_lists_the_fillers(manifest, source, cases):
    run, plan = _prepare(manifest, source, cases)
    md = (run.path / "calibration.md").read_text()
    assert "Batch-25 fillers" in md and all(f"`{c}`: 15 fillers" in md for c in plan.fillers)


# --- Fresh review (loop 2) regressions ---------------------------------------------------------


def test_cli_select_prepare_forecast_report(source, capsys):
    from theoeval.calibration.__main__ import main

    assert main(["select", "--name", "cli", "--sources", "src-1", "--seed", "1"]) == 0
    assert "10 questions, 100 pairs, 20 sets, 10 comparisons" in capsys.readouterr().out
    assert main(["select", "--name", "cli", "--sources", "src-1"]) == 3  # chosen once
    assert main(["prepare", "--name", "cli", "--run", "cli-run", "--model", "claude-sonnet-5-5"]) == 0
    out = capsys.readouterr().out
    assert "Calibration forecast" in out and "nothing sent" in out
    run = RunDir.open("cli-run")
    assert {j.model for j in JobBook.load(run).jobs.values()} == {"claude-sonnet-5-5"}
    assert main(["forecast", "--run", "cli-run", "--tokens-per-window", "1000000"]) == 0
    assert main(["report", "--run", "cli-run"]) == 0
    assert (run.path / "derived" / "calibration_agreement.md").exists()


def test_a_source_without_texts_is_refused(chosen):
    make_source("src-notext", [chosen[0][0].case_id])
    (Path(os.environ["THEOEVAL_HOME"]) / "runs" / "src-notext" / TEXTS).unlink()
    with pytest.raises(Exception, match="texts.jsonl"):
        Source.load("src-notext")


def test_passages_without_text_are_not_chosen(chosen):
    src = make_source("src-gaps", [c.case_id for c, _ in chosen])
    for p in list(src.passages.values())[::3]:
        src.texts.texts.pop(p.content_sha256, None)
    m = build_manifest("gaps", chosen, [src], created_at=AT)
    assert all(src.has_text(src.passages[p.passage_id]) for p in m.pairs)
    assert any("no stored text" in s for s in m.shortfalls)


def test_extrapolated_jobs_widen_the_high_end(manifest, source, cases):
    from theoeval.calibration.plan import PilotUsage

    run, plan = _prepare(manifest, source, cases)
    # A pilot of single passages only: a narrow range of sizes.
    narrow = PilotUsage(run_id="p", points={"passage": [(5_500, 4_000.0), (6_000, 4_100.0), (7_000, 4_200.0)],
                                            "set": [(9_000, 5_000.0), (10_000, 5_500.0)],
                                            "preference": [(14_000, 6_000.0), (15_000, 6_500.0)]},
                        tries=7, jobs=7, unknown=0)
    f = forecast(plan.jobs, plan.conditions, pilot=narrow)
    assert "outside the sizes the pilot measured" in f.bases["passage"]
    b25 = [j for j in plan.jobs if plan.conditions[j.job_id] == "passage:b25"]
    m = narrow.model("passage")
    assert m is not None
    for j in b25:
        _, _, hi, out = m.predict(j.est_tokens)
        assert out and hi >= j.est_tokens * m.worst_ratio


# --- Records the dashboard reads (judgeview) ----------------------------------------------------


def test_the_queue_leaves_its_session_report_and_judgeview_reads_the_cap(manifest, source, cases):
    from theoeval.judge.queue import QUEUE_SESSION
    from theoeval.judgeview import queue_state

    run, _ = _prepare(manifest, source, cases, run_id="sess", batch_sizes=(1,), repeats=1)
    _judge(run, cases, FakeJudge(limit_after=4))
    doc = json.loads((run.path / QUEUE_SESSION).read_text())
    assert doc["stopped"] == "subscription_limit" and doc["complete"] is False
    assert doc["limits"]["max_tries"] == 3 and "at" in doc and doc["remaining"]
    state = queue_state(run, JobBook.load(run))
    assert "from judge_queue.json" in json.dumps(state)
    assert state["retry_cap"]["known"] is True and state["limits"]["session_stop"] == "subscription_limit"


def test_the_agreement_file_has_the_keys_judgeview_knows(manifest, source, cases):
    from theoeval.judgeview import AGREEMENT_KEYS

    run, _ = _prepare(manifest, source, cases, run_id="keys", batch_sizes=(1,), repeats=2)
    _judge(run, cases, FakeJudge(position_bias=True))
    write_report(run)
    doc = json.loads((run.path / "derived" / "calibration_agreement.json").read_text())
    assert set(doc) == set(AGREEMENT_KEYS)
    assert doc["version"] == "agreement-v1" and doc["reversal_rate"] == 1.0


# --- Gap J9: the #707 review's follow-ups -------------------------------------------------------


def test_two_digit_years_are_archaic_but_a_day_of_the_month_is_not():
    from theoeval.calibration.manifest import _year

    def year(date):
        return _year(Passage.model_construct(date=date))

    assert year("c. 95") == 95 and year("AD 50") == 50
    assert year("15 May 1891") == 1891 and year("1265-1274") == 1265 and year("") is None
    assert year("15 May") is None and year("Epiphany, 6 January") is None
    assert year("3 April 33") == 33 and year("May 15, 33") == 33 and year("4 Mar. 95") == 95
    assert year("April 33") == 33 and year("12-13 May") is None and year("May 12-13") is None
    assert year("martyred 95") == 95  # a word that starts like a month is not one


def test_a_short_batch_25_is_reported(chosen, cases):
    src = make_source("src-small", [c.case_id for c, _ in chosen], n_passages=20)
    m = build_manifest("cal-small", chosen, [src], created_at=AT, seed=1)
    run, plan = _prepare(m, src, cases, run_id="cal-small-run")
    assert plan.short and all(n < 25 for n in plan.short.values())
    assert "(short: a batch of" in (run.path / "calibration.md").read_text()


def test_one_passage_id_with_two_texts_across_sources_is_refused(manifest, source, chosen, cases):
    other = make_source("src-2", [c.case_id for c, _ in chosen])
    first, second = manifest.pairs[0], next(p for p in manifest.pairs[1:] if p.case_id == manifest.pairs[0].case_id)
    other.passages[first.passage_id] = other.passages[first.passage_id].model_copy(update={"content_sha256": "0" * 64})
    pairs = list(manifest.pairs)
    pairs[pairs.index(second)] = second.model_copy(update={"source_run": "src-2", "passage_id": first.passage_id})
    with pytest.raises(ValueError, match="different text or attribution in two source runs"):
        prepare_calibration_run(manifest.model_copy(update={"pairs": tuple(pairs)}), [source, other], cases,
                                run_id="cal-clash", home=None, model=MODEL, effort="high", created_at=AT)
    # The same text with a repaired date: the queue would refuse those jobs mid-run.
    other.passages[first.passage_id] = source.passages[first.passage_id].model_copy(update={"date": "c. 1999"})
    with pytest.raises(ValueError, match="different text or attribution"):
        prepare_calibration_run(manifest.model_copy(update={"pairs": tuple(pairs)}), [source, other], cases,
                                run_id="cal-clash-2", home=None, model=MODEL, effort="high", created_at=AT)


def test_the_forecast_warns_when_the_pilot_judged_with_another_model(source, capsys):
    from theoeval.calibration.__main__ import main

    assert main(["select", "--name", "warn", "--sources", "src-1", "--seed", "1"]) == 0
    assert main(["prepare", "--name", "warn", "--run", "warn-pilot", "--model", "claude-sonnet-5-5"]) == 0
    assert main(["prepare", "--name", "warn", "--run", "warn-run", "--model", MODEL]) == 0
    capsys.readouterr()
    assert main(["forecast", "--run", "warn-run", "--pilot", "warn-pilot"]) == 0
    assert "**Warning:** the pilot judged with" in capsys.readouterr().out
    assert main(["forecast", "--run", "warn-run", "--pilot", "warn-run"]) == 0
    assert "**Warning:**" not in capsys.readouterr().out

def test_a_fixed_sample_extends_to_five_draws_and_is_reported_apart(manifest, source, cases):
    from theoeval.calibration.plan import extend_repeats

    run, plan = _prepare(manifest, source, cases, run_id="ext", batch_sizes=(1,), repeats=3)
    _judge(run, cases, FakeJudge())
    before = run_agreement(run)
    jobs = extend_repeats(run, cases=cases, texts=JsonlTextStore(run.path / TEXTS), sample=8, seed=2, to=5)
    assert len(jobs) == 8 * 2 and {j.repetition for j in jobs} == {3, 4}
    with pytest.raises(ValueError, match="already plans"):
        extend_repeats(run, cases=cases, texts=JsonlTextStore(run.path / TEXTS), to=3)
    _judge(run, cases, FakeJudge())
    after = run_agreement(run)
    assert after.passage_repeat["passage:b1"] == before.passage_repeat["passage:b1"]
    assert after.passage_repeat["passage:b1:x5"].n == 8 * 10  # every pair of five draws
    assert "passage:b1:x5" not in after.passage_vs_single


def test_extend_keeps_one_fixed_sample(manifest, source, cases):
    from theoeval.calibration.plan import extend_repeats

    run, _ = _prepare(manifest, source, cases, run_id="ext2", batch_sizes=(1,), repeats=3)
    texts = JsonlTextStore(run.path / TEXTS)
    with pytest.raises(ValueError, match="odd"):
        extend_repeats(run, cases=cases, texts=texts, to=4)
    extend_repeats(run, cases=cases, texts=texts, sample=4, seed=1, to=5)
    with pytest.raises(ValueError, match="one fixed sample"):
        extend_repeats(run, cases=cases, texts=texts, sample=4, seed=2, to=5)
    assert extend_repeats(run, cases=cases, texts=texts, sample=4, seed=1, to=5)  # same sample: idempotent plan


def test_after_judging_the_suggested_ceiling_covers_the_whole_run(manifest, source, cases):
    from theoeval.calibration.__main__ import _forecast_md
    from theoeval.calibration.plan import extend_repeats

    run, _ = _prepare(manifest, source, cases, run_id="ceil", batch_sizes=(1,), repeats=3)
    _judge(run, cases, FakeJudge())
    used = JobBook.load(run).tokens_used()
    extend_repeats(run, cases=cases, texts=JsonlTextStore(run.path / TEXTS), sample=8, seed=2, to=5)
    md = _forecast_md(run, None, None)
    ceiling = int(re.search(r"--max-tokens (\d+)", md).group(1))
    assert used > 0 and ceiling > used and f"{used:,} tokens this run has already used" in md
    report = _judge(run, cases, FakeJudge(), limits=Limits(max_tokens=ceiling))
    assert report.complete


# --- Gap J8: proposing a batch size ------------------------------------------------------------


def _ps(n, within, severe, kappa):
    return PairStats(n=n, exact=within, within_one=within, severe=severe, kappa=kappa)


def test_the_largest_batch_that_holds_is_proposed_and_none_is_skipped_over():
    from theoeval.calibration.agreement import recommend_batch

    rep = {"passage:b1": _ps(300, 0.97, 3, 0.82)}
    vs = {"passage:b5": _ps(100, 0.98, 1, 0.81), "passage:b10": _ps(100, 0.96, 2, 0.79),
          "passage:b25": _ps(100, 0.91, 5, 0.72)}
    got = recommend_batch(rep, vs)
    assert got["batch"] == "passage:b10"
    assert [c["holds"] for c in got["checked"]] == [True, True, False]
    assert "within one grade 91%" in got["checked"][2]["why"] and "severe 5%" in got["checked"][2]["why"]
    # b10 fails on kappa alone, so b25 is not proposed even though it would hold.
    vs["passage:b10"] = _ps(100, 0.99, 0, 0.70)
    vs["passage:b25"] = _ps(100, 0.99, 0, 0.82)
    assert recommend_batch(rep, vs)["batch"] == "passage:b5"
    assert recommend_batch({}, vs)["batch"] is None  # no single-passage baseline, nothing to propose
    # A planned size with no valid grade at all (every output invalid) stops the proposal too.
    vs = {"passage:b5": _ps(100, 0.98, 1, 0.81), "passage:b25": _ps(100, 0.99, 0, 0.82)}
    got = recommend_batch(rep, vs, planned=["passage:b1", "passage:b5", "passage:b10", "passage:b25", "set"])
    assert got["batch"] == "passage:b5" and got["checked"][1]["why"] == "no valid judgments"
    # A size with jobs still to judge does not hold yet, whatever its figures so far.
    vs = {"passage:b5": _ps(100, 0.98, 1, 0.81), "passage:b10": _ps(3, 1.0, 0, 0.82)}
    got = recommend_batch(rep, vs, unfinished={"passage:b10"})
    assert got["batch"] == "passage:b5" and got["checked"][1]["why"] == "still being judged"
    assert recommend_batch(rep, vs, unfinished={"passage:b1"})["batch"] is None  # none yet
    # Finished, but on fewer pairs (one was unjudgeable): compared on the pairs it has.
    assert recommend_batch(rep, {"passage:b5": _ps(97, 0.98, 1, 0.81)})["batch"] == "passage:b5"
    # But pairs missing because the judge kept failing at that size: it does not hold.
    got = recommend_batch(rep, {"passage:b5": _ps(97, 0.98, 1, 0.81)}, exhausted={"passage:b5": 1})
    assert got["batch"] == "passage:b1" and "out of tries" in got["checked"][0]["why"]


def test_the_report_proposes_a_batch(manifest, source, cases):
    run, _ = _prepare(manifest, source, cases, run_id="j8", batch_sizes=(1, 5), repeats=2)
    _judge(run, cases, FakeJudge())
    r = write_report(run)
    assert r.batch_choice["batch"] == "passage:b5"  # the fake judge grades the same alone and in a batch
    md = (run.path / "derived" / "calibration_agreement.md").read_text()
    assert "## Batch size" in md and "You confirm it" in md


def test_a_report_during_judging_proposes_nothing_past_what_is_finished(manifest, source, cases):
    run, _ = _prepare(manifest, source, cases, run_id="j8-part", batch_sizes=(1, 5), repeats=2)
    _judge(run, cases, FakeJudge(), limits=Limits(max_jobs=3))
    r = write_report(run)
    assert r.batch_choice["batch"] is None
    assert all(not c["holds"] for c in r.batch_choice["checked"])


def test_a_size_whose_jobs_ran_out_of_tries_on_invalid_output_is_not_proposed(manifest, source, cases):
    run, _ = _prepare(manifest, source, cases, run_id="j8-bad", batch_sizes=(1, 5), repeats=2)
    garbage = CallResult(outcome="ok", text="not a verdict", usage={"input_tokens": 10}, usage_known=True)

    class FailsAtFive(FakeJudge):
        """Valid alone, unusable once five or more passages share a prompt."""

        def call(self, prompt):
            return garbage if prompt.count("[g") >= 5 else super().call(prompt)

    _judge(run, cases, FailsAtFive())  # the default retry cap, the one the report uses
    r = write_report(run)
    assert r.batch_choice["batch"] == "passage:b1"
    (b5_check,) = [c for c in r.batch_choice["checked"] if c["condition"] == "passage:b5"]
    assert not b5_check["holds"] and "out of tries" in b5_check["why"]
