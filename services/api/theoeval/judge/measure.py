"""What one judging run cost the subscription, measured (Carter, 20 Dec, item 5).

Before any large calibration or citation experiment, the smallest pilots (Trials 1 and 2)
measure what judging really uses, so its cost can be weighed against Carter's own
development use of the same account. :func:`measure` reads only the run's records and
returns, in plain words:

- **time**: the judging's active time (its requests and the time between them), split into
  sessions where nothing was sent for :data:`SESSION_GAP` or more (a stop at a subscription
  limit, then a resume), and the waiting between sessions. Planning-time records
  (try 0) are left out;
- **tokens**: input, output, prompt-cache writes and reads (the prompt cache: a repeated
  prompt start the provider bills more cheaply) over this run's own requests, and how many
  requests reported no usage, including tries that died mid-call and left no record of it;
- **requests**: how many were sent, how each ended, and the **retries**: a request sent
  again because the previous try failed (invalid output, a backend error or an interrupted
  try). Waiting at a subscription limit and sending again is not a retry;
- **batching**: passages graded per request, by calibration condition (batch of 1, batch of
  25...) when the run is a calibration run, else by kind of request; a comparison shows two
  result lists, and both count;
- **reuse**: how many passages this run's searches saw were already graded, or planned, by
  another judging run of the same pool, so this run did not judge them (recorded when the run was planned,
  ``captured.REUSE``); a calibration or pilot run builds its own pool, so has none;
- **the account's usage**: the claude.ai ``/usage`` percentages (this 5-hour session and the
  week) before and after, pasted by the operator (``--before``/``--after``, ``SESSION/WEEK``)
  or from the hourly log (``--usage-log``, lines ``time,acct,session_pct,week_pct``). They
  are account-wide: anything else on the account between them counts too.

Nothing here calls anything. ``python -m theoeval.judge measure --run R`` prints the report
and writes it to ``derived/judge_measure.json`` (recomputable), keeping readings an earlier
call recorded when this one gives none.
"""
from __future__ import annotations

import csv
import json
from collections import Counter
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta
from pathlib import Path
from statistics import median
from typing import Any

from theoeval.artifacts import RunDir, atomic_write_text
from theoeval.judge.jobs import COUNTS_AS_TRY, TERMINAL, JobEvent, JudgeJob
from theoeval.records import ProviderSpan

SESSION_GAP = timedelta(minutes=10)
OUT = "derived/judge_measure.json"
_TOKENS = (("input_tokens", "input"), ("output_tokens", "output"),
           ("cache_creation_input_tokens", "prompt-cache writes"), ("cache_read_input_tokens", "prompt-cache reads"))
_OUTCOME_WORDS = {"valid": "graded", "uncertain": "unsure", "abstained": "declined", "invalid": "invalid output",
                  "error": "backend error", "limit": "stopped at a subscription limit", "refused": "refused",
                  "interrupted": "interrupted", "unjudgeable": "too large to judge"}


@dataclass(frozen=True)
class UsageReading:
    """One `/usage` reading of an account: percent of this 5-hour session and of the week."""

    session_pct: float
    week_pct: float
    at: str | None = None
    source: str = "pasted by the operator"

    @classmethod
    def parse(cls, text: str) -> UsageReading:
        """``SESSION/WEEK``, e.g. ``12/30``, as the operator reads them off ``/usage``."""
        try:
            s, w = (float(x.strip().rstrip("%")) for x in text.split("/"))
        except ValueError as e:
            raise ValueError(f"a usage reading is SESSION/WEEK in percent, e.g. 12/30; got {text!r}") from e
        return cls(s, w)


def _aware(t: datetime) -> datetime:
    return t if t.tzinfo is not None else t.astimezone()  # a time without a zone is local


