"""The saved answers of the final ranking model, and how they are bought and replayed.

One :class:`Answer` is one request about one question with one prompt. Its raw text is
kept, so every setup that uses it goes back through production's own decoding
(``listwise.rerank_pool``) and none of them asks the model again.

- Both prompts are asked about the same frozen cards in the same saved order, with
  production's model, effort, answer limit and answer schema. Only the system prompt differs.
- An answer that breaks production's contract is kept and marked. Production would fall
  back to the previous order; here the request is asked again, at most :data:`MAX_TRIES`
  times in all, so a setup is compared on a real ranking, and how often each prompt broke
  the contract is reported beside the results.
- ``draw`` numbers independent repeats, which measure how much the model varies. Draw 0 is
  the experiment's answer.

:func:`buy` is the only paid code. It needs a cap and a name (``policy.SpendPolicy``),
reserves each request's worst case first, and keeps a ledger that survives a crash.
"""

from __future__ import annotations

import asyncio
import contextlib
import dataclasses
import fcntl
import json
import time
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest import mock

from app.rag.steps.llm_rerank.base import ScoreResult
from app.rag.steps.types import RankedChunk

from theoeval.artifacts import ArtifactError, atomic_write_text, default_home
from theoeval.final_selection import EXPERIMENT
from theoeval.final_selection.freeze import Frozen, experiment_dir
from theoeval.final_selection.prompts import PROMPTS, using
from theoeval.hashing import sha256
from theoeval.policy import BudgetExhausted, PolicyRefused, SpendPolicy

MAX_TRIES = 3
FORMAT = 1


class AnswerInvalid(RuntimeError):
    """The saved text breaks production's answer contract."""


@dataclass(frozen=True)
class Answer:
    case_id: str
    prompt: str
    draw: int
    try_no: int
    frozen: str          # the frozen input's digest
    system_sha256: str
    user_sha256: str
    model: str
    effort: str
    max_tokens: int
    text: str
    input_tokens: int
    output_tokens: int
    seconds: float
    cost_usd: str        # from the tokens the provider reported
    at: str
    problem: str | None = None  # why production's contract refuses it
    format: int = FORMAT

    @property
    def valid(self) -> bool:
        return self.problem is None


@dataclass(frozen=True)
class Request:
    """What the model is sent for one frozen question and prompt, exactly as production
    builds it from cards in this order."""

    system: str
    user: str
    schema: dict[str, Any]
    max_tokens: int
    model: str
    effort: str


class _Provider:
    """Production's Luna provider, with its one call handed to ``answer``."""

    name = "luna"

    def __init__(self, answer: Any) -> None:
        from app.rag.steps.llm_rerank.openai_provider import PROVIDER

        self.model_id, self.reasoning_effort = PROVIDER.model_id, PROVIDER.reasoning_effort
        self.answer = answer

    def is_ready(self) -> bool:
        return True

    async def score(self, system: str, user: str, max_tokens: int, output_schema: dict[str, Any] | None = None) -> Any:
        return await self.answer(Request(system, user, output_schema or {}, max_tokens, self.model_id, self.reasoning_effort))


@contextlib.contextmanager
def _saved_order(frozen: Frozen) -> Iterator[None]:
    """Make production's shuffle of the cards land on the saved order."""
    from app.rag.steps.llm_rerank import listwise

    place = {pid: n for n, pid in enumerate(frozen.order)}

    def shuffle(cards: list[Any]) -> None:
        cards.sort(key=lambda c: place[c.chunk_id])

    with mock.patch.object(listwise, "random", SimpleNamespace(shuffle=shuffle)):
        yield


