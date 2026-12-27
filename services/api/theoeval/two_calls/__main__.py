"""Experiment 011, part 1. Offline unless a command says otherwise.

    python -m theoeval.two_calls rehearse                every step on invented data, in a throwaway folder
    python -m theoeval.two_calls check-live              the live rule, rebuilt, against docs/eval/site-choice.md
    python -m theoeval.two_calls check-shortlist         exceptional passages the shortlist keeps, by the first call's prompt
    python -m theoeval.two_calls prompt                  the second call's instructions
    python -m theoeval.two_calls plan                    what is saved, what would be bought and its cost
    python -m theoeval.two_calls ask --paid --cap USD --authorized-by NAME
    python -m theoeval.two_calls build --run exp011-...  the three setups' lists, from saved answers
    python -m theoeval.two_calls read --run RUN [--json FILE]   what the passage grades say, and the rule once it is judged
    python -m theoeval.two_calls judge-plan --run RUN    the chosen setup against the live site, side by side only

``--prompt NAME`` picks another version of the instructions. Judging is the ordinary queue.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
import tempfile
from pathlib import Path
from statistics import mean

REFUSED = 3


async def _ask(cap, name: str, prompt: str, home: Path | None) -> int:
    from theoeval.model_comparison import providers
    from theoeval.model_comparison.answers import buy
    from theoeval.two_calls import study

    plan = study.plan_for(home)
    adapter = providers.OpenAI(plan.spec.limits.timeout_seconds)

    async def wanted(store):
        return study.in_turn(await study.cases(plan, prompt, store))

    try:
        got = await buy(plan, cap_usd=cap, authorized_by=name, wanted=wanted, send=lambda _, body: adapter.send(body), say=lambda s: print(s, flush=True))
    finally:
        await adapter.close()
    print(f"{got.asked} requests, {got.valid} usable answers")
    for k, why in got.left_alone.items():
        print(f"left alone: {k}: {why}")
    if got.stopped:
        print(f"stopped: {got.stopped}")
    return 1 if got.stopped or got.left_alone else 0


def main(argv: list[str] | None = None) -> int:
    from theoeval.two_calls import arrange

    ap = argparse.ArgumentParser(prog="python -m theoeval.two_calls", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--home", type=Path)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("rehearse", "check-live", "check-shortlist", "prompt", "plan", "ask", "build", "read", "judge-plan"):
        p = sub.add_parser(name)
        p.add_argument("--prompt", default=arrange.CURRENT, choices=sorted(arrange.PROMPTS))
        if name in ("build", "read", "judge-plan"):
            p.add_argument("--run", required=True)
    sub.choices["read"].add_argument("--json", type=Path)
    p = sub.choices["ask"]
    p.add_argument("--paid", action="store_true")
    p.add_argument("--cap")
    p.add_argument("--authorized-by")
    a = ap.parse_args(argv)

    from theoeval import offline_settings

    offline_settings.load()
    if a.cmd == "ask" and (why := offline_settings.refuse_placeholders()) is not None:
        print(why, file=sys.stderr)
        return REFUSED

    from theoeval.artifacts import ArtifactError
    from theoeval.final_selection import judging
    from theoeval.final_selection.__main__ import _paid
    from theoeval.model_comparison.spec import SpecError
    from theoeval.policy import PolicyRefused
    from theoeval.two_calls import study

    try:
        if a.cmd == "prompt":
            print(arrange.system_for(a.prompt, ()))
        elif a.cmd == "rehearse":
            from theoeval.two_calls.rehearsal import rehearse

            with tempfile.TemporaryDirectory(prefix="theoeval-rehearsal-") as home:
                got = asyncio.run(rehearse(Path(home)))
            print(f"rehearsal passed: {len(got['open'])} invented questions, verdict {got['verdict']!r}. Its numbers mean nothing.")
        elif a.cmd == "check-live":
            rows = [r for s, arm in (("exp006-dev-30", "B-production"), ("exp010-fresh-30", "gpt-6-luna-medium")) for r in asyncio.run(study.replay(s, arm, a.home))]
            print(f"{len(rows)} open questions: " + ", ".join(f"{k} {mean(r[k] for r in rows):.1f}" for k in rows[0]))
        elif a.cmd == "check-shortlist":
            for p in ("production", "direct-v1"):
                k = asyncio.run(study.kept(study.plan_for(a.home), p))
                print(f"{p:11} keeps {k['kept']} of {k['exceptional']} exceptional passages, {k['share']:.1f}%; "
                      f"averaged by question {k['by_question']:.1f}%; shortlists of {k['shortlist']:.1f}")
        elif a.cmd == "plan":
            e = asyncio.run(study.estimate(study.plan_for(a.home), a.prompt))
            for k, r in e["rows"].items():
                print(f"{k:22} saved {r['saved']:3} to ask {r['to_ask']:3}  prompt tokens {r['prompt'] / max(1, r['to_ask']):7.0f} each  "
                      f"expected ${r['expected']:.3f}  ceiling ${r['ceiling']:.2f}")
            n = e["shortlists"]
            print(f"expected ${sum(r['expected'] for r in e['rows'].values()):.2f}, ceiling ${sum(r['ceiling'] for r in e['rows'].values()):.2f}, "
                  f"spent ${e['spent']:.4f}, cap ${study.CAP}. Shortlists hold {min(n)} to {max(n)} passages, {mean(n):.1f} on average")
        elif a.cmd == "ask":
            return REFUSED if (cap := _paid(a)) is None else asyncio.run(_ask(cap, a.authorized_by.strip(), a.prompt, a.home))
        elif a.cmd == "build":
            rd = asyncio.run(study.build(study.plan_for(a.home), a.run, a.prompt))
            print(f"run {rd.path.name}: nothing sent. Fell back: {rd.manifest().scope['fallbacks']}")
        else:
            d = asyncio.run(study.read(a.run, a.home))
            print(study.text(d))
            if a.cmd == "read" and a.json:
                a.json.write_text(json.dumps(d, ensure_ascii=False, indent=1), "utf-8")
            if a.cmd == "judge-plan":
                for task, r in judging.summary(study.judge_plan(a.run, a.home, d["pick"])).items():
                    print(f"{task:11} {r['requests']:5} requests, about {r['tokens'] / 1e6:.1f}M tokens")
    except (SpecError, ArtifactError, PolicyRefused) as exc:
        print(f"refused: {exc}", file=sys.stderr)
        return REFUSED
    return 0


if __name__ == "__main__":
    sys.exit(main())
