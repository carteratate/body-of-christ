import os

import pytest

from config import Settings, _env_bool


def _base_kwargs(**overrides):
    kwargs = dict(
        DATABASE_URL="postgres://x",
        OPENAI_API_KEY="sk-x",
        QDRANT_URL="https://q",
        QDRANT_API_KEY="qk",
    )
    kwargs.update(overrides)
    return kwargs


def test_require_anthropic_raises_when_missing():
    s = Settings(**_base_kwargs(ANTHROPIC_API_KEY=None))
    with pytest.raises(EnvironmentError):
        s.require_anthropic()


def test_per_pass_temperature_defaults():
    s = Settings(**_base_kwargs())
    # Pass 1 must stay None: Opus 5 removed `temperature`, so sending it at all
    # is a 400, and client.py omits the parameter entirely when it is None.
    assert s.PASS1_TEMPERATURE is None
    assert s.PASS2_TEMPERATURE == 0.0
    assert s.PASS3_TEMPERATURE == 0.3


def test_pass1_thinking_defaults_off_at_default_effort():
    s = Settings(**_base_kwargs())
    # Opus 5 thinks by default and max_tokens caps thinking + output together,
    # so Pass 1 disables it to protect a 4096-token tool payload. Disabling is
    # only legal at effort `high` or below, and None means "omit" (API default
    # `high`) — so these two defaults are only valid together.
    assert s.PASS1_THINKING is False
    assert s.PASS1_EFFORT is None


@pytest.mark.parametrize("value,expected", [
    ("1", True), ("true", True), ("True", True), ("yes", True), ("on", True),
    ("0", False), ("false", False), ("no", False), ("", False),
])
def test_env_bool_parses_common_truthy_falsy_strings(value, expected):
    os.environ["_TEST_ENV_BOOL"] = value
    try:
        assert _env_bool("_TEST_ENV_BOOL", False) is expected
    finally:
        del os.environ["_TEST_ENV_BOOL"]


def test_env_bool_uses_default_when_unset():
    os.environ.pop("_TEST_ENV_BOOL_UNSET", None)
    assert _env_bool("_TEST_ENV_BOOL_UNSET", True) is True
    assert _env_bool("_TEST_ENV_BOOL_UNSET", False) is False
