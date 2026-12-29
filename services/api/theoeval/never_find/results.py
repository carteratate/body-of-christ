"""What is graded, and what the grades say: where great passages die, what Luna's rating hides, and which model finds more."""

from __future__ import annotations

import json
import random
from collections import Counter
from collections.abc import Callable, Iterable, Mapping, Sequence
from pathlib import Path
from typing import Any

from theoeval.artifacts import ArtifactError, atomic_write_text
from theoeval.never_find import EXPERIMENT, embedders, hunt, library, readers, sweep, trace
from theoeval.two_calls.confirm import sign_flip

HIGH, SAMPLE, TOP = 0.90, 300, 10
EXCEPTIONAL, STRONG = 4, 3
MODELS = (library.OURS, *embedders.ALL)
LUCK = 0.10


def lists(key: str, home: Path | None = None) -> dict[str, dict[str, Any]]:
    return json.loads(sweep.path_of("lists", key, home).read_text("utf-8"))


def top(found: Mapping[str, Mapping[str, Any]], model: str, depth: int = TOP) -> set[str]:
    return {i for c in found[model].values() for i in c["all"][:depth]}


def choose(rated: Mapping[str, Mapping[str, float]], tops: Mapping[str, set[str]], finds: Mapping[str, set[str]], graded: Mapping[str, Iterable[str]],
           high: float = HIGH, size: int = SAMPLE) -> tuple[dict[str, list[str]], dict[str, Any]]:
    """What needs a grade, and the random sample of what nobody would otherwise have looked at."""
    first = {k: tops[k] | finds[k] | {i for i, s in r.items() if s >= high} for k, r in rated.items()}
    unseen = sorted((k, i) for k, r in rated.items() for i in r if i not in first[k] and i not in set(graded[k]))
    drawn = sorted(random.Random(f"{EXPERIMENT}:unseen").sample(unseen, min(size, len(unseen))))
    wanted = {k: sorted(v | {i for q, i in drawn if q == k}) for k, v in first.items()}
    return wanted, {"high": high, "unseen": len(unseen), "drawn": drawn}


def sample_path(home: Path | None = None) -> Path:
    return library.folder(home).parent / "sweep" / "sample.json"


def ratings(key: str, home: Path | None = None) -> dict[str, float]:
    return json.loads(sweep.path_of("ratings", key, home).read_text("utf-8"))


async def grades(keys: Sequence[str], home: Path | None = None) -> dict[str, dict[str, int]]:
    """Every grade on file for anything found by anyone."""
    from theoeval.more_ways import library as live_library
    from theoeval.rerankers import study

    ids = {k: set(ratings(k, home)) for k in keys}
    have = await live_library.passages({i for v in ids.values() for i in v})
    return study.grades_of({k: {i: have[i] for i in v if i in have} for k, v in ids.items()}, home=home)


async def queue(keys: Sequence[str], home: Path | None = None) -> None:
    """Prepare the grades still missing, blind. Sends nothing. The sample is drawn once."""
    from theoeval.more_ways import grading

    path = sample_path(home)
    if path.exists():
        raise ArtifactError("the sample is already drawn; judge the run it prepared")
    rated = {k: ratings(k, home) for k in keys}
    finds = {k: {f["id"] for f in hunt.finds(k, home) or []} for k in keys}
    tops = {k: {i for m in MODELS for i in top(lists(k, home), m)} for k in keys}
    wanted, drawn = choose(rated, tops, finds, await grades(keys, home))
    print({"passages": sum(map(len, wanted.values())), "rated high": sum(s >= HIGH for r in rated.values() for s in r.values()), "nobody would look at": drawn["unseen"]})
    await grading.queue("sweep", wanted, home, EXPERIMENT)
    atomic_write_text(path, json.dumps(drawn) + "\n")


# --- reading the grades -----------------------------------------------------------------------


def compare(per: Mapping[str, Mapping[str, set[str]]], graded: Mapping[str, Mapping[str, int]], least: int = EXCEPTIONAL) -> dict[str, Any]:
    """Each model's passages of this grade against ours, every question counted once."""
    held = {m: {k: {i for i in v[m] if graded[k].get(i, 0) >= least} for k, v in per.items()} for m in MODELS}
    out: dict[str, Any] = {}
    for m in MODELS:
        ours = held[library.OURS]
        lean = [len(held[m][k]) - len(ours[k]) for k in per]
        out[m] = {"held": sum(len(v) for v in held[m].values()), "not in ours": sum(len(held[m][k] - ours[k]) for k in per), "only in ours": sum(len(ours[k] - held[m][k]) for k in per)}
        if m != library.OURS:
            out[m] |= {"questions more": sum(x > 0 for x in lean), "questions fewer": sum(x < 0 for x in lean), "chance": sign_flip(lean)}
            out[m]["earns a test"] = sum(lean) > 0 and out[m]["chance"] < LUCK
    return out


