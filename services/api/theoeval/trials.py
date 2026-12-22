"""The trial kit: the three smallest real trials, and a rehearsal of each.

Each trial is a list of steps, and each step is an exact command Carter runs from
``services/api``. A step is ``offline`` (nothing leaves this machine), ``subscription``
(it uses Carter's Claude subscription, never money) or ``paid`` (it spends dollars, under
a cap he sets). ``docs/eval/trials.md`` explains each trial in plain words.

``python -m theoeval trial rehearse N`` runs every step of trial N through the same command
code, in a throwaway folder, with stand-ins for everything real:

- the ``claude`` command is :class:`theoeval.judge.rehearsal.RehearsalCli`, which answers
  as the subscription would but starts nothing;
- the search providers are the runner-port fakes (``theoeval.ports``), and the database
  lookup of each document's access answers "full";
- the network is blocked, and so is every process but ``git`` (which records the commit);
- the dashboard step is checked through its read API rather than started.

A rehearsal that passes shows the path works end to end right before the real thing. It
says nothing about the real judge's grades or the real providers' answers.
"""
from __future__ import annotations

import asyncio
import contextlib
import io
import os
import socket
import subprocess
import tempfile
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any, Literal
from unittest import mock

Kind = Literal["offline", "subscription", "paid", "view"]

# Fixed names, so a trial's steps find each other and a rerun resumes rather than restarts.
SAMPLE_RUN = "trial1-sample"
JUDGE_RUN = "trial1-judge"
POOL = "prayer-pool"
CAL_NAME = "trial2-pilot"
CAL_RUN = "trial2-judge"
LIVE_RUN = "trial3-live"
PRODUCTION = "hyde_cohere_luna_seats10t80_ftsminmatch"  # app/rag/pipeline.py's _PRODUCTION_PIPELINE
LIVE_SUITE = "smoke-10"


# The account a subscription step judges on, as `trial show` prints it; Carter's two are
# $HOME/.claude-a and $HOME/.claude-b.
ACCOUNT = "$HOME/.claude-a"


@dataclass(frozen=True)
class Step:
    kind: Kind
    module: str  # "theoeval", "theoeval.judge" or "theoeval.calibration"
    args: tuple[str, ...]
    says: str  # what it does, in plain words

    @property
    def reads_corpus(self) -> bool:
        return self.kind == "paid" or "--resolve-corpus" in self.args

    def command(self, **values: str) -> str:
        # A subscription step names the account it judges on: without CLAUDE_CONFIG_DIR the
        # preflight refuses (claude would read ~/.claude, which may be another login).
        account = [f"CLAUDE_CONFIG_DIR={values.get('account', ACCOUNT)}"] if self.kind == "subscription" else []
        # Production names the live vector alias on Railway; a checkout's .env does not, and the code's
        # default ("chunks") no longer exists. The commands that read the live corpus name it.
        corpus = ["QDRANT_READ_COLLECTION=chunks_live"] if self.reads_corpus else []
        return " ".join([*account, *corpus, ".venv/bin/python", "-m", self.module, *(a.format(**values) for a in self.args)])


@dataclass(frozen=True)
class Trial:
    number: int
    title: str
    steps: tuple[Step, ...]
    values: dict[str, str] = field(default_factory=dict)


def _prayer_case() -> str:
    from theoeval.fixture import load_fixture

    return load_fixture("prayer").case.case_id


