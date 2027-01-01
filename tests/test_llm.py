"""Tests for llm.py that need no network: a fake client stands in for the SDK's.

The real call is checked by hand with `uv run python -m secondsmatter.llm`.
"""

from types import SimpleNamespace

import anthropic
import httpx2
import pytest

from secondsmatter import llm

REQUEST = httpx2.Request("POST", "https://api.anthropic.com/v1/messages")


def fake_client(create):
    return SimpleNamespace(messages=SimpleNamespace(create=create))


def status_error(kind, code):
    """The exception the SDK raises when the API answers with this status code."""
    return kind("from the API", response=httpx2.Response(code, request=REQUEST), body=None)


# Break caught: an SDK exception escapes llm.py, so the agent would have to
# import `anthropic` to catch it (breaking the layer rule, D12) or crash. Or the person is
# told to wait when the spending limit is reached: that is a 429 too, and no wait fixes it.
@pytest.mark.parametrize(
    ("failure", "message"),
    [
        (anthropic.APIConnectionError(request=REQUEST), "network"),
        (status_error(anthropic.AuthenticationError, 401), "API key"),
        (status_error(anthropic.RateLimitError, 429), "Wait a minute"),
        (status_error(anthropic.EnforcedSpendLimitReachedError, 429), "spending limit"),
        (status_error(anthropic.InternalServerError, 500), "500"),
    ],
)
def test_api_failures_become_model_error(monkeypatch, failure, message):
    def create(**kwargs):
        raise failure

    monkeypatch.setattr(llm, "_client", lambda: fake_client(create))

    with pytest.raises(llm.ModelError, match=message):
        llm.send([{"role": "user", "content": "hi"}], [])
