"""What calibration judges: ten varied questions, ~100 pairs, 20 sets and 10 comparisons.

The plan (#686, "Pooling and reliability") asks for ten varied questions, about 100
question-passage pairs, 20 sets and ten comparisons, including late evidence, archaic
language, reversed order, rejected voices, duplicate translations and independent
testimony. :func:`build_manifest` chooses them deterministically from captured runs and
records why each was chosen; :func:`render_markdown` is the page Carter reads before any
judging starts. Selection never looks at a grade: none exists yet, and choosing by grade
would bias the calibration.

Strata a pair can carry (a pair may carry several):

- ``displayed``: shown to the reader in some attempt.
- ``cut``: seen but never shown.
- ``late``: shown at position 6 or lower, or cut by a stage after fusion (late evidence).
- ``archaic``: dated before 1700.
- ``rejected_voice``: an objection, or a voice the source does not speak in.
- ``duplicate_translation``: another passage of the question shares its reference with
  different text.
- ``independent_testimony``: a witness before 600 by an author other than another early
  witness in the same question.
"""

from __future__ import annotations

import random
import re
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import ClassVar

from pydantic import BaseModel, ConfigDict

from theoeval.calibration.sources import Sighting, Source
from theoeval.hashing import passage_subject_hash
from theoeval.judge.jobs import displayed_subjects
from theoeval.hashing import set_hash
from theoeval.records import Case, Passage, Record

TARGETS = {"questions": 10, "pairs": 100, "sets": 20, "comparisons": 10}
STRATA = ("late", "archaic", "rejected_voice", "duplicate_translation", "independent_testimony", "displayed", "cut")


