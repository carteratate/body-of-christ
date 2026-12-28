"""How two setups' rankings of the same candidates differ, whatever threshold follows.

Everything is read from a finished run and its passages' grades. A passage's *place* is where its
score puts it among the question's candidates, from 0 (lowest) to 100 (highest), ties sharing a
place, so two models that use the scale differently can be compared. ``tilt`` is a model's place
minus the grade's place, averaged: above 0, the model puts such passages too high.

These are differences seen, not reasons for them, and many groups are looked at: one whose range
only just leaves 0 is a hint.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Callable, Mapping, Sequence
from math import log2
from pathlib import Path
from statistics import mean
from typing import Any

from theoeval.artifacts import ArtifactError, RunDir
from theoeval.final_selection import analysis
from theoeval.final_selection.weights import paired
from theoeval.threshold_study.study import repeats

TOPS = (3, 5, 10)
FIFTHS = 5
Scores = Mapping[str, float]
Measure = Callable[[Scores, Mapping[str, int]], float | None]


def places(values: Scores) -> dict[str, float]:
    v = list(values.values())
    n = max(1, len(v) - 1)
    return {i: 100 * (sum(o < x for o in v) + 0.5 * (sum(o == x for o in v) - 1)) / n for i, x in values.items()}


def ordered(scores: Scores, grades: Mapping[str, int]) -> float | None:
    """Of the pairs with different grades, the share put in the right order; a tie counts half."""
    ids = list(grades)
    got = [0.5 if scores[a] == scores[b] else float(scores[a] > scores[b]) for a in ids for b in ids if grades[a] > grades[b]]
    return 100 * mean(got) if got else None


def ndcg(scores: Scores, grades: Mapping[str, int], n: int) -> float | None:
    """How close the first ``n`` by score alone come to the best ``n`` there are, the first counting
    most. Passages with the same score share the places they fill, so luck in a tie changes nothing."""
    worth = [2 ** grades[i] - 1.0 for i in sorted(scores, key=lambda i: -scores[i])]
    level = sorted(scores.values(), reverse=True)
    even = [mean(w for w, s in zip(worth, level, strict=True) if s == x) for x in level]
    gain = lambda w: sum(x / log2(k + 2) for k, x in enumerate(w[:n]))  # noqa: E731
    best = gain(sorted(worth, reverse=True))
    return 100 * gain(even) / best if best else None


def noise(answers: Mapping[str, Sequence[Scores]], grades: Mapping[str, Mapping[str, int]],
          measure: Measure = ordered) -> dict[str, float] | None:
    """How much of ``measure`` one answer loses to chance: the average of several answers
    against one. ``endless`` carries that on to infinitely many, chance falling as 1/n."""
    cases = [c for c, a in answers.items() if len(a) > 1]
    if not cases:
        return None
    n = min(len(answers[c]) for c in cases)
    one = mean(measure(a, grades[c]) or 0 for c in cases for a in answers[c][:n])
    avg = mean(measure({i: mean(a[i] for a in answers[c][:n]) for i in grades[c]}, grades[c]) or 0 for c in cases)
    return {"questions": len(cases), "answers": n, "one": one, "averaged": avg, "endless": one + (avg - one) / (1 - 1 / n)}


def head(n: int) -> Measure:
    return lambda s, g: ndcg(s, g, n)


def tilts(rows: Sequence[Mapping[str, Any]], by: Callable[[Mapping[str, Any]], str], a: str, b: str,
          families: Mapping[str, str]) -> dict[str, dict[str, Any]]:
    groups: dict[str, dict[str, list[Mapping[str, Any]]]] = defaultdict(lambda: defaultdict(list))
    for r in rows:
        groups[by(r)][r["case_id"]].append(r)
    out = {}
    for name, cases in sorted(groups.items()):
        tilt = {k: mean(mean(r[k] - r["grade_place"] for r in v) for v in cases.values()) for k in (a, b)}
        got = paired({c: mean(r[a] - r[b] for r in v) for c, v in cases.items()}, families)
        out[name] = {"passages": sum(map(len, cases.values())), "questions": len(cases), **tilt,
                     "difference": got["mean"], "interval": got["ranges"][0]}
    return out


def tops(scores: Mapping[str, Scores], grades: Mapping[str, Mapping[str, int]], n: int) -> Counter[int]:
    """Grades of each question's first ``n`` by score alone, before any of the site's rules."""
    out: Counter[int] = Counter()
    for c, s in scores.items():
        out.update(grades[c][i] for i in sorted(s, key=lambda i: -s[i])[:n])
    return out


async def compare(run_id: str, a: str, b: str, home: Path | None = None) -> dict[str, Any]:
    run = RunDir.open(run_id, home)
    ev = analysis._Evidence(run_id, home)
    unknown = {a, b} - {x.arm_id for x in ev.design.arms}
    if unknown:
        raise ArtifactError(f"{run_id} has no setup {', '.join(sorted(unknown))}")
    ranking = {k: ev.design.by_id[k].ranking for k in (a, b)}
    cases = [c for c in sorted(ev.side) if ev.cases[c].profile == "open"
             and len(ev.grades.get(c, {})) == len(ev.side[c]["pool"]) and len(set(ev.grades[c].values())) > 1]
    if not cases:
        raise ArtifactError(f"{run_id}: no open question has every passage graded")
    families = {c: ev.cases[c].family_id or c for c in cases}
    grades = {c: ev.grades[c] for c in cases}
    scores = {k: {c: {i: s for i, s, _ in ev.side[c]["rankings"][ranking[k]]} for c in cases} for k in (a, b)}
    rows = []
    for c in cases:
        f, truth = ev.frozen_for(c), places({i: float(g) for i, g in grades[c].items()})
        at = {k: places(scores[k][c]) for k in (a, b)}
        for n, i in enumerate(f.order):
            rows.append({"case_id": c, "grade": grades[c][i], "grade_place": truth[i], a: at[a][i], b: at[b][i],
                         "collection": f.chunk(i).collection, "fifth": n * FIFTHS // len(f.order), "words": len(f.chunk(i).content.split())})
    long = sorted(r["words"] for r in rows)
    cuts = [long[len(long) * q // FIFTHS] for q in range(1, FIFTHS)]

    def gap(measure: Measure) -> dict[str, Any]:
        v = {k: {c: measure(scores[k][c], grades[c]) or 0.0 for c in cases} for k in (a, b)}
        got = paired({c: v[a][c] - v[b][c] for c in cases}, families)
        return {a: mean(v[a].values()), b: mean(v[b].values()), "difference": got["mean"], "interval": got["ranges"][0],
                "each": {c: v[a][c] - v[b][c] for c in cases}}

    def early(wanted: Callable[[str, str], bool]) -> float | None:
        got = [n < len(ev.frozen_for(c).order) / FIFTHS for c in cases for n, i in enumerate(ev.frozen_for(c).order) if wanted(c, i)]
        return 100 * mean(got) if got else None

    ten = {k: {c: set(sorted(s, key=lambda i: -s[i])[:10]) for c, s in x.items()} for k, x in scores.items()}

    held = await repeats(run, home, {k: ev.design.by_id[k] for k in (a, b)}, grades)
    luck = {}
    for k, draws in held.items():
        answers: dict[str, list[Scores]] = defaultdict(list)
        for _, x in sorted(draws.items()):
            for c, r in x.items():
                answers[c].append({p.chunk_id: p.reranker_score for p in r})
        luck[k] = {"ordering": noise(answers, grades), "first_5": noise(answers, grades, head(5))}
    return {
        "run_id": run.path.name, "setups": [a, b], "questions": len(cases), "noise": luck,
        "ordering": gap(ordered), "first": {str(n): gap(head(n)) for n in TOPS},
        "tops": {k: {str(n): {str(g): tops(scores[k], grades, n)[g] for g in range(5)} for n in TOPS} for k in (a, b)},
        "from_first_fifth": {"exceptional": early(lambda c, i: grades[c][i] == 4),
                             **{k: early(lambda c, i, k=k: i in ten[k][c]) for k in (a, b)}},
        "place_in_prompt": tilts(rows, lambda r: f"fifth {r['fifth'] + 1}", a, b, families),
        "collection": tilts(rows, lambda r: r["collection"], a, b, families),
        "length": tilts(rows, lambda r: f"fifth {1 + sum(r['words'] >= x for x in cuts)}", a, b, families),
        "grade": tilts(rows, lambda r: str(r["grade"]), a, b, families)}


def text(d: Mapping[str, Any]) -> str:
    a, b = d["setups"]
    span = lambda x: f"{x['interval'][0]:+.1f} to {x['interval'][1]:+.1f}" if x["interval"] else "no range"  # noqa: E731
    out = [f"{a} against {b}, {d['questions']} questions of {d['run_id']}",
           f"pairs in the right order: {d['ordering'][a]:.1f}% and {d['ordering'][b]:.1f}% ({span(d['ordering'])}); "
           f"{a} better on {sum(x > 0 for x in d['ordering']['each'].values())}, {b} on {sum(x < 0 for x in d['ordering']['each'].values())}"]
    for n, x in d["first"].items():
        out.append(f"first {n}: {x[a]:.1f} and {x[b]:.1f} of 100 ({span(x)}); grades 4 to 0: "
                   + " and ".join("/".join(str(d["tops"][k][n][str(g)]) for g in range(4, -1, -1)) for k in (a, b)))
    for k, both in d["noise"].items():
        for what, x in both.items():
            if x:
                out.append(f"chance, {what}, {k}: one answer {x['one']:.1f}, {x['answers']} averaged {x['averaged']:.1f}, "
                           f"endlessly many about {x['endless']:.1f} ({x['questions']} questions)")
    out.append("share that stood in the first fifth of the prompt: " + ", ".join(
        f"{'exceptional passages' if k == 'exceptional' else 'first ten of ' + k} {x:.0f}%" for k, x in d["from_first_fifth"].items() if x is not None))
    for name in ("place_in_prompt", "collection", "length", "grade"):
        out.append(f"\n{name.replace('_', ' ')}: tilt of each (+ = too high), then the difference")
        out += [f"  {k:16} {x['passages']:5} passages {x[a]:+6.1f} {x[b]:+6.1f}   {x['difference']:+5.1f} ({span(x)})" for k, x in d[name].items()]
    return "\n".join(out)


__all__ = ["compare", "noise", "ndcg", "ordered", "places", "text", "tilts", "tops"]
