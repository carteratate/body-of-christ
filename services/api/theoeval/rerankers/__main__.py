"""Experiment 012 (docs/eval/experiment-012.md). Offline unless a command says otherwise.

    python -m theoeval.rerankers rehearse         both parts on invented data, in a throwaway folder
    python -m theoeval.rerankers plan             what is spent, what is left to buy, both limits
    python -m theoeval.rerankers probe NAME --paid --cap USD --authorized-by WHO   one invented request of over 10,000 tokens
    python -m theoeval.rerankers score --part 1|2 [--only NAME ...] --paid --cap USD --authorized-by WHO
    python -m theoeval.rerankers grade-plan       plans part 1's grades and the second grades; sends nothing
    python -m theoeval.rerankers part-1           the reading and the rule for going on
    python -m theoeval.rerankers matches          is the shipped search what Experiment 011 asked?
    python -m theoeval.rerankers freeze           part 2's candidates; reads the live library, writes nothing to it
    python -m theoeval.rerankers ask --paid --cap USD --authorized-by WHO          part 2's answers
    python -m theoeval.rerankers lists            builds part 2's runs and plans their judging; sends nothing
    python -m theoeval.rerankers part-2 --json FILE   everything, and the rule for switching

``--cap`` covers the whole experiment. Judging is the ordinary queue (``python -m theoeval.judge judge``).
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
import tempfile
from decimal import Decimal
from pathlib import Path

REFUSED = 3


async def _probe(name: str, cap: Decimal, who: str) -> int:
    """Whether the provider answers a request of this size now, and how it says what it bills."""
    import time

    from theoeval.model_comparison.answers import Store
    from theoeval.policy import SpendPolicy
    from theoeval.rerankers import EXPERIMENT
    from theoeval.rerankers.providers import ALL, Client, cost, worst_case

    r, store = ALL[name], Store(EXPERIMENT)
    docs = {"invented": [f"Invented passage {n}. " + "The gardener waters the young trees each morning before the sun is high. " * 20 for n in range(60)]}
    query = "When does the gardener water the trees?"
    with store.alone():
        policy = SpendPolicy("paid", cap, who)
        policy._spent = store.spent()
        held, key = policy.reserve(worst_case(r, query, docs)), f"probe:{name}:{time.time_ns()}"
        store.log(id=key, state="reserved", usd=str(held))
        web = Client()
        try:
            (call,), seconds = await web.search(r, query, docs)
        finally:
            await web.close()
        usd = Decimal(0) if call.problem else cost(r, call)
        store.log(id=key, state="settled", usd=str(held if usd is None else usd), known=usd is not None)
    print(f"{r.title}: {call.problem or 'ok'}, {seconds:.2f}s, tokens {call.tokens}, units {call.units}, "
          f"${'not said' if usd is None else usd}, billing {call.billing}")
    return 0 if call.problem is None else 1


async def _score(part: int, only: list[str] | None, cap: Decimal, who: str) -> int:
    from theoeval.rerankers import lists, study
    from theoeval.rerankers.providers import ALL, NEW, Client

    if part == 1:
        new = [ALL[n] for n in only] if only else list(NEW)
        ids = sorted(study.load_suite(study.SUITE).case_ids)
        held = {k: study.load(k) for k in ids}
        wanted = [(held[k], r) for k, r in study.order(ids, new, study.again())]
    else:
        wanted = lists.wanted_scores(None)
    web = Client()
    try:
        got = await study.buy(wanted, web, cap_usd=cap, authorized_by=who, say=lambda s: print(s, flush=True))
    finally:
        await web.close()
    print(f"{got.searches} searches scored" + (f"\nstopped: {got.stopped}" if got.stopped else "")
          + (f"\nrefused for the rate limit, left for later: {', '.join(sorted(got.limited))}" if got.limited else ""))
    return 1 if got.stopped or got.limited else 0


def _plan() -> None:
    from theoeval.model_comparison.answers import Store
    from theoeval.rerankers import EXPERIMENT, study
    from theoeval.rerankers.providers import NEW, TODAY

    ids = sorted(study.load_suite(study.SUITE).case_ids)
    searches = [study.load(k) for k in ids]
    chars = sum(len(d) + len(s.question) for s in searches for v in s.documents(NEW[0]).values() for d in v)
    print(f"spent ${Store(EXPERIMENT).spent():.4f} of ${study.CAP}")
    for r in NEW:
        left = sum(study.saved(s, r, None) is None for s in searches)
        assert r.per_million is not None
        print(f"part 1  {r.title:22} {left:3} searches left, about ${left / len(ids) * chars / 4.4 * float(r.per_million) / 1e6:.2f}")
    left = [s for s in searches if s.key in study.again() and study.saved(s, TODAY, None) is None]
    print(f"part 1  {TODAY.title:22} {len(left):3} searches left, about ${0.0225 * len(left):.2f}")
    print("part 2  scores for 45 more searches at most $0.35; two-call answers at most twice $1.70")
    places = sum(len(s.frozen.pool) for s in searches)
    print(f"grading: today passes on {places} passages, all graded; the new ones are counted by grade-plan. Limits: "
          f"{study.JUDGE_PART_1 / 1e6:.0f}M tokens in part 1 (about {study.JUDGE_PART_1 // study.JUDGE_EACH} grades), {study.JUDGE_TOKENS / 1e6:.0f}M in all")


async def _grade_plan() -> int:
    from theoeval.artifacts import atomic_write_text
    from theoeval.model_comparison.answers import Store
    from theoeval.rerankers import EXPERIMENT, study
    from theoeval.rerankers.providers import NEW

    ids = sorted(study.load_suite(study.SUITE).case_ids)
    rerankers = study.rerankers_scored(None, ids)
    if len(rerankers) < len(NEW):
        print(f"refused: only {', '.join(r.title for r in rerankers)} scored every search; grading now would leave the others out", file=sys.stderr)
        return REFUSED
    searches = {k: study.load(k) for k in ids}
    before = study.grades_of({k: s.by_id() for k, s in searches.items()})
    chosen = {k: study.every_pick(s, rerankers, None) for k, s in searches.items()}

    def wanted(names) -> dict[str, list[str]]:
        return {k: sorted({i for n in chosen[k] if names(n) for i in chosen[k][n]}) for k in ids}

    def missing(want, keys) -> int:
        return sum(i not in before[k] for k in keys for i in want[k])

    limit = (study.JUDGE_PART_1 // study.JUDGE_EACH) - study.CHECKED
    main, whole, keys = wanted(lambda n: not n.endswith("(as sent today)")), wanted(lambda _: True), ids
    print(f"to grade: {missing(main, ids)} for the setups, {missing(whole, ids)} with the picks limited to what is sent today; room for {limit}")
    want = whole if missing(whole, ids) <= limit else main
    if missing(want, ids) > limit:
        n = next((n for n in range(len(ids) - 1, study.FEWEST - 1, -1) if missing(want, study.fewer(n)) <= limit), None)
        if n is None:
            print(f"refused: even {study.FEWEST} questions pass the limit", file=sys.stderr)
            return REFUSED
        keys = study.fewer(n)
        atomic_write_text(Store(EXPERIMENT).folder / "questions.json", json.dumps(keys) + "\n")
    run = await study.grading_run(study.RUN, {k: (searches[k], want[k]) for k in keys})
    got = study.plan_grading(run.path.name)
    # Drawn from what earlier experiments graded, before this one adds anything.
    study.plan_check(study.RUN, study.checked({k: {i: g for i, g in before[k].items() if i in want[k]} for k in keys}))
    print(f"{len(keys)} questions; {got.added} grades in {got.run.path.name}, {study.CHECKED} second grades in {study.CHECK_RUN}: "
          f"about {(got.added + study.CHECKED) * study.JUDGE_EACH / 1e6:.1f}M tokens")
    return 0


async def _freeze() -> int:
    from app.db import close_pool, init_pool
    from app.rag.qdrant_client import close_qdrant, init_qdrant
    from theoeval.rerankers import lists, study
    from theoeval.two_calls import confirm

    r, way = lists.chosen_setup(None)
    await init_pool()
    init_qdrant()
    gone = 0
    try:
        for g, folder in confirm.SETS.items():
            for k in confirm.keys(g):
                s = study.load(k, experiment=folder)
                if (got := study.saved(s, r, None)) is None:
                    print(f"refused: {k} has no scores from {r.title}", file=sys.stderr)
                    return REFUSED
                f, lost = await lists.freeze_new(s, got, way, lists.from_the_library, g)
                gone += len(lost)
                print(f"{k}: {len(f.pool)} passages" + (f"; {len(lost)} no longer in the library as searched: {', '.join(lost)}" if lost else ""), flush=True)
    finally:
        await close_qdrant()
        await close_pool()
    print(f"{gone} passages are gone or changed")
    return 0


async def _ask(cap: Decimal, who: str) -> int:
    from theoeval.model_comparison import providers
    from theoeval.rerankers import lists

    plan = lists.Plan()
    adapter = providers.OpenAI(plan.spec.limits.timeout_seconds)
    try:
        got = await lists.ask_all(plan, cap_usd=cap, authorized_by=who, send=lambda _, b: adapter.send(b), say=lambda s: print(s, flush=True))
    finally:
        await adapter.close()
    print(f"{got.asked} requests, {got.valid} usable" + (f"\nstopped: {got.stopped}" if got.stopped else ""))
    return 1 if got.stopped else 0


async def _lists() -> int:
    from theoeval.final_selection import judging
    from theoeval.rerankers import lists, study
    from theoeval.two_calls import confirm

    plan = lists.Plan()
    for g in confirm.SETS:
        await lists.build(plan, g)
        n = judging.summary(lists.judge_plan(g, None)).get("preference", {"requests": 0})["requests"]
        print(f"{lists.run_of(g)}-judge: {n} comparisons, about {n * lists.JUDGE_EACH / 1e6:.2f}M tokens")
    if missing := lists.ungraded(None):
        run = await study.grading_run(lists.SHOWN_RUN, missing)
        print(f"{study.plan_grading(run.path.name).run.path.name}: {sum(len(i) for _, i in missing.values())} grades")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m theoeval.rerankers", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("rehearse", "plan", "probe", "score", "grade-plan", "part-1", "matches", "freeze", "ask", "lists", "part-2"):
        sub.add_parser(name)
    for name in ("probe", "score", "ask"):
        p = sub.choices[name]
        p.add_argument("--paid", action="store_true")
        p.add_argument("--cap")
        p.add_argument("--authorized-by")
    sub.choices["probe"].add_argument("name", choices=("today", "pro", "fast", "voyage"))
    sub.choices["score"].add_argument("--part", type=int, choices=(1, 2), required=True)
    sub.choices["score"].add_argument("--only", nargs="+", choices=("pro", "fast", "voyage"))
    sub.choices["part-2"].add_argument("--json", type=Path, required=True)
    a = ap.parse_args(argv)

    from theoeval import offline_settings

    offline_settings.load()
    if a.cmd in ("probe", "score", "ask", "freeze") and (why := offline_settings.refuse_placeholders()) is not None:
        print(why, file=sys.stderr)
        return REFUSED

    from theoeval.artifacts import ArtifactError
    from theoeval.final_selection.__main__ import _gentle, _paid
    from theoeval.policy import PolicyRefused
    from theoeval.rerankers import lists, study

    try:
        if a.cmd == "rehearse":
            from theoeval.rerankers.providers import PRO
            from theoeval.rerankers.rehearsal import rehearse, rehearse_part_2

            with tempfile.TemporaryDirectory(prefix="theoeval-rehearsal-") as home:
                one = asyncio.run(rehearse(Path(home), sorted(study.load_suite(study.SUITE).case_ids)[:4]))
                two = asyncio.run(rehearse_part_2(Path(home), PRO, study.OVERALL))
            print(f"rehearsal passed: part 1 {one['rule']}, part 2 {two['rule']['verdict']!r}. Its numbers mean nothing.")
        elif a.cmd == "plan":
            _plan()
        elif a.cmd in ("probe", "score", "ask"):
            if (cap := _paid(a)) is None:
                return REFUSED
            who = a.authorized_by.strip()
            _gentle()
            return asyncio.run(_probe(a.name, cap, who) if a.cmd == "probe" else _score(a.part, a.only, cap, who) if a.cmd == "score" else _ask(cap, who))
        elif a.cmd == "grade-plan":
            return asyncio.run(_grade_plan())
        elif a.cmd == "part-1":
            keys = study.questions()
            got = study.write_part_1(study.rerankers_scored(None, keys))
            for n, r in {"today": got["today"], **got["setups"]}.items():
                span = "" if n == "today" else f"  {r['difference']:+.2f} ({r['range'][0]:+.2f} to {r['range'][1]:+.2f}), good {r['difference_good']:+.2f} " \
                    f"({r['range_good'][0]:+.2f} to {r['range_good'][1]:+.2f}), ${r['usd']:.4f}, {r['seconds']:.2f}s"
                print(f"{n:24} exceptional {r['exceptional']:.2f}, strong or better {r['good']:.2f}, weak {r['weak']:.2f}{span}")
            print(json.dumps(got["rule"], indent=1))
        elif a.cmd == "matches":
            print("\n".join(asyncio.run(lists.matches())) or "the shipped search matches exactly")
        elif a.cmd == "freeze":
            _gentle()
            return asyncio.run(_freeze())
        elif a.cmd == "lists":
            return asyncio.run(_lists())
        else:
            r, _ = lists.chosen_setup(None)
            d = asyncio.run(lists.read_part_2(lists.Plan(), r))
            a.json.write_text(json.dumps(d, ensure_ascii=False, indent=1), "utf-8")
            print(json.dumps({k: d.get(k) for k in ("rule", "judged", "graded", "time", "spent")}, indent=1, default=str))
    except (ArtifactError, PolicyRefused) as exc:
        print(f"refused: {exc}", file=sys.stderr)
        return REFUSED
    return 0


if __name__ == "__main__":
    sys.exit(main())