class _M(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class CalQuestion(_M):
    case_id: str
    question: str
    category: str | None
    why: str


class CalPair(_M):
    case_id: str
    source_run: str
    passage_id: str
    subject_hash: str
    strata: tuple[str, ...]
    label: str  # reference, title and author, for the reader of the manifest


class SetRef(_M):
    source_run: str
    attempt_id: str
    arm_id: str
    set_hash: str
    n_cards: int


class CalSet(_M):
    case_id: str
    set: SetRef
    reversed_probe: bool = False  # also judge it in reverse order (an order-effect probe)


class CalComparison(_M):
    case_id: str
    first: SetRef
    second: SetRef


class CalibrationManifest(Record):
    KIND: ClassVar[str] = "calibration_manifest"

    name: str
    created_at: datetime
    seed: int
    source_runs: tuple[str, ...]
    questions: tuple[CalQuestion, ...]
    pairs: tuple[CalPair, ...]
    sets: tuple[CalSet, ...]
    comparisons: tuple[CalComparison, ...]
    targets: dict[str, int]
    shortfalls: tuple[str, ...] = ()


# --- Question choice ------------------------------------------------------------------


def _family(case: Case) -> str:
    return (case.category or case.intent or "other").split("_")[0]


def select_questions(cases: Sequence[Case], *, n: int = 10, seed: int = 0, require: Sequence[str] = ()) -> list[tuple[Case, str]]:
    """``n`` varied questions: one per category family in turn, so no family repeats until
    every family has one. ``require`` names case IDs that must be included (the pilot's
    question, for one). Only open-profile cases; deterministic for a seed."""
    rng = random.Random(seed)
    pool = [c for c in cases if c.profile == "open"]
    chosen: list[tuple[Case, str]] = []
    by_id = {c.case_id: c for c in pool}
    for cid in require:
        if cid not in by_id:
            raise ValueError(f"required case {cid} is not an open case of the suite")
        chosen.append((by_id[cid], f"required; family {_family(by_id[cid])}"))
    families: dict[str, list[Case]] = {}
    for c in pool:
        if c.case_id not in require:
            families.setdefault(_family(c), []).append(c)
    for members in families.values():
        rng.shuffle(members)
    order = sorted(families)
    rng.shuffle(order)
    used = {_family(c) for c, _ in chosen}
    rounds = 0
    while len(chosen) < n and any(families.values()):
        for fam in order:
            if len(chosen) >= n:
                break
            if not families[fam] or (rounds == 0 and fam in used):
                continue
            c = families[fam].pop()
            tag = " (corpus-risk)" if "corpus-risk" in c.tags else ""
            chosen.append((c, f"family {fam}, round {rounds + 1}{tag}"))
        rounds += 1
    return chosen


# --- Pair strata ----------------------------------------------------------------------

_YEAR = re.compile(r"\b(\d{3,4})\b")
_SHORT_YEAR = re.compile(r"\b(\d{1,2})\b")  # "c. 95", "AD 50": only when no longer number is there
_MONTH = (r"\b(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?"
          r"|sept?(?:ember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)\b\.?")
_DAY_NO = r"(?:[12]\d|3[01]|0?[1-9])(?:st|nd|rd|th)?"  # 1 to 31: a larger number is a year
_DAY = re.compile(rf"\b(?:\d{{1,2}}[-–])?{_DAY_NO}\s+{_MONTH}|{_MONTH}\s+{_DAY_NO}(?:[-–]{_DAY_NO})?\b,?", re.I)
_REJECTED = ("objection", "heretic", "rejected", "opponent", "adversar", "interlocutor")


def _year(p: Passage) -> int | None:
    date = p.date or ""
    m = _YEAR.search(date)
    if m:
        return int(m.group(1))
    short = _SHORT_YEAR.findall(_DAY.sub(" ", date))  # a day beside its month is not a year
    return int(short[-1]) if short else None


def _strata(s: Sighting, others: Sequence[Sighting]) -> tuple[str, ...]:
    p = s.passage
    out = []
    if s.late_cut or (s.display_position is not None and s.display_position >= 6):
        out.append("late")
    y = _year(p)
    if y is not None and y < 1700:
        out.append("archaic")
    who = " ".join(x for x in (p.role, p.voice, p.speaker) if x).lower()
    if any(k in who for k in _REJECTED) and "reply" not in who:
        out.append("rejected_voice")
    if p.reference and any(o.passage.reference == p.reference and o.passage.content_sha256 != p.content_sha256 for o in others):
        out.append("duplicate_translation")
    if y is not None and y < 600 and p.author and any(
        o.passage.author and o.passage.author != p.author and (_year(o.passage) or 9999) < 600 for o in others
    ):
        out.append("independent_testimony")
    out.append("displayed" if s.displayed else "cut")
    return tuple(out)


def _label(p: Passage) -> str:
    return " · ".join(x for x in (p.reference or p.document_title, p.author, p.date) if x)


def choose_pairs(case_id: str, source: Source, *, n: int, rng: random.Random) -> list[CalPair]:
    """Up to ``n`` passages of one question: first one for each stratum present, in
    ``STRATA``'s fixed order, then an even mix of shown and cut passages."""
    sightings = [s for s in source.sightings(case_id).values() if source.has_text(s.passage)]
    sightings.sort(key=lambda s: s.passage.passage_id)
    rng.shuffle(sightings)
    tagged = [(s, _strata(s, [o for o in sightings if o is not s])) for s in sightings]
    chosen: dict[str, tuple[Sighting, tuple[str, ...]]] = {}
    for stratum in STRATA:
        if len(chosen) >= n:
            break
        for s, st in tagged:
            if stratum in st and s.passage.passage_id not in chosen:
                chosen[s.passage.passage_id] = (s, st)
                break
    rest = [(s, st) for s, st in tagged if s.passage.passage_id not in chosen]
    shown = [x for x in rest if x[0].displayed]
    cut = [x for x in rest if not x[0].displayed]
    while len(chosen) < n and (shown or cut):
        for bucket in (shown, cut):
            if bucket and len(chosen) < n:
                s, st = bucket.pop(0)
                chosen[s.passage.passage_id] = (s, st)
    return [
        CalPair(case_id=case_id, source_run=source.run_id, passage_id=s.passage.passage_id,
                subject_hash=passage_subject_hash(s.passage.model_copy(update={"context_sha256": None})),
                strata=st, label=_label(s.passage))
        for s, st in chosen.values()
    ]


def _set_refs(case: Case, sources: Sequence[Source]) -> list[SetRef]:
    """Distinct displayed sets of a case across sources, one per set hash, arms interleaved."""
    seen: dict[str, SetRef] = {}
    for src in sources:
        for a in src.case_attempts(case.case_id):
            shown = src.displayed(a.attempt_id)
            if not all(src.has_text(p) for p in shown):
                continue  # a set the judge cannot be shown whole
            h = set_hash(case.case_id, displayed_subjects(shown))
            if a.displayed_set_hash is not None and a.displayed_set_hash != h:
                continue  # stale capture: the recorded hash does not match what it shows
            seen.setdefault(h, SetRef(source_run=src.run_id, attempt_id=a.attempt_id, arm_id=a.arm_id,
                                      set_hash=h, n_cards=len(shown)))
    refs = list(seen.values())
    by_arm: dict[str, list[SetRef]] = {}
    for r in refs:
        by_arm.setdefault(r.arm_id, []).append(r)
    out: list[SetRef] = []
    while any(by_arm.values()):
        for arm in sorted(by_arm):
            if by_arm[arm]:
                out.append(by_arm[arm].pop(0))
    return out


@dataclass(frozen=True)
class Counts:
    pairs_per_question: int = 10
    sets_per_question: int = 2
    comparisons_per_question: int = 1


def build_manifest(
    name: str, questions: Sequence[tuple[Case, str]], sources: Sequence[Source], *,
    created_at: datetime, seed: int = 0, counts: Counts = Counts(),
) -> CalibrationManifest:
    rng = random.Random(seed)
    pairs: list[CalPair] = []
    sets: list[CalSet] = []
    comps: list[CalComparison] = []
    shortfalls: list[str] = []
    for case, _why in questions:
        holders = [s for s in sources if s.sightings(case.case_id)]
        if not holders:
            shortfalls.append(f"{case.case_id}: no source run holds it")
            continue
        got = choose_pairs(case.case_id, holders[0], n=counts.pairs_per_question, rng=rng)
        textless = sum(not holders[0].has_text(s.passage) for s in holders[0].sightings(case.case_id).values())
        if textless:
            shortfalls.append(f"{case.case_id}: {textless} passages have no stored text and were not considered")
        if len(got) < counts.pairs_per_question:
            shortfalls.append(f"{case.case_id}: {len(got)} of {counts.pairs_per_question} pairs")
        pairs += got
        refs = _set_refs(case, sources)
        probe_given = False
        for r in refs[: counts.sets_per_question]:
            # Reversing a one-card set changes nothing: probe the first set with two or more.
            probe = not probe_given and r.n_cards >= 2
            probe_given |= probe
            sets.append(CalSet(case_id=case.case_id, set=r, reversed_probe=probe))
        if refs[: counts.sets_per_question] and not probe_given:
            shortfalls.append(f"{case.case_id}: no set of two or more cards to judge reversed")
        if len(refs) < counts.sets_per_question:
            shortfalls.append(f"{case.case_id}: {len(refs)} of {counts.sets_per_question} distinct sets")
        for k in range(counts.comparisons_per_question):
            if len(refs) >= 2 + k:
                comps.append(CalComparison(case_id=case.case_id, first=refs[0], second=refs[1 + k]))
                if refs[0].arm_id == refs[1 + k].arm_id:
                    shortfalls.append(f"{case.case_id}: comparison {k + 1} is between two sets of one arm")
            else:
                shortfalls.append(f"{case.case_id}: no second distinct set for comparison {k + 1}")
    return CalibrationManifest(
        name=name, created_at=created_at, seed=seed, source_runs=tuple(s.run_id for s in sources),
        questions=tuple(CalQuestion(case_id=c.case_id, question=c.question, category=c.category, why=w)
                        for c, w in questions),
        pairs=tuple(pairs), sets=tuple(sets), comparisons=tuple(comps),
        targets={"questions": len(questions), "pairs": len(questions) * counts.pairs_per_question,
                 "sets": len(questions) * counts.sets_per_question,
                 "comparisons": len(questions) * counts.comparisons_per_question},
        shortfalls=tuple(shortfalls),
    )


def render_markdown(m: CalibrationManifest) -> str:
    """The manifest as Carter reads it: no hashes, every choice with its reason."""
    lines = [f"# Calibration manifest: {m.name}", "",
             f"Chosen {m.created_at:%d %b %Y} from runs {', '.join(m.source_runs)} (seed {m.seed}). "
             "Chosen without looking at any grade.", "",
             "| | Questions | Pairs | Sets | Comparisons |", "|---|---|---|---|---|",
             f"| Target | {m.targets['questions']} | {m.targets['pairs']} | {m.targets['sets']} | {m.targets['comparisons']} |",
             f"| Chosen | {len(m.questions)} | {len(m.pairs)} | {len(m.sets)} | {len(m.comparisons)} |", ""]
    if m.shortfalls:
        lines += ["**Shortfalls**", ""] + [f"- {s}" for s in m.shortfalls] + [""]
    counts = {s: sum(s in p.strata for p in m.pairs) for s in STRATA}
    lines += ["Pairs by stratum: " + ", ".join(f"{s} {n}" for s, n in counts.items()), ""]
    for q in m.questions:
        lines += [f"## {q.question}", "", f"`{q.case_id}` · {q.category or 'uncategorized'} · {q.why}", ""]
        ps = [p for p in m.pairs if p.case_id == q.case_id]
        if ps:
            lines += ["| Passage | Why |", "|---|---|"] + [f"| {p.label} | {', '.join(p.strata)} |" for p in ps] + [""]
        for s in (s for s in m.sets if s.case_id == q.case_id):
            probe = "; also judged in reverse order" if s.reversed_probe else ""
            lines.append(f"- Set: arm `{s.set.arm_id}`, {s.set.n_cards} cards{probe}")
        for c in (c for c in m.comparisons if c.case_id == q.case_id):
            lines.append(f"- Comparison: arm `{c.first.arm_id}` vs arm `{c.second.arm_id}`, judged with both sides")
        lines.append("")
    return "\n".join(lines)
