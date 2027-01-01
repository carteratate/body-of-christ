#!/usr/bin/env python3
"""Counts and times for the search animation and its preview, from saved searches.

Reads two saved experiment folders (never writes to them) and writes one small JSON file:
for each search, the steps a live one reports (`src/lib/search-progress.ts`), in the order
and at the moment they happened. It also writes `estimates.json`, which the live animation uses. No passage text and no passage ids.

    python3 apps/web/scripts/build_search_animation_data.py

How a passage is counted. Several searches of a collection often find the same passage.
Each is counted once, for the meaning search that ranked it highest (a tie goes to the
question, then to the earlier made-up answer). Keyword finds were saved without ids, so
keyword search is credited only with passages no meaning search returned. The parts
therefore add up to the whole, and nothing here is estimated except times (see `clock`).
"""
import collections
import json
import random
import statistics
from pathlib import Path

ROOT = Path.home() / ".local/share/theoeval/experiments"
JOURNEY = Path(__file__).resolve().parents[1] / "src/components/search/journey"
OUT = Path(__file__).resolve().parents[1] / "src/components/search/journey/preview/searches.json"

# Thousands of words that search reads, counted in the live library on 31 Dec 2026.
WORDS = {
    "church-fathers": 15686, "theologians": 11920, "papal": 2916, "summa": 2465, "bible": 892,
    "catechism": 446, "roman-curia": 432, "councils": 404, "church-law": 258,
}
KEEP = 0.30  # Luna's floor, and Cohere's (which still sends a collection's best one)

PICKS = [  # key, why it is here
    ("legacy-024", "Nine collections, usual speed"),
    ("legacy-025", "Nine collections, a slow one"),
    ("new-006", "Nine collections, most results from one"),
    ("legacy-037", "Nine collections, few passages good enough"),
    ("legacy-066.narrow", "Three collections, with the Bible"),
    ("legacy-054.narrow", "Three collections, keyword search was slow"),
    ("legacy-041.narrow", "Three collections, quick"),
    ("legacy-065.narrow", "One collection, the quickest"),
    ("legacy-044.narrow", "The Bible alone, eight made-up answers"),
    ("legacy-055.narrow", "Papal documents alone (yellow turning gold)"),
]


def load(path):
    return json.loads(path.read_text())


def timing(key):
    for folder in ("live-timing-5s", "live-timing"):  # the 5 s wait is what is live
        path = ROOT / "exp017" / folder / f"{key}.json"
        if path.exists():
            return load(path)
    return None


def typical_steps(size):
    """The middle value of each step over the timed searches with as many collections."""
    steps = collections.defaultdict(list)
    for folder in ("live-timing", "live-timing-5s"):
        for path in sorted((ROOT / "exp017" / folder).glob("*.json")):
            run = load(path)
            if run["collections"] == size:
                for step in ("embed", "hyde", "retrieve_vector", "retrieve_fts", "rrf",
                             "fetch_positions", "rerank", "named_passages",
                             "named_passages_wait", "dedup", "arrange", "fetch_context"):
                    if step in run["steps"] or step == "named_passages_wait":
                        steps[step].append(run["steps"].get(step, 0.0))
    return {step: statistics.median(values) for step, values in steps.items()}


def final_pick(size):
    """Terra's usual time, and how many passages it shows, with the instructions live since
    31 Dec 2026 (Experiments 022 and 023). Nothing before the final pick changed."""
    runs = [run for folder in ("exp022", "exp023")
            for run in map(load, sorted((ROOT / folder / "lists").rglob("*.json")))
            if len(run["collections"]) == size]
    return (statistics.median(run["timings"]["arrange"] for run in runs),
            statistics.mean(len(run["shown"]) for run in runs))


def count(ids, owner):
    return dict(sorted(collections.Counter(owner[i] for i in ids).items()))


