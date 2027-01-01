"""Tracing: the record of what the code did, sent to Langfuse (D10).

This is the only module that imports `langfuse`. One dispatcher message is one trace:
the turn is its root, and each model request and tool call is a timed step inside it.

What people wrote, what the model answered and what the tools exchanged are recorded only
when TRACE_CONTENT is true. The steps, times, tokens and outcomes are always recorded.
Without Langfuse keys tracing is off, and the application works the same.

The pattern follows the Capstone Handbook, chapter 7, and its expense-agent example.
"""

from collections.abc import Iterator
from contextlib import contextmanager
from functools import lru_cache
from typing import Any

from langfuse import Langfuse, propagate_attributes

from secondsmatter.config import get_settings


@lru_cache(maxsize=1)
def _client() -> Langfuse:
    """The Langfuse client, built once per process, on first use.

    With keys, the SDK reads them, the address and the environment name from the
    environment itself, so they never pass through our code. Without keys it gets
    stand-ins and is switched off; otherwise it would warn on every use.
    """
    if get_settings().tracing_on:
        return Langfuse()
    return Langfuse(public_key="none", secret_key="none", tracing_enabled=False)


def _content(value: Any) -> Any:
    """The value if words may be recorded, else None, which the SDK leaves out."""
    return value if get_settings().trace_content else None


@contextmanager
def _step(**details) -> Iterator[Any]:
    """Open one timed step. If the code inside raises, the step is marked as failed with
    the error's type, and the error carries on.

    The error is raised again only after the step is closed. Letting it pass through
    the SDK would record its message, which can quote what the dispatcher wrote.
    """
    failure = None
    with _client().start_as_current_observation(**details) as step:
        try:
            yield step
        except Exception as error:
            failure = error
            step.update(level="ERROR", status_message=type(error).__name__)
    if failure is not None:
        raise failure


@contextmanager
def agent_turn(message: str, conversation_id: str) -> Iterator[Any]:
    """The root of one message's trace. Steps opened inside it become its children, and
    all of them carry the conversation id, so one conversation can be found as a whole."""
    with propagate_attributes(session_id=conversation_id):
        with _step(as_type="agent", name="secondsmatter", input=_content(message)) as turn:
            yield turn


def end_turn(turn: Any, outcome: str, rounds: int, answer: str) -> None:
    """Record how the turn ended. Anything but an answer, or a pause for a person to
    confirm, is marked ERROR, so that a filter in Langfuse finds it."""
    failed = outcome not in ("answered", "needs_confirmation")
    turn.update(
        output=_content(answer),
        metadata={"outcome": outcome, "rounds": rounds},
        level="ERROR" if failed else None,
        status_message=outcome if failed else None,
    )


def model_call(model: str, messages: list):
    """One request to the model. Used with `with`, around the request."""
    return _step(
        as_type="generation", name="messages.create", model=model, input=_content(messages)
    )


def model_result(step: Any, reply: Any) -> None:
    """The model that answered, why it stopped, and the tokens billed. Thinking is
    already counted in the output tokens."""
    step.update(
        model=reply.model,
        output=_content(reply.content),
        metadata={"stop_reason": reply.stop_reason},
        usage_details={"input": reply.usage.input_tokens, "output": reply.usage.output_tokens},
    )


def tool_call(name: str, call_id: str, tool_input: dict):
    """One tool run, with the id the model gave the call. Used with `with`."""
    return _step(
        as_type="tool", name=name, input=_content(tool_input), metadata={"call_id": call_id}
    )


def tool_result(step: Any, result: dict) -> None:
    """What the tool returned. A returned error (D11) is marked with a fixed label: its
    text can quote the input, so it stays with the content. So is a dispatch that a person
    declined, to tell it from one that was sent. A tool that broke is marked with the type
    of the exception, to tell a fault of ours from a tool that said no."""
    status = result.get("status")
    labels = {"error": result.get("exception", "tool_error"), "declined": "declined"}
    step.update(
        output=_content(result),
        level="ERROR" if status == "error" else None,
        status_message=labels.get(status),
    )
