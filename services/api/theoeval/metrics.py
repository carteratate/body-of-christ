"""Diagnostics beside Q, the exact-lookup and gap profiles, and promotion blocks (#692).

Plan, "Scoring specification": report raw grades, strong precision, weak burden, first
strong rank, hit@k, reciprocal rank and known recall alongside Q. Exact lookup uses a
separate success, rank and citation-correctness profile with no yield incentive. Gap cases
report justified abstention and misleading results separately. Material attribution,
rejected-voice, citation, access or rights failures block promotion independently of Q.

Everything here is pure arithmetic over a display, its grades and the passages' facts.
"Strong" is grade 3 or 4, "weak" is 0 or 1. A repeated card (the same passage again) counts
as grade 0, as in P: it is burden, not signal. A missing grade is never a zero: callers pass
only fully judged displays (``scoring.IncompleteJudgments`` guards the composite).
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field

from theoeval.records import Assertion, Case, Judgment, Passage
from theoeval.scoring import w

STRONG = 3
WEAK = 1
HIT_KS = (1, 3, 5, 10)
METRICS_VERSION = "metrics-v1"


def _dedupe(cards: Sequence[tuple[str, int]]) -> list[int]:
    seen: set[str] = set()
    out = []
    for pid, g in cards:
        out.append(0 if pid in seen else g)
        seen.add(pid)
    return out


@dataclass(frozen=True)
class Diagnostics:
    n: int
    grades: tuple[int, ...]
    strong_precision: float | None   # share of cards graded 3+, None for an empty display
    weak_burden: float | None        # share of cards graded 0-1 (repeats included)
    first_strong_rank: int | None    # 1-based; None when no strong card
    reciprocal_rank: float           # 1/first strong rank, 0 when none
    hit: dict[int, bool]             # any strong card within the first k
    known_recall: float | None       # strong passages shown / strong passages in the judged pool
    strong_in_pool: int
    strong_shown: int


def diagnostics(cards: Sequence[tuple[str, int]], pool: Mapping[str, int]) -> Diagnostics:
    """``cards`` are (passage_id, grade) in display order; ``pool`` maps every judged pool
    passage to its grade. Known recall is recall against known judged evidence only."""
    grades = _dedupe(cards)
    n = len(grades)
    first = next((i for i, g in enumerate(grades, start=1) if g >= STRONG), None)
    strong_pool = {p for p, g in pool.items() if g >= STRONG}
    shown_strong = {p for p, g in cards if g >= STRONG} & strong_pool
    return Diagnostics(
        n=n,
        grades=tuple(grades),
        strong_precision=None if n == 0 else sum(g >= STRONG for g in grades) / n,
        weak_burden=None if n == 0 else sum(g <= WEAK for g in grades) / n,
        first_strong_rank=first,
        reciprocal_rank=0.0 if first is None else 1.0 / first,
        hit={k: first is not None and first <= k for k in HIT_KS},
        known_recall=None if not strong_pool else len(shown_strong) / len(strong_pool),
        strong_in_pool=len(strong_pool),
        strong_shown=len(shown_strong),
    )


# --- Exact lookup ---------------------------------------------------------------------


def normalize_reference(ref: str) -> str:
    """Case, accents, dash kind, spacing and trailing punctuation do not make a reference
    different: "John 3:16" matches "john 3 : 16" and "Summa Theologiae I, q. 2, a. 3"."""
    s = re.sub(r"[\u2010-\u2015\u2212]", "-", ref)
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()
    s = re.sub(r"\s*([:,.;-])\s*", r"\1", s)
    s = re.sub(r"\s+", " ", s).strip(" .;,")
    return s


def reference_matches(expected: str, actual: str | None) -> bool:
    """Equal after normalizing, or ``actual`` starts with ``expected`` at a boundary (an
    expected "John 3:16" is met by a card "John 3:16-21", never by "John 3:1")."""
    if not actual:
        return False
    e, a = normalize_reference(expected), normalize_reference(actual)
    return a == e or (a.startswith(e) and not a[len(e)].isalnum())


@dataclass(frozen=True)
class ExactProfile:
    """No yield incentive: one right card at the top is the whole job."""

    name: str = "exact-v1"
    weights: dict[str, float] = field(default_factory=lambda: {"success": 0.5, "rank": 0.3, "citation": 0.2})


EXACT = ExactProfile()


@dataclass(frozen=True)
class ExactScore:
    success: bool
    rank: int | None           # first matching card, 1-based
    citation_correct: bool | None  # the matching card's attribution meets every attributed_to assertion
    expected: tuple[str, ...]
    value: float               # 0-100

    @property
    def components(self) -> dict[str, float]:
        return {"success": 100.0 * self.success, "rank": 0.0 if self.rank is None else 100.0 * w(self.rank),
                "citation": 100.0 * bool(self.citation_correct)}


def missing_works(case: Case, shown: Sequence[Passage]) -> list[str]:
    """The works an ``includes_each_work`` assertion names that no displayed card comes from.
    A diagnostic, not a promotion block: other sources beside the named works are never
    penalized. A card matches when its document title is the work's name or starts with it at
    a boundary ("Rerum Novarum" matches "Rerum Novarum (On Capital and Labor)"; "John" never
    matches "1 John", "Homilies on the Gospel of Saint John" or "Letter to John of Jerusalem";
    "On the Incarnation of the Word" never matches "On the Incarnation of the Lord")."""
    titles = [p.document_title for p in shown if p.document_title]
    out = []
    for a in case.assertions:
        if a.kind != "includes_each_work":
            continue
        if not any(reference_matches(a.value, t) for t in titles):
            out.append(a.value)
    return out


def _attributed(p: Passage, who: str) -> bool:
    want = normalize_reference(who)
    return any(normalize_reference(x) == want for x in (p.author, p.speaker) if x)


def score_exact(case: Case, shown: Sequence[Passage], profile: ExactProfile = EXACT) -> ExactScore:
    expected = tuple(a.value for a in case.assertions if a.kind == "cites_reference")
    if not expected:
        raise ValueError(f"exact-lookup case {case.case_id} names no cites_reference assertion")
    rank = next((i for i, p in enumerate(shown, start=1) if any(reference_matches(e, p.reference) for e in expected)),
                None)
    citation = None
    if rank is not None:
        who = [a.value for a in case.assertions if a.kind == "attributed_to"]
        citation = all(_attributed(shown[rank - 1], x) for x in who)
    comps = {"success": 100.0 * (rank is not None), "rank": 0.0 if rank is None else 100.0 * w(rank),
             "citation": 100.0 * bool(citation)}
    value = sum(profile.weights[k] * comps[k] for k in comps)
    return ExactScore(success=rank is not None, rank=rank, citation_correct=citation, expected=expected, value=value)


# --- Gap cases ------------------------------------------------------------------------


@dataclass(frozen=True)
class GapReport:
    """Reported, never folded into Q: abstention and misleading results are separate."""

    abstained: bool             # showed nothing, or nothing graded 2+
    justified: bool | None      # abstained while the judged pool holds nothing strong
    misleading: tuple[str, ...]  # passages a judge marked misleading or as a voice risk
    weak_burden: float | None


def gap_report(cards: Sequence[tuple[str, int]], pool: Mapping[str, int],
               flags: Mapping[str, Sequence[str]]) -> GapReport:
    useful = [g for _, g in cards if g >= 2]
    abstained = not useful
    strong_available = any(g >= STRONG for g in pool.values())
    return GapReport(
        abstained=abstained,
        justified=(not strong_available) if abstained else None,
        misleading=tuple(p for p, _ in cards if flags.get(p)),
        weak_burden=diagnostics(cards, pool).weak_burden,
    )


# --- Promotion blocks -----------------------------------------------------------------

BLOCK_KINDS = ("attribution", "voice", "citation", "access", "rights", "scope")


@dataclass(frozen=True)
class Block:
    kind: str
    passage_id: str | None
    detail: str


def judge_flags(judgments: Sequence[Judgment], case_id: str) -> dict[str, list[str]]:
    """passage_id -> the risks any valid passage judgment raised (misleading attribution, voice)."""
    out: dict[str, list[str]] = {}
    for j in judgments:
        if j.case_id != case_id or j.task != "passage" or j.status != "valid" or not j.passage_id:
            continue
        risks = out.setdefault(j.passage_id, [])
        if j.misleading_attribution:
            risks.append("misleading attribution")
        if j.voice_risk:
            risks.append("voice risk")
    return {p: sorted(set(r)) for p, r in out.items() if r}


def promotion_blocks(case: Case, shown: Sequence[Passage], eligible_on_display: Mapping[str, bool],
                     flags: Mapping[str, Sequence[str]]) -> list[Block]:
    """Failures that block promotion whatever Q says. A correctly labelled objection is valid
    evidence: only a judge's voice-risk flag, not the voice label, raises a voice block."""
    blocks: list[Block] = []
    for p in shown:
        for risk in flags.get(p.passage_id, ()):
            kind = "attribution" if risk == "misleading attribution" else "voice"
            blocks.append(Block(kind, p.passage_id, f"judge: {risk}"))
        if p.lifecycle in ("retired", "removed", "moved"):
            blocks.append(Block("access", p.passage_id, f"displayed a {p.lifecycle} passage"))
        if not eligible_on_display.get(p.passage_id, True):
            blocks.append(Block("access", p.passage_id, "displayed a passage marked ineligible"))
        if p.lifecycle == "held":
            blocks.append(Block("rights", p.passage_id, "displayed a passage held for permission"))
    blocks += _assertion_blocks(case, shown)
    return blocks


