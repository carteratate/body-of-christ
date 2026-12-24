"""The plan's operator commands, added to ``python -m theoeval`` (step 3, #693).

    validate   check every case, suite, scenario and committed fixture
    plan       a dry-run execution plan and its budget forecast (calls nothing)
    run        an offline fixture run; or, with --paid, --cap and --authorized-by, a live
               suite run through eval2b's live runner (#695), refused without all three
               or when the worst case with re-attempts exceeds the cap
    judge      the judge queue (#691): python -m theoeval.judge's commands
    compare    paired per-case score differences between two arms or runs
    losses     the passages a stage cut, with their grades

Nothing here calls a provider except ``run --paid``, which hands the plan to
``theoeval.live.run_live``. ``__main__`` registers these beside ``sample``, ``export``,
``serve`` and ``dashboard``.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Callable, Mapping
from pathlib import Path
from statistics import mean, median
from typing import Any

HomeFn = Callable[[argparse.Namespace], Path | None]

NOT_YET = 2  # exit status of a command whose step has not landed
REFUSED = 3  # a spend rule refused the command (as the judge CLI's 3)
STOPPED_AT_CAP = 4  # a paid run stopped at its cap; it resumes with the same --run-id


def _print(value: Any, as_json: bool) -> None:
    if as_json:
        print(json.dumps(value, indent=2, default=str))
        return
    for key, val in value.items() if isinstance(value, dict) else ():
        if isinstance(val, (dict, list)):
            print(f"{key}:")
            print("  " + json.dumps(val, default=str, indent=2).replace("\n", "\n  "))
        else:
            print(f"{key}: {val}")


# --- validate --------------------------------------------------------------------------


def cmd_validate(args: argparse.Namespace, home: HomeFn) -> int:
    from theoeval.fixture import FIXTURES, load_fixture
    from theoeval.suites.__main__ import main as suites_main

    try:
        status = suites_main(["validate"])
    except (ValueError, RuntimeError) as exc:  # SuiteError, ScenarioError, DefaultsChanged
        print(f"invalid: {exc}", file=sys.stderr)
        return 1
    for path in sorted(p for p in FIXTURES.iterdir() if (p / "spec.json").exists()):
        try:
            load_fixture(path.name)
        except ValueError as exc:
            print(f"fixture {path.name}: invalid: {exc}", file=sys.stderr)
            status = 1
            continue
        print(f"fixture {path.name}: ok")
    return status


# --- plan --------------------------------------------------------------------------------


def _arms(codes: list[str] | None, pipelines: list[str] | None, replicas: int = 1):
    from theoeval.records import ArmConfig
    from theoeval.suites.__main__ import EIGHT_ARMS

    arms = [a for a in EIGHT_ARMS if codes is None or a.code in codes]
    if codes is not None and len(arms) != len(set(codes)):
        raise SystemExit(f"--arms takes codes 000 to 111, got {codes}")
    if pipelines:
        from theoeval.suites.plan import registry_pipeline

        for name in pipelines:
            config = registry_pipeline(name)
            if config is None:
                raise SystemExit(f"--pipelines: no registry pipeline {name!r}")
            arms.append(ArmConfig(
                arm_id=name, label=name, hyde=config.retrieval.hyde, dedicated_rerank=config.rerank.use_cohere,
                listwise_rerank=config.rerank.llm_provider is not None, pipeline=name,
            ))
        if codes is None:
            arms = arms[len(EIGHT_ARMS):]
    if replicas > 1:  # copies of a setup share its retrieval, so only the reranking repeats
        from theoeval.variability import replica_id

        arms = [a.model_copy(update={"arm_id": replica_id(a.arm_id, n), "label": replica_id(a.label, n)})
                for a in arms for n in range(1, replicas + 1)]
    return arms


def _live_corpus(typed: Any):
    """The live corpus's identity, read now. A part typed on the command line is only a check:
    it must match what is live."""
    from theoeval import corpus_identity, offline_settings
    from theoeval.suites.plan import UNRESOLVED

    if (why := offline_settings.refuse_placeholders()) is not None:
        print(why, file=sys.stderr)
        raise SystemExit(REFUSED)
    try:
        live = corpus_identity.resolve_now()
    except corpus_identity.IdentityError as exc:
        print(f"refused: {exc}", file=sys.stderr)
        raise SystemExit(REFUSED) from None
    for name, value in typed.to_json().items():
        if value not in (UNRESOLVED, live.to_json()[name]):
            print(f"refused: --{name.replace('_', '-')} says {value}, but the live one is {live.to_json()[name]}",
                  file=sys.stderr)
            raise SystemExit(REFUSED)
    return live


def _plan(args: argparse.Namespace):
    """The plan the shared plan options name, or None (with a message) when the suite needs
    a file that is not here yet."""
    from theoeval.suites.plan import CorpusIdentity, build_plan
    from theoeval.suites.suite import SuiteUnavailable, load_suite

    try:
        suite = load_suite(args.suite)
    except SuiteUnavailable as exc:
        print(exc, file=sys.stderr)
        return None
    corpus = CorpusIdentity(args.corpus, args.vector_index, args.embedding_version)
    if getattr(args, "paid", False) or getattr(args, "resolve_corpus", False):
        corpus = _live_corpus(corpus)
    return build_plan(
        suite, args.scenario, _arms(args.arms, args.pipelines, args.replicas), corpus=corpus,
        repetitions=args.repetitions, seed=args.seed, exhaustive=args.exhaustive or 0,
    )


def _live():
    """eval2b's live runner (#695, ``theoeval/live.py``), or None while it is not merged."""
    import importlib

    try:
        return importlib.import_module("theoeval.live")
    except ModuleNotFoundError as exc:
        if exc.name != "theoeval.live":
            raise
        print("the live runner (#695, eval2b's theoeval/live.py) is not merged yet", file=sys.stderr)
        return None


