"""Experiment 011, part 2 (``confirm.py``). Offline unless a command says otherwise.

    python -m theoeval.two_calls.part2 rehearse     every step on invented data, in a throwaway folder
    python -m theoeval.two_calls.part2 pairings     the 30 narrow searches
    python -m theoeval.two_calls.part2 plan         what is spent, what is left to buy, and both limits
    python -m theoeval.two_calls.part2 search --set new|narrow --paid --cap USD --authorized-by NAME   then its candidates are saved
    python -m theoeval.two_calls.part2 ask --paid --cap USD --authorized-by NAME     the cap covers searches and answers together
    python -m theoeval.two_calls.part2 build        the three runs of lists, from saved answers
    python -m theoeval.two_calls.part2 judge-plan --pair live|one-call   sends nothing; judging is the ordinary queue
    python -m theoeval.two_calls.part2 blind --port N    Carter's reading page; shows no result
    python -m theoeval.two_calls.part2 read --json FILE  everything, and the rule (--skip-blind: Carter left his reading out)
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


def _lists(plan, home: Path | None) -> dict[str, dict[str, list[str]]]:
    from theoeval.artifacts import RunDir
    from theoeval.final_selection.build import sidecars
    from theoeval.two_calls import confirm

    sides = {g: sidecars(RunDir.open(confirm.run_of(g), home)) for g in confirm.SETS}
    return {k: sides[g][plan.frozen[k].case_id]["shown"] for k, g in plan.group.items()}


async def _ask(cap: Decimal, name: str, home: Path | None) -> int:
    from theoeval.model_comparison import providers
    from theoeval.two_calls import confirm

    plan = confirm.Plan(home)
    left = min(cap, confirm.CAP) - confirm.searches_spent(home)
    adapter = providers.OpenAI(plan.spec.limits.timeout_seconds)
    try:
        got = await confirm.ask_all(plan, cap_usd=left, authorized_by=name, send=lambda _, body: adapter.send(body), say=lambda s: print(s, flush=True))
    finally:
        await adapter.close()
    print(f"{got.asked} requests, {got.valid} usable answers" + (f"\nstopped: {got.stopped}" if got.stopped else ""))
    return 1 if got.stopped else 0


def _searched(run_id: str, want: set[str], home: Path | None) -> bool:
    from theoeval.artifacts import ArtifactError, RunDir, latest_attempts
    from theoeval.records import Attempt

    try:
        done = latest_attempts(RunDir.open(run_id, home).iter(Attempt))
    except ArtifactError:
        return False
    return want <= {a.case_id for a in done if a.completion == "completed" and a.quality_eligible}


def _search(group: str, cap: Decimal, name: str, home: Path | None) -> int:
    from theoeval.final_selection import freeze_live, live_steps
    from theoeval.two_calls import confirm

    others = confirm.searches_spent(home) + confirm.Store(confirm.EXPERIMENT, home).spent()
    if cap + others > confirm.CAP:
        print(f"refused: ${cap} more would pass the ${confirm.CAP} of part 2 (${others} is spent)", file=sys.stderr)
        return REFUSED
    folder, run_id = confirm.SETS[group], confirm.SEARCHED[group]
    want = {k.removesuffix(".narrow") for k in confirm.keys(group)}
    suite = "fresh-30" if group == confirm.NARROWED else confirm.SUITE
    if not _searched(run_id, want, home):  # a run already whole is only saved: its plan was for searches not saved yet
        live_steps.search(suite, run_id, cap_usd=cap, authorized_by=name, home=home, experiment=folder, only=want,
                          scenario=confirm.NARROW if group == confirm.NARROWED else "fresh-visitor")
    found = [f for f in freeze_live.find([run_id], home) if f.attempt.case_id in want]
    picked = freeze_live.choose(found, {}, home, experiment=folder)
    saved = asyncio.run(freeze_live.freeze_all([(f, "frozen") for f in picked], home, experiment=folder))
    print(f"{len(saved)} searches saved; {len(want - {f.attempt.case_id for f in found})} not usable")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m theoeval.two_calls.part2", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--home", type=Path)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("rehearse", "pairings", "plan", "search", "ask", "build", "judge-plan", "blind", "read"):
        sub.add_parser(name)
    for name in ("search", "ask"):
        p = sub.choices[name]
        p.add_argument("--paid", action="store_true")
        p.add_argument("--cap")
        p.add_argument("--authorized-by")
    sub.choices["search"].add_argument("--set", required=True, choices=("new", "narrow"), dest="group")
    sub.choices["judge-plan"].add_argument("--pair", required=True, choices=("live", "one-call"))
    sub.choices["blind"].add_argument("--port", type=int, required=True)
    sub.choices["read"].add_argument("--json", type=Path, required=True)
    sub.choices["read"].add_argument("--skip-blind", action="store_true")
    a = ap.parse_args(argv)

    from theoeval import offline_settings

    offline_settings.load()
    if a.cmd in ("search", "ask") and (why := offline_settings.refuse_placeholders()) is not None:
        print(why, file=sys.stderr)
        return REFUSED

    from theoeval.artifacts import ArtifactError
    from theoeval.final_selection import judging
    from theoeval.final_selection.__main__ import _gentle, _paid
    from theoeval.policy import PolicyRefused
    from theoeval.suites.scenarios import scenario
    from theoeval.two_calls import blind, confirm
    from theoeval.two_calls.study import A, B

    try:
        if a.cmd == "rehearse":
            from theoeval.two_calls.rehearsal import rehearse_part_2

            with tempfile.TemporaryDirectory(prefix="theoeval-rehearsal-") as home:
                got = asyncio.run(rehearse_part_2(Path(home)))
            print(f"rehearsal passed: {len(got['searches'])} invented searches, verdict {got['rule']['verdict']!r}. Its numbers mean nothing.")
        elif a.cmd == "pairings":
            for c, e in scenario(confirm.NARROW).cases.items():
                print(f"{c:12} {', '.join(e['collections'])}")
        elif a.cmd == "plan":
            e = asyncio.run(confirm.estimate(confirm.Plan(a.home)))
            for k, r in e["rows"].items():
                print(f"{k:18} left {r['left']:4}  expected ${r['expected']:.2f}  one request at worst ${r['worst']:.3f}")
            whole = e["searches"] + e["answers"] + sum(r["expected"] for r in e["rows"].values())
            n = 2 * (2 * len(confirm.keys("new")) + 2 * len(confirm.keys("fresh")) + len(confirm.keys("narrow")))
            print(f"spent ${e['searches']:.2f} on searches and ${e['answers']:.2f} on answers; whole of part 2 about ${whole:.2f} of ${confirm.CAP}"
                  + (f", without {len(e['missing'])} searches still to buy and their answers" if e["missing"] else ""))
            print(f"judging: {n} comparisons, about {n * confirm.JUDGE_EACH / 1e6:.1f}M of {confirm.JUDGE_TOKENS / 1e6:.0f}M tokens")
        elif a.cmd in ("search", "ask"):
            if (cap := _paid(a)) is None:
                return REFUSED
            name = a.authorized_by.strip()
            if a.cmd == "ask":
                return asyncio.run(_ask(cap, name, a.home))
            _gentle()
            return _search(a.group, cap, name, a.home)
        elif a.cmd == "build":
            plan = confirm.Plan(a.home)
            for g in confirm.SETS:
                rd = asyncio.run(confirm.build(plan, g))
                print(f"run {rd.path.name}: {len(plan.of(g))} searches, nothing sent")
        elif a.cmd == "judge-plan":
            pair = (A, B) if a.pair == "live" else (confirm.D, B)
            for g in confirm.SETS if a.pair == "live" else (confirm.FRESH, confirm.NEW):
                got = judging.summary(confirm.judge_plan(g, a.home, pair)).get("preference", {"requests": 0})
                print(f"{confirm.run_of(g)}-judge: {got['requests']} comparisons to send, about {got['requests'] * confirm.JUDGE_EACH / 1e6:.2f}M tokens")
        elif a.cmd == "blind":
            plan = confirm.Plan(a.home)
            print(f"listening on port {a.port}", flush=True)
            blind.server(plan, _lists(plan, a.home), a.port).serve_forever()
        else:
            plan = confirm.Plan(a.home)
            d = asyncio.run(confirm.read_all(plan, blind.tally(a.home, blind.chosen(_lists(plan, a.home))), a.skip_blind))
            d["steadiness"] = asyncio.run(confirm.steadiness(plan))
            a.json.write_text(json.dumps(d, ensure_ascii=False, indent=1), "utf-8")
            print(json.dumps(d.get("rule", "not judged yet"), indent=1))
    except (ArtifactError, PolicyRefused) as exc:
        print(f"refused: {exc}", file=sys.stderr)
        return REFUSED
    return 0


if __name__ == "__main__":
    sys.exit(main())
