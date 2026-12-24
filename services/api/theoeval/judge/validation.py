"""Validate a judge's output against its job, and turn it into Judgment records.

Nothing partial is scored. An output that is not exactly one JSON object, misses or repeats
an ID, names an ID the job never showed, reorders a set's cards, puts a value out of range,
or quotes text that is not in the passage, invalidates the whole try: every item of the job
is recorded ``invalid`` with the reasons, and the queue may retry within its cap.

A valid output may still mark single items ``uncertain`` or ``abstain``; those are recorded
with that status and no grade, distinct from invalid ones.
"""

from __future__ import annotations

import json
import re
import unicodedata
from dataclasses import dataclass, field
from typing import Any

from theoeval.judge.jobs import JobItem, JudgeJob
from theoeval.records import CardContribution, Judgment, JudgmentStatus

_LABELS = ("distinct", "corroboration", "elaboration", "repetition", "none")
_FIT = ("good", "partial", "poor", "n/a")
_SPAN = ("start", "middle", "end", "throughout")
_STATUS: dict[str, JudgmentStatus] = {"graded": "valid", "uncertain": "uncertain", "abstain": "abstained"}


class OutputInvalid(ValueError):
    pass


@dataclass
class Verdict:
    """The validated result of one try. ``errors`` is empty exactly when it is valid."""

    errors: list[str] = field(default_factory=list)
    judgments: list[Judgment] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.errors

    @property
    def state(self) -> str:
        if self.errors:
            return "invalid"
        statuses = {j.status for j in self.judgments}
        if statuses == {"valid"}:
            return "valid"
        if "uncertain" in statuses:
            return "uncertain"
        return "abstained" if statuses == {"abstained"} else "valid"


_FENCE = re.compile(r"^```(?:json)?\s*\n(.*)\n```\s*$", re.S)


def parse_object(text: str) -> dict[str, Any]:
    """Exactly one JSON object. A code fence around it is tolerated; prose is not."""
    s = text.strip()
    m = _FENCE.match(s)
    if m:
        s = m.group(1).strip()
    try:
        obj = json.loads(s)
    except json.JSONDecodeError as e:
        raise OutputInvalid(f"not one JSON object: {e.msg}") from e
    if not isinstance(obj, dict):
        raise OutputInvalid("the output is JSON but not an object")
    return obj


_QUOTES = str.maketrans({"\u2018": "'", "\u2019": "'", "\u201c": '"', "\u201d": '"', "\u2013": "-", "\u2014": "-"})


def _norm(s: str) -> str:
    s = unicodedata.normalize("NFKC", s).translate(_QUOTES).casefold()
    return re.sub(r"\s+", " ", s).strip()


def quote_found(quote: str, *sources: str | None) -> bool:
    q = _norm(quote).strip(" .,;:'\"…").replace("...", "…")
    parts = [p.strip() for p in q.split("…") if p.strip()]
    if not parts or any(len(p) < 8 for p in parts):
        return False  # each piece must be long enough to support something
    hay = [_norm(s) for s in sources if s]
    # An elided quote ("a … b") must match each piece, in order, in one source.
    for h in hay:
        pos = 0
        for part in parts:
            i = h.find(part, pos)
            if i < 0:
                break
            pos = i + len(part)
        else:
            return True
    return False


def _int(v: Any, name: str, errors: list[str], where: str) -> int | None:
    if v is None:
        return None
    if type(v) is not int or not 0 <= v <= 4:
        errors.append(f"{where}: {name} must be an integer 0-4")
        return None
    return v


def _bool(v: Any, name: str, errors: list[str], where: str) -> bool | None:
    if type(v) is not bool:
        errors.append(f"{where}: {name} must be true or false")
        return None
    return v


def _str(v: Any, name: str, errors: list[str], where: str, *, optional: bool = False) -> str | None:
    if v is None and optional:
        return None
    if not isinstance(v, str) or not v.strip():
        errors.append(f"{where}: {name} must be a nonempty string")
        return None
    return v


def _coverage(given: list[Any], expected: list[str], where: str, errors: list[str], *, ordered: bool) -> None:
    ids = [g for g in given]
    if any(not isinstance(i, str) for i in ids):
        errors.append(f"{where}: every id is a string")
        return
    dupes = sorted({i for i in ids if ids.count(i) > 1})
    if dupes:
        errors.append(f"{where}: repeated ids {dupes}")
    unknown = sorted(set(ids) - set(expected))
    if unknown:
        errors.append(f"{where}: ids the job never showed {unknown}")
    missing = [i for i in expected if i not in ids]
    if missing:
        errors.append(f"{where}: missing ids {missing}")
    if ordered and not (dupes or unknown or missing) and ids != expected:
        errors.append(f"{where}: cards are not in the order shown")