def lanes(col, lists, read):
    """[(kind, passages credited)] over what Cohere read, question first, keyword last."""
    names = [f"{col}/query"] + sorted(
        (n for n in lists if n.startswith(f"{col}/hyde")),
        key=lambda n: int(n.rsplit("_", 1)[1]) if "_" in n.split("/")[1] else 0)
    ranks = [{pid: rank for rank, (pid, _) in enumerate(lists[n])} for n in names]
    credited = [0] * (len(names) + 1)
    for pid in read:
        found = [(r[pid], i) for i, r in enumerate(ranks) if pid in r]
        credited[min(found)[1] if found else -1] += 1
    kinds = ["question"] + ["imagined"] * (len(names) - 1) + ["keyword"]
    return [{"kind": k, "count": c} for k, c in zip(kinds, credited)]


def clock(key, size, cohere_s):
    """When each step finished, in seconds. Steps nest as `runner.py` runs them: keyword
    search and naming start with the question; the meaning searches wait for the made-up
    answers; `rerank` covers Cohere, any wait for the names, and Luna."""
    run = timing(key)
    s = run["steps"] if run else typical_steps(size)
    imagined = s["embed"] + s["hyde"]
    meaning = imagined + s["retrieve_vector"]
    keyword = s["retrieve_fts"]
    found = max(meaning, keyword) + s.get("rrf", 0) + s["fetch_positions"]
    cohere = found + min(cohere_s, s["rerank"] / 2)
    pooled = cohere + s.get("named_passages_wait", 0)
    rated = found + s["rerank"]
    shortlisted = rated + s["dedup"]
    done = shortlisted + s["arrange"] + s.get("fetch_context", 0)
    if run:
        assert abs(done - run["total"]) < 0.25, (key, done, run["total"])
    named = min(s.get("named_passages", pooled), pooled)
    return {"keyword": keyword, "imagined": imagined, "meaning": meaning, "found": found,
            "cohere": cohere, "named": named, "pooled": pooled, "rated": rated,
            "shortlisted": shortlisted, "results": done}, bool(run)


def build(key, note):
    old = load(ROOT / "exp015/searches" / f"{key}.json")["sides"]["new"]
    new = load(ROOT / "exp017/lists/straight" / f"{key}.json")
    cols = new["collections"]
    assert all(old["candidates"].get(c) == new["candidates"].get(c) for c in cols), key

    seats = 10 if len(cols) == 9 else 25
    owner = {p["chunk_id"]: p["collection"] for p in new["pool"]}
    found, sent_ids = {}, set()
    for call in new["cohere"]:
        col, scores = call["collection"], call["scores"]
        read = new["candidates"][col][:len(scores)]
        found[col] = lanes(col, old["lists"], read)
        assert sum(x["count"] for x in found[col]) == len(read)
        best = sorted(range(len(read)), key=lambda i: -scores[i])[:seats]
        sent_ids |= {read[i] for n, i in enumerate(best) if n == 0 or scores[i] >= KEEP}
    assert sent_ids <= set(owner), (key, "Cohere's picks are all rated by Luna")
    joined = set(owner) - sent_ids
    assert joined <= set(new["extra"]["straight"]), (key, "anything else rated was named")

    order = new["card_orders"][0]
    scores = {order[r["position"]]: r["score"]
              for r in json.loads(new["calls"][0]["text"])["results"]}
    assert set(scores) == set(owner)
    kept = [i for i, score in scores.items() if score >= KEEP]
    shortlist = new["card_orders"][1]
    shown = [p["chunk_id"] for p in new["shown"]]
    assert shown == [shortlist[p] for p in json.loads(new["calls"][1]["text"])["positions"]]
    assert set(shown) <= set(shortlist) <= set(kept)

    # How long Cohere took is saved only in the earlier run of the same search.
    cohere_s = max(c["ended"] for c in old["cohere"]) - min(c["began"] for c in old["cohere"])
    at, timed = clock(key, len(cols), cohere_s)

    def event(kind, step, **data):
        return {"type": kind, "at": round(at[step], 2) if step else 0, **data}

    # Made up: the saved runs recorded only when the last sample passage was written. They are
    # written side by side, so each gets its own share of that time, and the slowest all of it.
    # The Bible's wait for its kinds of book to be picked, unless it is searched alone.
    made_up = random.Random(key)
    samples = {c: sum(x["kind"] == "imagined" for x in found[c]) for c in cols}
    share = {(c, i): made_up.uniform(0.7 if c == "bible" and len(cols) > 1 else 0.45, 1)
             for c in cols for i in range(samples[c])}
    slowest = max(share.values())
    written = [{"type": "written", "at": round(at["imagined"] * part / slowest, 2),
                "collection": c, "sample": i} for (c, i), part in share.items()]

    events = [
        *written,
        event("started", None, collections=cols),
        event("planned", None, samples=samples),
        event("keyword", "keyword"),
        event("found", "found", collections=found),
        event("scored", "cohere", sent=count(sent_ids, owner)),
        event("named", "named"),
        event("pooled", "pooled", total=len(owner), joined=len(joined)),
        event("rated", "rated", kept=len(kept)),
        event("results", "results", count=len(shown)),
    ]
    events.sort(key=lambda e: e["at"])  # stable, so equal moments keep the order above
    return {"key": key, "question": new["question"], "note": note,
            "ownTimes": timed, "shown": [owner[i] for i in shown], "events": events}


