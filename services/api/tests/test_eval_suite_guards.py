"""Fail-fast on unrecoverable API errors.

Skipping a query and continuing is right for a transient blip. It is wrong for a
dead credential: the suite pays Cohere and OpenAI in full for every subsequent
query, producing results the judge can never score. This happened live — the
Anthropic balance hit zero mid-run and the suite carried on to the next queries.
"""
from __future__ import annotations

from pathlib import Path

import pytest

from tests.helpers import load_script

suite = load_script(Path(__file__).resolve().parents[1] / "scripts" / "run_eval_suite.py",
                    "run_eval_suite")


@pytest.mark.parametrize("msg", [
    "Judge call failed: Error code: 400 - {'message': 'Your credit balance is too low'}",
    "Error code: 401 - {'type': 'authentication_error'}",
    "Error code: 401 - invalid x-api-key",
    "Error code: 403 - {'type': 'permission_error'}",
])
def test_fatal_errors_abort_the_suite(msg):
    with pytest.raises(SystemExit) as e:
        suite._abort_if_fatal(msg, "q3")
    assert "q3" in str(e.value)


@pytest.mark.parametrize("msg", [
    "Error code: 429 - rate_limit_error",
    "Connection error: temporary failure in name resolution",
    "Request timed out after 300s",
    "",
])
def test_transient_errors_do_not_abort(msg):
    suite._abort_if_fatal(msg, "q3")  # must not raise — these deserve a retry


def test_fatal_match_is_case_insensitive():
    with pytest.raises(SystemExit):
        suite._abort_if_fatal("YOUR CREDIT BALANCE IS TOO LOW", "preflight")
