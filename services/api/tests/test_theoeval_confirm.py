"""Experiment 011, part 2 (theoeval/two_calls/confirm.py): the searches, the rule, and Carter's blind page."""

from __future__ import annotations

import asyncio
import threading
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter

import pytest

from theoeval.artifacts import RunDir
from theoeval.judge.jobs import JudgeJob
from theoeval.two_calls import blind, confirm, rehearsal
from theoeval.two_calls.study import A, B


@pytest.fixture(scope="module")
def home(tmp_path_factory):
    return tmp_path_factory.mktemp("part-2")


@pytest.fixture(scope="module")
def done(home):
    return asyncio.run(rehearsal.rehearse_part_2(home))


# --- the searches -----------------------------------------------------------------------------


# --- the rule ---------------------------------------------------------------------------------


def test_luck_is_worked_out_exactly():
    assert confirm.sign_flip([1.0] * 5) == 2 / 32
    assert confirm.sign_flip([1.0, -1.0]) == 1.0 and confirm.sign_flip([0.0]) == 1.0
    assert confirm.sign_flip([1.0, 0.5]) == 0.5  # +-1.5 in two of four, +-0.5 in the others


def results(wide: str, narrow: str) -> dict[str, str]:
    name = {"+": B, "-": A, "0": "depends_on_order"}
    return {**{f"q{i}": name[x] for i, x in enumerate(wide)}, **{f"q{i}.narrow": name[x] for i, x in enumerate(narrow)}}


def rule(r, *, points=0.5, weak=0.0, failed=0, blind=None, skipped=False):
    return confirm.decide(r, {f"q{i}": points + i / 100 for i in range(5)}, {f"q{i}": weak for i in range(5)}, failed, blind, skipped)


def test_each_question_counts_once():
    assert confirm.by_question(results("++0", "-0")) == {"q0": 0, "q1": 0.5, "q2": 0}


GOOD = results("+" * 12, "+++-")


# --- a rehearsal ------------------------------------------------------------------------------


def test_only_the_lists_are_judged(done, home):
    for g in (confirm.NEW, confirm.NARROWED):
        assert {j.task for j in RunDir.open(f"{confirm.run_of(g)}-judge", home).iter(JudgeJob)} == {"preference"}


def test_a_stopped_session_asks_nothing_twice_and_failed_tries_count_in_the_time(done, home):
    plan = confirm.Plan(home, list(done["searches"]))
    store = confirm.Store(confirm.EXPERIMENT, home)
    k = next(k for k, x in done["searches"].items() if x["fell_back"])
    got = asyncio.run(confirm.answer(plan, store, confirm.Unit(k, B)))
    assert len(got.tries) >= 3 and got.seconds == pytest.approx(sum(t.seconds for t in got.tries))
    assert all(confirm.ended(plan, asyncio.run(confirm.steps(plan, store, u))) for u in (confirm.Unit(k, s) for s in confirm.setups(plan, k)))


# --- the blind page ---------------------------------------------------------------------------


def test_the_page_says_nothing_of_the_setups_and_keeps_each_choice(done, home):
    plan = confirm.Plan(home, list(done["searches"]))
    lists = {k: x["shown"] for k, x in done["searches"].items()}
    keys = blind.chosen(lists)
    assert blind.tally(home, keys) is None
    srv = blind.server(plan, lists, 0, "127.0.0.1")
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        base = f"http://127.0.0.1:{srv.server_address[1]}"
        want: Counter[str] = Counter()
        for n, k in enumerate(keys):
            said = urllib.request.urlopen(f"{base}/{n}").read().decode()
            assert not any(w in said.lower() for w in ("terra", "luna", "live-site", "two-call", "grade", "score"))
            assert plan.frozen[k].chunk(lists[k][blind.left(k)][0]).reference in said.split('id="R"')[0]
            urllib.request.urlopen(f"{base}/{n}", urllib.parse.urlencode({"choice": "left", "note": "<b>"}).encode())
            want[blind.left(k)] += 1
        with pytest.raises(urllib.error.HTTPError):
            urllib.request.urlopen(f"{base}/0", b"choice=neither")
        assert "&lt;b&gt;" in urllib.request.urlopen(f"{base}/0").read().decode()
    finally:
        srv.shutdown()
    assert blind.tally(home, keys) == dict(want)