def _positive_int(text: str) -> int:
    value = int(text)
    if value <= 0:
        raise argparse.ArgumentTypeError(f"must be a positive number of tokens, got {text}")
    return value


def _depth_factor(text: str) -> int:
    value = int(text)
    if not 2 <= value <= 10:
        raise argparse.ArgumentTypeError(f"looks 2 to 10 times deeper, got {text}")
    return value


def _cap(text: str | None):
    from decimal import Decimal, InvalidOperation

    if text is None:
        return None
    try:
        cap = Decimal(text)
    except InvalidOperation:
        cap = None
    if cap is None or not cap.is_finite() or cap <= 0:
        print(f"refused: --cap takes a positive amount of dollars, e.g. 25 or 12.50; got {text!r}", file=sys.stderr)
        raise SystemExit(REFUSED)
    return cap


def cmd_plan(args: argparse.Namespace, home: HomeFn) -> int:
    from theoeval.forecast import forecast
    from theoeval.suites.cache import StageCache

    if args.cap is not None and not args.approval:
        print("--cap is checked by the approval: add --approval", file=sys.stderr)
        return REFUSED
    cap = _cap(args.cap)
    plan = _plan(args)
    if plan is None:
        return NOT_YET
    cached = StageCache(home(args)).keys("retrieval") if args.use_cache else frozenset()
    out: dict[str, Any] = {
        "plan": plan.dry_run(cached),
        "forecast": forecast(plan, cached_keys=cached, max_card_tokens=args.max_card_tokens).to_json(),
    }
    if args.approval:
        live = _live()
        if live is None:
            return NOT_YET
        out["approval"] = live.approval(plan, cached_keys=cached, cap_usd=cap)
    if args.items:
        out["items"] = [i.to_json() for i in plan.items]
    _print(out, args.json)
    return 0


# --- run ---------------------------------------------------------------------------------


def cmd_run(args: argparse.Namespace, home: HomeFn) -> int:
    if (args.fixture or args.fastlane) and (args.paid or args.cap is not None or args.authorized_by):
        print("refused: --fixture and --fastlane run offline; --paid, --cap and --authorized-by are for a suite",
              file=sys.stderr)
        return REFUSED
    if args.fastlane:
        from theoeval.fastlane import AcceptanceError, run_fastlane

        try:
            rd = run_fastlane(args.fixture or "prayer", home=home(args), run_id=args.run_id)
        except AcceptanceError as exc:  # an arm failed; nothing was written
            print(f"acceptance run failed: {exc}", file=sys.stderr)
            return 1
        print(f"run {rd.path.name}: the eight Fastlane arms and the production control, offline")
        return 0
    if args.fixture:
        from theoeval.sample import run_sample

        rd = run_sample(args.fixture, home=home(args), run_id=args.run_id)
        print(f"run {rd.path.name}: fixture {args.fixture} run offline, scored and exported to {rd.path / 'tables'}")
        return 0
    if not args.paid:
        print(
            "A live run calls paid providers. It needs --paid, a --cap in dollars and the name of\n"
            "who approved it (--authorized-by); Carter approves every paid run. See what it would\n"
            "do and cost first with:\n"
            f"  python -m theoeval plan --suite {args.suite} --scenario {args.scenario} --approval --cap USD",
            file=sys.stderr,
        )
        return REFUSED
    return _run_paid(args, home)


