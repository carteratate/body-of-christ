"""What one judging run cost the subscription, measured (Carter, 20 Dec, item 5).

Before any large calibration or citation experiment, the smallest pilots (Trials 1 and 2)
measure what judging really uses, so its cost can be weighed against Carter's own
development use of the same account. ``measure(run)`` reads only the run's records and
returns, in plain words:

- **time**: from the first request sent to the last outcome recorded (wall clock), and the
  time the requests themselves took;
- **tokens**: input, output, prompt-cache writes and reads, summed over every request, and
  how many requests reported no usage;
- **requests**: how many were sent, how each ended, and the retries (a job sent more than
  once: invalid output, a backend error or an interrupted try; a subscription limit is not
  a retry, the job just waits);
- **batching**: passages graded per request, for passage requests, and the result lists
  and comparisons, which are one per request;
- **reuse**: passages this run's questions needed that it did not judge itself, because an
  earlier judging run of the same pool had graded them (``captured.prepare_captured_run``
  leaves those out);
- **the account's usage**: the claude.ai `/usage` percentages (this 5-hour session and the
  week) before and after, from the hourly log (``--usage-log``, lines
  ``time,acct,session_pct,week_pct``) or as the operator pasted them (``--before`` and
  ``--after``, ``SESSION/WEEK``). They are account-wide: whatever else ran on the account in
  that time is in them too, so the report says what else may have counted.

Nothing here calls anything; ``python -m theoeval.judge measure --run R`` prints the report
and writes ``judge_measure.json`` beside the run's records.
"""
from __future__ import annotations

import csv
from collections import Counter
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path
from statistics import median
from typing import Any

from theoeval.artifacts import RunDir, atomic_write_text
from theoeval.judge.jobs import COUNTS_AS_TRY, JobEvent, JudgeJob
from theoeval.records import ProviderSpan

_TOKENS = (("input_tokens", "input"), ("output_tokens", "output"),
           ("cache_creation_input_tokens", "prompt-cache writes"), ("cache_read_input_tokens", "prompt-cache reads"))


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


