"""What a plan would cost, take and reuse. Sends nothing.

Two figures per model. **Expected** starts from what production's model was really sent and
wrote for the same questions, adjusted for the other model's prices, tokenizer and reasoning
setting; once a model has answered some questions, its own answers take over. **Ceiling** adds
every request's worst case: the largest prompt its bytes allow and an answer that runs to its
limit. The paid caller holds the ceiling of each request before sending it, so the expected
figure can be wrong without the cap being passed.
"""

from __future__ import annotations

from collections.abc import Mapping
from decimal import Decimal
from statistics import mean, median
from typing import Any

from theoeval.final_selection import judging, responses
from theoeval.model_comparison.answers import Store, items, worst_case
from theoeval.model_comparison.providers import Tokens
from theoeval.model_comparison.spec import Plan

VISIBLE = 11      # tokens to write one candidate's position and score
# Tokens a model thinks before it writes, by setting. ``medium`` is what gpt-5.6-luna averaged on
# these questions; the others are guesses around it, and screening replaces them.
THINKING = {"none": 0, "minimal": 0, "low": 400, "medium": 700, "high": 2_000, "xhigh": 4_000, "max": 8_000}
FALLBACK_CHARS = 4.2  # characters a token, when no earlier answer says how long the prompt is
MILLION = Decimal(1_000_000)


def _seen(plan: Plan) -> dict[str, responses.Answer]:
    """Production's own saved answer to each question, for its true length and time."""
    out = {}
    for c in plan.case_ids:
        try:
            a = responses.chosen(c, plan.spec.prompt, 0, plan.home)
        except OSError:
            a = None
        if a is not None:
            out[c] = a
    return out


async def estimate(plan: Plan) -> dict[str, Any]:
    store, seen, cat = Store(plan.spec.experiment, plan.home), _seen(plan), plan.catalog
    wanted = await items(plan, store)
    models = []
    for e in plan.spec.models:
        facts = cat.models[e.model]
        if e.saved_answers:
            models.append({"key": e.key, "title": e.title, "saved": len(plan.case_ids), "to_ask": 0, "expected_usd": 0.0,
                           "ceiling_usd": 0.0, "basis": f"answers {e.saved_answers} already saved"})
            continue
        mine = [i for i in wanted if i.entry.key == e.key]
        left = [i for i in mine if i.answer is None and len(i.tries) < plan.spec.limits.tries]
        own = [i.answer for i in mine if i.answer and i.answer.output_tokens is not None]
        expected = Decimal(0)
        for i in left:
            old, cards = seen.get(i.case_id), len(plan.frozen[i.case_id].pool)
            prompt = round((old.input_tokens if old else (len(i.ask.system) + len(i.ask.user)) / FALLBACK_CHARS) * facts.tokens_vs_luna)
            output = round(mean(a.output_tokens or 0 for a in own)) if own else VISIBLE * cards + THINKING[e.reasoning]
            # OpenAI charges a new prompt as a cache write; the others only when asked to store it.
            expected += Tokens(prompt, output, cache_write=prompt if e.provider == "openai" else 0).cost(facts)
        models.append({
            "key": e.key, "title": e.title, "saved": len(mine) - len(left), "to_ask": len(left), "expected_usd": float(expected),
            "ceiling_usd": float(sum((worst_case(i.ask, facts) for i in left), Decimal(0))),
            "basis": f"{len(own)} of its own answers" if own else "production's answers to the same questions"})
    n = sum(m["to_ask"] for m in models)
    pace = median(a.seconds for a in seen.values()) if seen else 15.0
    spent = store.spent()
    return {
        "experiment": plan.spec.experiment, "fingerprint": plan.fingerprint, "questions": len(plan.case_ids),
        "repetitions": plan.spec.repetitions, "models": models, "to_ask": n, "spent_usd": float(spent),
        "expected_usd": sum(m["expected_usd"] for m in models), "ceiling_usd": sum(m["ceiling_usd"] for m in models),
        "limit_usd": float(plan.spec.limits.max_usd), "minutes": n * pace / plan.spec.limits.concurrency / 60, "judging": judging_needs(plan)}


def judging_needs(plan: Plan) -> dict[str, Any]:
    """The most judging the plan can need. Lists another model already gave cost nothing, and
    neither does a grade of the same request, so the true number is usually lower."""
    s, q = plan.spec, len(plan.case_ids)
    graded, pool = judging.graded_ids(plan.home), sum(len(f.pool) for f in plan.frozen.values())
    have = sum(len(set(f.pool) & graded.get(c, set())) for c, f in plan.frozen.items())
    fresh = [e for e in s.models if not e.saved_answers]
    pairs = len(fresh) - (0 if s.entry(s.baseline).saved_answers else 1) if s.judge.side_by_side == "baseline" else 0
    asks: Mapping[str, int] = {"passage": pool - have, "set": q * len(s.models), "preference": 2 * q * pairs}
    return {"passages": pool, "passages_graded": have, "requests": dict(asks),
            "tokens": sum(n * judging.TOKENS[k] for k, n in asks.items())}


def render(e: Mapping[str, Any]) -> str:
    j = e["judging"]
    rows = [f"{e['experiment']}: {e['questions']} questions, {e['repetitions']} answer(s) each. Plan {e['fingerprint'][:12]}", "",
            f"{'model':34}{'saved':>7}{'to ask':>8}{'expected':>11}{'ceiling':>10}  estimated from"]
    rows += [f"{m['key']:34}{m['saved']:>7}{m['to_ask']:>8}{'$%.3f' % m['expected_usd']:>11}{'$%.2f' % m['ceiling_usd']:>10}  {m['basis']}"
             for m in e["models"]]
    rows += [f"{'all':34}{'':7}{e['to_ask']:>8}{'$%.3f' % e['expected_usd']:>11}{'$%.2f' % e['ceiling_usd']:>10}", "",
             f"Spent so far: ${e['spent_usd']:.4f}. The spec allows ${e['limit_usd']:.2f} in all.",
             f"About {e['minutes']:.0f} minutes of asking, if every model takes as long as production's does.",
             f"Judging, at most: {j['requests']['set']} whole lists, {j['requests']['preference']} side by side, "
             f"{j['requests']['passage']} passages ({j['passages_graded']} of {j['passages']} already graded); "
             f"about {j['tokens'] / 1e6:.1f}M subscription tokens, no dollars."]
    return "\n".join(rows)
