"""Judge agreement for a calibration run, computed only from its judgment records.

What it reports (plan #686, "Pooling and reliability"):

- **Judge variance on fixed inputs**: for each passage, set grade and orientation, every
  pair of repeated draws under the same condition. Exact agreement, within-one agreement,
  severe disagreements (two grades or more) and quadratic-weighted kappa.
- **Batch effects**: each pair's median grade alone (b1) against its median in batches of
  5, 10 and 25. Only the manifest's pairs count, not the b25 fillers.
- **Order effects**: a set's grades in display order against the same set reversed, and
  preference side reversals: the same comparison and repetition judged with both
  orientations, mapped back to the runner's order, disagreeing.
- **Spread and validity**: grade histograms and the valid, invalid, uncertain, abstained
  and unjudgeable counts per condition.

Only judgments from completed tries count (``JobBook.complete_batches()``). Model agreement
measures consistency; whether the grades are right is not something agreement can show.
"""

from __future__ import annotations

import itertools
import json
import statistics
from collections import Counter, defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import asdict, dataclass, field

from theoeval.artifacts import RunDir, atomic_write_text
from theoeval.calibration.plan import load_plan
from theoeval.judge.jobs import TERMINAL
from theoeval.judge.queue import JobBook, Limits
from theoeval.records import Judgment

GRADES = 5  # 0-4


def weighted_kappa(pairs: Sequence[tuple[int, int]], k: int = GRADES) -> float | None:
    """Cohen's kappa with quadratic weights over grades 0..k-1. None when undefined (no
    pairs, or every rating in one category so chance disagreement is zero)."""
    n = len(pairs)
    if n == 0:
        return None
    obs = [[0.0] * k for _ in range(k)]
    for a, b in pairs:
        obs[a][b] += 1
    rows = [sum(obs[i]) for i in range(k)]
    cols = [sum(obs[i][j] for i in range(k)) for j in range(k)]
    w = [[((i - j) ** 2) / ((k - 1) ** 2) for j in range(k)] for i in range(k)]
    observed = sum(w[i][j] * obs[i][j] for i in range(k) for j in range(k)) / n
    expected = sum(w[i][j] * rows[i] * cols[j] for i in range(k) for j in range(k)) / (n * n)
    if expected == 0:
        return None
    return 1 - observed / expected


AGREEMENT_VERSION = "agreement-v1"

# When a batch size "holds" (Carter question 10's proposed default; he confirms the batch):
# its median grades against judging alone agree within one grade at least this often,
WITHIN_ONE_MIN = 0.95
# disagree by two grades or more at most this often,
SEVERE_MAX = 0.02
# and their weighted kappa is at most this far below single-passage repeat kappa.
KAPPA_GAP_MAX = 0.05


@dataclass
class PairStats:
    n: int
    exact: float | None
    within_one: float | None
    severe: int
    kappa: float | None

    @classmethod
    def of(cls, pairs: Sequence[tuple[int, int]]) -> PairStats:
        n = len(pairs)
        if n == 0:
            return cls(0, None, None, 0, None)
        return cls(
            n=n,
            exact=sum(a == b for a, b in pairs) / n,
            within_one=sum(abs(a - b) <= 1 for a, b in pairs) / n,
            severe=sum(abs(a - b) >= 2 for a, b in pairs),
            kappa=weighted_kappa(pairs),
        )


def _rep_pairs(draws: dict[tuple, dict[int, int]]) -> list[tuple[int, int]]:
    """Every pair of repetitions of each subject, a grade from each."""
    out = []
    for by_rep in draws.values():
        for r1, r2 in itertools.combinations(sorted(by_rep), 2):
            out.append((by_rep[r1], by_rep[r2]))
    return out


@dataclass
class AgreementReport:
    run_id: str
    validity: dict[str, dict[str, int]]
    passage_repeat: dict[str, PairStats]
    passage_vs_single: dict[str, PairStats]
    histograms: dict[str, dict[int, int]]
    spread: dict[str, float | None]
    set_repeat: dict[str, PairStats]
    set_order: dict[str, PairStats]
    preference_repeat: dict[str, float | None]
    side_reversals: int  # both orientations chose a side, and they chose different ones
    side_pairs: int  # pairs where both orientations chose a side
    tie_mismatches: int  # one orientation chose a side, the other called it a tie
    preference_counts: dict[str, int] = field(default_factory=dict)
    batch_choice: dict = field(default_factory=dict)  # see recommend_batch

    @property
    def reversal_rate(self) -> float | None:
        return self.side_reversals / self.side_pairs if self.side_pairs else None

    def to_json(self) -> str:
        """The report file the dashboard reads (``judgeview.AGREEMENT_KEYS``): bump
        ``AGREEMENT_VERSION`` whenever a key changes meaning or goes away."""
        doc = {"version": AGREEMENT_VERSION, **asdict(self), "reversal_rate": self.reversal_rate}
        return json.dumps(doc, indent=1, sort_keys=True, default=str)


