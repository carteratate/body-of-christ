"""Judging, as the dashboard shows it: the judge queue, the versioned pools and the
calibration report, read from local artifacts only.

Nothing here writes, starts a process or touches the network. It reads:

- a run's ``judge_jobs.jsonl`` and ``judge_events.jsonl`` (step 2C), with
  ``judge_preflight.json`` and, when the queue has written it, ``judge_queue.json`` (the
  last session's report and limits);
- ``$THEOEVAL_HOME/pools/<name>/v<k>.json``, every version of every pool;
- the run's ``derived/calibration_agreement.json`` and ``forecast.md`` (step 4a).

The calibration report is read as JSON with the keys agreed with the calibration lane; it
never imports ``theoeval.calibration``, so that module can change while the file keeps its
keys. Unknown keys are passed through and named; missing ones are absent, not zero.

What cannot be read is said: without ``judge_queue.json`` the retry cap is unknown, so
"exhausted" is an estimate at the queue's default cap and is labelled as one.
"""

from __future__ import annotations

import json
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from theoeval.artifacts import ArtifactError, RunDir
from theoeval.judge.jobs import COUNTS_AS_TRY, TERMINAL
from theoeval.judge.pools import Graded, Pool, PoolGrades, PoolStore
from theoeval.judge.queue import JobBook, Limits
from theoeval.judge.rubrics import RUBRICS
from theoeval.records import Judgment

JUDGEVIEW_VERSION = "judgeview-v1"
DONE = frozenset({"valid", "uncertain", "abstained"})
MAX_LISTED = 200
FORECAST_MAX_CHARS = 20_000
# The keys of the calibration report this view knows (feat/eval-calibration, AgreementReport).
AGREEMENT_KEYS = (
    "version", "run_id", "validity", "passage_repeat", "passage_vs_single", "histograms", "spread", "set_repeat",
    "set_order", "preference_repeat", "side_reversals", "side_pairs", "preference_counts", "reversal_rate",
)


def _fig(value: Any, key: str, *, scope: str, numerator: Any = None, denominator: Any = None,
         exclusions: list[str] | None = None, contributing: list[str] | None = None) -> dict[str, Any]:
    ids = list(dict.fromkeys(contributing or []))
    return {"value": value, "key": key, "numerator": numerator, "denominator": denominator, "scope": scope,
            "version": JUDGEVIEW_VERSION, "exclusions": exclusions or [], "contributing": ids[:MAX_LISTED],
            "n_contributing": len(ids), "unit": None}


def _json(path: Path) -> tuple[dict[str, Any] | None, str | None]:
    """A JSON object from ``path``: (data, None), (None, None) when absent, or (None, why)."""
    if not path.exists():
        return None, None
    try:
        data = json.loads(path.read_text("utf-8"))
    except (OSError, ValueError) as e:
        return None, f"{path.name} could not be read ({type(e).__name__})"
    if not isinstance(data, dict):
        return None, f"{path.name} is not a JSON object"
    return data, None


# --- The queue ------------------------------------------------------------------------


def _streak(states: list[str], of: str) -> int:
    best = cur = 0
    for s in states:
        cur = cur + 1 if s == of else 0
        best = max(best, cur)
    return best