async def _through_production(frozen: Frozen, prompt: str, answer: Any) -> tuple[list[RankedChunk], list[dict]]:
    """Run ``listwise.rerank_pool`` with ``answer`` as the model. (ranking, what it fell back on)."""
    from app.rag.steps import degradation
    from app.rag.steps.cost_tracker import CostTracker
    from app.rag.steps.llm_rerank import listwise

    degradation.begin_degradation_accounting(degradation.DegradationPolicy.ALLOW)
    # Its log lines warn about a live search; here the caller reads what happened instead.
    with using(prompt), _saved_order(frozen), mock.patch.object(listwise.logger, "disabled", True):
        ranked = await listwise.rerank_pool(frozen.pool_chunks(), frozen.question, CostTracker(), _Provider(answer))
    return ranked, degradation.event_dicts()


async def request_for(frozen: Frozen, prompt: str) -> Request:
    """The request production would send, without sending it."""
    seen: list[Request] = []

    async def note(r: Request) -> ScoreResult:
        seen.append(r)
        return ScoreResult("", 0, 0, completion_error="not sent")

    await _through_production(frozen, prompt, note)
    return seen[0]


def _check_request(answer: Answer, frozen: Frozen, r: Request) -> None:
    wrong = [n for n, a, b in (
        ("the frozen candidates", answer.frozen, frozen.digest),
        ("the prompt", answer.system_sha256, sha256(r.system)),
        ("the cards", answer.user_sha256, sha256(r.user)),
        ("the model", answer.model, r.model),
        ("the reasoning effort", answer.effort, r.effort),
        ("the answer limit", answer.max_tokens, r.max_tokens),
    ) if a != b]
    if wrong:
        raise ArtifactError(f"{answer.case_id} {answer.prompt}: saved under different inputs: {', '.join(wrong)}")


async def ranking(frozen: Frozen, answer: Answer) -> list[RankedChunk]:
    """The ranking a saved answer gives, through production's decoding. Refuses an answer
    asked of anything but this input, and one production's contract refuses."""

    async def replay(r: Request) -> ScoreResult:
        _check_request(answer, frozen, r)
        return ScoreResult(answer.text, answer.input_tokens, answer.output_tokens)

    _check_request(answer, frozen, await request_for(frozen, answer.prompt))  # rerank_pool absorbs a refusal
    if answer.problem:
        raise AnswerInvalid(f"{frozen.case_id} {answer.prompt}: {answer.problem}")
    ranked, fell_back = await _through_production(frozen, answer.prompt, replay)
    if fell_back:
        raise AnswerInvalid(f"{frozen.case_id} {answer.prompt}: {fell_back[0].get('reason')}")
    return ranked


# --- saved answers ----------------------------------------------------------------------------


def _path(a: Answer, home: Path | None) -> Path:
    return experiment_dir(home, "answers", a.case_id) / f"{a.prompt}-d{a.draw}-t{a.try_no}.json"


def save(answer: Answer, home: Path | None = None) -> Path:
    path = _path(answer, home)
    if path.exists():
        raise ArtifactError(f"{path.name} of {answer.case_id} is already saved; answers never change")
    atomic_write_text(path, json.dumps(dataclasses.asdict(answer), indent=1, ensure_ascii=False) + "\n")
    return path


def saved(case_id: str, home: Path | None = None) -> list[Answer]:
    out = []
    for path in sorted(experiment_dir(home, "answers", case_id).glob("*.json")):
        raw = json.loads(path.read_text("utf-8"))
        if raw.get("format") != FORMAT:
            raise ArtifactError(f"{path}: answer format {raw.get('format')}; this code reads {FORMAT}")
        out.append(Answer(**raw))
    return sorted(out, key=lambda a: (a.prompt, a.draw, a.try_no))


def chosen(case_id: str, prompt: str, draw: int = 0, home: Path | None = None) -> Answer | None:
    """The first valid try, which is the one every setup uses."""
    return next((a for a in saved(case_id, home) if (a.prompt, a.draw) == (prompt, draw) and a.valid), None)


# --- buying -----------------------------------------------------------------------------------

LEDGER = "ledger.jsonl"


@dataclass(frozen=True)
class Want:
    case_id: str
    prompt: str
    draw: int = 0