def _run_paid(args: argparse.Namespace, home: HomeFn) -> int:
    from theoeval import offline_settings

    if (why := offline_settings.refuse_placeholders()) is not None:
        print(why, file=sys.stderr)
        return REFUSED
    try:
        import app.config  # noqa: F401  (the real settings, or a plain refusal)
    except Exception as e:  # pydantic's ValidationError: a required setting is missing
        errors = getattr(e, "errors", None)
        named = sorted({str(x["loc"][0]) for x in errors() if x.get("loc")}) if callable(errors) else []
        print("refused: a paid run needs the real settings, read from .env in the folder you run it "
              f"from (services/api); missing or invalid: {', '.join(named) or type(e).__name__}", file=sys.stderr)
        return REFUSED
    from theoeval.forecast import forecast
    from theoeval.policy import BudgetExhausted, PolicyRefused
    from theoeval.suites.cache import StageCache
    from theoeval.suites.recovery import PlanMismatch

    from theoeval.forecast import MAX_CARD_TOKENS

    cap = _cap(args.cap)
    if cap is None or not (args.authorized_by or "").strip() or not args.run_id:
        # The run id is required so a run stopped at its cap can be resumed, never restarted.
        print("refused: a paid run needs --cap USD, --authorized-by NAME and --run-id ID", file=sys.stderr)
        return REFUSED
    if args.max_card_tokens < MAX_CARD_TOKENS:
        # The card bound is an assumption about the corpus: a paid run may raise it, never lower it.
        print(f"refused: a paid run cannot lower --max-card-tokens below {MAX_CARD_TOKENS}", file=sys.stderr)
        return REFUSED
    from theoeval.suites.partitions import HoldoutRefused, refuse_holdout
    from theoeval.suites.suite import SuiteUnavailable, load_suite

    try:  # before the live corpus is read
        refuse_holdout(load_suite(args.suite).case_ids, deliberate=args.holdout)
    except HoldoutRefused as exc:
        print(f"refused: {exc}", file=sys.stderr)
        return REFUSED
    except SuiteUnavailable:
        pass  # _plan says which file is missing
    plan = _plan(args)
    if plan is None:
        return NOT_YET
    from theoeval.suites.plan import registry_pipeline

    cited = [a.arm_id for a in plan.arms
             if a.pipeline and getattr(registry_pipeline(a.pipeline), "citation", None) is not None]
    if cited:
        print(f"refused: {', '.join(cited)} are citation setups (#728). They cannot run paid yet: no live "
              "citation proposer is connected, and connecting one needs Carter's approval. They run offline "
              "on stand-ins in the tests (theoeval.citation_source).", file=sys.stderr)
        return REFUSED
    cache = StageCache(home(args))
    cached = cache.keys("retrieval")
    f = forecast(plan, cached_keys=cached, max_card_tokens=args.max_card_tokens)
    worst = f.worst_with_reattempts_usd
    if worst is None:
        print(f"refused: the forecast is unbounded (no pinned price for {', '.join(f.unpriced)})", file=sys.stderr)
        return REFUSED
    live = _live()
    if live is None:
        return NOT_YET
    sheet = live.approval(plan, cached_keys=cached, cap_usd=cap)
    _print({"approval": sheet}, args.json)
    if not sheet["can_start"]:
        # The cap must cover the next search's worst case; below the whole plan's worst case
        # the run starts and stops cleanly at the cap (live.approval, `cap_covers`).
        print(f"refused: {'; '.join(sheet['refusals'])}", file=sys.stderr)
        return REFUSED
    if worst > cap:
        print(f"note: the cap ${cap} covers {sheet['cap_covers']}", file=sys.stderr)
    try:
        rd = live.run_live(
            plan, cap_usd=cap, authorized_by=args.authorized_by.strip(), run_id=args.run_id,
            home=home(args), cache=cache, max_card_tokens=args.max_card_tokens, holdout=args.holdout,
        )
    except getattr(live, "PolicyRefused", PolicyRefused) as exc:
        print(f"refused: {exc}", file=sys.stderr)
        return REFUSED
    except (getattr(live, "CorpusStop", BudgetExhausted), PlanMismatch) as exc:
        new_id = "; use a new --run-id" if isinstance(exc, PlanMismatch) else ""
        print(f"{exc}{new_id}", file=sys.stderr)
        return REFUSED
    except getattr(live, "BudgetExhausted", BudgetExhausted) as exc:
        # live.run_live's message says how far it got and how to go further.
        print(f"stopped at the cap: {exc}", file=sys.stderr)
        return STOPPED_AT_CAP
    print(f"run {rd.path.name}: {len(plan.items)} items, live")
    if plan.exhaustive:
        from theoeval.discards import DepthProbe

        without = [p.attempt_id for p in rd.iter(DepthProbe) if not p.collected]
        print(f"{len(without)} searches have no early discards" + (f": {', '.join(without[:5])}" if without else ""))
    return 0


# --- judge -------------------------------------------------------------------------------


def forward_judge(argv: list[str]) -> int | None:
    """``[--home H] judge ARGS…`` runs the judge queue's own CLI (``python -m theoeval.judge``,
    step 2C) on ARGS, help included; None for any other command. Its refusals stand: the
    subscription runs need Carter's confirmation flags. The judge CLI reads its runs from
    $THEOEVAL_HOME, so ``--home`` is passed on that way."""
    rest = list(argv)
    home: str | None = None
    if rest[:1] == ["--home"] and len(rest) >= 2:
        home, rest = rest[1], rest[2:]
    elif rest and rest[0].startswith("--home="):
        home, rest = rest[0].split("=", 1)[1], rest[1:]
    if not rest or rest[0] != "judge":
        return None
    import os

    from theoeval.judge.__main__ import main as judge_main

    if home is not None:
        os.environ["THEOEVAL_HOME"] = str(Path(home).expanduser())
    try:
        return judge_main(rest[1:] or ["--help"])
    except SystemExit as exc:  # argparse's --help and usage errors
        return exc.code if isinstance(exc.code, int) else 1