def queue_state(run: RunDir, book: JobBook) -> dict[str, Any]:
    session, session_error = _json(run.path / "judge_queue.json")
    limits = (session or {}).get("limits") or {}
    max_tries = limits.get("max_tries")
    cap_known = isinstance(max_tries, int) and max_tries >= 1
    cap = max_tries if cap_known else Limits().max_tries

    jobs = []
    states: Counter[str] = Counter()
    failed_tries: Counter[str] = Counter()
    limit_hits, refusals = [], []
    tokens = unknown_usage = dispatched = 0
    timeline: list[tuple[Any, str]] = []
    for job_id, job in book.jobs.items():
        evs = book.events.get(job_id, [])
        state = book.state(job_id)
        tries = book.tries(job_id)
        for e in evs:
            timeline.append((e.at, e.state))
            if e.state == "dispatched":
                dispatched += 1
                continue
            if e.state in COUNTS_AS_TRY:
                failed_tries[e.state] += 1
            if e.state == "limit":
                limit_hits.append({"job_id": job_id, "at": e.at.isoformat(), "detail": e.detail})
            if e.state == "refused":
                refusals.append({"job_id": job_id, "at": e.at.isoformat(), "detail": e.detail})
            if e.try_no >= 1:
                tokens += e.used_tokens if e.used_tokens is not None else e.reserved_tokens
                unknown_usage += e.used_tokens is None and e.reserved_tokens > 0
        if state in TERMINAL:
            group = "done" if state in DONE else "unjudgeable"
        elif tries >= cap:
            group = "exhausted"
        elif state == "dispatched":
            group = "in_flight"  # dispatched with no outcome: still running, or a crash the next session closes
        else:
            group = "left"
        states[group] += 1
        last = evs[-1] if evs else None
        jobs.append({
            "job_id": job_id, "task": job.task, "case_id": job.case_id, "variant": job.context_variant,
            "repetition": job.repetition, "items": len(job.items) + len(job.items_b), "est_tokens": job.est_tokens,
            "state": state, "group": group, "tries": tries,
            "last_at": last.at.isoformat() if last else None,
            "detail": (last.detail if last else None) or job.unjudgeable_reason,
            "pool": f"{job.pool_name}/v{job.pool_version}" if job.pool_name else None,
        })
    timeline.sort(key=lambda t: t[0])
    errors_in_row = _streak([s for _, s in timeline if s != "dispatched"], "error")
    n = len(jobs)
    ids = {g: [j["job_id"] for j in jobs if j["group"] == g] for g in ("done", "left", "exhausted", "in_flight", "unjudgeable")}
    left = [j for j in jobs if j["group"] in ("left", "in_flight")]
    cap_note = (f"retry cap {cap} from judge_queue.json" if cap_known else
                f"retry cap unknown (no judge_queue.json): exhausted is estimated at the queue's default, {cap}")
    by_task: dict[str, Counter[str]] = defaultdict(Counter)
    for j in jobs:
        by_task[j["task"]][j["group"]] += 1
    return {
        "jobs": jobs[:MAX_LISTED],
        "n_jobs": n,
        "groups": {g: states.get(g, 0) for g in ("done", "left", "in_flight", "exhausted", "unjudgeable")},
        "states": dict(Counter(j["state"] for j in jobs)),
        "by_task": {t: dict(c) for t, c in sorted(by_task.items())},
        "figures": {
            "done": _fig(len(ids["done"]) / n if n else None, "judge_done", numerator=len(ids["done"]), denominator=n,
                         scope="jobs whose last try ended valid, uncertain or abstained", contributing=ids["done"]),
            "left": _fig(len(left), "judge_left", scope="jobs still to judge: never tried, stopped by a limit, "
                         "or dispatched with no outcome", contributing=[j["job_id"] for j in left],
                         exclusions=[f"{len(ids['exhausted'])} exhausted job(s): out of tries ({cap_note})"]
                         if ids["exhausted"] else []),
            "failed_tries": _fig(sum(failed_tries.values()), "judge_failed_tries",
                                 scope="tries that count against the retry cap: invalid output, backend error, "
                                       "interrupted", numerator=dict(failed_tries)),
        },
        "left_tokens": sum(j["est_tokens"] for j in left),
        "failed_tries": dict(failed_tries),
        "limits": {
            "subscription": limit_hits,
            "refused": refusals,
            "backend_errors_in_row": errors_in_row,
            "backend_errors_stopped": errors_in_row >= Limits().max_consecutive_errors,
            "session_stop": (session or {}).get("stopped"),
            "resets_at": (session or {}).get("resets_at"),
        },
        "tokens": {"used_or_reserved": tokens, "unknown_usage_tries": unknown_usage, "dispatched": dispatched,
                   "note": "a try whose usage is unknown counts its whole reservation"},
        "retry_cap": {"value": cap, "known": cap_known, "note": cap_note},
        "session": session,
        "session_error": session_error,
    }


def preflight_state(run: RunDir) -> dict[str, Any] | None:
    data, error = _json(run.path / "judge_preflight.json")
    if error:
        return {"error": error}
    if data is None:
        return None
    checks = data.get("checks") or []
    return {
        "ok": data.get("ok"), "at": data.get("at"), "model": data.get("model"), "effort": data.get("effort"),
        "subscription_type": data.get("subscription_type"), "cli_version": data.get("cli_version"),
        "extra_usage_off_confirmed": data.get("extra_usage_off_confirmed"),
        "checks": [{"name": c.get("name"), "ok": c.get("ok"), "detail": c.get("detail")}
                   for c in checks if isinstance(c, dict)],
    }


# --- Pools ----------------------------------------------------------------------------


