"""Every cut-off, from a run's saved scores. Asks no model anything.

python -m theoeval.threshold_study study --run RUN
python -m theoeval.threshold_study build --run RUN --as exp008-NAME SETUP@0.45 ... [--side-by-side SETUP@0.45 ...]
python -m theoeval.threshold_study behaviour --run RUN --first SETUP --second SETUP    how two rankings differ, whatever the cut-off
python -m theoeval.threshold_study repeated --run RUN    setups asked several times: all their answers together, and averaged into one
python -m theoeval.threshold_study repeated --run RUN --as expNNN-NAME --average SETUP --answers 2    a run of it for the judge

A built run is judged and analysed like any other: ``theoeval.final_selection judge-plan``,
``theoeval.judge judge``, ``theoeval.final_selection analyse``."""

from __future__ import annotations

import argparse
import asyncio
import sys
from pathlib import Path

from theoeval.artifacts import ArtifactError


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m theoeval.threshold_study", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--home", type=Path)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("study", help="work out every cut-off's lists and save them for the dashboard")
    p.add_argument("--run", required=True)
    b = sub.add_parser("build", help="write a run of chosen cut-offs for the judge")
    b.add_argument("--run", required=True)
    b.add_argument("--as", dest="name", required=True)
    b.add_argument("setups", nargs="+", metavar="SETUP@CUTOFF")
    b.add_argument("--side-by-side", nargs="*", default=[], metavar="SETUP@CUTOFF")
    w = sub.add_parser("behaviour", help="compare two setups' rankings by kind of passage")
    w.add_argument("--run", required=True)
    w.add_argument("--first", required=True)
    w.add_argument("--second", required=True)
    r = sub.add_parser("repeated", help="read every setup on all its answers, at today's cut-off and at a matched one")
    r.add_argument("--run", required=True)
    r.add_argument("--as", dest="name", help="also write a run for the judge, with one setup's answers averaged")
    r.add_argument("--average", metavar="SETUP")
    r.add_argument("--answers", type=int, default=2)
    a = ap.parse_args(argv)
    from theoeval.threshold_study import study
    from theoeval.threshold_study.build import build

    try:
        if a.cmd == "behaviour":
            from theoeval.threshold_study.behaviour import compare, text

            print(text(asyncio.run(compare(a.run, a.first, a.second, a.home))))
            return 0
        if a.cmd == "repeated":
            from theoeval.threshold_study import repeated

            if a.name:
                if not a.average:
                    ap.error("--as needs --average SETUP")
                rd = asyncio.run(repeated.build(a.run, a.name, a.average, a.answers, a.home))
                print(f"run {rd.path.name} built; no model was asked")
                return 0
            print(repeated.text(asyncio.run(repeated.read(a.run, a.home))))
            return 0
        if a.cmd == "build":
            rd = asyncio.run(build(a.run, a.name, a.setups, a.side_by_side, a.home))
            print(f"run {rd.path.name} built; no model was asked")
            return 0
        out = asyncio.run(study.write(a.run, a.home))
    except ArtifactError as exc:
        print(exc, file=sys.stderr)
        return 1
    print(render(out))
    return 0


def render(out: dict) -> str:
    rows = [f"{out['run_id']}: {len(out['questions'])} questions, points from the passages alone (of 75)", "",
            f"{'setup':28}{'now':>6}{'points':>8}{'best':>6}{'points':>8}  as good from-to   held out (95% range)     perfect"]
    for s in out["setups"]:
        c = s["choice"]
        h = c["left_out"]
        rows.append(f"{s['key']:28}{c['now']:>6.2f}{c['at_now']:>8.2f}{c['best']:>6.2f}{c['at_best']:>8.2f}  "
                    f"{c['level'][0]:.2f} to {c['level'][1]:.2f}     "
                    + (f"{h['mean']:+.2f} ({h['interval'][0]:+.2f} to {h['interval'][1]:+.2f})" if h and h["interval"] else "-")
                    + f"  {c['perfect']:.2f}")
    return "\n".join(rows)


if __name__ == "__main__":
    raise SystemExit(main())