def cmd_judge(args: argparse.Namespace, home: HomeFn) -> int:  # reached only through --help listings
    return forward_judge(["judge"]) or 0


# --- compare -----------------------------------------------------------------------------


def _scores(run_id: str, profile: str, home: Path | None) -> list[Any]:
    from theoeval.artifacts import RunDir, read_jsonl
    from theoeval.records import Score

    rd = RunDir.open(run_id, home)
    path = rd.path / "derived" / f"scores-{profile}.jsonl"
    if not path.exists():
        raise SystemExit(f"run {run_id} has no {profile} scores ({path.name}); score it first")
    return read_jsonl(path, Score).records


def _families(run_id: str, home: Path | None) -> dict[str, str]:
    """case id -> family id, from the cases the run recorded (step 2D); empty for a run
    recorded before it kept its cases, whose cases then resample one by one."""
    from theoeval.artifacts import RunDir
    from theoeval.records import Case

    return {c.case_id: c.family_id for c in RunDir.open(run_id, home).iter(Case)}


def compare(baseline: list[Any], candidate: list[Any], *, families: Mapping[str, str] | None = None,
            seed: int = 0) -> dict[str, Any]:
    """Paired per-case differences, candidate minus baseline, over the cases both scored
    against the same judgment pool, with a 95% paired bootstrap interval that resamples
    whole question families (``bootstrap.paired_bootstrap``). Cases scored against
    different pools are listed and left out: their scores are not comparable."""
    from dataclasses import asdict

    from theoeval.bootstrap import BOOTSTRAP_ITERATIONS, paired_bootstrap

    from theoeval.scoring_run import POOL_JUDGED

    base = {s.case_id: s for s in baseline if s.case_id is not None and s.value is not None}
    cand = {s.case_id: s for s in candidate if s.case_id is not None and s.value is not None}
    common = sorted(base.keys() & cand.keys())
    mismatched = [c for c in common if base[c].pool_version != cand[c].pool_version]
    # A question whose pool is not wholly graded is not compared (Carter's review item 2).
    partly = [c for c in common if c not in mismatched
              and any((j := s.components.get(POOL_JUDGED)) is not None and j < 1 for s in (base[c], cand[c]))]
    paired = [c for c in common if c not in mismatched and c not in partly]
    deltas = {c: round(cand[c].value - base[c].value, 4) for c in paired}
    return {
        "cases_paired": len(paired),
        "only_baseline": sorted(base.keys() - cand.keys()),
        "only_candidate": sorted(cand.keys() - base.keys()),
        "pool_version_differs": mismatched,
        "partly_graded": partly,
        "comparable": bool(paired),
        "reason": None if paired else (
            "no question was scored against the same graded passages by both" if mismatched and not partly
            else "no question both scored is wholly graded" if partly else "no question was scored by both"),
        "mean_difference": round(mean(deltas.values()), 4) if deltas else None,
        "median_difference": round(median(deltas.values()), 4) if deltas else None,
        "win_tie_loss": [sum(d > 0 for d in deltas.values()), sum(d == 0 for d in deltas.values()),
                         sum(d < 0 for d in deltas.values())],
        "per_case": deltas,
        "bootstrap": asdict(paired_bootstrap(
            {c: base[c].value for c in paired}, {c: cand[c].value for c in paired},
            families=families, seed=seed, iterations=BOOTSTRAP_ITERATIONS)),
    }


def _same_corpus(b_run: str, c_run: str, home: Path | None) -> None:
    """Refuse to compare two runs that searched different corpora, or that do not say which."""
    from theoeval.artifacts import RunDir
    from theoeval.suites.plan import CorpusIdentity

    read = {}
    for r in (b_run, c_run):
        m = RunDir.open(r, home).manifest()
        read[r] = CorpusIdentity(m.corpus_publication, m.vector_index, m.embedding_version)
        if read[r].unresolved:
            raise SystemExit(f"not comparable: run {r} does not record its {', '.join(read[r].unresolved)}")
    if read[b_run] != read[c_run]:
        raise SystemExit(f"not comparable: {b_run} searched {read[b_run].to_json()} and {c_run} searched "
                         f"{read[c_run].to_json()}, so a difference could be the corpus")