def _pool_names(home: Path) -> list[str]:
    root = home / "pools"
    if not root.is_dir():
        return []
    return sorted(p.name for p in root.iterdir() if p.is_dir() and not p.name.startswith("."))


def pools_state(home: Path, book: JobBook | None, judgments: list[Judgment]) -> dict[str, Any]:
    store = PoolStore(home)
    used = {(j.pool_name, j.pool_version) for j in (book.jobs.values() if book else ()) if j.pool_name}
    batches = book.complete_batches() if book else {}
    rubric = RUBRICS["passage"].version
    out, errors = [], []
    for name in _pool_names(home):
        try:
            versions = store.versions(name)
        except ArtifactError as e:
            errors.append(f"{name}: {e}")
            continue
        rows, prev = [], None
        for v in versions:
            try:
                pool: Pool = store.read(name, v)
            except (ArtifactError, ValueError) as e:
                errors.append(f"{name} v{v}: could not be read ({type(e).__name__})")
                continue
            keys = {(e.case_id, e.subject_hash) for e in pool.entries}
            added = len(keys - prev) if prev is not None else len(keys)
            row: dict[str, Any] = {
                "version": v, "parent_version": pool.parent_version, "created_at": pool.created_at.isoformat(),
                "entries": len(pool.entries), "added": added, "cases": len({e.case_id for e in pool.entries}),
                "contexts": sum(len(e.contexts) for e in pool.entries), "digest": pool.digest[:12],
                "used_by_run": (name, v) in used,
            }
            if book is not None and book.jobs:
                grades = PoolGrades(pool, judgments, rubric_version=rubric, batches=batches)
                reasons: Counter[str] = Counter()
                judged_ids, open_ids = [], []
                for e in pool.entries:
                    g = grades.grade(e.case_id, e.passage)
                    if isinstance(g, Graded):
                        judged_ids.append(e.subject_hash[:12])
                    else:
                        reasons[g.reason] += 1
                        open_ids.append(e.subject_hash[:12])
                n = len(pool.entries)
                row["coverage"] = _fig(
                    len(judged_ids) / n if n else None, "pool_coverage", numerator=len(judged_ids), denominator=n,
                    scope=f"entries with a valid raw grade from this run's completed tries (rubric {rubric})",
                    exclusions=[f"{k}: {c}" for k, c in sorted(reasons.items())], contributing=judged_ids)
                row["unknown"] = dict(reasons)
            rows.append(row)
            prev = keys
        out.append({"name": name, "versions": rows})
    return {"pools": out, "errors": errors, "root": "$THEOEVAL_HOME/pools",
            "note": "A version is written once and only adds to its parent. Coverage counts only this run's "
                    "completed tries; an unjudged entry is unknown, never 0."}


# --- Calibration ----------------------------------------------------------------------


def calibration_state(run: RunDir) -> dict[str, Any] | None:
    data, error = _json(run.path / "derived" / "calibration_agreement.json")
    forecast = run.path / "forecast.md"
    text = None
    if forecast.exists():
        try:
            text = forecast.read_text("utf-8")[:FORECAST_MAX_CHARS]
        except OSError:
            text = None
    if data is None and error is None and text is None:
        return None
    if error:
        return {"error": error, "forecast": text}
    report = dict(data or {})
    if "reversal_rate" not in report and report.get("side_pairs"):
        report["reversal_rate"] = report.get("side_reversals", 0) / report["side_pairs"]
    return {
        "report": report or None,
        "version": report.get("version"),
        "unknown_keys": sorted(set(report) - set(AGREEMENT_KEYS)),
        "forecast": text,
        "note": "Agreement measures the judge's consistency on fixed inputs; it cannot show that a grade is right.",
    }


# --- All of it ------------------------------------------------------------------------


def judging(run_path: Path, home: Path) -> dict[str, Any]:
    run = RunDir(run_path)
    has_jobs = (run_path / "judge_jobs.jsonl").exists()
    out: dict[str, Any] = {"version": JUDGEVIEW_VERSION, "available": has_jobs, "queue": None, "error": None}
    book = None
    judgments: list[Judgment] = []
    if has_jobs:
        try:
            book = JobBook.load(run)
            judgments = list(run.iter(Judgment))
            out["queue"] = queue_state(run, book)
        except (ArtifactError, ValueError) as e:
            out["error"] = f"the judge queue's records could not be read ({type(e).__name__})"
            book = None
    out["preflight"] = preflight_state(run)
    out["pools"] = pools_state(home, book, judgments)
    out["calibration"] = calibration_state(run)
    return out
