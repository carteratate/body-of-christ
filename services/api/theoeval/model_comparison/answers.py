"""What each model answered, and how the answers are bought.

One :class:`Saved` is one request to one model about one question. Its raw text is kept and goes
back through production's own decoding (``listwise.rerank_pool``), so building, judging and
reporting never ask again. A try that failed is kept too, with its reason: nothing stands in for
a model that did not answer.

An answer belongs to its model's *settings* (model, reasoning, answer limit, extra parameters)
and to the exact request. Change a setting and the old answers no longer match, so new ones are
asked for; the grades of passages do not depend on them and stay.

:func:`buy` is the only paid code. It needs a cap and a name, holds each request's worst case
before sending it, and keeps a ledger that survives a crash.
"""

from __future__ import annotations

import asyncio
import contextlib
import dataclasses
import fcntl
import json
import time
from collections import Counter
from collections.abc import Awaitable, Callable, Iterator, Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

from app.rag.steps.llm_rerank.base import ScoreResult
from app.rag.steps.types import RankedChunk

from theoeval.artifacts import ArtifactError, atomic_write_text
from theoeval.final_selection import responses
from theoeval.final_selection.freeze import Frozen, experiment_dir
from theoeval.hashing import sha256
from theoeval.model_comparison import providers
from theoeval.model_comparison.providers import Ask, Failure, Reply, Tokens
from theoeval.model_comparison.spec import Entry, ModelFacts, Plan, catalog
from theoeval.policy import BudgetExhausted, PolicyRefused, SpendPolicy

FORMAT = 1
LEDGER = "ledger.jsonl"
# Trouble on the way to the model, which says nothing about its answers. It uses up tries for this
# session only: once the provider or the network is back, the question can be asked again.
OUTSIDE = frozenset({"rate_limited", "overloaded", "timeout", "connection", "provider_error"})
GIVE_UP_AFTER = 3  # failed questions in a row before a model is left alone for this session


def settings_id(e: Entry) -> str:
    return sha256(json.dumps([e.provider, e.model, e.reasoning, e.max_output_tokens, e.params, *([e.prompt] if e.prompt else [])], sort_keys=True))[:10]


@dataclass(frozen=True)
class Saved:
    case_id: str
    provider: str
    model: str
    reasoning: str
    max_output_tokens: int
    params: dict[str, Any]
    settings: str            # settings_id
    draw: int
    try_no: int
    order: int               # how many requests this experiment had made before this one
    frozen: str              # the frozen input's digest
    system_sha256: str
    user_sha256: str
    schema_sha256: str
    at: str
    seconds: float           # from sending the request to holding the whole answer, nothing else
    waited: float            # seconds waited before this try because the last one failed
    text: str = ""
    answered_as: str | None = None   # the model name the provider answered with
    request_id: str | None = None
    prompt_tokens: int | None = None
    cached_tokens: int = 0
    cache_write_tokens: int = 0
    output_tokens: int | None = None
    reasoning_tokens: int | None = None
    cost_usd: str = "0"
    cost_known: bool = True
    prices: str = ""         # the catalogue version the cost was worked out with
    kind: str | None = None  # what went wrong, in one word
    problem: str | None = None
    format: int = FORMAT

    @property
    def valid(self) -> bool:
        return self.problem is None

    @property
    def outside(self) -> bool:
        return self.kind in OUTSIDE


def diagnose(text: str, expected: int) -> tuple[str, str] | None:
    """(kind, words) for an answer that breaks the contract, else None. Production's own
    decoding has the last word (:func:`ranking`); this only names what it saw."""
    try:
        got = json.loads(text)
    except json.JSONDecodeError:
        return "malformed_json", "the answer is not JSON" if text.strip() else "the answer is empty"
    rows = got.get("results") if isinstance(got, dict) else None
    if not isinstance(rows, list) or set(got) != {"results"} or any(not isinstance(r, dict) or set(r) != {"position", "score"} for r in rows):
        return "wrong_shape", "the answer is JSON of another shape"
    seen = Counter(r["position"] if isinstance(r["position"], int) else str(r["position"]) for r in rows)
    want = set(range(expected))
    if twice := sorted(str(p) for p, n in seen.items() if n > 1):
        return "duplicate_positions", f"scored twice: {', '.join(twice[:5])}"
    if missing := sorted(want - set(seen)):
        return "missing_scores", f"{len(missing)} of {expected} candidates have no score"
    if extra := set(seen) - want:
        return "unknown_positions", f"{len(extra)} scores for candidates that do not exist"
    if [r["position"] for r in rows] != list(range(expected)):
        return "wrong_order", "every candidate is scored, but not in the order asked for"
    if bad := [r["score"] for r in rows if isinstance(r["score"], bool) or not isinstance(r["score"], int | float) or not 0 <= r["score"] <= 1]:
        return "score_out_of_range", f"{len(bad)} scores are not between 0 and 1, such as {bad[0]!r}"
    return None