def _same_scoring(b_run: str, c_run: str, base: list[Any], cand: list[Any], profile: str,
                  home: Path | None) -> None:
    """Refuse a comparison of setups not scored the same way (Carter's review item 2): another
    profile in the scores, or two runs scored by different versions of the scoring code. Pools
    are checked question by question in :func:`compare`."""
    from theoeval.artifacts import RunDir

    other = sorted({s.profile for s in (*base, *cand)} - {profile})
    if other:
        raise SystemExit(f"not comparable: the {profile} scores hold scores of another profile ({', '.join(other)})")
    if b_run != c_run:
        _same_corpus(b_run, c_run, home)
        # A run that names no version was scored by the first one, as the dashboard reads it.
        versions = {r: RunDir.open(r, home).manifest().metric_version or "scoring-v1" for r in (b_run, c_run)}
        if versions[b_run] != versions[c_run]:
            raise SystemExit(f"not comparable: {b_run} was scored by {versions[b_run]} and "
                             f"{c_run} by {versions[c_run]} of the scoring code")


def cmd_compare(args: argparse.Namespace, home: HomeFn) -> int:
    runs = args.runs
    if len(runs) not in (1, 2):
        raise SystemExit("--runs takes one run (two arms of it) or two runs")
    b_run, c_run = runs[0], runs[-1]
    b_all, c_all = _scores(b_run, args.profile, home(args)), _scores(c_run, args.profile, home(args))
    b_arms = sorted({s.arm_id for s in b_all})
    c_arms = sorted({s.arm_id for s in c_all})
    b_arm = args.baseline or (b_arms[0] if len(runs) == 2 and len(b_arms) == 1 else None)
    c_arm = args.candidate or (c_arms[0] if len(runs) == 2 and len(c_arms) == 1 else None)
    if b_arm is None or c_arm is None:
        raise SystemExit(f"name the arms: --baseline {b_arms} --candidate {c_arms}")
    if b_run == c_run and b_arm == c_arm:
        raise SystemExit("baseline and candidate are the same arm of the same run")
    _same_scoring(b_run, c_run, [s for s in b_all if s.arm_id == b_arm], [s for s in c_all if s.arm_id == c_arm],
                  args.profile, home(args))
    families = {**_families(b_run, home(args)), **_families(c_run, home(args))}
    result = compare([s for s in b_all if s.arm_id == b_arm], [s for s in c_all if s.arm_id == c_arm],
                     families=families, seed=args.seed)
    _print({"profile": args.profile, "baseline": f"{b_run}/{b_arm}", "candidate": f"{c_run}/{c_arm}", **result},
           args.json)
    if not result["comparable"]:
        print(f"not comparable: {result['reason']}", file=sys.stderr)
        return 1
    return 0


# --- score -------------------------------------------------------------------------------


class PoolChoiceError(ValueError):
    """No usable frozen pool: none named or used, more than one, or one that cannot be read."""