def _price(model: str, input_tokens: int, output_tokens: int) -> Decimal:
    from app.rag.steps.cost_tracker import CostTracker

    t = CostTracker()
    t.record("rerank_listwise_luna", model, input_tokens=input_tokens, output_tokens=output_tokens)
    if not t.cost_eligible:
        raise PolicyRefused(f"no pinned price for {model}")
    return Decimal(str(t.total_cost()))


def worst_case(r: Request) -> Decimal:
    """One request's most: a token holds at least one byte of what is sent, and the answer
    (reasoning included) stops at the limit."""
    sent = len(r.system.encode()) + len(r.user.encode()) + len(json.dumps(r.schema).encode())
    return _price(r.model, sent + 1_000, r.max_tokens)


def expected_tokens(r: Request) -> int:
    """A plain estimate of what is sent: about 4.2 bytes a token on these passages."""
    return round((len(r.system.encode()) + len(r.user.encode())) / 4.2)


def spent(home: Path | None = None, *, experiment: str | None = None) -> Decimal:
    """Every settled request, and the worst case of any that never settled (a crash
    mid-request: the provider may have billed it)."""
    path = experiment_dir(home, experiment=experiment) / LEDGER
    rows = [json.loads(x) for x in path.read_text("utf-8").splitlines() if x.strip()] if path.exists() else []
    settled = {r["id"]: Decimal(r["usd"]) for r in rows if r["state"] == "settled"}
    held = {r["id"]: Decimal(r["usd"]) for r in rows if r["state"] == "reserved"}
    return sum((settled.get(i, h) for i, h in held.items()), Decimal(0))


def search_spent(home: Path | None = None, but: str | None = None, *, experiment: str | None = None) -> Decimal:
    """What the experiment's own paid searches cost, plus what an unfinished one still
    reserves. ``but`` leaves one run out. Its runs are the paid ones named ``exp006...``,
    or after ``experiment``."""
    total = Decimal(0)
    root = (home or default_home()) / "runs"
    for path in sorted(root.glob(f"{experiment or EXPERIMENT}*")) if root.exists() else []:
        manifest = path / "manifest.json"
        if path.name == but or not manifest.exists() or json.loads(manifest.read_text("utf-8"))["mode"] != "paid":
            continue
        cost: dict[str, Decimal] = {}
        for name in ("attempts.jsonl", "held_attempts.jsonl"):
            latest: dict[str, Decimal] = {}  # an attempt is written when it starts and again when it settles
            for line in (path / name).read_text("utf-8").splitlines() if (path / name).exists() else []:
                a = json.loads(line)
                a = a.get("attempt", a)
                latest[a["attempt_id"]] = Decimal(str(a["spend_usd"] or 0)) + Decimal(str(a["reserved_usd"] or 0))
            for k, v in latest.items():
                cost[k] = max(v, cost.get(k, Decimal(0)))
        total += sum(cost.values(), Decimal(0))
    return total


@contextlib.contextmanager
def spending(home: Path | None = None) -> Iterator[None]:
    """One paid command at a time: two would each see the whole cap as free."""
    folder = experiment_dir(home)
    folder.mkdir(parents=True, exist_ok=True)
    with open(folder / "spending.lock", "w", encoding="utf-8") as f:
        try:
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise PolicyRefused("another paid command of this experiment is running; wait for it to end") from None
        yield


def _log(home: Path | None, **row: Any) -> None:
    path = experiment_dir(home) / LEDGER
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps({"at": datetime.now(UTC).isoformat(), **row}) + "\n")
        f.flush()


def missing(wants: Iterable[Want], home: Path | None = None) -> list[Want]:
    """The wants with no valid answer and tries left."""
    out = []
    for w in wants:
        tries = [a for a in saved(w.case_id, home) if (a.prompt, a.draw) == (w.prompt, w.draw)]
        if not any(a.valid for a in tries) and len(tries) < MAX_TRIES:
            out.append(w)
    return out