async def ask_for(frozen: Frozen, prompt: str, e: Entry, draw: int = 0) -> Ask:
    """What production would send for these candidates, addressed to this model."""
    r = await responses.request_for(frozen, prompt)
    return Ask(e.model, e.reasoning, r.system, r.user, r.schema, e.max_output_tokens, dict(e.params), f"theoeval-{settings_id(e)}-{draw}")


def _schema_id(schema: Mapping[str, Any]) -> str:
    return sha256(json.dumps(schema, sort_keys=True))


async def ranking(frozen: Frozen, prompt: str, text: str) -> list[RankedChunk]:
    """The ranking an answer gives, through production's decoding. Refuses what production would."""

    async def replay(_: responses.Request) -> ScoreResult:
        return ScoreResult(text, 0, 0)

    ranked, fell_back = await responses._through_production(frozen, prompt, replay)
    if fell_back:
        raise responses.AnswerInvalid(f"production's decoding refuses it: {fell_back[0].get('reason')}")
    return ranked


class Store:
    """An experiment's saved answers and its ledger."""

    def __init__(self, experiment: str, home: Path | None = None) -> None:
        self.experiment, self.home = experiment, home
        self.folder = experiment_dir(home, experiment=experiment)

    # -- answers --

    def _path(self, a: Saved) -> Path:
        return self.folder / "answers" / a.case_id / f"{a.model}-{a.reasoning}-{a.settings}-d{a.draw}-t{a.try_no}.json"

    def save(self, a: Saved) -> None:
        if (path := self._path(a)).exists():
            raise ArtifactError(f"{path.name} of {a.case_id} is already saved; answers never change")
        atomic_write_text(path, json.dumps(dataclasses.asdict(a), indent=1, ensure_ascii=False) + "\n")

    def tries(self, case_id: str, e: Entry, draw: int, ask: Ask, frozen: Frozen) -> list[Saved]:
        """Every saved try of this exact request, the first one first."""
        out = []
        for path in sorted((self.folder / "answers" / case_id).glob(f"{e.model}-{e.reasoning}-{settings_id(e)}-d{draw}-t*.json")):
            raw = json.loads(path.read_text("utf-8"))
            if raw.get("format") != FORMAT:
                raise ArtifactError(f"{path}: answer format {raw.get('format')}; this code reads {FORMAT}")
            a = Saved(**raw)
            same = {"the candidates": (a.frozen, frozen.digest), "the instructions": (a.system_sha256, sha256(ask.system)),
                    "the cards": (a.user_sha256, sha256(ask.user)), "the answer schema": (a.schema_sha256, _schema_id(ask.schema))}
            if wrong := [k for k, (x, y) in same.items() if x != y]:
                raise ArtifactError(f"{path}: saved for another request ({', '.join(wrong)} changed). Give the comparison a new experiment name")
            out.append(a)
        return sorted(out, key=lambda a: a.try_no)

    def asked(self) -> int:
        return sum(1 for _ in (self.folder / "answers").glob("*/*.json"))

    # -- money --

    def spent(self) -> Decimal:
        """Every settled request, and the worst case of any that never settled."""
        path = self.folder / LEDGER
        rows = [json.loads(x) for x in path.read_text("utf-8").splitlines() if x.strip()] if path.exists() else []
        settled = {r["id"]: Decimal(r["usd"]) for r in rows if r["state"] == "settled"}
        return sum((settled.get(r["id"], Decimal(r["usd"])) for r in rows if r["state"] == "reserved"), Decimal(0))

    def log(self, **row: Any) -> None:
        self.folder.mkdir(parents=True, exist_ok=True)
        with open(self.folder / LEDGER, "a", encoding="utf-8") as f:
            f.write(json.dumps({"at": datetime.now(UTC).isoformat(), **row}) + "\n")
            f.flush()

    @contextlib.contextmanager
    def alone(self) -> Iterator[None]:
        """One paid command at a time: two would each see the whole cap as free."""
        self.folder.mkdir(parents=True, exist_ok=True)
        with open(self.folder / "spending.lock", "w", encoding="utf-8") as f:
            try:
                fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                raise PolicyRefused("another paid command of this experiment is running; wait for it to end") from None
            yield