def readings_from_log(path: Path, account: str, start: datetime, end: datetime) -> tuple[UsageReading | None,
                                                                                         UsageReading | None]:
    """The last reading at or before ``start`` and the first at or after ``end``, for
    ``account`` (``a`` or ``b``), from the hourly log. A reading of ``?`` is skipped."""
    before = after = None
    with open(path, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            if row.get("acct") != account:
                continue
            try:
                at = datetime.fromisoformat(row["time"])
                reading = UsageReading(float(row["session_pct"]), float(row["week_pct"]), row["time"],
                                       f"hourly log {path.name}")
            except (KeyError, ValueError):
                continue
            if at <= start:
                before = reading
            elif at >= end and after is None:
                after = reading
    return before, after


def _pool_reuse(run: RunDir, jobs: list[JudgeJob]) -> dict[str, Any]:
    from theoeval.judge.pools import PoolStore

    names = {(j.pool_name, j.pool_version) for j in jobs if j.pool_name and j.pool_version}
    if len(names) != 1:
        return {"needed": None, "judged_here": None, "reused": None,
                "note": "no single judgment pool names this run's jobs, so reuse cannot be counted"}
    (name, version), = names
    assert name is not None and version is not None
    try:
        pool = PoolStore(run.path.parent.parent).read(name, version)
    except Exception as e:  # noqa: BLE001 - a missing pool only means this figure is unknown
        return {"needed": None, "judged_here": None, "reused": None,
                "note": f"pool {name} v{version} could not be read ({type(e).__name__})"}
    cases = {j.case_id for j in jobs}
    needed = {(e.case_id, e.subject_hash) for e in pool.entries if e.case_id in cases}
    here = {(j.case_id, it.subject_hash) for j in jobs if j.task == "passage"
            and j.context_variant in (None, "raw") for it in j.items}
    reused = needed - here
    return {"pool": f"{name} v{version}", "needed": len(needed), "judged_here": len(needed & here),
            "reused": len(reused),
            "note": "passages these questions needed that an earlier judging run of the pool had already graded"}


def measure(run: RunDir, *, before: UsageReading | None = None, after: UsageReading | None = None,
            account: str | None = None) -> dict[str, Any]:
    jobs = {j.job_id: j for j in run.iter(JudgeJob)}
    events = sorted(run.iter(JobEvent), key=lambda e: e.at)
    # Only this run's own tries: the queue names each `<job_id>#<try>` (a run folder can
    # hold other judge spans, a sample's synthetic ones for one).
    spans = [s for s in run.iter(ProviderSpan) if s.stage == "judge" and s.span_id.split("#")[0] in jobs]
    sent = [e for e in events if e.state == "dispatched"]
    outcomes = Counter(e.state for e in events if e.state != "dispatched")
    tries = Counter(e.job_id for e in sent)

    start = sent[0].at if sent else None
    end = events[-1].at if events else None
    durations = [(s.end_ns - s.start_ns) / 1e9 for s in spans]
    tokens = {label: int(sum(s.usage.get(key, 0) for s in spans)) for key, label in _TOKENS}
    no_usage = sum(1 for s in spans if not s.usage_known)

    by_task: dict[str, dict[str, float]] = {}
    for e in sent:
        job = jobs.get(e.job_id)
        if job is None:
            continue
        t = by_task.setdefault(job.task, {"requests": 0, "items": 0})
        t["requests"] += 1
        t["items"] += len(job.items)
    passages = by_task.get("passage")

    report: dict[str, Any] = {
        "run": run.path.name,
        "account": account,
        "time": {
            "started": start.isoformat() if start else None,
            "ended": end.isoformat() if end else None,
            "elapsed_s": round((end - start).total_seconds(), 1) if start and end else None,
            "request_time_s": round(sum(durations), 1),
            "median_request_s": round(median(durations), 1) if durations else None,
        },
        "tokens": {**tokens, "requests_without_usage": no_usage},
        "requests": {
            "sent": len(sent),
            "jobs": len(jobs),
            "jobs_sent": len(tries),
            "retries": sum(n - 1 for n in tries.values()),
            "jobs_retried": sum(1 for n in tries.values() if n > 1),
            "outcomes": dict(sorted(outcomes.items())),
            "failed_tries": sum(outcomes[s] for s in COUNTS_AS_TRY),
            "limits": outcomes.get("limit", 0),
        },
        "batching": {
            "passages_per_request": round(passages["items"] / passages["requests"], 2)
            if passages and passages["requests"] else None,
            "by_task": {task: {"requests": int(v["requests"]),
                               "items_per_request": round(v["items"] / v["requests"], 2)}
                        for task, v in sorted(by_task.items())},
        },
        "reuse": _pool_reuse(run, list(jobs.values())),
        "usage": _usage(before, after),
    }
    atomic_write_text(run.path / "judge_measure.json", _json(report))
    return report


def _usage(before: UsageReading | None, after: UsageReading | None) -> dict[str, Any]:
    out: dict[str, Any] = {"before": asdict(before) if before else None, "after": asdict(after) if after else None}
    if before and after:
        out["session_points"] = round(after.session_pct - before.session_pct, 1)
        out["week_points"] = round(after.week_pct - before.week_pct, 1)
        out["note"] = ("account-wide readings: anything else on this account between them counts too, and a "
                       "5-hour session that reset in between makes the session figure meaningless")
    else:
        out["note"] = ("no before-and-after readings: pass --usage-log with --account, or --before and "
                       "--after as read off /usage (SESSION/WEEK)")
    return out


def _json(value: Any) -> str:
    import json

    return json.dumps(value, indent=2, sort_keys=True) + "\n"


def render(r: dict[str, Any]) -> str:
    """The report in plain words, one figure a line."""
    t, k, q, b, u, re = r["time"], r["tokens"], r["requests"], r["batching"], r["usage"], r["reuse"]
    lines = [f"Judging run {r['run']}" + (f" on account {r['account']}" if r["account"] else "")]
    lines.append(f"- Time: {t['elapsed_s']} s from the first request to the last outcome; the requests "
                 f"themselves took {t['request_time_s']} s (median {t['median_request_s']} s each).")
    lines.append(f"- Tokens: {k['input']:,} in, {k['output']:,} out, {k['prompt-cache writes']:,} written to and "
                 f"{k['prompt-cache reads']:,} read from the prompt cache"
                 + (f"; {k['requests_without_usage']} request(s) reported no usage" if k["requests_without_usage"]
                    else "") + ".")
    lines.append(f"- Requests: {q['sent']} sent for {q['jobs_sent']} of {q['jobs']} jobs; {q['retries']} were "
                 f"retries ({q['jobs_retried']} job(s) sent more than once); outcomes {q['outcomes'] or 'none'}"
                 + (f"; {q['limits']} hit a subscription limit and waited" if q["limits"] else "") + ".")
    per = b["passages_per_request"]
    lines.append("- Batching: " + (f"{per} passages graded per passage request" if per is not None
                                   else "no passage requests") + "; "
                 + ", ".join(f"{task} {v['requests']} request(s), {v['items_per_request']} item(s) each"
                             for task, v in b["by_task"].items()) + ".")
    if re.get("reused") is None:
        lines.append(f"- Reuse: unknown ({re['note']}).")
    else:
        lines.append(f"- Reuse: {re['reused']} of {re['needed']} passages these questions needed were already "
                     f"graded by an earlier judging run of {re['pool']}, so not judged again; "
                     f"{re['judged_here']} judged here.")
    if "week_points" in u:
        lines.append(f"- Account usage: session {u['before']['session_pct']:g}% -> {u['after']['session_pct']:g}% "
                     f"(+{u['session_points']:g} points), week {u['before']['week_pct']:g}% -> "
                     f"{u['after']['week_pct']:g}% (+{u['week_points']:g} points). {u['note'].capitalize()}.")
    else:
        lines.append(f"- Account usage: not measured ({u['note']}).")
    return "\n".join(lines)


def account_of(run: RunDir) -> str | None:
    """``a`` or ``b`` from the preflight report's config directory, when it names one."""
    import json

    path = run.path / "judge_preflight.json"
    if not path.exists():
        return None
    try:
        cfg = json.loads(path.read_text("utf-8")).get("config_dir") or ""
    except (OSError, ValueError):
        return None
    name = Path(cfg).name
    return name.removeprefix(".claude-") if name.startswith(".claude-") else None