def _size(cond: str) -> int | None:
    tail = cond.removeprefix("passage:b")
    return int(tail) if tail.isdigit() else None


def recommend_batch(passage_repeat: dict[str, PairStats], vs_single: dict[str, PairStats],
                    planned: Iterable[str] = (), unfinished: Iterable[str] = (),
                    exhausted: Mapping[str, int] | None = None) -> dict:
    """The largest batch size that holds, with every smaller one holding too, so one bad
    size is never skipped over. Single-passage judging (b1) is the floor and always holds.
    A size with no pairs, or an undefined kappa, does not hold: nothing shows it agrees.
    ``planned`` names every batch condition the run planned, so a size with no valid grade
    at all (every output invalid, or not judged yet) is checked too, and stops the proposal.
    ``unfinished`` names the conditions with jobs still to judge (open, tries left): such a
    size does not hold yet, and while b1 is unfinished no size does. A finished size is
    compared on the pairs it has: a pair that is unjudgeable or never drew a valid grade
    does not keep it waiting. ``exhausted`` counts, per condition, the jobs that ran out of
    tries without a valid outcome: their pairs are missing because the judge failed at
    that size, so the size does not hold."""
    base = passage_repeat.get("passage:b1")
    rule = {"within_one_min": WITHIN_ONE_MIN, "severe_max": SEVERE_MAX, "kappa_gap_max": KAPPA_GAP_MAX,
            "b1_repeat_kappa": base.kappa if base else None}
    waiting = set(unfinished)
    checked = []
    sizes = {c for c in (*vs_single, *planned) if _size(c) is not None and c != "passage:b1"}
    for cond in sorted(sizes, key=lambda c: _size(c) or 0):
        s = vs_single.get(cond)
        why = []
        if cond in waiting or "passage:b1" in waiting:
            why.append("still being judged" if cond in waiting else "single-passage judging still running")
        elif (exhausted or {}).get(cond):
            why.append(f"{exhausted[cond]} job(s) out of tries without a valid result")
        elif s is None:
            why.append("no valid judgments")
        elif not s.n:
            why.append("no pairs judged both ways")
        else:
            if s.within_one is None or s.within_one < WITHIN_ONE_MIN:
                why.append(f"within one grade {_pct(s.within_one)}, below {_pct(WITHIN_ONE_MIN)}")
            if s.severe / s.n > SEVERE_MAX:
                why.append(f"severe {_pct(s.severe / s.n)}, above {_pct(SEVERE_MAX)}")
            if rule["b1_repeat_kappa"] is None:
                why.append("single-passage repeat kappa undefined")
            elif s.kappa is None:
                why.append("kappa undefined")
            elif rule["b1_repeat_kappa"] - s.kappa > KAPPA_GAP_MAX:
                why.append(f"kappa {s.kappa:.2f}, more than {KAPPA_GAP_MAX} below single-passage repeats "
                           f"({rule['b1_repeat_kappa']:.2f})")
        checked.append({"condition": cond, "holds": not why, "why": "; ".join(why)})
    batch = "passage:b1" if base is not None and "passage:b1" not in waiting else None
    for c in checked:
        if not c["holds"]:
            break
        batch = c["condition"]
    return {"batch": batch, "rule": rule, "checked": checked}


def _runner_side(j: Judgment) -> str | None:
    """A preference mapped back to the runner's order: first, second or tie."""
    if j.preference is None or j.swapped is None:
        return None
    if j.preference == "tie":
        return "tie"
    shown_first = j.preference == "A"
    return "first" if shown_first != j.swapped else "second"