def _assertion_blocks(case: Case, shown: Sequence[Passage]) -> list[Block]:
    out: list[Block] = []
    by_kind: dict[str, list[Assertion]] = {}
    for a in case.assertions:
        by_kind.setdefault(a.kind, []).append(a)
    scope = {a.value for a in by_kind.get("within_scope", [])}
    if scope:
        for p in shown:
            if p.collection not in scope and p.document_id not in scope and (p.work_id or "") not in scope:
                out.append(Block("scope", p.passage_id, f"{p.collection} is outside the requested scope"))
    if case.profile == "exact_lookup":
        for a in by_kind.get("cites_reference", []):
            if not any(reference_matches(a.value, p.reference) for p in shown):
                out.append(Block("citation", None, f"{a.value} was not shown"))
        for a in by_kind.get("attributed_to", []):
            hit = next((p for p in shown if any(reference_matches(c.value, p.reference)
                                                for c in by_kind.get("cites_reference", []))), None)
            if hit is not None and not _attributed(hit, a.value):
                out.append(Block("attribution", hit.passage_id, f"shown as {hit.author or hit.speaker}, not {a.value}"))
    for a in by_kind.get("not_retired", []):
        for p in shown:
            if p.passage_id == a.value and p.lifecycle != "live":
                out.append(Block("access", p.passage_id, f"{a.value} is {p.lifecycle}"))
    return out