def frozen_pool_for(run_id: str, home: Path | None, *, pool: str | None = None, version: int | None = None,
                    rubric: str | None = None) -> tuple[Any, list[Any], dict[str, Any]]:
    """The frozen pool a run is scored against and the judgments that grade it: (FrozenPool,
    judgments, choice), where ``choice`` names the pool, version and rubric so the views can
    rebuild the same pool (``frozen_pool.json``). Grades come from the judgments of every run
    under the home whose passage judge jobs judged that pool, counted from their completed tries
    only. The pool, version and rubric default to the only ones those jobs used."""
    from theoeval.artifacts import ArtifactError, RunDir
    from theoeval.hashing import passage_subject_hash, sha256
    from theoeval.judge.pools import PoolGrades, PoolStore
    from theoeval.judge.queue import JobBook
    from theoeval.judge.rubrics import RUBRICS
    from theoeval.records import Judgment
    from theoeval.scoring_run import FrozenPool

    rd = RunDir.open(run_id, home)
    # Every run's passage jobs: which pools, versions and rubrics were judged, and where.
    judged_in: list[tuple[RunDir, JobBook]] = []
    used: set[tuple[str, int | None, str]] = set()
    # A loss sample (judge/losses.py) grades a biased few to measure what each stage lost: it never scores.
    judging = sorted(p for p in rd.path.parent.iterdir() if p.is_dir() and (p / "judge_jobs.jsonl").exists()
                     and not (p / "loss_sample.json").exists())
    for path in judging:
        try:
            other = RunDir.open(path.name, home)
            book = JobBook.load(other)
        except (ArtifactError, OSError, ValueError) as exc:
            print(f"skipping run {path.name}: its judge jobs cannot be read ({exc})", file=sys.stderr)
            continue
        mine = {(j.pool_name, j.pool_version, j.rubric_version) for j in book.jobs.values()
                if j.task == "passage" and j.pool_name}
        if mine:
            judged_in.append((other, book))
            used |= mine

    def only(values: set, what: str, flag: str):
        if len(values) == 1:
            return next(iter(values))
        if not values:
            return None
        raise PoolChoiceError(f"judge jobs used more than one {what} ({', '.join(map(str, sorted(values)))}): name one with {flag}")

    name = pool or only({u[0] for u in used}, "pool", "--pool")
    if name is None:
        raise PoolChoiceError("no judge jobs under this home name a pool: name one with --pool")
    store = PoolStore(home)
    k = version if version is not None else only({u[1] for u in used if u[0] == name and u[1] is not None},
                                                  f"version of pool {name}", "--pool-version")
    try:
        frozen_pool = store.read(name, k) if k is not None else store.latest(name)
    except ArtifactError as exc:
        raise PoolChoiceError(f"pool {name} v{k}: {exc}") from None
    if frozen_pool is None:
        raise PoolChoiceError(f"no written pool {name!r}")
    rubric = rubric or only({u[2] for u in used if u[0] == name and u[1] == frozen_pool.version},
                            f"rubric for {name} v{frozen_pool.version}", "--rubric") or RUBRICS["passage"].version
    names = {o.path.name for o, book in judged_in if any(j.pool_name == name for j in book.jobs.values())}
    names.add(rd.path.name)  # its own judgments too (set judgments, a fixture's grades)
    # Its judging runs too, even one that holds only set and preference jobs (every passage it
    # saw was judged by another run of the pool).
    for path in judging:
        try:
            if RunDir.open(path.name, home).manifest().parent_run_id == run_id:
                names.add(path.name)
        except (ArtifactError, OSError, ValueError):
            continue
    judgments, batches, ids = [], {}, set()
    for o, book in judged_in:
        if o.path.name in names:
            batches.update(book.complete_batches())
    for n in sorted(names):
        for j in RunDir.open(n, home).iter(Judgment):
            if j.judgment_id not in ids:  # a judgment copied into two runs is one draw
                ids.add(j.judgment_id)
                judgments.append(j)
    if any(j.backend != "synthetic" for j in judgments):
        # Once a judge has graded, an example's made-up grades never count beside its own.
        judgments = [j for j in judgments if j.backend != "synthetic"]
    subjects = {(e.case_id, e.subject_hash) for e in frozen_pool.entries}
    # Y and P read displayed-context grades: they name the label too.
    subjects |= {(e.case_id, passage_subject_hash(d, d.context_sha256)) for e in frozen_pool.entries for d in e.displayed()}
    counted = sorted(j.judgment_id for j in judgments
                     if j.task == "passage" and j.rubric_version == rubric and (j.case_id, j.subject_hash) in subjects
                     and (j.batch_id is None or j.batch_id in batches))
    frozen = FrozenPool(frozen_pool, PoolGrades(frozen_pool, judgments, rubric_version=rubric, batches=batches),
                        judgments_digest=sha256("\n".join(counted)), counted=tuple(counted))
    return frozen, judgments, {"pool": name, "version": frozen_pool.version, "rubric": rubric, "label": frozen.label}


def score_against_pool(run_id: str, home: Path | None, *, pool: str | None = None, version: int | None = None,
                       rubric: str | None = None) -> tuple[str, dict[str, int]]:
    """Rescore a run's open questions against a written pool version (:func:`frozen_pool_for`),
    for every profile, record the choice in ``derived/frozen_pool.json`` so the dashboard scores
    against the same version, and re-export its tables. Returns the pool label and, per
    profile, how many scores have a value. Writes nothing when no score would have one."""
    from theoeval.artifacts import RunDir
    from theoeval.export import export_run
    from theoeval.records import Attempt, Case, Passage, StageEvent
    from theoeval.scoring import PROFILES
    from theoeval.scoring_run import score_run

    rd = RunDir.open(run_id, home)
    try:
        frozen, judgments, choice = frozen_pool_for(run_id, home, pool=pool, version=version, rubric=rubric)
    except PoolChoiceError as exc:
        raise SystemExit(str(exc)) from None
    attempts, events = list(rd.iter(Attempt)), list(rd.iter(StageEvent))
    passages = {p.passage_id: p for p in rd.iter(Passage)}
    cases = {c.case_id: c for c in rd.iter(Case)} or None
    manifest = rd.manifest()
    # Each arm's stored interval is against the last arm, the views' default baseline.
    baseline = manifest.arms[-1].arm_id if manifest.arms else None
    scored = {profile.name: score_run(manifest, attempts, events, judgments, profile, passages, cases,
                                      frozen=frozen, baseline=baseline) for profile in PROFILES.values()}
    counts = {n: sum(1 for s in scores if s.value is not None) for n, scores in scored.items()}
    if not any(counts.values()):
        raise SystemExit(f"nothing in run {run_id} scores against {frozen.label}; its scores are left as they were")
    for n, scores in scored.items():
        rd.write_derived(f"scores-{n}", scores)
    write_frozen_choice(rd.path, choice)
    export_run(rd)
    return frozen.label, counts


FROZEN_CHOICE = "frozen_pool.json"


def write_frozen_choice(run_path: Path, choice: dict[str, Any]) -> None:
    """Record which frozen pool a run's stored scores used, atomically, beside them."""
    from theoeval.artifacts import atomic_write_text

    atomic_write_text(run_path / "derived" / FROZEN_CHOICE, json.dumps(choice, sort_keys=True) + "\n")