def trials() -> dict[int, Trial]:
    return {
        1: Trial(1, "Judge the prayer example for real, then score it", (
            Step("offline", "theoeval", ("sample", "--run-id", SAMPLE_RUN),
                 "Run the prayer example's two search setups offline (the same run the dashboard shows today)."),
            Step("offline", "theoeval.judge", ("pilot", "--run", JUDGE_RUN, "--dry-run"),
                 "Plan the judging and print how many requests and tokens it may use. Sends nothing."),
            Step("subscription", "theoeval.judge", ("preflight", "--extra-usage-off-confirmed", "{date}"),
                 "Check the subscription is set up safely: one short test request."),
            Step("subscription", "theoeval.judge",
                 ("pilot", "--run", JUDGE_RUN, "--extra-usage-off-confirmed", "{date}"),
                 "Judge the prayer passages, both result lists and one side-by-side comparison."),
            Step("offline", "theoeval.judge", ("status", "--run", JUDGE_RUN),
                 "Show how many judging requests are done, pending or failed."),
            Step("offline", "theoeval.judge",
                 ("measure", "--run", JUDGE_RUN, "--before", "{usage_before}", "--after", "{usage_after}"),
                 "Measure what the judging used: time, tokens, requests, batching, reuse, and the account's "
                 "/usage before and after (type /usage on that account just before the judging step and "
                 "just after it, and give each as SESSION/WEEK percent)."),
            Step("offline", "theoeval", ("score", "--run", SAMPLE_RUN, "--pool", POOL),
                 "Score the prayer run with the real grades instead of the example ones."),
            # Carter opens it from his phone or laptop, over Tailscale: it must listen beyond localhost.
            Step("view", "theoeval", ("dashboard", "--host", "0.0.0.0"),
                 f"Open the dashboard and look at run {SAMPLE_RUN}."),
        )),
        2: Trial(2, "The calibration pilot's first question", (
            Step("offline", "theoeval.calibration",
                 ("select", "--name", CAL_NAME, "--sources", SAMPLE_RUN, "--questions", "1", "--require", "{case}"),
                 "Choose the passages and lists to judge for one question (the prayer question)."),
            Step("offline", "theoeval.calibration",
                 ("prepare", "--name", CAL_NAME, "--run", CAL_RUN, "--batch-sizes", "1", "25", "--repeats", "1"),
                 "Plan the judging requests and print the forecast. Sends nothing."),
            Step("subscription", "theoeval.calibration",
                 ("judge", "--run", CAL_RUN, "--extra-usage-off-confirmed", "{date}"),
                 "Judge them: each passage alone and in a batch of 25, so we learn what batching changes."),
            Step("offline", "theoeval.calibration", ("report", "--run", CAL_RUN),
                 "Write the agreement report: do grades change when passages are judged in batches?"),
            Step("offline", "theoeval.judge",
                 ("measure", "--run", CAL_RUN, "--before", "{usage_before}", "--after", "{usage_after}"),
                 "Measure what the judging used: time, tokens, requests, batching, reuse, and the account's "
                 "/usage before and after (type /usage on that account just before the judging step and "
                 "just after it, and give each as SESSION/WEEK percent)."),
        )),
        3: Trial(3, "One paid live search run on the ten smoke questions", (
            Step("offline", "theoeval",
                 ("plan", "--suite", LIVE_SUITE, "--pipelines", PRODUCTION, "--approval", "--cap", "{cap}",
                  "--resolve-corpus"),
                 "Name the live corpus (read-only, about half a minute) and show the bill: the expected cost, "
                 "the worst case, and whether the cap covers it. Buys nothing."),
            Step("paid", "theoeval",
                 ("run", "--suite", LIVE_SUITE, "--pipelines", PRODUCTION, "--paid", "--cap", "{cap}",
                  "--authorized-by", "{who}", "--run-id", LIVE_RUN),
                 "Run production's search on the ten questions against the real providers, under the cap."),
            Step("view", "theoeval", ("dashboard", "--host", "0.0.0.0"),
                 f"Open the dashboard and look at run {LIVE_RUN}: its stages, timings and cost."),
        )),
    }


# --- the rehearsal --------------------------------------------------------------------------


@dataclass
class StepResult:
    step: Step
    command: str
    code: int
    output: str


@dataclass
class Rehearsal:
    trial: Trial
    home: Path
    results: list[StepResult] = field(default_factory=list)
    checks: list[tuple[str, bool, str]] = field(default_factory=list)
    judge_calls: int = 0

    @property
    def ok(self) -> bool:
        return all(r.code == 0 for r in self.results) and all(ok for _, ok, _ in self.checks)

    def render(self) -> str:
        lines = [f"Rehearsal of trial {self.trial.number}: {self.trial.title}",
                 f"(a throwaway folder: {self.home}; stand-ins for the judge and the providers)", ""]
        for n, r in enumerate(self.results, 1):
            lines.append(f"{'ok ' if r.code == 0 else 'NO '} step {n} [{r.step.kind}] {r.command}")
            lines += [f"      {line}" for line in r.output.strip().splitlines()[-12:]]
        lines.append("")
        for name, ok, detail in self.checks:
            lines.append(f"{'ok ' if ok else 'NO '} {name}: {detail}")
        if self.ok:
            lines.append(f"\nPASSED: every step ran through the real command code; "
                         f"the judge stand-in answered {self.judge_calls} request(s).")
        else:
            lines.append(f"\nFAILED: the folder is kept for a look: {self.home}" if self.home.exists()
                         else "\nFAILED: nothing was run and no folder was made.")
        return "\n".join(lines)


