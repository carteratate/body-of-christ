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

from theoeval.bootstrap import NOT_ESTIMATED
from theoeval.artifacts import ArtifactError, RunDir
from theoeval.judge.jobs import COUNTS_AS_TRY, TERMINAL, JobEvent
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
    "set_order", "preference_repeat", "side_reversals", "side_pairs", "tie_mismatches", "preference_counts",
    "reversal_rate", "batch_choice",
)
SYNTHETIC_POOL_PREFIX = "synthetic-"


def _str(v: Any) -> str | None:
    return v if isinstance(v, str) else None


def _int(v: Any) -> int | None:
    return v if isinstance(v, int) and not isinstance(v, bool) else None


def _bool(v: Any) -> bool | None:
    return v if isinstance(v, bool) else None


def _fig(value: Any, key: str, *, scope: str, numerator: Any = None, denominator: Any = None,
         exclusions: list[str] | None = None, contributing: list[str] | None = None) -> dict[str, Any]:
    ids = list(dict.fromkeys(contributing or []))
    return {"value": value, "key": key, "numerator": numerator, "denominator": denominator, "scope": scope,
            "version": JUDGEVIEW_VERSION, "exclusions": exclusions or [], "contributing": ids[:MAX_LISTED],
            "n_contributing": len(ids), "unit": None, "uncertainty": NOT_ESTIMATED}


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



def queue_state(run: RunDir, book: JobBook) -> dict[str, Any]:
    session, session_error = _json(run.path / "judge_queue.json")
    limits = (session or {}).get("limits")
    if session is not None and not isinstance(limits, dict):
        session_error = session_error or "judge_queue.json has no limits object"
        limits = {}
    limits = limits or {}
    max_tries = _int(limits.get("max_tries"))
    cap_known = isinstance(max_tries, int) and max_tries >= 1
    cap = max_tries if cap_known else Limits().max_tries

    jobs = []
    states: Counter[str] = Counter()
    failed_tries: Counter[str] = Counter()
    limit_hits, refusals = [], []
    tokens = unknown_usage = dispatched = 0
    for job_id, job in book.jobs.items():
        evs = book.events.get(job_id, [])
        state = book.state(job_id)
        tries = book.tries(job_id)
        for e in evs:
            if e.state == "dispatched":
                dispatched += 1
                continue
            if e.state in COUNTS_AS_TRY:
                failed_tries[e.state] += 1
            if e.state == "limit":
                limit_hits.append({"job_id": job_id, "at": e.at.isoformat(), "detail": e.detail,
                                   "still_pending": state not in TERMINAL})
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
    # The queue counts errors in a row within one session and resets on any other outcome. The
    # files keep no session boundary, so the view shows only the trailing streak, in the order
    # the events were appended, and says the queue stopped only when its report says so.
    outcomes = [e.state for e in run.iter(JobEvent) if e.state != "dispatched"]
    trailing = 0
    for s in reversed(outcomes):
        if s != "error":
            break
        trailing += 1
    session_stop = _str((session or {}).get("stopped"))
    n = len(jobs)
    ids = {g: [j["job_id"] for j in jobs if j["group"] == g] for g in ("done", "left", "exhausted", "in_flight", "unjudgeable")}
    left = [j for j in jobs if j["group"] in ("left", "in_flight")]
    cap_note = (f"each job gets at most {cap} tries (from judge_queue.json, the grading queue's own report)" if cap_known else
                f"how many tries each job gets was not recorded, so \"out of tries\" assumes the usual {cap}")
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
            # A figure's numerator is a number or text (the drawer prints it): the breakdown
            # goes in the scope, never as an object.
            "failed_tries": _fig(sum(failed_tries.values()), "judge_failed_tries",
                                 scope="tries that count against the retry cap: invalid output, backend error, "
                                       "interrupted" + (f" ({', '.join(f'{n} {k}' for k, n in sorted(failed_tries.items()))})"
                                                        if failed_tries else ""),
                                 numerator=sum(failed_tries.values())),
        },
        "left_tokens": sum(j["est_tokens"] for j in left),
        "failed_tries": dict(failed_tries),
        "limits": {
            "subscription": limit_hits,
            "refused": refusals,
            "trailing_backend_errors": trailing,
            "backend_errors_stopped": session_stop == "backend_errors",
            "session_stop": session_stop,
            "resets_at": _int((session or {}).get("resets_at")),
        },
        "tokens": {"used_or_reserved": tokens, "unknown_usage_tries": unknown_usage, "dispatched": dispatched,
                   "note": "a job whose usage was not reported counts everything set aside for it"},
        "retry_cap": {"value": cap, "known": cap_known, "note": cap_note},
        "session_error": session_error,
    }


def _masked(text: str | None) -> str | None:
    """The account's email as the dashboard shows it (``c***@example.com``): the dashboard
    may be served on the tailnet, and the terminal's preflight line already named it whole."""
    import re

    return None if text is None else re.sub(r"(?<![\w.%+-])([\w%+-])[\w.%+-]*@", r"\1***@", text)


def preflight_state(run: RunDir) -> dict[str, Any] | None:
    data, error = _json(run.path / "judge_preflight.json")
    if error:
        return {"error": error}
    if data is None:
        return None
    checks = data.get("checks")
    return {
        "ok": _bool(data.get("ok")), "at": _str(data.get("at")), "model": _str(data.get("model")),
        "effort": _str(data.get("effort")), "subscription_type": _str(data.get("subscription_type")),
        "cli_version": _str(data.get("cli_version")),
        "extra_usage_off_confirmed": _str(data.get("extra_usage_off_confirmed")),
        "checks": [{"name": _str(c.get("name")), "ok": _bool(c.get("ok")), "detail": _masked(_str(c.get("detail")))}
                   for c in (checks if isinstance(checks, list) else []) if isinstance(c, dict)],
    }


