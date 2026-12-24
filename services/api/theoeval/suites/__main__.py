"""``python -m theoeval.suites validate`` and ``... plan --suite S --scenario X``.

Offline: it reads the committed suites and the API's code, and calls nothing.
"""

from __future__ import annotations

import argparse
import json
import sys

from theoeval.records import ArmConfig
from theoeval.suites.defaults import fresh_visitor
from theoeval.suites.partitions import check as check_partitions
from theoeval.suites.plan import CorpusIdentity, build_plan
from theoeval.suites.scenarios import NotApplicable, load_scenarios, resolve
from theoeval.suites.suite import SuiteUnavailable, load_cases, load_suite, suite_names, validate

# The plan's eight architecture arms (HyDE, dedicated rerank, listwise): 000 to 111.
EIGHT_ARMS = tuple(
    ArmConfig(arm_id=f"a{h}{d}{l}", label=f"arm {h}{d}{l}", hyde=bool(h), dedicated_rerank=bool(d), listwise_rerank=bool(l))
    for h, d, l in ((0, 0, 0), (1, 0, 0), (0, 1, 0), (0, 0, 1), (1, 1, 0), (1, 0, 1), (0, 1, 1), (1, 1, 1))
)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m theoeval.suites")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("validate", help="check every case, suite and scenario")
    p = sub.add_parser("plan", help="print a dry-run plan (calls nothing)")
    p.add_argument("--suite", default="smoke-10", choices=suite_names())
    p.add_argument("--scenario", default="fresh-visitor")
    p.add_argument("--arms", nargs="+", default=None, help="arm codes such as 111 000 (default: all eight)")
    p.add_argument("--repetitions", type=int, default=1)
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--corpus", default="unresolved", help="corpus publication id (recorded in the capture key)")
    p.add_argument("--items", action="store_true", help="also print every plan item")
    args = ap.parse_args(argv)
    from theoeval import offline_settings

    offline_settings.load()  # offline only: works from a checkout with no .env (G-new-2)

    if args.cmd == "validate":
        validate()
        split = check_partitions()
        defaults = fresh_visitor()
        counts = {}
        for sc in load_scenarios().values():
            for source in ("cases", "diagnostics"):
                for case in load_cases(source):
                    resolve(case, sc, defaults)
            counts[sc.scenario_id] = sum(
                1 for c in load_cases() if not isinstance(resolve(c, sc, defaults), NotApplicable))
        sizes: dict[str, int | str] = {}
        for n in suite_names():
            try:
                sizes[n] = len(load_suite(n).cases)
            except SuiteUnavailable as exc:
                sizes[n] = f"unavailable: {exc}"
        print(json.dumps({
            "suites": sizes,
            "partitions": split,
            "scenario_cases": counts,
            "fresh_visitor": defaults.to_json(),
        }, indent=2))
        return 0

    arms = EIGHT_ARMS if not args.arms else tuple(a for a in EIGHT_ARMS if a.code in args.arms)
    try:
        suite = load_suite(args.suite)
    except SuiteUnavailable as exc:
        print(exc, file=sys.stderr)
        return 2
    plan = build_plan(
        suite, args.scenario, arms,
        corpus=CorpusIdentity(args.corpus, "unresolved", "unresolved"),
        repetitions=args.repetitions, seed=args.seed,
    )
    out = plan.dry_run()
    if args.items:
        out["items"] = [i.to_json() for i in plan.items]
    print(json.dumps(out, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