@dataclass(frozen=True)
class Shown:
    """The text the judge was shown for one anonymous ID, for checking quotations."""

    text: str
    context: str | None = None


def _base(job: JudgeJob, try_no: int, backend: str, span_id: str | None) -> dict[str, Any]:
    return dict(
        case_id=job.case_id, task=job.task, rubric_version=job.rubric_version, backend=backend,
        model=job.model, effort=job.effort, batch_id=f"{job.job_id}#{try_no}", span_id=span_id,
        repetition=job.repetition,
    )


def _invalid(job: JudgeJob, try_no: int, backend: str, span_id: str | None, errors: list[str]) -> Verdict:
    base = _base(job, try_no, backend, span_id)
    flags = tuple(e[:200] for e in errors[:10])
    if job.task == "passage":
        js = [
            Judgment(
                judgment_id=f"{job.job_id}#{try_no}:{it.anon_id}", request_hash=it.request_hash or "",
                subject_hash=it.subject_hash, passage_id=it.passage_id, context_variant=job.context_variant,
                batch_position=n, status="invalid", flags=flags, **base,
            )
            for n, it in enumerate(job.items)
        ]
    else:
        js = [Judgment(
            judgment_id=f"{job.job_id}#{try_no}", request_hash=job.request_hash or "",
            subject_hash=job.subject_hash or "", subject_hash_b=job.subject_hash_b, swapped=job.swapped,
            status="invalid", flags=flags, **base,
        )]
    return Verdict(errors=errors, judgments=js)


def unjudgeable(job: JudgeJob, backend: str) -> list[Judgment]:
    """The records that say a job's items could not be judged intact."""
    v = _invalid(job, 0, backend, None, [job.unjudgeable_reason or "unjudgeable"])
    return [j.model_copy(update={"status": "unjudgeable"}) for j in v.judgments]


def validate(
    job: JudgeJob, text: str, shown: dict[str, Shown], *, try_no: int, backend: str, span_id: str | None = None,
) -> Verdict:
    """Validate one try's raw output text against its job."""
    errors: list[str] = []
    try:
        obj = parse_object(text)
    except OutputInvalid as e:
        return _invalid(job, try_no, backend, span_id, [str(e)])
    if job.task == "passage":
        js = _passage(job, obj, shown, try_no, backend, span_id, errors)
    elif job.task == "set":
        js = _set(job, obj, try_no, backend, span_id, errors)
    else:
        js = _preference(job, obj, try_no, backend, span_id, errors)
    if errors:
        return _invalid(job, try_no, backend, span_id, errors)
    return Verdict(judgments=js)


def _status(v: Any, where: str, errors: list[str]) -> JudgmentStatus | None:
    if v not in _STATUS:
        errors.append(f"{where}: status must be graded, uncertain or abstain")
        return None
    return _STATUS[v]


def _passage(job, obj, shown, try_no, backend, span_id, errors) -> list[Judgment]:
    rows = obj.get("judgments")
    if not isinstance(rows, list) or not all(isinstance(r, dict) for r in rows):
        errors.append("judgments must be a list of objects")
        return []
    if set(obj) - {"judgments"}:
        errors.append(f"unexpected top-level keys {sorted(set(obj) - {'judgments'})}")
    by_id: dict[str, JobItem] = {it.anon_id: it for it in job.items}
    _coverage([r.get("id") for r in rows], list(by_id), "judgments", errors, ordered=False)
    if errors:
        return []
    out = []
    base = _base(job, try_no, backend, span_id)
    position = {it.anon_id: n for n, it in enumerate(job.items)}
    for r in rows:
        where = str(r["id"])
        it = by_id[r["id"]]
        status = _status(r.get("status"), where, errors)
        grade = _int(r.get("grade"), "grade", errors, where)
        if status == "valid" and grade is None:
            errors.append(f"{where}: a graded passage needs a grade")
        if status in ("uncertain", "abstained") and r.get("grade") is not None:
            errors.append(f"{where}: an {r.get('status')} passage carries no grade")
        justification = _str(r.get("justification"), "justification", errors, where)
        quote = r.get("supporting_quote")
        if quote is not None and not isinstance(quote, str):
            errors.append(f"{where}: supporting_quote must be a string or null")
            quote = None
        if status == "valid" and grade is not None and grade >= 2 and not quote:
            errors.append(f"{where}: a grade of 2 or more needs a supporting quote")
        if quote:
            s = shown.get(it.anon_id)
            if s is None or not quote_found(quote, s.text, s.context):
                errors.append(f"{where}: supporting_quote is not in the passage or its context")
        span = r.get("span_location")
        if span is not None and span not in _SPAN:
            errors.append(f"{where}: span_location must be one of {list(_SPAN)} or null")
        fit = r.get("historical_authority_fit")
        if fit not in _FIT:
            errors.append(f"{where}: historical_authority_fit must be one of {list(_FIT)}")
        ctx = _bool(r.get("context_sufficient"), "context_sufficient", errors, where)
        voice = _bool(r.get("voice_risk"), "voice_risk", errors, where)
        misleading = _bool(r.get("misleading_attribution"), "misleading_attribution", errors, where)
        if errors or status is None:
            continue
        out.append(Judgment(
            judgment_id=f"{job.job_id}#{try_no}:{it.anon_id}", request_hash=it.request_hash or "",
            subject_hash=it.subject_hash, passage_id=it.passage_id, context_variant=job.context_variant,
            batch_position=position[it.anon_id], status=status,
            grade=grade if status == "valid" else None, justification=justification, supporting_span=quote,
            relevant_span_location=span, context_sufficient=ctx, historical_authority_fit=fit,
            voice_risk=voice, misleading_attribution=misleading, **base,
        ))
    return out