async def buy(wants: Sequence[Want], frozen: dict[str, Frozen], *, cap_usd: Decimal, authorized_by: str,
              send: Any, home: Path | None = None, concurrency: int = 2) -> dict[str, Any]:
    """Ask the model for every want still missing. ``send`` takes a :class:`Request` and
    returns production's ``ScoreResult``; it must not retry by itself, so that one
    reservation covers one request. ``cap_usd`` covers the whole experiment: every answer in
    the ledger and every paid search, earlier sessions included. Stops, keeping what it has,
    when the cap cannot cover the next one."""
    with spending(home):
        return await _buy(wants, frozen, cap_usd=cap_usd, authorized_by=authorized_by, send=send, home=home,
                          concurrency=concurrency)


async def _buy(wants: Sequence[Want], frozen: dict[str, Frozen], *, cap_usd: Decimal, authorized_by: str,
               send: Any, home: Path | None, concurrency: int) -> dict[str, Any]:
    policy = SpendPolicy("paid", cap_usd, authorized_by)
    policy._spent = spent(home) + search_spent(home)
    if bad := {w.prompt for w in wants} - set(PROMPTS):
        raise PolicyRefused(f"unknown prompts {sorted(bad)}")
    gate, stop = asyncio.Semaphore(concurrency), asyncio.Event()
    done: list[Answer] = []
    failures: list[str] = []

    async def one(w: Want) -> None:
        async with gate:
            while not stop.is_set() and missing([w], home):
                f = frozen[w.case_id]
                r = await request_for(f, w.prompt)
                try_no = 1 + sum(1 for a in saved(w.case_id, home) if (a.prompt, a.draw) == (w.prompt, w.draw))
                try:
                    held = policy.reserve(worst_case(r))
                except BudgetExhausted as exc:
                    failures.append(str(exc))
                    stop.set()
                    return
                key = f"{w.case_id}:{w.prompt}:d{w.draw}:t{try_no}:{time.time_ns()}"
                _log(home, id=key, state="reserved", usd=str(held))
                t0 = time.perf_counter()
                try:
                    got = await send(r)
                except Exception as exc:  # noqa: BLE001 - whether it was billed is unknown: keep the worst case
                    policy.settle(held, held)
                    _log(home, id=key, state="settled", usd=str(held), known=False)
                    failures.append(f"{w.case_id} {w.prompt}: {type(exc).__name__}")
                    if len(failures) >= 3:
                        stop.set()
                    return
                seconds = time.perf_counter() - t0
                known = bool(got.input_tokens)
                cost = _price(r.model, got.input_tokens, got.output_tokens) if known else held
                _log(home, id=key, state="settled", usd=str(cost), known=known)
                answer = Answer(
                    case_id=w.case_id, prompt=w.prompt, draw=w.draw, try_no=try_no, frozen=f.digest,
                    system_sha256=sha256(r.system), user_sha256=sha256(r.user), model=r.model, effort=r.effort,
                    max_tokens=r.max_tokens, text=got.text, input_tokens=got.input_tokens,
                    output_tokens=got.output_tokens, seconds=round(seconds, 3), cost_usd=str(cost),
                    at=datetime.now(UTC).isoformat(), problem=got.completion_error)
                if answer.valid:
                    try:
                        await ranking(f, answer)
                    except AnswerInvalid as exc:
                        answer = dataclasses.replace(answer, problem=str(exc).split(": ", 1)[-1])
                save(answer, home)
                done.append(answer)
                try:
                    policy.settle(held, cost)
                except BudgetExhausted as exc:  # the bound was wrong; the money is spent and recorded
                    failures.append(str(exc))
                    stop.set()

    await asyncio.gather(*(one(w) for w in missing(wants, home)))
    return {"asked": len(done), "valid": sum(a.valid for a in done), "failures": failures,
            "spent_usd": str(spent(home) + search_spent(home)), "still_missing": len(missing(wants, home)), "stopped": stop.is_set()}
