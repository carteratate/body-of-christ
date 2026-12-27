"""``python -m theoeval.suites validate``. Plans are ``python -m theoeval plan``.

Offline: it reads the committed suites and the API's code, and calls nothing.
"""

from __future__ import annotations

import argparse
import json
import sys

from theoeval.records import ArmConfig
from theoeval.suites.defaults import fresh_visitor
from theoeval.suites.partitions import check as check_partitions
from theoeval.suites.scenarios import NotApplicable, load_scenarios, resolve
from theoeval.suites.suite import load_cases, load_suite, suite_names, validate

# The plan's eight architecture arms (HyDE, dedicated rerank, listwise): 000 to 111.
EIGHT_ARMS = tuple(
    ArmConfig(arm_id=f"a{h}{d}{l}", label=f"arm {h}{d}{l}", hyde=bool(h), dedicated_rerank=bool(d), listwise_rerank=bool(l))
    for h, d, l in ((0, 0, 0), (1, 0, 0), (0, 1, 0), (0, 0, 1), (1, 1, 0), (1, 0, 1), (0, 1, 1), (1, 1, 1))
)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m theoeval.suites")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("validate", help="check every case, suite and scenario")
    ap.parse_args(argv)
    from theoeval import offline_settings

    offline_settings.load()  # offline only: works from a checkout with no .env (G-new-2)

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
    print(json.dumps({
        "suites": {n: len(load_suite(n).cases) for n in suite_names()},
        "partitions": split,
        "scenario_cases": counts,
        "fresh_visitor": defaults.to_json(),
    }, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