def _main(module: str) -> Callable[[list[str]], int]:
    if module == "theoeval":
        from theoeval.__main__ import main
    elif module == "theoeval.judge":
        from theoeval.judge.__main__ import main
    elif module == "theoeval.calibration":
        from theoeval.calibration.__main__ import main
    else:  # pragma: no cover
        raise ValueError(module)
    return main


def _refuse_network(*_a: Any, **_k: Any) -> None:
    raise RuntimeError("a rehearsal never touches the network")


def _only_git(real: Callable[..., Any]) -> Callable[..., Any]:
    def guarded(args: Any, *a: Any, **k: Any) -> Any:
        argv = [args] if isinstance(args, str) else list(args)
        if not argv or Path(str(argv[0])).name != "git":
            raise RuntimeError(f"a rehearsal starts no process but git (asked for {argv[:1]})")
        return real(args, *a, **k)
    return guarded


def _provider_script():
    """Four passages in each fresh-visitor collection but the first, every provider healthy."""
    from theoeval.ports import FakePassage, PortScript
    from theoeval.suites.defaults import recorded

    passages, vector, fts, cohere = [], {}, {}, {}
    for col in recorded()["collections"]:
        ids = [f"{col}-{n}" for n in range(4)]
        passages += [FakePassage(i, col, f"doc-{col}", f"Work {col}", f"Rehearsal passage {i}.", position=10 * n,
                                 chapter_key=f"{col}.{n}") for n, i in enumerate(ids)]
        vector[(col, "query")] = ids
        vector[(col, "hyde")] = ids[::-1]
        fts[col] = ids[:2]
        cohere[col] = {i: round(0.9 - 0.1 * n, 2) for n, i in enumerate(ids)}
    # One collection finds far more than the merge keeps, so the rehearsal meets passages a live run
    # names in its events but does not record.
    col = recorded()["collections"][0]
    many = [f"{col}-x{n}" for n in range(150)]
    passages += [FakePassage(i, col, f"doc-{col}", f"Work {col}", f"Rehearsal passage {i}.", position=100 + n,
                             chapter_key=f"{col}.x{n}") for n, i in enumerate(many)]
    vector[(col, "query")], vector[(col, "hyde")], fts[col] = many[:50], many[50:100], many[100:]
    cohere[col] = {i: round(0.9 - 0.001 * n, 3) for n, i in enumerate(many)}
    return PortScript.of(passages, vector=vector, fts=fts, cohere=cohere,
                         listwise={p.chunk_id: 0.8 for p in passages},
                         hyde={c: 1 for c in recorded()["collections"]})


def _modules_holding(real: Any, always: tuple[Any, ...]) -> list[Any]:
    """Every loaded theoeval module that bound the real ``claude`` port by name (the
    judge CLI, its session, calibration...), so no refactor can start the real judge in
    a rehearsal. The modules the trials run are imported first."""
    import importlib
    import sys

    for name in ("theoeval.judge.session", "theoeval.calibration.__main__", "theoeval.judge.__main__"):
        with contextlib.suppress(ImportError):
            importlib.import_module(name)
    found = {id(m): m for m in always}
    for name, mod in list(sys.modules.items()):
        if name.startswith("theoeval") and getattr(mod, "SubprocessPort", None) is real:
            found[id(mod)] = mod
    return list(found.values())