def _set(job, obj, try_no, backend, span_id, errors) -> list[Judgment]:
    cards = obj.get("cards")
    if not isinstance(cards, list) or not all(isinstance(c, dict) for c in cards):
        errors.append("cards must be a list of objects")
        return []
    expected = [it.anon_id for it in job.items]
    _coverage([c.get("id") for c in cards], expected, "cards", errors, ordered=True)
    if errors:
        return []
    by_id = {it.anon_id: it for it in job.items}
    contributions = []
    for n, c in enumerate(cards):
        where = str(c["id"])
        label = c.get("label")
        if label not in _LABELS:
            errors.append(f"{where}: label must be one of {list(_LABELS)}")
            continue
        if n == 0 and label not in ("distinct", "none"):
            errors.append(f"{where}: the first card has nothing before it; it is distinct or none")
        reason = _str(c.get("reason"), "reason", errors, where)
        insight = _str(c.get("insight"), "insight", errors, where, optional=True)
        if reason:
            contributions.append(CardContribution(
                passage_id=by_id[c["id"]].passage_id, label=label, reason=reason, insight=insight,
            ))
    status = _status(obj.get("status"), "set", errors)
    comp = _int(obj.get("complementarity"), "complementarity", errors, "set")
    hol = _int(obj.get("holistic"), "holistic", errors, "set")
    if status == "valid" and (comp is None or hol is None):
        errors.append("set: a graded set needs complementarity and holistic grades")
    if status in ("uncertain", "abstained") and (obj.get("complementarity") is not None or obj.get("holistic") is not None):
        errors.append("set: an ungraded set carries no grades")
    justification = _str(obj.get("justification"), "justification", errors, "set")
    if errors or status is None:
        return []
    return [Judgment(
        judgment_id=f"{job.job_id}#{try_no}", request_hash=job.request_hash, subject_hash=job.subject_hash,
        status=status, complementarity=comp if status == "valid" else None,
        holistic=hol if status == "valid" else None, justification=justification,
        contributions=tuple(contributions), **_base(job, try_no, backend, span_id),
    )]


def _preference(job, obj, try_no, backend, span_id, errors) -> list[Judgment]:
    status = _status(obj.get("status"), "preference", errors)
    pref = obj.get("preference")
    if status == "valid" and pref not in ("A", "B", "tie"):
        errors.append("preference: must be A, B or tie")
    if status in ("uncertain", "abstained") and pref is not None:
        errors.append("preference: an ungraded preference names no side")
    decisive = obj.get("decisive", [])
    ids = {it.anon_id: it.passage_id for it in (*job.items, *job.items_b)}
    if not isinstance(decisive, list) or not all(isinstance(d, str) for d in decisive):
        errors.append("preference: decisive must be a list of card ids")
        decisive = []
    unknown = sorted(set(decisive) - set(ids))
    if unknown:
        errors.append(f"preference: decisive names cards never shown {unknown}")
    if len(decisive) != len(set(decisive)):
        errors.append("preference: decisive repeats a card")
    justification = _str(obj.get("justification"), "justification", errors, "preference")
    if errors or status is None:
        return []
    # Decisive cards map back to real passages here, outside the judge; the side stays as
    # shown, and ``swapped`` maps it to the runner's order.
    return [Judgment(
        judgment_id=f"{job.job_id}#{try_no}", request_hash=job.request_hash, subject_hash=job.subject_hash,
        subject_hash_b=job.subject_hash_b, swapped=job.swapped, status=status,
        preference=pref if status == "valid" else None, justification=justification,
        decisive=tuple(ids[d] for d in decisive), **_base(job, try_no, backend, span_id),
    )]