def hidden(drawn: Mapping[str, Any], graded: Mapping[str, Mapping[str, int]]) -> dict[str, Any]:
    """From the random sample: about how many great passages nobody looked at."""
    got = Counter(graded[k].get(i) for k, i in drawn["drawn"])
    if None in got:
        raise ArtifactError(f"{got[None]} passages of the sample have no grade yet")
    n = len(drawn["drawn"])
    return {"sample": n, "grades": dict(got), "of": drawn["unseen"], "exceptional, about": drawn["unseen"] * got[EXCEPTIONAL] / n,
            "none seen, still possible up to": drawn["unseen"] * 3 / n if not got[EXCEPTIONAL] else None}


async def read(keys: Sequence[str], home: Path | None = None) -> dict[str, Any]:
    graded, found = await grades(keys, home), {k: lists(k, home) for k in keys}
    where = {k: await trace.of(k, list(graded[k]), home) for k in keys}
    with (library.folder(home) / "catalogue.jsonl").open(encoding="utf-8") as f:
        collection = {r["id"]: r["collection"] for r in map(json.loads, f)}
    hunted = {k: {f["id"] for f in hunt.finds(k, home) or []} for k in keys}
    rated = {k: ratings(k, home) for k in keys}
    tops = {(k, m, d): top(found[k], m, d) for k in keys for m in MODELS for d in (TOP, sweep.KEPT)}
    rows = [{"key": k, "id": i, "grade": g, "where": where[k][i], "collection": collection[i], "rating": rated[k].get(i), "hunted": i in hunted[k],
             **{f"{m} {d}": i in tops[k, m, d] for m in MODELS for d in (TOP, sweep.KEPT)}} for k in keys for i, g in graded[k].items()]
    out: dict[str, Any] = {"rows": rows}
    for name, least in (("exceptional", EXCEPTIONAL), ("strong or better", STRONG)):
        mine = [r for r in rows if r["grade"] >= least]
        never = [r for r in mine if r["where"] == trace.NEVER]
        out[name] = {
            "graded": len(mine), "where": {s: sum(r["where"] == s for r in mine) for s in trace.STEPS},
            "by collection": {c: {s: n for s in trace.STEPS if (n := sum(r["where"] == s and r["collection"] == c for r in mine))} for c in sorted({r["collection"] for r in mine})},
            "found by the hunt alone": sum(r["hunted"] and not any(r[f"{m} {sweep.KEPT}"] for m in MODELS) and r["where"] == trace.NEVER for r in mine),
            "never found": {"all": len(never), "hunted": sum(r["hunted"] for r in never), **{f"{m} {d}": sum(r[f"{m} {d}"] for r in never) for m in MODELS for d in (TOP, sweep.KEPT)}},
            **{f"best {d}": compare({k: {m: tops[k, m, d] for m in MODELS} for k in keys}, graded, least) for d in (TOP, sweep.KEPT)}}
    out["hidden"] = hidden(json.loads(sample_path(home).read_text("utf-8")), graded)
    atomic_write_text(library.folder(home).parent / "results.json", json.dumps(out, indent=1) + "\n")
    return out


def sittings(home: Path | None = None) -> tuple[list[dict[str, Any]], dict[str, str], Callable[[str], str]]:
    """What the two readers read: each question's list, and every exceptional passage readers did not get."""
    rows = json.loads((library.folder(home).parent / "results.json").read_text("utf-8"))["rows"]
    with (library.folder(home) / "catalogue.jsonl").open(encoding="utf-8") as f:
        have = {r["id"]: r for r in map(json.loads, f)}
    jobs, questions = [], {}
    for k in sorted({r["key"] for r in rows}):
        run = sweep.run_of(k, home)
        questions[k], grade = run["question"], {r["id"]: r["grade"] for r in rows if r["key"] == k}
        shown = {c["chunk_id"]: grade.get(c["chunk_id"]) for c in run["shown"]}
        jobs += readers.sittings(k, shown, [i for i, g in grade.items() if g == EXCEPTIONAL and i not in shown])

    def text(i: str) -> str:
        r = have[i]
        return f"{r['collection']} | {r['author']} | {r['title']} | {r['reference']}\n{r['content']}"

    return jobs, questions, text