def worst_case(ask: Ask, facts: ModelFacts) -> Decimal:
    """The most one request can cost: a token holds at least one byte of what is sent, and the
    answer, its reasoning included, stops at the limit."""
    sent = len(ask.system.encode()) + len(ask.user.encode()) + len(json.dumps(ask.schema).encode()) + 1_000
    p = facts.price(sent)
    return (sent * max(p.input, p.cache_write) + ask.max_output_tokens * p.output) / Decimal(1_000_000)


@dataclass
class Item:
    """One answer the plan wants, and what is saved of it."""

    case_id: str
    entry: Entry
    draw: int
    ask: Ask
    tries: list[Saved]
    # What is wrong with an answer, for a request that is not production's ranking: (kind, words) or None.
    check: Callable[[str], tuple[str, str] | None] | None = None

    @property
    def answer(self) -> Saved | None:
        return next((a for a in self.tries if a.valid), None)

    def open(self, tries: int) -> bool:
        """Whether it may still be asked: no answer yet, and the model has not spoiled ``tries`` of them."""
        return self.answer is None and sum(not t.outside for t in self.tries) < tries


async def items(plan: Plan, store: Store | None = None) -> list[Item]:
    """Everything the plan asks for, in order, with what is already saved."""
    store = store or Store(plan.spec.experiment, plan.home)
    out = []
    for case, key, draw in plan.schedule():
        e = plan.spec.entry(key)
        cards = plan.cards(case, draw)
        ask = await ask_for(cards, plan.spec.prompt_of(e), e, draw)
        out.append(Item(case, e, draw, ask, store.tries(case, e, draw, ask, cards)))
    return out


Send = Callable[[str, dict[str, Any]], Awaitable[Reply]]


@dataclass
class Bought:
    asked: int = 0
    valid: int = 0
    notes: list[str] = field(default_factory=list)
    stopped: str | None = None          # why the whole session ended early
    left_alone: dict[str, str] = field(default_factory=dict)  # model -> why it was given up this session


async def buy(plan: Plan, *, cap_usd: Decimal, authorized_by: str, send: Send, only: tuple[str, ...] | None = None,
              wanted: Callable[[Store], Awaitable[list[Item]]] | None = None, say: Callable[[str], None] = lambda _: None, sleep: Callable[[float], Awaitable[None]] = asyncio.sleep) -> Bought:
    """Ask every model every question it has not answered yet, in the plan's order.

    ``send(provider, body)`` makes one request and never retries. ``cap_usd`` covers the whole
    experiment, earlier sessions included, and can never pass the spec's own limit. ``only``
    keeps to some of the questions, and ``wanted`` asks for other things than the plan's own. Safe to stop and start again at any point."""
    limits = plan.spec.limits
    if cap_usd > limits.max_usd:
        raise PolicyRefused(f"the spec allows ${limits.max_usd} for {plan.spec.experiment}; ${cap_usd} is more")
    store = Store(plan.spec.experiment, plan.home)
    with store.alone():
        policy = SpendPolicy("paid", cap_usd, authorized_by)
        policy._spent = store.spent()
        todo = [i for i in await (wanted(store) if wanted else items(plan, store)) if (only is None or i.case_id in only) and i.open(limits.tries)]
        out, gate, halt = Bought(), asyncio.Semaphore(limits.concurrency), asyncio.Event()
        order, in_a_row = store.asked(), Counter()

        async def one(i: Item) -> None:
            nonlocal order
            async with gate:
                if halt.is_set() or i.entry.key in out.left_alone:
                    return
                waited, before = 0.0, len(i.tries)
                while i.open(limits.tries) and len(i.tries) - before < limits.tries:
                    try:
                        held = policy.reserve(worst_case(i.ask, catalog().models[i.entry.model]))
                    except BudgetExhausted as exc:
                        out.stopped = str(exc)
                        halt.set()
                        return
                    order += 1
                    a, pause = await _one_try(plan, store, policy, i, held, send, order, waited, len(i.tries) - before)
                    out.asked += 1
                    say(f"{i.case_id} {i.entry.key} repeat {i.draw}: {'ok' if a.valid else a.kind}, {a.seconds:.1f}s, ${Decimal(a.cost_usd):.4f}"
                        + (f", {a.cached_tokens} tokens remembered" if a.cached_tokens else ""))
                    if a.valid:
                        out.valid += 1
                        in_a_row[i.entry.key] = 0
                        return
                    out.notes.append(f"{i.case_id} {i.entry.key}: {a.problem}")
                    if a.kind in ("no_access", "bad_request"):  # the next question would fail the same way
                        out.left_alone[i.entry.key] = a.problem or ""
                        return
                    if pause is None:
                        break
                    waited = pause
                    if pause and i.open(limits.tries) and len(i.tries) - before < limits.tries:
                        await sleep(pause)
                in_a_row[i.entry.key] += 1
                if in_a_row[i.entry.key] >= GIVE_UP_AFTER:
                    out.left_alone[i.entry.key] = f"no usable answer to {GIVE_UP_AFTER} questions in a row"

        await asyncio.gather(*(one(i) for i in todo))
        return out


