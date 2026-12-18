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


# Break caught: an SDK exception escapes llm.py, so the agent would have to
# import `anthropic` to catch it (breaking the layer rule, D12) or crash.
@pytest.mark.parametrize(
    "failure",
    [
        anthropic.APIConnectionError(request=REQUEST),
        anthropic.AuthenticationError(
            "bad key", response=httpx2.Response(401, request=REQUEST), body=None
        ),
        anthropic.InternalServerError(
            "down", response=httpx2.Response(500, request=REQUEST), body=None
        ),
    ],
)
def test_api_failures_become_model_error(monkeypatch, failure):
    def create(**kwargs):
        raise failure

    monkeypatch.setattr(llm, "_client", lambda: fake_client(create))

    with pytest.raises(llm.ModelError):
        llm.send([{"role": "user", "content": "hi"}], [])