def agreement(judgments: Iterable[Judgment], conditions: dict[str, str], complete: dict[str, int],
              pair_subjects: set[str], *, set_origin: dict[str, str] | None = None, run_id: str = "",
              unfinished: Iterable[str] = (), exhausted: Mapping[str, int] | None = None) -> AgreementReport:
    validity: dict[str, Counter[str]] = defaultdict(Counter)
    passage: dict[str, dict[tuple, dict[int, int]]] = defaultdict(lambda: defaultdict(dict))
    sets: dict[str, dict[str, dict[tuple, dict[int, int]]]] = {
        g: defaultdict(lambda: defaultdict(dict)) for g in ("complementarity", "holistic")}
    prefs: dict[str, dict[tuple, dict[int, str]]] = defaultdict(lambda: defaultdict(dict))
    hist: dict[str, Counter[int]] = defaultdict(Counter)
    for j in judgments:
        job_id = (j.batch_id or "").rpartition("#")[0]
        cond = conditions.get(job_id)
        if cond is None:
            continue
        validity[cond][j.status] += 1
        if j.status != "valid" or j.batch_id not in complete:
            continue
        if j.task == "passage" and j.grade is not None:
            key = (j.case_id, j.subject_hash, j.context_variant)
            passage[cond][key][j.repetition] = j.grade
            hist[cond][j.grade] += 1
        elif j.task == "set" and j.complementarity is not None and j.holistic is not None:
            # A reversed probe has its own hash; key both by the displayed set they judge.
            origin = (set_origin or {}).get(job_id, j.subject_hash)
            sets["complementarity"][cond][(j.case_id, origin)][j.repetition] = j.complementarity
            sets["holistic"][cond][(j.case_id, origin)][j.repetition] = j.holistic
        elif j.task == "preference":
            side = _runner_side(j)
            if side is not None:
                pair = tuple(sorted((j.subject_hash, j.subject_hash_b or "")))
                prefs[cond][(j.case_id, pair)][j.repetition] = side

    passage_repeat = {c: PairStats.of(_rep_pairs(d)) for c, d in sorted(passage.items())}
    # A fixed sample extended to more single-passage draws (plan.extend_repeats): its figure
    # counts all of the sample's draws, the first three too; b1's own figure is unchanged.
    extended = sorted(c for c in passage if c.startswith("passage:b1:x"))
    for c in extended:
        b1 = passage.get("passage:b1", {})
        passage_repeat[c] = PairStats.of(_rep_pairs({k: {**b1.get(k, {}), **v} for k, v in passage[c].items()}))
    medians = {c: {k: int(statistics.median_low(v.values())) for k, v in d.items() if k[1] in pair_subjects}
               for c, d in passage.items() if c not in extended}
    single = medians.get("passage:b1", {})
    vs_single = {}
    for c, m in sorted(medians.items()):
        if c == "passage:b1":
            continue
        vs_single[c] = PairStats.of([(single[k], g) for k, g in m.items() if k in single])
    spread = {c: (statistics.pstdev(list(h.elements())) if sum(h.values()) > 1 else None) for c, h in hist.items()}

    set_repeat = {f"{g}:{c}": PairStats.of(_rep_pairs(d)) for g, by in sets.items() for c, d in sorted(by.items())}
    set_order = {}
    for g, by in sets.items():
        fwd, rev = by.get("set", {}), by.get("set:reversed", {})
        pairs = [(int(statistics.median_low(fwd[k].values())), int(statistics.median_low(rev[k].values())))
                 for k in rev if k in fwd]
        set_order[g] = PairStats.of(pairs)

    pref_repeat = {}
    for c, d in prefs.items():
        agree = total = 0
        for by_rep in d.values():
            for r1, r2 in itertools.combinations(sorted(by_rep), 2):
                total += 1
                agree += by_rep[r1] == by_rep[r2]
        pref_repeat[c] = agree / total if total else None
    ab, ba = prefs.get("preference:ab", {}), prefs.get("preference:ba", {})
    reversals = pairs_n = tie_mismatch = 0
    for k, by_rep in ab.items():
        for rep, side in by_rep.items():
            other = ba.get(k, {}).get(rep)
            if other is None:
                continue
            if "tie" in (side, other):
                tie_mismatch += side != other
                continue
            pairs_n += 1
            reversals += side != other
    counts = Counter(s for d in prefs.values() for by in d.values() for s in by.values())

    return AgreementReport(
        run_id=run_id, validity={c: dict(v) for c, v in sorted(validity.items())},
        passage_repeat=passage_repeat, passage_vs_single=vs_single,
        histograms={c: {g: h[g] for g in range(GRADES)} for c, h in sorted(hist.items())},
        spread=spread, set_repeat=set_repeat, set_order=set_order, preference_repeat=pref_repeat,
        side_reversals=reversals, side_pairs=pairs_n, tie_mismatches=tie_mismatch, preference_counts=dict(counts),
        batch_choice=recommend_batch(passage_repeat, vs_single, planned=conditions.values(), unfinished=unfinished,
                                     exhausted=exhausted),
    )


