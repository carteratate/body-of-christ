"""What a stage needs bought and judged, worked out from what is already saved.

Known where the candidates are frozen; for a question not searched yet, the average of the
frozen ones stands in, and the report says how many stand-ins it used.
"""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path
from statistics import mean
from typing import Any

from theoeval.final_selection import judging, responses, stability
from theoeval.final_selection.arms import HEAD_TO_HEAD
from theoeval.final_selection.freeze import frozen_ids, read
from theoeval.final_selection.prompts import PROMPTS
from theoeval.suites.suite import load_suite

# Measured on earlier paid runs of this corpus (21 and 22 Dec 2026).
HYDE_USD, COHERE_CALL_USD, COLLECTIONS = 0.0037, 0.0025, 9
ANSWER_TOKENS = 1_600         # what the model writes back, its reasoning included
REFUSED_SHARE = 0.10          # allowance for answers that break the contract and are asked again
SEARCH_WORST_USD = 0.12       # one search's reserved worst case without the final AI step
JUDGE_REQUESTS_PER_HOUR = 3_700  # 562 requests in 9 minutes, six at a time
UNIQUE_LISTS = 7.0            # different lists among eight setups on one question


async def stage(suite: str, home: Path | None = None) -> dict[str, Any]:
    ids = list(load_suite(suite).case_ids)
    have = [c for c in ids if c in set(frozen_ids(home))]
    frozen = {c: read(c, home) for c in frozen_ids(home)}
    sent: dict[str, dict[str, int]] = {}
    worst: list[Decimal] = []
    for c, f in frozen.items():
        reqs = {p: await responses.request_for(f, p) for p in PROMPTS}
        sent[c] = {p: responses.expected_tokens(r) for p, r in reqs.items()}
        worst += [responses.worst_case(r) for r in reqs.values()]
    typical = {p: round(mean(t[p] for t in sent.values())) for p in PROMPTS} if sent else dict.fromkeys(PROMPTS, 45_000)
    wants = [responses.Want(c, p) for c in ids for p in PROMPTS]
    todo = responses.missing(wants, home)
    model = "gpt-5.6-luna"
    ask = sum(float(responses._price(model, sent.get(w.case_id, typical)[w.prompt], ANSWER_TOKENS)) for w in todo)
    graded = judging.graded_ids(home)
    pool = {c: len(f.pool) for c, f in frozen.items()}
    average_pool = mean(pool.values()) if pool else 80
    reused = sum(len(set(frozen[c].pool) & graded.get(c, set())) for c in have)
    passages = round(sum(pool.get(c, average_pool) for c in ids))
    new_search = len(ids) - len(have)
    lists = round(UNIQUE_LISTS * len(ids))
    pairs = 2 * len(HEAD_TO_HEAD) * len(ids)
    tokens = {"passage": (passages - reused) * judging.TOKENS["passage"], "set": lists * judging.TOKENS["set"],
              "preference": pairs * judging.TOKENS["preference"]}
    requests = {"passage": passages - reused, "set": lists, "preference": pairs}
    search = new_search * (HYDE_USD + COLLECTIONS * COHERE_CALL_USD)
    return {
        "suite": suite, "questions": len(ids), "frozen": len(have), "searches": new_search, "answers": len(todo),
        "input_tokens": typical, "worst_answer_usd": float(max(worst)) if worst else 0.055,
        "search_usd": search, "answers_usd": ask * (1 + REFUSED_SHARE), "passages": passages, "reused": reused,
        "requests": requests, "tokens": tokens,
        "judge_hours": sum(requests.values()) / JUDGE_REQUESTS_PER_HOUR,
        "reserve_usd": new_search * SEARCH_WORST_USD + len(todo) * (1 + REFUSED_SHARE) * (float(max(worst)) if worst else 0.055),
    }


async def repeats(home: Path | None = None) -> dict[str, Any]:
    """The stability substudy on top of a stage that holds its ten questions: two more
    answers to each prompt. No search and no passage grade is new."""
    p = await stage(stability.SUITE, home)
    ids = load_suite(stability.SUITE).case_ids
    n = len(ids) * len(stability.REPEATS)
    answers = n * len(PROMPTS)
    each = sum(float(responses._price("gpt-5.6-luna", t, ANSWER_TOKENS)) for t in p["input_tokens"].values()) / len(PROMPTS)
    lists = round(UNIQUE_LISTS * n)
    return {"answers": answers, "answers_usd": answers * each * (1 + REFUSED_SHARE),
            "reserve_usd": answers * (1 + REFUSED_SHARE) * p["worst_answer_usd"], "lists": lists,
            "tokens": lists * judging.TOKENS["set"], "judge_hours": lists / JUDGE_REQUESTS_PER_HOUR}


def render_repeats(p: dict[str, Any]) -> str:
    return "\n".join([
        "stability substudy, on top: 10 questions, 2 more answers to each prompt",
        f"  model answers to buy     {p['answers']:5}   ${p['answers_usd']:.2f}",
        f"  if every call hit its limit      ${p['reserve_usd']:.2f}",
        f"  whole lists to grade     {p['lists']:5}   {p['tokens'] / 1e6:.1f}M tokens (no new passage grades)",
    ])


def render(p: dict[str, Any]) -> str:
    r, t = p["requests"], p["tokens"]
    return "\n".join([
        f"{p['suite']}: {p['questions']} questions, {p['frozen']} already searched and saved",
        f"  searches to buy          {p['searches']:5}   ${p['search_usd']:.2f}",
        f"  model answers to buy     {p['answers']:5}   ${p['answers_usd']:.2f} (about {p['input_tokens']} tokens in)",
        f"  expected                         ${p['search_usd'] + p['answers_usd']:.2f}",
        f"  if every call hit its limit      ${p['reserve_usd']:.2f}",
        f"  passages to grade        {r['passage']:5}   {t['passage'] / 1e6:.1f}M tokens ({p['reused']} of {p['passages']} already graded)",
        f"  whole lists to grade     {r['set']:5}   {t['set'] / 1e6:.1f}M tokens",
        f"  head-to-head choices     {r['preference']:5}   {t['preference'] / 1e6:.1f}M tokens",
        f"  judging time                {p['judge_hours']:.1f} hours of requests, six at a time",
    ])