def read_frozen_choice(run_path: Path) -> dict[str, Any] | None:
    path = run_path / "derived" / FROZEN_CHOICE
    return json.loads(path.read_text("utf-8")) if path.exists() else None


def cmd_score(args: argparse.Namespace, home: HomeFn) -> int:
    label, counts = score_against_pool(args.run_id, home(args), pool=args.pool, version=args.pool_version,
                                       rubric=args.rubric)
    print(f"run {args.run_id} rescored against pool {label}: "
          + ", ".join(f"{p} {n} score(s)" for p, n in counts.items()))
    return 0


# --- losses ------------------------------------------------------------------------------



def losses(run_id: str, home: Path | None, *, stage: str | None = None, arm: str | None = None,
           case: str | None = None) -> list[dict[str, Any]]:
    """Each passage an attempt saw but did not display, at the stage that lost it
    (``scoring_run.lost_at``, the dashboard's rule)."""
    from theoeval.artifacts import RunDir, latest_attempts
    from theoeval.records import Attempt, Judgment, Passage, StageEvent
    from theoeval.scoring_run import lost_at

    rd = RunDir.open(run_id, home)
    attempts = [a for a in latest_attempts(rd.iter(Attempt))
                if (arm is None or a.arm_id == arm) and (case is None or a.case_id == case)]
    events: dict[str, list[StageEvent]] = {}
    for e in rd.iter(StageEvent):
        events.setdefault(e.attempt_id, []).append(e)
    passages = {p.passage_id: p for p in rd.iter(Passage)}
    grades: dict[tuple[str, str], list[int]] = {}
    for j in rd.iter(Judgment):
        if j.task == "passage" and j.status == "valid" and j.passage_id and j.grade is not None:
            grades.setdefault((j.case_id, j.passage_id), []).append(j.grade)
    out: list[dict[str, Any]] = []
    for a in attempts:
        for pid, e in lost_at(events.get(a.attempt_id, []), a.attempt_id).items():
            if stage is not None and e.stage != stage:
                continue
            p = passages.get(pid)
            g = grades.get((a.case_id, pid), [])
            out.append({
                "case": a.case_id, "arm": a.arm_id, "repetition": a.repetition, "stage": e.stage,
                "decision": e.decision, "reason": e.reason, "input_rank": e.input_rank,
                "merged_into": e.merged_into, "passage": pid, "reference": p.reference if p else None,
                "grades": sorted(g), "grade_median": median(g) if g else None,
            })
    out.sort(key=lambda r: (r["case"], r["arm"], r["repetition"],
                            1 if r["grade_median"] is None else 0, -(r["grade_median"] or 0)))
    return out


def cmd_losses(args: argparse.Namespace, home: HomeFn) -> int:
    rows = losses(args.run_id, home(args), stage=args.stage, arm=args.arm, case=args.case)
    if args.json:
        print(json.dumps(rows, indent=2, default=str))
        return 0
    if not rows:
        print("no losses" + (f" at {args.stage}" if args.stage else ""))
    for r in rows:
        grade = "unjudged" if r["grade_median"] is None else f"grade {r['grade_median']}"
        why = r["reason"] or ("into " + r["merged_into"] if r["merged_into"] else "not selected")
        print(f"{r['case']} {r['arm']} r{r['repetition']}  {r['stage']:<16} {grade:<9} {r['reference'] or r['passage']}"
              f"  ({r['decision']}: {why})")
    return 0


def cmd_variability(args: argparse.Namespace, home: HomeFn) -> int:
    from theoeval.artifacts import ArtifactError
    from theoeval.variability import analyse, render

    try:
        report = analyse(args.run_id, home(args), judged=args.judged, without_hyde=args.without_hyde)
    except (ArtifactError, ValueError) as exc:
        print(f"refused: {exc}", file=sys.stderr)
        return REFUSED
    print(json.dumps(report, indent=1) if args.json else render(report))
    return 0


# --- registration ------------------------------------------------------------------------


