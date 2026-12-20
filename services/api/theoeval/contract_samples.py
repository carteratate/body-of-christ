"""Samples of the read API's JSON, committed beside the dashboard's types (G28).

The dashboard's ``src/lib/types.ts`` mirrors these payloads by hand. Two checks keep them
together:

- ``src/lib/contract.test.ts`` imports the samples written here and assigns each to its
  TypeScript type, so ``tsc`` fails when the dashboard expects a field the API no longer
  sends, or a type it no longer has;
- ``tests/test_theoeval_contract_samples.py`` rebuilds the samples and fails when their
  shape (keys and JSON types) differs from the committed ones, so a change to a view must
  refresh them, which makes ``tsc`` look at it.

Refresh after changing a view:

    cd services/api && .venv/bin/python -m theoeval.contract_samples --write

Everything is built offline from the synthetic and sample runs in a temporary home.
"""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient

REPO = Path(__file__).resolve().parents[3]
OUT = REPO / "apps" / "eval-dashboard" / "src" / "lib" / "contract"
MAX_ITEMS = 3
MAX_CHARS = 40


def _trim(v: Any) -> Any:
    """Small and stable: lists keep their first items, long strings are cut."""
    if isinstance(v, dict):
        return {k: _trim(x) for k, x in v.items()}
    if isinstance(v, list):
        return [_trim(x) for x in v[:MAX_ITEMS]]
    if isinstance(v, str) and len(v) > MAX_CHARS:
        return v[:MAX_CHARS]
    return v


def build() -> dict[str, Any]:
    from theoeval.judging_sample import run_judging_sample
    from theoeval.readapi import make_app
    from theoeval.synthetic import run_synthetic

    with tempfile.TemporaryDirectory(prefix="theoeval-contract-") as tmp:
        home = Path(tmp)
        run_synthetic(home=home, run_id="contract-syn", n_cases=5, seed=0)
        judging = run_judging_sample(home, run_id="contract-judging")
        client = TestClient(make_app(home))

        def get(path: str, **params: Any) -> Any:
            r = client.get(path, params=params)
            if r.status_code != 200:
                raise RuntimeError(f"{path}: {r.status_code} {r.text[:200]}")
            return r.json()

        syn = "/api/runs/contract-syn"
        attempt = get(f"{syn}/views/latency")["per_arm"]["a111"]["attempts"][0]["attempt_id"]
        case = get(f"/api/runs/{judging.path.name}/cases/fixture-prayer")
        arm = case["arms"][0]
        lost = arm["lost"][0]["passage_id"] if arm["lost"] else arm["displayed"][0]["passage_id"]
        out = {
            "runs": get("/api/runs"),
            "definitions": get("/api/definitions"),
            "overview": get(f"{syn}/views/overview", cost_cap=0.01),
            "quality": get(f"{syn}/views/quality"),
            "trace": get(f"{syn}/views/trace", arm="a111"),
            "latency": get(f"{syn}/views/latency", attempt=attempt),
            "cost": get(f"{syn}/views/cost"),
            "reliability": get(f"/api/runs/{judging.path.name}/views/reliability"),
            "case": case,
            "passage": get(f"/api/runs/{judging.path.name}/attempts/{arm['attempt_id']}/passages/{lost}"),
            "step1_overview": get(f"/api/runs/{judging.path.name}/overview"),
        }
    return {k: _trim(v) for k, v in out.items()}


def shape(v: Any) -> Any:
    """Keys and JSON types, recursively; a list's shape is its items' shapes merged."""
    if isinstance(v, dict):
        return {k: shape(x) for k, x in sorted(v.items())}
    if isinstance(v, list):
        return ["list", sorted({json.dumps(shape(x), sort_keys=True) for x in v})]
    if v is None:
        return "null"
    if isinstance(v, bool):
        return "bool"
    if isinstance(v, (int, float)):
        return "number"
    return "string"


def differences(a: Any, b: Any, path: str = "$") -> list[str]:
    """Where two samples' shapes differ. A null on either side matches any type (a value
    that happens to be missing in one build is not a contract change)."""
    if a == "null" or b == "null":
        return []
    if isinstance(a, dict) and isinstance(b, dict):
        out = [f"{path}.{k}: only in the committed sample" for k in a.keys() - b.keys()]
        out += [f"{path}.{k}: new in the API" for k in b.keys() - a.keys()]
        for k in a.keys() & b.keys():
            out += differences(a[k], b[k], f"{path}.{k}")
        return out
    if isinstance(a, list) and isinstance(b, list):
        ia = [json.loads(x) for x in a[1]]
        ib = [json.loads(x) for x in b[1]]
        if not ia or not ib:
            return []
        # Compare the first item shape of each: lists hold one kind of record here.
        return differences(ia[0], ib[0], f"{path}[]")
    return [] if a == b else [f"{path}: {a} in the committed sample, {b} from the API"]


def write(samples: dict[str, Any], out: Path = OUT) -> None:
    out.mkdir(parents=True, exist_ok=True)
    for name, payload in samples.items():
        (out / f"{name}.json").write_text(json.dumps(payload, indent=1, sort_keys=True, ensure_ascii=False) + "\n",
                                          "utf-8")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m theoeval.contract_samples")
    ap.add_argument("--write", action="store_true", help=f"rewrite the samples under {OUT.relative_to(REPO)}")
    a = ap.parse_args(argv)
    samples = build()
    if a.write:
        write(samples)
        print(f"wrote {len(samples)} samples to {OUT.relative_to(REPO)}")
        return 0
    bad = []
    for name, payload in samples.items():
        path = OUT / f"{name}.json"
        if not path.exists():
            bad.append(f"{name}: no committed sample")
            continue
        bad += [f"{name}: {d}" for d in differences(shape(json.loads(path.read_text("utf-8"))), shape(payload))]
    print("\n".join(bad) or "samples match the API's shapes")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
