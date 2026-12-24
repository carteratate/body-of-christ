"""The trial kit (docs/eval/trials.md): each trial's rehearsal runs every step through the
real command code with stand-ins, and passes. Nothing real runs: the rehearsal blocks the
network and every process but git, and the judge's ``claude`` is a stand-in."""
from __future__ import annotations

import contextlib
import os
import socket

import pytest

from theoeval import trials
from theoeval.__main__ import main


@pytest.mark.parametrize("number", [1, 2, 3])
def test_a_trials_rehearsal_passes_end_to_end(number, tmp_path):
    before = dict(os.environ)
    r = trials.rehearse(number, tmp_path / "home")
    assert r.ok, r.render()
    assert [x.step.kind for x in r.results if x.step.kind != "view"] and all(x.code == 0 for x in r.results)
    assert dict(os.environ) == before  # the stand-ins are undone
    assert socket.socket.connect is not trials._refuse_network
    if number in (1, 2):
        assert r.judge_calls > 0  # the judge ran, against the stand-in
    else:
        assert r.judge_calls == 0


def test_a_rehearsal_starts_no_process_but_git(tmp_path):
    import subprocess

    with trials._stand_ins(tmp_path, 1):
        with pytest.raises(RuntimeError, match="no process but git"):
            subprocess.run(["claude", "--version"])
        with pytest.raises(RuntimeError, match="network"):
            socket.create_connection(("example.com", 443))


def test_every_trial_names_what_it_uses():
    kinds = {n: {s.kind for s in t.steps} for n, t in trials.trials().items()}
    assert "subscription" in kinds[1] and "subscription" in kinds[2] and "paid" in kinds[3]
    assert "paid" not in kinds[1] | kinds[2]


def test_show_prints_every_exact_command(capsys):
    assert main(["trial", "show", "all"]) == 0
    out = capsys.readouterr().out
    for t in trials.trials().values():
        for step in t.steps:
            assert step.args[0] in out
    assert "--extra-usage-off-confirmed YYYY-MM-DD" in out and "--authorized-by Carter" in out


def test_a_rehearsal_that_cannot_set_up_fails_plainly(tmp_path, monkeypatch):
    @contextlib.contextmanager
    def broken(home, number):
        raise RuntimeError("no settings")
        yield

    monkeypatch.setattr(trials, "_stand_ins", broken)
    r = trials.rehearse(3, tmp_path / "home")
    assert not r.ok and "FAILED" in r.render() and "trials worktree" in r.render()


def test_no_module_keeps_the_real_claude_port_during_a_rehearsal(tmp_path):
    import sys

    from theoeval.judge import backend

    real = backend.SubprocessPort
    with trials._stand_ins(tmp_path / "home", 1):
        holding = [n for n, m in list(sys.modules.items())
                   if n.startswith("theoeval") and getattr(m, "SubprocessPort", None) is real]
    assert holding == []


def test_trial_show_names_the_account_on_judging_steps_only():
    import contextlib
    import io

    from theoeval.__main__ import main
    from theoeval.trials import trials

    for account in (None, "$HOME/.claude-b"):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            assert main(["trial", "show", "all", *(["--account", account] if account else [])]) == 0
        lines = out.getvalue().splitlines()
        named = [ln.strip() for ln in lines if "CLAUDE_CONFIG_DIR=" in ln]
        wanted = sum(1 for t in trials().values() for s in t.steps if s.kind == "subscription")
        assert len(named) == wanted
        assert all(ln.startswith(f"CLAUDE_CONFIG_DIR={account or '$HOME/.claude-a'} ") for ln in named)
    for t in trials().values():
        for s in t.steps:
            assert ("CLAUDE_CONFIG_DIR=" in s.command(**_values())) == (s.kind == "subscription"), s


def _values():
    return {"date": "D", "cap": "10", "who": "w", "case": "c", "usage_before": "S/W", "usage_after": "S/W"}


def test_trial_show_takes_a_or_b_as_shorthand_and_refuses_what_the_preflight_would():
    import contextlib
    import io

    import pytest

    from theoeval.__main__ import main

    for given, printed in (("a", "$HOME/.claude-a"), ("b", "$HOME/.claude-b"), ("/srv/claude", "/srv/claude"),
                           ("$HOME/.claude-x", "$HOME/.claude-x")):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            assert main(["trial", "show", "1", "--account", given]) == 0
        named = [ln.strip() for ln in out.getvalue().splitlines() if "CLAUDE_CONFIG_DIR=" in ln]
        assert named and all(ln.startswith(f"CLAUDE_CONFIG_DIR={printed} ") for ln in named)
    for bad in ("c", "claude-b", ".claude-b", "~/.claude-b", "", "HOME/.claude-a", "/srv/my claude",
                "/srv/$(x)", "$HOMEX/.claude-a"):
        err = io.StringIO()
        with contextlib.redirect_stderr(err), pytest.raises(SystemExit) as stop:
            main(["trial", "show", "1", "--account", bad])
        assert stop.value.code == 2 and "not an account" in err.getvalue()


def test_the_doc_gives_exactly_the_commands_trial_show_prints():
    """docs/eval/trials.md is followed word for word: each trial's command lines there must be
    exactly the ones `trial show` prints, in order (both keep YYYY-MM-DD and S/W as typed)."""
    import io
    import re
    from pathlib import Path

    doc = (Path(__file__).resolve().parents[3] / "docs" / "eval" / "trials.md").read_text("utf-8")
    sections = re.split(r"^## Trial (\d+)", doc, flags=re.M)
    assert {int(n) for n in sections[1::2]} == set(trials.trials())  # a renamed heading fails, not skips
    for number, body in zip(sections[1::2], sections[2::2]):
        body = re.split(r"^## ", body, flags=re.M)[0]  # up to the next section, not the end of the file
        documented = [ln.strip() for ln in body.splitlines()
                      if ln.strip().startswith((".venv/bin/python", "CLAUDE_CONFIG_DIR=", "QDRANT_READ_COLLECTION="))]
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            assert main(["trial", "show", number]) == 0
        shown = [ln.strip() for ln in out.getvalue().splitlines()
                 if ln.strip().startswith((".venv/bin/python", "CLAUDE_CONFIG_DIR=", "QDRANT_READ_COLLECTION="))]
        assert documented and documented == shown, f"trial {number}"


def test_after_trial_1_the_question_page_shows_the_judges_grades(tmp_path):
    import json

    from theoeval.artifacts import RunDir
    from theoeval.readapi import RunReader

    home = tmp_path / "home"
    assert trials.rehearse(1, home).ok
    reader = RunReader(RunDir.open(trials.SAMPLE_RUN, home).path)
    arms = reader.case(trials._prayer_case())["arms"]
    assert arms and all(a["set"] for a in arms) and "synthetic:" not in json.dumps([a["set"] for a in arms])