@contextlib.contextmanager
def _stand_ins(home: Path, trial: int) -> Iterator[Any]:
    from theoeval.judge import __main__ as judge_main
    from theoeval.judge import backend
    from theoeval.judge.rehearsal import RehearsalCli

    cli = RehearsalCli()
    operator = home / "operator"
    (operator / ".claude").mkdir(parents=True, exist_ok=True)
    (operator / ".claude-a").mkdir(parents=True, exist_ok=True)
    env = {k: v for k, v in os.environ.items() if not k.startswith(("ANTHROPIC_", "CLAUDE_", "AWS_"))}
    # The account is named, as the real trial's commands name it (CLAUDE_CONFIG_DIR=...).
    env.update({"THEOEVAL_HOME": str(home), "HOME": str(operator), "CLAUDE_CONFIG_DIR": str(operator / ".claude-a")})
    with contextlib.ExitStack() as stack:
        stack.enter_context(mock.patch.dict(os.environ, env, clear=True))
        for target in _modules_holding(backend.SubprocessPort, (backend, judge_main)):
            stack.enter_context(mock.patch.object(target, "SubprocessPort", lambda: cli))
        stack.enter_context(mock.patch("theoeval.judge.preflight.MANAGED_SETTINGS", ()))
        stack.enter_context(mock.patch.object(socket.socket, "connect", _refuse_network))
        stack.enter_context(mock.patch.object(socket, "getaddrinfo", _refuse_network))
        stack.enter_context(mock.patch.object(socket, "create_connection", _refuse_network))
        stack.enter_context(mock.patch.object(subprocess, "run", _only_git(subprocess.run)))
        stack.enter_context(mock.patch.object(subprocess, "Popen", _only_git(subprocess.Popen)))
        if trial == 3:
            from theoeval import corpus_identity, live
            from theoeval.ports import fake_ports
            from theoeval.suites.plan import CorpusIdentity

            async def rehearsal_corpus():
                return CorpusIdentity("rehearsal", "rehearsal-index", "rehearsal-embedding")

            @contextlib.asynccontextmanager
            async def no_clients():
                yield

            async def full_access(document_ids):
                return {d: "full" for d in document_ids}

            stack.enter_context(fake_ports(_provider_script()))
            stack.enter_context(mock.patch.object(corpus_identity, "resolve", rehearsal_corpus))
            stack.enter_context(mock.patch.object(corpus_identity, "quick", rehearsal_corpus))
            stack.enter_context(mock.patch.object(corpus_identity, "resolve_now",
                                                  lambda: asyncio.run(rehearsal_corpus())))
            stack.enter_context(mock.patch.object(live, "production_providers", no_clients))
            stack.enter_context(mock.patch.object(live, "documents_access", full_access))
        yield cli


def _view(rehearsal: Rehearsal, run_id: str) -> StepResult:
    """The dashboard step: its read API, asked what the dashboard would ask."""
    from fastapi.testclient import TestClient

    from theoeval.readapi import make_app

    client = TestClient(make_app(rehearsal.home))
    runs = client.get("/api/runs")
    found = runs.status_code == 200 and any(r.get("run_id") == run_id for r in _run_list(runs.json()))
    overview = client.get(f"/api/runs/{run_id}/overview")
    out = (f"GET /api/runs -> {runs.status_code}, run {run_id} {'listed' if found else 'NOT listed'}\n"
           f"GET /api/runs/{run_id}/overview -> {overview.status_code}")
    return StepResult(Step("view", "theoeval", ("dashboard",), "read API"), "(read API check)",
                      0 if found and overview.status_code == 200 else 1, out)


def _run_list(payload: Any) -> list[dict]:
    if isinstance(payload, dict):
        payload = payload.get("runs", [])
    return [r for r in payload if isinstance(r, dict)]


def rehearse(number: int, home: Path | None = None, *, cap: str = "10") -> Rehearsal:
    """Run every step of trial ``number`` with stand-ins, in ``home`` (a new temporary
    folder by default, never the real runs folder). Trial 2 and 3 need trial 1's sample
    run, so a rehearsal of either runs that first."""
    from theoeval import offline_settings

    trial = trials()[number]
    if number == 3 and offline_settings.filled:  # refuse before making a folder
        r = Rehearsal(trial, home or Path("(no folder made)"))
        r.checks = [("stand-ins set up", False, "trial 3's rehearsal goes through the paid-run path, which needs "
                     "the real settings: run it from the trials worktree, whose services/api/.env is linked (docs/eval/trials.md)")]
        return r
    home = home or Path(tempfile.mkdtemp(prefix=f"theoeval-rehearsal-{number}-"))
    # The rehearsal's stand-in judge uses no subscription, so its /usage readings are equal.
    values = {"date": date.today().isoformat(), "cap": cap, "who": "rehearsal", "case": _prayer_case(),
              "usage_before": "0/0", "usage_after": "0/0"}
    r = Rehearsal(trial, home)
    try:
        stand_ins = _stand_ins(home, number)
        cli = stand_ins.__enter__()
    except Exception as exc:  # e.g. trial 3 without the checkout's .env: a failed step, not a traceback
        r.checks = [("stand-ins set up", False, f"{type(exc).__name__}: {exc} (trial 3 reads the "
                     f"checkout's .env for settings: run it from the trials worktree)")]
        return r
    try:
        steps = list(trial.steps)
        if number == 2 and not (home / "runs" / SAMPLE_RUN).exists():
            steps.insert(0, trials()[1].steps[0])
        for step in steps:
            if step.kind == "view":
                r.results.append(_view(r, LIVE_RUN if number == 3 else SAMPLE_RUN))
                continue
            argv = [a.format(**values) for a in step.args]
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
                try:
                    code = _main(step.module)(argv)
                except SystemExit as exc:
                    code = exc.code if isinstance(exc.code, int) else 1
                    if not isinstance(exc.code, int) and exc.code:
                        print(exc.code)
                except Exception as exc:  # a crash is the step failing; the report says how
                    code = 1
                    print(f"{type(exc).__name__}: {exc}")
            r.results.append(StepResult(step, step.command(**values), code or 0, buf.getvalue()))
            if code:
                break
        r.judge_calls = cli.judge_calls
    finally:
        stand_ins.__exit__(None, None, None)
    r.checks = _checks(number, home)
    return r