def run_agreement(run: RunDir) -> AgreementReport:
    plan = load_plan(run)
    book = JobBook.load(run)
    cap = Limits().max_tries
    unfinished = {plan["conditions"][jid] for jid in book.jobs if jid in plan["conditions"]
                  and book.state(jid) not in TERMINAL and book.tries(jid) < cap}
    exhausted = Counter(plan["conditions"][jid] for jid in book.jobs if jid in plan["conditions"]
                        and book.state(jid) not in TERMINAL and book.tries(jid) >= cap)
    return agreement(run.iter(Judgment), plan["conditions"], book.complete_batches(), set(plan["pair_subjects"]),
                     set_origin=plan.get("set_origin", {}), run_id=run.manifest().run_id, unfinished=unfinished,
                     exhausted=exhausted)


def _pct(x: float | None) -> str:
    return "undefined" if x is None else f"{100 * x:.0f}%"


def _k(x: float | None) -> str:
    return "undefined" if x is None else f"{x:.2f}"


def _row(name: str, s: PairStats) -> str:
    return f"| {name} | {s.n} | {_pct(s.exact)} | {_pct(s.within_one)} | {s.severe} | {_k(s.kappa)} |"


def render_report(r: AgreementReport) -> str:
    head = "| | Pairs | Exact | Within one | Severe (≥2) | Weighted κ |\n|---|---|---|---|---|---|"
    lines = [f"# Judge calibration: agreement for `{r.run_id}`", "",
             "Model agreement measures consistency, not whether the grades are right. Every figure below is "
             "computed from this run's judgment records; only completed tries count.", "",
             "## Passage grades: repeated draws of the same input", "", head]
    lines += [_row(c, s) for c, s in r.passage_repeat.items()]
    lines += ["", "## Passage grades: batched against judged alone (medians, manifest pairs only)", "", head]
    lines += [_row(f"{c} vs passage:b1", s) for c, s in r.passage_vs_single.items()]
    bc = r.batch_choice
    if bc:
        rule = bc["rule"]
        lines += ["", "## Batch size", "",
                  f"Proposed: **{bc['batch'] or 'none'}**. You confirm it before the rubric is frozen.", "",
                  f"A size holds when, against judging alone, its grades agree within one grade at least "
                  f"{_pct(rule['within_one_min'])} of the time, differ by two or more at most "
                  f"{_pct(rule['severe_max'])} of the time, and its kappa is at most {rule['kappa_gap_max']} below "
                  f"single-passage repeat kappa ({_k(rule['b1_repeat_kappa'])}). The proposal is the largest "
                  "size that holds with every smaller size holding too.", ""]
        lines += [f"- {c['condition']}: " + ("holds" if c["holds"] else f"does not hold ({c['why']})")
                  for c in bc["checked"]]
    lines += ["", "## Grade distribution", "", "| Condition | 0 | 1 | 2 | 3 | 4 | Spread (sd) |", "|---|---|---|---|---|---|---|"]
    for c, h in r.histograms.items():
        sd = r.spread.get(c)
        lines.append(f"| {c} | " + " | ".join(str(h[g]) for g in range(GRADES)) + f" | {'undefined' if sd is None else f'{sd:.2f}'} |")
    lines += ["", "## Set grades", "", head]
    lines += [_row(f"repeat {c}", s) for c, s in r.set_repeat.items()]
    lines += [_row(f"order: {g} shown vs reversed", s) for g, s in r.set_order.items()]
    lines += ["", "## Preferences", "",
              f"Side reversals: {r.side_reversals} of {r.side_pairs} paired judgments ({_pct(r.reversal_rate)}), "
              "after mapping both orientations back to the runner's order. Pairs where both orientations chose a "
              f"side count; {r.tie_mismatches} more had a tie in one orientation only.", ""]
    lines += [f"- Repeat agreement, {c}: {_pct(v)}" for c, v in sorted(r.preference_repeat.items())]
    if r.preference_counts:
        lines.append("- Choices (runner's order): " + ", ".join(f"{k} {v}" for k, v in sorted(r.preference_counts.items())))
    lines += ["", "## Validity", "", "| Condition | valid | invalid | uncertain | abstained | unjudgeable |", "|---|---|---|---|---|---|"]
    for c, v in r.validity.items():
        lines.append(f"| {c} | " + " | ".join(str(v.get(s, 0)) for s in ("valid", "invalid", "uncertain", "abstained", "unjudgeable")) + " |")
    return "\n".join(lines)


def write_report(run: RunDir) -> AgreementReport:
    r = run_agreement(run)
    atomic_write_text(run.path / "derived" / "calibration_agreement.json", r.to_json() + "\n")
    atomic_write_text(run.path / "derived" / "calibration_agreement.md", render_report(r) + "\n")
    return r