# --- Pools ----------------------------------------------------------------------------


def _pool_names(home: Path) -> list[str]:
    root = home / "pools"
    if not root.is_dir():
        return []
    return sorted(p.name for p in root.iterdir() if p.is_dir() and not p.name.startswith("."))


def pools_state(home: Path, book: JobBook | None, judgments: list[Judgment]) -> dict[str, Any]:
    store = PoolStore(home)
    jobs = list(book.jobs.values()) if book else []
    used = {(j.pool_name, j.pool_version) for j in jobs if j.pool_name}
    batches = book.complete_batches() if book else {}
    # The rubric each pool version's passage jobs used, so a later rubric edit does not empty coverage.
    rubric_of: dict[tuple[str, int | None], list[str]] = defaultdict(list)
    for j in jobs:
        if j.task == "passage" and j.pool_name and j.rubric_version not in rubric_of[(j.pool_name, j.pool_version)]:
            rubric_of[(j.pool_name, j.pool_version)].append(j.rubric_version)
    rubrics = sorted({r for rs in rubric_of.values() for r in rs}) or [RUBRICS["passage"].version]
    out, errors = [], []
    for name in _pool_names(home):
        try:
            versions = store.versions(name)
        except (ArtifactError, OSError) as e:
            errors.append(f"{name}: could not be listed ({type(e).__name__})")
            continue
        rows: list[dict[str, Any]] = []
        prev: set[tuple[str, str]] | None = None
        prev_ctx: set[tuple[str, str, str]] | None = None
        for v in versions:
            try:
                pool: Pool = store.read(name, v)
            except (ArtifactError, ValueError, OSError) as e:
                errors.append(f"{name} v{v}: could not be read ({type(e).__name__})")
                continue
            keys = {(e.case_id, e.subject_hash) for e in pool.entries}
            ctx = {(e.case_id, e.subject_hash, c) for e in pool.entries for c in e.contexts}
            added = len(keys - prev) if prev is not None else len(keys)
            added_ctx = len(ctx - prev_ctx) if prev_ctx is not None else len(ctx)
            row: dict[str, Any] = {
                "version": v, "parent_version": pool.parent_version, "created_at": pool.created_at.isoformat(),
                "entries": len(pool.entries), "added": added, "added_contexts": added_ctx,
                "cases": len({e.case_id for e in pool.entries}),
                "contexts": sum(len(e.contexts) for e in pool.entries), "digest": pool.digest[:12],
                "used_by_run": (name, v) in used,
            }
            # Coverage only for a version this run judges: another pool's 0% would read as a measurement.
            if (name, v) in used:
                mine = sorted(rubric_of.get((name, v), [])) or [RUBRICS["passage"].version]
                rubric, others = mine[-1], mine[:-1]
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
                    exclusions=[f"{k}: {c}" for k, c in sorted(reasons.items())]
                    + [f"judgments under rubric {o} are not counted" for o in others], contributing=judged_ids)
                row["unknown"] = dict(reasons)
            rows.append(row)
            prev, prev_ctx = keys, ctx
        out.append({"name": name, "synthetic": name.startswith(SYNTHETIC_POOL_PREFIX), "versions": rows})
    return _pools_result(out, errors, rubrics)


def _pools_result(pools: list[dict[str, Any]], errors: list[str], rubrics: list[str]) -> dict[str, Any]:
    return {"pools": pools, "errors": errors, "root": "$THEOEVAL_HOME/pools", "rubrics": rubrics,
            "note": "Every grade list saved on this computer is listed, not only this run's. A saved version never "
                    "changes; a new one only adds passages to the one before. \"Graded\" is filled in only for the "
                    "versions this run is graded into (\"—\" otherwise); a passage not graded yet is unknown, never "
                    "counted as 0."}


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
    problems = [k for k in ("side_reversals", "side_pairs", "tie_mismatches")
                if k in report and _int(report[k]) is None]
    for k in problems:
        report[k] = None  # shown as absent, and named
    if not isinstance(report.get("reversal_rate"), (int, float)) or isinstance(report.get("reversal_rate"), bool):
        report.pop("reversal_rate", None)
        pairs, rev = _int(report.get("side_pairs")), _int(report.get("side_reversals"))
        if pairs and rev is not None:
            report["reversal_rate"] = rev / pairs
    return {
        "report": report or None,
        "version": _str(report.get("version")),
        "bad_fields": problems,
        "unknown_keys": sorted(set(report) - set(AGREEMENT_KEYS)),
        "forecast": text,
        "note": "This shows whether the judge is consistent, not whether its grades are right.",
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
        except Exception as e:  # noqa: BLE001 - reported on the page instead
            out["error"] = f"the judge queue's records could not be read ({type(e).__name__})"
            out["queue"] = None
            book = None
            judgments = []
    # One damaged file must not take down the others or the view.
    for key, read in (("preflight", lambda: preflight_state(run)),
                      ("pools", lambda: pools_state(home, book, judgments)),
                      ("calibration", lambda: calibration_state(run))):
        try:
            out[key] = read()
        except Exception as e:  # noqa: BLE001 - reported on the page instead
            why = f"{key} could not be read ({type(e).__name__})"
            out[key] = {"error": why} if key != "pools" else _pools_result([], [why], [])
    return out