def register(sub: argparse._SubParsersAction, home: HomeFn) -> None:
    def bind(fn):
        return lambda args: fn(args, home)

    v = sub.add_parser("validate", help="check every case, suite, scenario and committed fixture")
    v.set_defaults(fn=bind(cmd_validate))

    from theoeval.forecast import MAX_CARD_TOKENS
    from theoeval.suites.suite import suite_names

    def plan_options(p: argparse.ArgumentParser) -> None:
        p.add_argument("--suite", default="smoke-10", choices=suite_names())
        p.add_argument("--scenario", default="fresh-visitor")
        p.add_argument("--arms", nargs="+", metavar="CODE",
                       help="architecture arms by code, 000 to 111 (HyDE, dedicated rerank, listwise); default all eight")
        p.add_argument("--pipelines", nargs="+", metavar="NAME", help="registry pipelines as arms (e.g. production)")
        p.add_argument("--repetitions", type=int, default=1)
        p.add_argument("--seed", type=int, default=0)
        p.add_argument("--corpus", default="unresolved",
                       help="corpus publication (part of every capture key). A paid run reads all three itself; "
                            "typing one only checks it")
        p.add_argument("--vector-index", default="unresolved")
        p.add_argument("--embedding-version", default="unresolved")
        p.add_argument("--max-card-tokens", type=_positive_int, default=MAX_CARD_TOKENS,
                       help="the largest listwise card the worst case assumes (the code sends whole passages)")
        p.add_argument("--cap", metavar="USD", help="the spend cap in dollars")
        p.add_argument("--replicas", type=int, choices=range(1, 6), default=1, metavar="K",
                       help="rerank each retrieval K times (1 to 5): what the rerankers alone change "
                            "(theoeval.variability)")
        p.add_argument("--exhaustive", type=_depth_factor, nargs="?", const=3, metavar="N",
                       help="also keep what the search lost before and in the merge, looking N times deeper "
                            "(default 3) after each search; free of provider cost (theoeval.discards)")

    p = sub.add_parser("plan", help="a dry-run plan and budget forecast for a suite (calls nothing)")
    plan_options(p)
    p.add_argument("--approval", action="store_true",
                   help="also the pre-run approval: the manifest a paid run would record and its cap check")
    p.add_argument("--resolve-corpus", action="store_true",
                   help="read the live corpus's identity first, as the paid run will (read-only, about half a minute)")
    p.add_argument("--use-cache", action="store_true", help="count captures already in $THEOEVAL_HOME/cache")
    p.add_argument("--items", action="store_true", help="also list every plan item")
    p.add_argument("--json", action="store_true")
    p.set_defaults(fn=bind(cmd_plan))

    r = sub.add_parser("run", help="run a fixture offline, or a suite live with --paid, a cap and an approver")
    r.add_argument("--fixture", help="a committed fixture, e.g. prayer (the same as `sample`)")
    r.add_argument("--fastlane", action="store_true",
                   help="the eight Fastlane arms and production's control through the real runner on fakes")
    r.add_argument("--run-id", help="names the run; an existing paid run's id resumes it")
    plan_options(r)
    r.add_argument("--paid", action="store_true", help="call the real providers, billed to production (Carter approves)")
    r.add_argument("--holdout", action="store_true",
                   help="this run is meant to use holdout questions (holdout-25, or a suite that includes them)")
    r.add_argument("--authorized-by", metavar="NAME", help="who approved this paid run and its cap")
    r.add_argument("--json", action="store_true")
    r.set_defaults(fn=bind(cmd_run))

    j = sub.add_parser("judge", add_help=False,
                       help="the subscription judge queue: python -m theoeval.judge's commands (#691)")
    j.add_argument("judge_args", nargs=argparse.REMAINDER,
                   help="command, preflight, pilot, status or export, and their options")
    j.set_defaults(fn=bind(cmd_judge))

    c = sub.add_parser("compare", help="paired per-case score differences between two arms or runs")
    c.add_argument("--runs", nargs="+", required=True, metavar="RUN_ID", help="one run (compare two of its arms) or two")
    c.add_argument("--profile", default="original-v1",
                   help="scoring profile (default: the dashboard's standard one, original-v1)")
    c.add_argument("--baseline", metavar="ARM")
    c.add_argument("--candidate", metavar="ARM")
    c.add_argument("--seed", type=int, default=0, help="the bootstrap's seed")
    c.add_argument("--json", action="store_true")
    c.set_defaults(fn=bind(cmd_compare))

    sc = sub.add_parser("score", help="rescore a run against a frozen judgment pool version (compare then pairs it)")
    sc.add_argument("--run", dest="run_id", required=True)
    sc.add_argument("--pool", help="pool name (default: the only pool any judging run under the home used)")
    sc.add_argument("--pool-version", type=int, help="pool version (default: the only version of it judged)")
    sc.add_argument("--rubric", help="passage rubric version (default: the only rubric its passage jobs used)")
    sc.set_defaults(fn=bind(cmd_score))

    v = sub.add_parser("variability", help="how much repeated searches differ, and which step causes it")
    v.add_argument("--run", dest="run_id", required=True, help="a run with --repetitions and --replicas")
    v.add_argument("--judged", help="the judging run of what it showed (for quality, not only overlap)")
    v.add_argument("--without-hyde", metavar="ARM", help="the setup without HyDE, to separate HyDE's share")
    v.add_argument("--json", action="store_true")
    v.set_defaults(fn=bind(cmd_variability))

    lo = sub.add_parser("losses", help="passages a stage cut, with their grades")
    lo.add_argument("--run", dest="run_id", required=True)
    lo.add_argument("--stage", help="only cuts at this stage, e.g. cohere or collection_trim")
    lo.add_argument("--arm")
    lo.add_argument("--case")
    lo.add_argument("--json", action="store_true")
    lo.set_defaults(fn=bind(cmd_losses))