def _grades_behind(home: Path) -> list[tuple[str, str]]:
    """(judgment id, backend) of every grade trial 1's scores count."""
    from theoeval.cli_ops import PoolChoiceError, frozen_pool_for

    try:
        return [(j.judgment_id, j.backend) for j in frozen_pool_for(SAMPLE_RUN, home, pool=POOL)[1]]
    except PoolChoiceError:
        return []


def _judgeable(run_id: str, home: Path) -> tuple[bool, str]:
    """Plan the judging of the run's passages (nothing is sent), as the step after trial 3 will."""
    from theoeval.artifacts import RunDir
    from theoeval.calibration.sources import Source
    from theoeval.judge.pools import candidates_from_run
    from theoeval.records import StageEvent

    try:
        source = Source.load(run_id, home)
        found = candidates_from_run(run_id, {a.attempt_id: a.case_id for a in source.attempts},
                                    {a.attempt_id: a.arm_id for a in source.attempts},
                                    RunDir.open(run_id, home).iter(StageEvent), source.passages)
        for case in {a.case_id for a in source.attempts}:
            source.sightings(case)
    except Exception as exc:
        return False, f"{type(exc).__name__}: {exc}"
    return bool(found), f"{len({c.passage.passage_id for c in found})} passages"


def _checks(number: int, home: Path) -> list[tuple[str, bool, str]]:
    """What a successful trial leaves behind, checked from its files."""
    from theoeval.artifacts import ArtifactError, RunDir, latest_attempts
    from theoeval.records import Attempt, Judgment, ProviderSpan

    def run(run_id: str) -> RunDir | None:
        try:
            return RunDir.open(run_id, home)
        except ArtifactError:
            return None

    out: list[tuple[str, bool, str]] = []
    if number == 1:
        judged = run(JUDGE_RUN)
        n = len(list(judged.iter(Judgment))) if judged else 0
        out.append(("judgments recorded", n > 0, f"{n} in run {JUDGE_RUN}"))
        sample = run(SAMPLE_RUN)
        scores = sample.path / "derived" / "scores-position-v1.jsonl" if sample else None
        out.append(("scores from the real grades", bool(scores and scores.exists()),
                    f"{scores}" if scores else "no sample run"))
        mixed = [i for i in _grades_behind(home) if i[1] == "synthetic"]
        out.append(("no made-up grade in the scores", bool(_grades_behind(home)) and not mixed,
                    f"{len(_grades_behind(home))} real grades counted, {len(mixed)} made-up"))
    if number == 2:
        cal = run(CAL_RUN)
        report = cal.path / "derived" / "calibration_agreement.md" if cal else None
        out.append(("agreement report", bool(report and report.exists()), f"{report}" if report else "no run"))
    if number == 3:
        rd = run(LIVE_RUN)
        attempts = latest_attempts(rd.iter(Attempt)) if rd else []
        done = [a for a in attempts if a.completion in ("completed", "degraded")]
        out.append(("every search finished", bool(attempts) and len(done) == len(attempts),
                    f"{len(done)} of {len(attempts)}"))
        spent = sum((a.spend_usd or 0) for a in attempts)
        cap = rd.manifest().cap_usd if rd else None
        out.append(("spend stayed under the cap", rd is not None and cap is not None and spent <= cap,
                    f"${spent} of ${cap} (stand-in prices: the providers' real rates on fake usage)"))
        spans = [s for s in rd.iter(ProviderSpan) if not s.cache_hit] if rd else []  # copies are no calls
        named = rd is not None and "unresolved" not in (rd.manifest().corpus_publication, rd.manifest().vector_index,
                                                        rd.manifest().embedding_version)
        out.append(("the run names its corpus", named, rd.manifest().corpus_publication if rd else "no run"))
        out.append(("its passages can be judged later", *_judgeable(LIVE_RUN, home)))
        out.append(("every paid call recorded", bool(spans) and all(s.billing == "paid" for s in spans),
                    f"{len(spans)} provider calls"))
    return out
