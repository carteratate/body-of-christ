"""More draws of judged passages: unbiased monitoring and targeted repeats (gap J5).

The plan: "Use median ordinal grades for odd repeats, retain every draw, repeat a random
sample plus borderline and influential cases. Report targeted repeats separately from
unbiased monitoring." :func:`plan_repeats` adds fresh draws to a judging run that already
holds passage grades. It never replaces one; the pool's grade stays the median of every draw.

- **monitor**: a seeded random sample of the judged entries, the same whatever their grades.
  Its agreement is an unbiased estimate of judge variance.
- **targeted**: entries chosen *because* of their grades. They are borderline (draws that
  disagree) or influential (displayed by this run's source: every displayed card enters the
  quality score, so all of them are re-drawn, not only the high ones, which would move their
  grades one way). Their agreement is biased by the choice and is reported apart.

An entry in both groups counts as monitor, and an entry once sampled stays monitor in later
rounds (``repeat_members.json``), so the sample stays unbiased. Each chosen entry
is brought up to ``draws`` valid draws (an odd number, so the median is a draw). Only the
raw variant is repeated. :func:`repeat_report` computes agreement for each group.
"""

from __future__ import annotations

import json
from collections import defaultdict
from dataclasses import asdict, dataclass, field

from theoeval.artifacts import RunDir, atomic_write_text
from theoeval.calibration.agreement import PairStats, _rep_pairs
from theoeval.hashing import sha256
from theoeval.judge.anonymity import TextStore
from theoeval.judge.captured import PLAN, plan_groups
from theoeval.judge.jobs import TERMINAL
from theoeval.judge.jobs import JudgeJob, plan_passage_jobs
from theoeval.judge.pools import Graded, PoolGrades, PoolStore
from theoeval.judge.queue import JobBook, Limits, add_jobs
from theoeval.judge.splitting import Budget
from theoeval.records import Case, Judgment

MONITOR, TARGETED = "repeat:monitor", "repeat:targeted"
REPORT = "repeat_agreement"
MEMBERS = "repeat_members.json"  # "case<TAB>subject" -> group, across rounds


@dataclass
class RepeatPlan:
    jobs: list[JudgeJob]
    chosen: dict[str, list[tuple[str, str, str]]] = field(default_factory=dict)  # group -> (case, subject, why)
    added: int = 0


def _passage_jobs(book: JobBook) -> list[JudgeJob]:
    return [j for j in book.jobs.values() if j.task == "passage" and j.context_variant == "raw" and j.pool_name]


def _grades(run: RunDir, book: JobBook) -> tuple[PoolGrades, str, str]:
    jobs = _passage_jobs(book)
    pools = {(j.pool_name, j.pool_version, j.rubric_version) for j in jobs}
    if len(pools) != 1:
        raise ValueError(f"run {run.path.name} judged {len(pools)} pools or rubrics; repeats need exactly one")
    name, version, rubric = pools.pop()
    assert name is not None and version is not None
    pool = PoolStore(run.path.parent.parent).read(name, version)  # <home>/runs/<run>
    return PoolGrades(pool, list(run.iter(Judgment)), rubric_version=rubric, batches=book.complete_batches()), name, rubric


