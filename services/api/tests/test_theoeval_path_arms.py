"""The path-subset arms (#695 experiment 3; gap audit O4): production's control with only
some of its three retrieval paths (direct vector, HyDE, keyword).

Fakes only (the runner-port fakes); no network. Each arm must ask for exactly the paths
it names and nothing else, keep the control's every other setting, and keep the control's
per-path depth, so removing a path never also deepens the others.
"""
from __future__ import annotations

import dataclasses

import pytest

from app.rag.pipelines import runner
from app.rag.pipelines.registry import FASTLANE_CONTROL, PATH_ARMS, RetrievalConfig, path_arm
from tests.runner_scenarios import SCENARIOS, run_scenario
from theoeval.records import ArmConfig
from theoeval.suites.plan import registry_pipeline, retrieval_shape

HEALTHY = next(s for s in SCENARIOS if s.name == "healthy")


def test_there_are_seven_arms_each_the_control_but_for_its_paths():
    assert sorted(PATH_ARMS) == ["001", "010", "011", "100", "101", "110", "111"]
    control_k, _ = runner._pool_sizes(FASTLANE_CONTROL, 3)
    for bits, arm in PATH_ARMS.items():
        query, hyde, fts = (b == "1" for b in bits)
        r = arm.retrieval
        assert (r.query, r.hyde, r.fts) == (query, hyde, fts)
        assert arm.rerank == FASTLANE_CONTROL.rerank, bits
        assert dataclasses.replace(r, query=True, hyde=True, fts=True, retrieval_k_override=None) \
            == FASTLANE_CONTROL.retrieval, bits
        assert runner._pool_sizes(arm, 3)[0] == control_k, bits  # depth pinned, not deepened
        assert registry_pipeline(f"paths_{bits}") is arm and path_arm(bits) is arm


def test_a_retrieval_with_no_path_is_refused():
    with pytest.raises(ValueError, match="at least one path"):
        RetrievalConfig(query=False, hyde=False, fts=False)
    with pytest.raises(ValueError):
        path_arm("000")


def test_production_keeps_every_path():
    assert FASTLANE_CONTROL.retrieval.query and FASTLANE_CONTROL.retrieval.hyde and FASTLANE_CONTROL.retrieval.fts


def _ports(calls) -> dict[str, set]:
    out: dict[str, set] = {"embed": set(), "hyde": set(), "vector": set(), "fts": set()}
    for c in calls:
        if c[0] in out:
            out[c[0]].add(repr(c[1:]))
    return out


@pytest.mark.parametrize("bits", sorted(PATH_ARMS))
async def test_an_arm_asks_for_exactly_its_paths(bits):
    query, hyde, fts = (b == "1" for b in bits)
    snap = await run_scenario(HEALTHY, pipeline=PATH_ARMS[bits])
    assert "error" not in snap, snap.get("error")
    ports = _ports(snap["calls"])
    labels = {c[2] for c in (call for call in snap["calls"] if call[0] == "vector")}
    assert bool(ports["embed"]) == query  # off, the question is not embedded at all
    assert ("query" in labels) == query
    assert bool(ports["hyde"]) == hyde and any(lbl.startswith("hyde") for lbl in labels) == hyde
    assert bool(ports["fts"]) == fts
    assert snap["result"]["chunks"], bits


async def test_all_three_paths_at_the_pinned_depth_is_the_control():
    """paths_111 pins k at the depth the control derives, so it is the control exactly."""
    arm = await run_scenario(HEALTHY, pipeline=PATH_ARMS["111"])
    control = await run_scenario(HEALTHY, pipeline=FASTLANE_CONTROL)
    for snap in (arm, control):
        snap["result"].pop("pipeline", None)
    assert arm == control


def test_each_arm_has_its_own_capture():
    def shape(bits: str):
        query, hyde, fts = (b == "1" for b in bits)
        return retrieval_shape(ArmConfig(arm_id=f"p{bits}", label=bits, hyde=hyde, dedicated_rerank=True,
                                         listwise_rerank=True, pipeline=f"paths_{bits}"))

    shapes = [shape(b) for b in sorted(PATH_ARMS)]
    assert all(isinstance(s, dict) for s in shapes)
    assert len({repr(s) for s in shapes}) == len(shapes)