def estimates():
    """What a typical search looks like, so a funnel can set off before its count is in.

    From all 75 saved searches: each search's usual share of a collection's passages and the
    most it ever had (the room its bubble is given), and by number of collections, the usual
    count and moment of each step."""
    keys = sorted(p.stem for p in (ROOT / "exp017/lists/straight").glob("*.json"))
    runs = [build(key, "") for key in keys]
    lanes, sizes = collections.defaultdict(list), collections.defaultdict(list)
    for run in runs:
        e = {x["type"]: x for x in run["events"]}
        for col, found in e["found"]["collections"].items():
            counts = [x["count"] for x in found]
            lanes[f"{col}/{len(counts)}"].append(counts)
        sizes[len(e["started"]["collections"])].append(e)
    mean = statistics.mean
    out = {"words": WORDS, "lanes": {}, "sizes": {}}
    for name, rows in sorted(lanes.items()):
        out["lanes"][name] = {"usual": [round(mean(c), 1) for c in zip(*rows)],
                              "most": [max(c) for c in zip(*rows)]}
    for size, events in sorted(sizes.items()):
        typical = clock("none", size, mean([0.7, 0.9]))[0]
        picking, shown = final_pick(size)
        typical["results"] += picking - typical_steps(size)["arrange"]
        out["sizes"][size] = {
            "at": {k: round(typical[v], 1) for k, v in {
                "written": "imagined", "found": "found", "named": "named", "rated": "rated", "results": "results"}.items()},
            "sent": round(mean(sum(e["scored"]["sent"].values()) for e in events) / size, 1),
            "joined": round(mean(e["pooled"]["joined"] for e in events), 1),
            "kept": round(mean(e["rated"]["kept"] for e in events), 1),
            "shown": round(shown, 1),
        }
    (JOURNEY / "estimates.json").write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps(out))


def main():
    estimates()
    searches = [build(key, note) for key, note in PICKS]
    OUT.write_text(json.dumps(searches, ensure_ascii=False, separators=(",", ":")) + "\n")
    print(f"{OUT}: {OUT.stat().st_size / 1024:.1f} KB")
    for s in searches:
        e = {x["type"]: x for x in s["events"]}
        f = e["found"]["collections"].values()
        print(f"{s['key']:18} {e['results']['at']:5.1f}s own={s['ownTimes']!s:5}",
              "read", sum(x["count"] for lanes in f for x in lanes),
              "sent", sum(e["scored"]["sent"].values()), "+named", e["pooled"]["joined"],
              "kept", e["rated"]["kept"], "shown", e["results"]["count"],
              {k: x["at"] for k, x in e.items()})
        print("    ", {c: [l["count"] for l in x] for c, x in e["found"]["collections"].items()})


if __name__ == "__main__":
    main()
