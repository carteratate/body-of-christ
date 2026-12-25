"""G28 (#686 gap audit): the dashboard's committed samples of the read API's JSON keep the
API's shape. The dashboard's `contract.check.ts` checks its types against the same samples
with tsc, so the two together tie `types.ts` to the API.

When this fails after a deliberate view change, refresh the samples and let tsc check them:

    cd services/api && .venv/bin/python -m theoeval.contract_samples --write
    cd apps/eval-dashboard && npm run typecheck
"""

from __future__ import annotations

import json
import socket

import pytest

from theoeval.contract_samples import OUT, build, differences, shape


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    def refuse(*_a, **_k):
        raise AssertionError("no network")

    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket, "getaddrinfo", refuse)


@pytest.fixture(scope="module")
def samples():
    return build()


def test_every_sample_is_committed_and_keeps_the_apis_shape(samples):
    problems = []
    for name, payload in samples.items():
        path = OUT / f"{name}.json"
        if not path.exists():
            problems.append(f"{name}: no committed sample")
            continue
        problems += [f"{name}: {d}" for d in differences(shape(json.loads(path.read_text("utf-8"))), shape(payload))]
    assert not problems, "refresh with `python -m theoeval.contract_samples --write`:\n" + "\n".join(problems)


def test_no_stale_sample_is_left_behind(samples):
    assert {p.stem for p in OUT.glob("*.json")} == set(samples)


def test_the_shape_check_notices_a_change():
    a = shape({"x": 1, "y": [{"z": "s"}], "n": None})
    assert differences(a, shape({"x": 1, "y": [{"z": "s"}], "n": 3})) == []  # null matches any type
    assert differences(a, shape({"x": "1", "y": [{"z": "s"}], "n": None})) == ["$.x: number in the committed sample, string from the API"]
    assert differences(a, shape({"x": 1, "y": [{"w": "s"}], "n": None})) == [
        "$.y[].z: only in the committed sample", "$.y[].w: new in the API"]


def test_samples_carry_no_machine_paths(samples):
    text = json.dumps(samples)
    assert "/tmp" not in text and "/home/" not in text


def test_every_field_has_a_value_somewhere_so_tsc_checks_its_type(samples):
    from theoeval.contract_samples import gaps

    # A field always null or always empty types as `null` or `never[]` in TypeScript, which
    # satisfies anything: enrich a sample, or list it in ALLOW_EMPTY with the reason.
    assert gaps(samples) == []


def test_volatile_values_are_fixed_and_lists_compare_every_item():
    from theoeval.contract_samples import VOLATILE, _trim

    t = _trim({"created_at": "2026-12-20T10:00:00", "git_sha": "abc", "x": [{"a": 1}, {"a": 2}, {"a": 3}, {"b": 1}]})
    assert t["created_at"] == VOLATILE["created_at"] and t["git_sha"] == VOLATILE["git_sha"]
    assert {"b": 1} in t["x"]  # kept past MAX_ITEMS because it fills a key the others lack
    a = shape({"y": [{"z": "s"}, {"w": 1}]})
    assert differences(a, shape({"y": [{"z": "s"}]})) == ["$.y[].w: only in the committed sample"]