async def _one_try(plan: Plan, store: Store, policy: SpendPolicy, i: Item, held: Decimal, send: Send, order: int,
                   waited: float, again: int) -> tuple[Saved, float | None]:
    """One request, settled and saved. Also how long to wait before another, or None not to ask again."""
    e, facts, limits = i.entry, catalog().models[i.entry.model], plan.spec.limits
    try_no = len(i.tries) + 1
    key = f"{i.case_id}:{e.model}:{e.reasoning}:d{i.draw}:t{try_no}:{time.time_ns()}"
    body = providers.ADAPTERS[e.provider].body(i.ask)
    base = Saved(
        case_id=i.case_id, provider=e.provider, model=e.model, reasoning=e.reasoning, max_output_tokens=e.max_output_tokens,
        params=dict(e.params), settings=settings_id(e), draw=i.draw, try_no=try_no, order=order, frozen=plan.cards(i.case_id, i.draw).digest,
        system_sha256=sha256(i.ask.system), user_sha256=sha256(i.ask.user), schema_sha256=_schema_id(i.ask.schema),
        at=datetime.now(UTC).isoformat(), seconds=0.0, waited=round(waited, 3), prices=catalog().version)
    store.log(id=key, state="reserved", usd=str(held))
    got: Reply | Failure
    t0 = time.perf_counter()
    try:
        got = await send(e.provider, body)
    except Exception as exc:  # noqa: BLE001 - every provider error becomes a recorded try
        got = providers.failure(exc)
    seconds = round(time.perf_counter() - t0, 3)
    pause: float | None = min(limits.backoff_seconds * 2 ** again, 120)
    if isinstance(got, Failure):
        cost, known = (Decimal(0), True) if got.billed is False else (held, False)
        a = dataclasses.replace(base, seconds=seconds, cost_usd=str(cost), cost_known=known, kind=got.kind, problem=got.text)
        pause = None if not got.again else min(max(got.wait or 0, pause or 0), 120)
    else:
        t: Tokens | None = got.tokens
        cost, known = (t.cost(facts), True) if t else (held, False)
        kind, problem = got.kind, got.problem
        if problem is None and (found := i.check(got.text) if i.check else diagnose(got.text, len(plan.frozen[i.case_id].pool))):
            kind, problem = found
        if problem is None and i.check is None:
            try:
                await ranking(plan.cards(i.case_id, i.draw), plan.spec.prompt_of(e), got.text)
            except responses.AnswerInvalid as exc:
                kind, problem = "refused_by_production", str(exc)
        a = dataclasses.replace(
            base, seconds=seconds, text=got.text, answered_as=got.model, request_id=got.request_id,
            prompt_tokens=t.prompt if t else None, cached_tokens=t.cached if t else 0, cache_write_tokens=t.cache_write if t else 0,
            output_tokens=t.output if t else None, reasoning_tokens=t.reasoning if t else None,
            cost_usd=str(cost), cost_known=known, kind=kind, problem=problem)
        pause = 0.0  # the provider is up; ask again at once
    store.log(id=key, state="settled", usd=str(cost), known=known)
    if a.kind != "no_access":  # nothing was asked: a key or a permission is missing, and that can be mended
        store.save(a)
        i.tries.append(a)
    with contextlib.suppress(BudgetExhausted):  # above its worst case: spent and recorded, and the next reservation stops the session
        policy.settle(held, cost)
    return a, pause


async def archived(e: Entry, case_id: str, prompt: str, frozen: Frozen, home: Path | None) -> responses.Answer:
    """An earlier experiment's saved answer for this model. Refused unless it was the same model,
    setting, candidates, instructions and cards."""
    if e.saved_answers != "exp006":
        raise ArtifactError(f"saved answers can come from exp006 only, not {e.saved_answers}")
    a = responses.chosen(case_id, prompt, e.saved_repeat, home)
    if a is None or (a.model, a.effort) != (e.model, e.reasoning):
        raise ArtifactError(f"{e.saved_answers} has no saved answer of {e.model}, reasoning {e.reasoning}, for {case_id}")
    r = await responses.request_for(frozen, prompt)
    if (a.frozen, a.system_sha256, a.user_sha256) != (frozen.digest, sha256(r.system), sha256(r.user)):
        raise ArtifactError(f"{case_id}: {e.saved_answers}'s answer was given to other candidates, instructions or cards than today's")
    return a