def readings_from_log(path: Path, account: str, start: datetime, end: datetime) -> tuple[UsageReading | None,
                                                                                         UsageReading | None]:
    """The last reading at or before ``start`` and the first at or after ``end``, for
    ``account`` (``a`` or ``b``), from the hourly log. A reading of ``?`` is skipped."""
    before = after = None
    start, end = _aware(start), _aware(end)
    with open(path, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            if row.get("acct") != account:
                continue
            try:
                at = _aware(datetime.fromisoformat(row["time"]))
                reading = UsageReading(float(row["session_pct"]), float(row["week_pct"]), row["time"],
                                       f"hourly log {path.name}")
            except (KeyError, ValueError, TypeError):
                continue
            if at <= start:
                before = reading
            elif at >= end and after is None:
                after = reading
    return before, after


def _reuse(run: RunDir, jobs: dict[str, JudgeJob], done: set[str]) -> dict[str, Any]:
    from theoeval.judge.captured import PLAN, REUSE

    here = {(j.case_id, it.subject_hash) for jid, j in jobs.items() if jid in done and j.task == "passage"
            and j.context_variant in (None, "raw") for it in j.items}
    out: dict[str, Any] = {"judged_here": len(here)}
    path = run.path / REUSE
    if path.exists():
        rec = json.loads(path.read_text("utf-8"))
        return {**out, "pool": f"{rec['pool']} v{rec['version']}", "seen": rec["needed"], "reused": rec["reused"]}
    if (run.path / PLAN).exists():  # planned from captured searches, before reuse was recorded
        return {**out, "reused": None, "why": "not recorded: the run was planned before reuse was recorded"}
    # A calibration or pilot run builds its own pool: nothing was graded before it.
    return {**out, "reused": None, "why": "this run built its own pool, so nothing was graded before it"}


def _conditions(run: RunDir) -> dict[str, str]:
    from theoeval.calibration.plan import PLAN_FILE

    path = run.path / PLAN_FILE
    return json.loads(path.read_text("utf-8")).get("conditions", {}) if path.exists() else {}


def measure(run: RunDir, *, before: UsageReading | None = None, after: UsageReading | None = None,
            account: str | None = None) -> dict[str, Any]:
    """The report; computes only (see :func:`write`)."""
    jobs = {j.job_id: j for j in run.iter(JudgeJob)}
    events = sorted((e for e in run.iter(JobEvent) if e.try_no >= 1), key=lambda e: e.at)
    # Only this run's own tries: the queue names each `<job_id>#<try>`.
    spans = [s for s in run.iter(ProviderSpan) if s.stage == "judge" and s.span_id.split("#")[0] in jobs]
    sent = [e for e in events if e.state == "dispatched"]
    outcome_of = {(e.job_id, e.try_no): e.state for e in events if e.state != "dispatched"}
    outcomes = Counter(outcome_of.values())
    retries = [e for e in sent if outcome_of.get((e.job_id, e.try_no - 1)) in COUNTS_AS_TRY]
    done = {jid for (jid, _), state in outcome_of.items() if state in TERMINAL}

    # Sessions: runs of activity with no gap of SESSION_GAP or more.
    sessions: list[list[datetime]] = []
    for e in events:
        if sessions and e.at - sessions[-1][1] < SESSION_GAP:
            sessions[-1][1] = e.at
        else:
            sessions.append([e.at, e.at])
    active = sum(((b - a).total_seconds() for a, b in sessions), 0.0)
    span_all = (events[-1].at - events[0].at).total_seconds() if events else 0.0

    durations = [(s.end_ns - s.start_ns) / 1e9 for s in spans]
    tokens = {label: int(sum(s.usage.get(key, 0) for s in spans)) for key, label in _TOKENS}
    # A try that died mid-call left no span; one closed as unjudgeable at dispatch sent nothing.
    closed = sum(1 for e in sent if outcome_of.get((e.job_id, e.try_no)) == "unjudgeable"
                 and f"{e.job_id}#{e.try_no}" not in {s.span_id for s in spans})
    no_usage = sum(1 for s in spans if not s.usage_known) + max(len(sent) - len(spans) - closed, 0)

    conditions = _conditions(run)
    groups: dict[str, dict[str, Any]] = {}
    for e in sent:
        job = jobs.get(e.job_id)
        if job is None:
            continue
        key = conditions.get(job.job_id, job.task)
        g = groups.setdefault(key, {"task": job.task, "requests": 0, "passages": 0})
        g["requests"] += 1
        g["passages"] += len(job.items) + len(job.items_b)
    passage_req = sum(g["requests"] for g in groups.values() if g["task"] == "passage")
    passage_n = sum(g["passages"] for g in groups.values() if g["task"] == "passage")

    return {
        "run": run.path.name, **_account(run, account),
        "time": {
            "started": events[0].at.isoformat() if events else None,
            "ended": events[-1].at.isoformat() if events else None,
            "active_s": round(active, 1), "sessions": len(sessions),
            "waiting_s": round(span_all - active, 1),
            "request_time_s": round(sum(durations), 1),
            "median_request_s": round(median(durations), 1) if durations else None,
        },
        "tokens": {**tokens, "requests_without_usage": no_usage},
        "requests": {
            "sent": len(sent), "jobs": len(jobs), "jobs_sent": len({e.job_id for e in sent}),
            "retries": len(retries), "outcomes": dict(sorted(outcomes.items())),
            "failed_tries": sum(outcomes[s] for s in COUNTS_AS_TRY),
            "interrupted": outcomes.get("interrupted", 0), "limits": outcomes.get("limit", 0),
        },
        "batching": {
            "passages_per_request": round(passage_n / passage_req, 2) if passage_req else None,
            "groups": {k: {"task": g["task"], "requests": g["requests"],
                           "passages_per_request": round(g["passages"] / g["requests"], 2)}
                       for k, g in sorted(groups.items())},
            "by": "calibration condition" if conditions else "kind of request",
        },
        "reuse": _reuse(run, jobs, done),
        "usage": _usage(before, after),
    }


def write(run: RunDir, report: dict[str, Any]) -> Path:
    """Write the report to ``derived/``. Readings an earlier call recorded are kept when
    this report has none (looking again never loses what the operator pasted)."""
    path = run.path / OUT
    if report["usage"]["before"] is None and report["usage"]["after"] is None and path.exists():
        try:
            report = {**report, "usage": json.loads(path.read_text("utf-8"))["usage"]}
        except (OSError, ValueError, KeyError):
            pass
    path.parent.mkdir(parents=True, exist_ok=True)
    atomic_write_text(path, json.dumps(report, indent=2, sort_keys=True) + "\n")
    return path


def _usage(before: UsageReading | None, after: UsageReading | None) -> dict[str, Any]:
    out: dict[str, Any] = {"before": asdict(before) if before else None, "after": asdict(after) if after else None}
    if before and after:
        out["session_points"] = round(after.session_pct - before.session_pct, 1)
        out["week_points"] = round(after.week_pct - before.week_pct, 1)
    return out


def _group_words(name: str, task: str) -> str:
    """A batching group in plain words: a calibration condition (``passage:b25``,
    ``preference:ba``...) or a kind of request."""
    kind, _, cond = name.partition(":")
    if kind == "passage":
        return f"passages judged in batches of {cond[1:]}" if cond.startswith("b") else "passages"
    if kind == "preference":
        return "comparisons (two result lists side by side" + (", sides swapped)" if cond == "ba" else ")")
    if kind == "set":
        return "result lists" + (f" ({cond})" if cond else "")
    return name if task == name else f"{name} ({task})"


def _signed(x: float) -> str:
    return f"{x:+g}"


def render(r: dict[str, Any]) -> str:
    """The report in plain words, one figure a line."""
    t, k, q, b, u, re = r["time"], r["tokens"], r["requests"], r["batching"], r["usage"], r["reuse"]
    who = r.get("account_named") or {}
    named = ", ".join(x for x in (who.get("email"), who.get("config_dir")) if x)
    lines = [f"What judging run {r['run']} used" + (f" on account {r['account']}" if r["account"] else "")
             + ((f" (the preflight checked {who['preflight_account'] or 'another folder'}: {named})"
                 if who.get("differs") else f" ({named}, as the preflight checked it)") if named else "")
             + ", to weigh against other use of the same subscription:"]
    if who.get("differs"):
        lines.append(f"- Note: --account {r['account']} is not the account the preflight checked "
                     f"({who['preflight_account'] or 'neither a nor b'}); the usage readings may be another account's.")
    if not q["sent"]:
        lines.append("- Nothing has been sent yet: no time, tokens or requests to report.")
    else:
        waiting = (f"; {t['sessions']} sessions, {t['waiting_s']:g} s waiting between them (a stop at a limit, "
                   "then a resume)" if t["sessions"] > 1 else "")
        lines.append(f"- Time: {t['active_s']:g} s judging{waiting}. The requests themselves took "
                     f"{t['request_time_s']:g} s (about {t['median_request_s']:g} s each).")
        lines.append(f"- Tokens: {k['input']:,} in, {k['output']:,} out; {k['prompt-cache writes']:,} written to and "
                     f"{k['prompt-cache reads']:,} read from the prompt cache (a repeated prompt start, billed "
                     "cheaper)" + (f". {k['requests_without_usage']} request(s) reported no usage, so the totals "
                                   "leave them out" if k["requests_without_usage"] else "") + ".")
        ended = ", ".join(f"{n} {_OUTCOME_WORDS.get(s, s)}" for s, n in q["outcomes"].items()) or "none ended yet"
        lines.append(f"- Requests: {q['sent']} sent for {q['jobs_sent']} of {q['jobs']} planned jobs ({ended}). "
                     f"Retries after a failed try: {q['retries']}"
                     + (f". Requests stopped at a subscription limit and sent again later: {q['limits']} (waiting, "
                        "not a retry)" if q["limits"] else "") + ".")
        per = ", ".join(
            f"{_group_words(name, g['task'])}: {g['requests']} request{'s' if g['requests'] != 1 else ''}, "
            f"{g['passages_per_request']:g} passage{'s' if g['passages_per_request'] != 1 else ''} each"
            for name, g in b["groups"].items())
        lines.append(f"- Batching, by {b['by']}: {per}.")
    if re.get("reused") is None:
        lines.append(f"- Reuse: none ({re['why']}); {re['judged_here']} passages graded here.")
    else:
        lines.append(f"- Reuse: {re['reused']} of the {re['seen']} passages this run's searches saw were already "
                     f"graded, or planned, by another judging run of the pool {re['pool']} (the shared set of "
                     f"graded passages), so this run did not judge them; {re['judged_here']} graded here.")
    if "week_points" in u:
        bf, af = u["before"], u["after"]
        line = (f"- Account usage: this 5-hour session {bf['session_pct']:g}% -> {af['session_pct']:g}% "
                f"({_signed(u['session_points'])} points), the week {bf['week_pct']:g}% -> {af['week_pct']:g}% "
                f"({_signed(u['week_points'])} points). These are account-wide: other work on the account "
                "between the readings counts too.")
        if u["session_points"] < 0 or u["week_points"] < 0:
            line += (" A figure went down, so the 5-hour session or the week reset between the readings: that "
                     "figure says nothing about this run.")
        lines.append(line)
    elif u["before"] or u["after"]:
        missing = "after" if u["before"] else "before"
        lines.append(f"- Account usage: no reading from {missing} the run (from the hourly log, the next reading "
                     "may not be in yet); give it with --" + missing + " SESSION/WEEK.")
    else:
        lines.append("- Account usage: not measured. Type /usage on the account just before and just after the "
                     "judging and pass --before and --after as SESSION/WEEK percent (or --usage-log with --account).")
    return "\n".join(lines)


def _preflight(run: RunDir) -> dict[str, Any]:
    path = run.path / "judge_preflight.json"
    try:
        data = json.loads(path.read_text("utf-8")) if path.exists() else {}
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _account(run: RunDir, given: str | None) -> dict[str, Any]:
    """The account the report names: ``given`` (``--account``) or the one the preflight
    checked (its ``config_dir``: ``.claude-a`` is ``a``), with its config directory. A
    report written before emails were left out still holds one: it is shown masked."""
    from theoeval.judgeview import _masked

    pre = _preflight(run)
    checked = account_of(run)
    email, cfg = pre.get("account_email"), pre.get("config_dir")
    def named_cfg(c: object) -> bool:
        return isinstance(c, str) and bool(c)

    named = {"email": _masked(email) if isinstance(email, str) and email else None,
             "config_dir": cfg if isinstance(cfg, str) and cfg else None,
             # Only a preflight that recorded its folder can disagree with --account.
             "preflight_account": checked, "differs": bool(given and named_cfg(cfg) and given != checked)}
    return {"account": given or checked, "account_named": named}


def account_of(run: RunDir) -> str | None:
    """``a`` or ``b`` from the preflight report's config directory (``PreflightReport.config_dir``,
    recorded once the preflight names the account), when it names one."""
    cfg = _preflight(run).get("config_dir")
    if not isinstance(cfg, str) or not cfg:
        return None
    return {".claude-a": "a", ".claude-b": "b"}.get(Path(cfg).name)  # Carter's two accounts only