def plan_repeats(
    run: RunDir, *, cases: dict[str, Case], texts: TextStore, sample_rate: float = 0.1, seed: int = 0,
    draws: int = 3, borderline: bool = True, influential: bool = True, budget: Budget = Budget(),
) -> RepeatPlan:
    if draws < 2 or draws % 2 == 0:
        raise ValueError("draws is odd and at least 3, so the median is one of the draws")
    if not 0 <= sample_rate <= 1:
        raise ValueError("sample_rate is between 0 and 1")
    book = JobBook.load(run)
    grades, _, _ = _grades(run, book)
    source = run.manifest().parent_run_id
    first = 1 + max((j.repetition for j in _passage_jobs(book)), default=-1)
    model_effort = {(j.model, j.effort) for j in _passage_jobs(book)}
    if len(model_effort) != 1:
        raise ValueError("the run's passage jobs name more than one model and effort")
    model, effort = model_effort.pop()

    # Draws still to come: items of open raw passage jobs that have tries left. A second
    # `repeat` before judging must not plan them again.
    cap = Limits().max_tries
    pending: dict[tuple[str, str], int] = defaultdict(int)
    for jid, j in book.jobs.items():
        if (j.task == "passage" and j.context_variant == "raw" and book.state(jid) not in TERMINAL
                and book.tries(jid) < cap):
            for it in j.items:
                pending[(j.case_id, it.subject_hash)] += 1
    members = _members(run)
    chosen: dict[str, list[tuple[str, str, str]]] = {MONITOR: [], TARGETED: []}
    need: dict[tuple[str, str], dict[str, int]] = defaultdict(dict)  # (case, group) -> subject -> more draws
    for e in grades.pool.entries:
        if e.case_id not in cases:
            continue
        g = grades.grade(e.case_id, e.passage)
        if not isinstance(g, Graded):
            continue  # only judged entries are repeated; the rest await their first draw
        key = _key(e.case_id, e.subject_hash)
        # The sample is drawn before anything about the entry is looked at, and an entry once
        # sampled stays monitor, so the monitor figure never depends on grades. It gets draws
        # only in a round whose sample takes it again; in any other round it is left alone,
        # never targeted.
        sampled_now = int(sha256(f"{seed}:{e.case_id}:{e.subject_hash}")[:8], 16) / 0x100000000 < sample_rate
        if sampled_now:
            members[key] = MONITOR
        elif members.get(key) == MONITOR:
            continue
        why = []
        if borderline and len(set(g.draws)) > 1:
            why.append("borderline: draws disagree")
        # Every displayed card enters the quality score, whatever its grade: re-drawing only
        # the high ones would move displayed grades one way.
        if influential and any(pv.displayed and (source is None or pv.run_id == source) for pv in e.provenance):
            why.append("influential: displayed")
        if members.get(key) == MONITOR:
            group, reason = MONITOR, "random sample"
        elif why:
            group, reason = TARGETED, "; ".join(why)
        else:
            continue
        more = draws - len(g.draws) - pending[(e.case_id, e.subject_hash)]
        if more <= 0:
            continue
        if group == TARGETED:  # a member only once it gets draws chosen for its grades
            members.setdefault(key, TARGETED)
        chosen[group].append((e.case_id, e.subject_hash, reason))
        need[(e.case_id, group)][e.subject_hash] = more

    jobs: list[JudgeJob] = []
    groups: dict[str, str] = {}
    for (case_id, group), subjects in sorted(need.items()):
        # Plan in rounds of one more draw, so an entry needing two draws gets two jobs.
        for k in range(max(subjects.values())):
            only = {s for s, n in subjects.items() if n > k}
            for j in plan_passage_jobs(run_id=run.manifest().run_id, case=cases[case_id], pool=grades.pool,
                                       texts=texts, model=model, effort=effort, budget=budget, repetitions=1,
                                       variants=("raw",), only=only, plan_tag=f":{group}",
                                       first_repetition=first + k):
                groups[j.job_id] = group
                jobs.append(j)
    added = add_jobs(run, jobs)
    known = plan_groups(run)
    known.update(groups)
    atomic_write_text(run.path / PLAN, json.dumps(known, indent=0, sort_keys=True) + "\n")
    atomic_write_text(run.path / MEMBERS, json.dumps(members, indent=0, sort_keys=True) + "\n")
    return RepeatPlan(jobs=jobs, chosen=chosen, added=added)


def _key(case_id: str, subject: str) -> str:
    return f"{case_id}\t{subject}"


def _members(run: RunDir) -> dict[str, str]:
    """Each repeated entry's group, kept across rounds (monitor wins once sampled)."""
    path = run.path / MEMBERS
    return json.loads(path.read_text()) if path.exists() else {}


@dataclass
class RepeatReport:
    version: str
    run_id: str
    monitor: PairStats
    targeted: PairStats
    subjects: dict[str, int]  # group -> entries with two or more draws

    def to_json(self) -> str:
        return json.dumps(asdict(self), indent=1, sort_keys=True)


def repeat_report(run: RunDir) -> RepeatReport:
    """Agreement among the draws of each group's entries, all draws counted (first ones too),
    from completed tries only. Monitor first: it is the estimate to quote."""
    book = JobBook.load(run)
    member = {tuple(k.split("\t", 1)): g for k, g in _members(run).items()}
    draws: dict[str, dict[tuple, dict[int, int]]] = {MONITOR: {}, TARGETED: {}}
    complete = book.complete_batches()
    for j in run.iter(Judgment):
        key = (j.case_id, j.subject_hash)
        if (j.task != "passage" or j.status != "valid" or j.grade is None or key not in member
                or (j.batch_id is not None and j.batch_id not in complete)):
            continue
        draws[member[key]].setdefault(key, {})[j.repetition] = j.grade
    return RepeatReport(
        version="repeats-v1", run_id=run.manifest().run_id,
        monitor=PairStats.of(_rep_pairs(draws[MONITOR])), targeted=PairStats.of(_rep_pairs(draws[TARGETED])),
        subjects={g: sum(1 for d in v.values() if len(d) >= 2) for g, v in draws.items()},
    )


def render_repeats(r: RepeatReport) -> str:
    def row(name: str, s: PairStats, n: int) -> str:
        pct = (lambda x: "—" if x is None else f"{x:.0%}")
        k = "—" if s.kappa is None else f"{s.kappa:.2f}"
        return f"| {name} | {n} | {s.n} | {pct(s.exact)} | {pct(s.within_one)} | {s.severe} | {k} |"
    return "\n".join([
        f"# Repeat agreement: `{r.run_id}`", "",
        "Monitor is a random sample: quote it as the judge's variance. Targeted entries were chosen for "
        "disagreeing draws or for being displayed; the disagreeing ones bias their agreement low, so it is "
        "shown apart. "
        "Agreement measures consistency, not whether the grades are right.", "",
        "| Group | Entries | Pairs | Exact | Within one | Severe (≥2) | Weighted κ |", "|---|---|---|---|---|---|---|",
        row("monitor", r.monitor, r.subjects[MONITOR]), row("targeted", r.targeted, r.subjects[TARGETED]),
    ])


def write_repeat_report(run: RunDir) -> RepeatReport:
    r = repeat_report(run)
    (run.path / "derived").mkdir(exist_ok=True)
    atomic_write_text(run.path / "derived" / f"{REPORT}.json", r.to_json() + "\n")
    atomic_write_text(run.path / "derived" / f"{REPORT}.md", render_repeats(r) + "\n")
    return r
