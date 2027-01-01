"""Tests for the traces, offline: the spans the Langfuse SDK would send, read from memory."""

from types import SimpleNamespace

import anthropic
import httpx2
import pytest
from opentelemetry.trace import StatusCode

from secondsmatter import llm, tools
from secondsmatter.agent import Conversation, resolve_pending, run_turn
from secondsmatter.places import Place
from secondsmatter.schemas import IncidentDraft

INCIDENT = {
    "call_type": "Medical Incident",
    "location_text": "Zebra Street",
    "summary": "Adult collapsed.",
}


def reply(stop_reason, *blocks):
    return SimpleNamespace(
        stop_reason=stop_reason,
        content=list(blocks),
        model="claude-test",
        usage=SimpleNamespace(input_tokens=11, output_tokens=7),
    )


def text(value):
    return SimpleNamespace(type="text", text=value)


def tool_use(name, tool_input):
    return SimpleNamespace(type="tool_use", id="toolu_01", name=name, input=tool_input)


@pytest.fixture
def script(monkeypatch):
    """script(...) makes the SDK client answer with these replies, in order. The real
    llm.send runs, because that is where a model call is traced."""

    def use(*replies):
        steps = list(replies)

        def create(**kwargs):
            step = steps.pop(0)
            if isinstance(step, Exception):
                raise step
            return step

        client = SimpleNamespace(messages=SimpleNamespace(create=create))
        monkeypatch.setattr(llm, "_client", lambda: client)

    return use


# Break caught: a message produces several unconnected traces, a model or tool call is
# missing from it, or the conversation id or the tokens are lost (component 6).
def test_a_message_is_one_trace_with_every_call_inside(script, spans):
    script(reply("tool_use", tool_use("extract_incident", INCIDENT)), reply("end_turn", text("Ok.")))
    conversation = Conversation()

    run_turn(conversation, "Collapse at Zebra Street.")

    first, tool, second, root = spans()
    assert root.parent is None
    for child, kind in ((first, "generation"), (tool, "tool"), (second, "generation")):
        assert child.parent == root.context
        assert child.attributes["langfuse.observation.type"] == kind
    assert '"input": 11' in first.attributes["langfuse.observation.usage_details"]
    assert first.attributes["langfuse.observation.model.name"] == "claude-test"
    assert {span.attributes["session.id"] for span in (first, tool, second, root)} == {
        conversation.id
    }


# Break caught: the deployed app, where TRACE_CONTENT is not true, sends what people wrote
# to a third party (D10); or a local trace is empty and cannot be debugged.
@pytest.mark.parametrize(("setting", "recorded"), [("", False), ("true", True)])
def test_words_are_traced_only_when_turned_on(monkeypatch, script, spans, setting, recorded):
    monkeypatch.setenv("TRACE_CONTENT", setting)
    script(
        reply("tool_use", tool_use("extract_incident", INCIDENT)),
        reply("end_turn", text("Recorded at Zebra Street.")),
    )

    run_turn(Conversation(), "Collapse at Zebra Street.")

    exported = "".join(span.to_json() for span in spans())
    assert ("Zebra" in exported) is recorded


# Break caught: a failure the code handled looks like a success in Langfuse, or the error's
# own text, which can quote what was sent, leaves with content off.
def test_a_failed_model_call_is_marked_without_the_error_text(monkeypatch, script, spans):
    monkeypatch.setenv("TRACE_CONTENT", "false")
    request = httpx2.Request("POST", "https://api.anthropic.com/v1/messages")
    script(
        anthropic.InternalServerError(
            "Zebra Street", response=httpx2.Response(500, request=request), body=None
        )
    )

    result = run_turn(Conversation(), "Collapse at Zebra Street.")

    assert result.outcome == "model_error"
    generation, root = spans()
    assert generation.status.status_code is StatusCode.ERROR
    assert generation.status.description == "InternalServerError"
    assert root.status.status_code is StatusCode.ERROR
    assert root.status.description == "model_error"
    assert "Zebra" not in generation.to_json() + root.to_json()


# Break caught: a fault in a tool ends the turn, or looks in Langfuse like a tool that only said no,
# or its text, which can quote what was written, leaves with content off.
def test_a_tool_that_breaks_is_marked_with_the_type_of_the_error(monkeypatch, script, spans):
    def broken(*words):
        raise KeyError(*words)

    monkeypatch.setenv("TRACE_CONTENT", "false")
    monkeypatch.setattr(tools, "find_places", broken)
    script(
        reply("tool_use", tool_use("find_location", {"place_name": "Zebra Street"})),
        reply("end_turn", text("I could not search.")),
    )

    result = run_turn(Conversation(), "Collapse at Zebra Street.")

    assert result.outcome == "answered"
    exported = spans()
    assert exported[1].status.status_code is StatusCode.ERROR
    assert exported[1].status.description == "KeyError"
    assert "Zebra" not in "".join(span.to_json() for span in exported)


# Break caught: the pause for a person shows up as a failure in Langfuse, the decision is not
# traced, or a declined dispatch cannot be told from one that was sent.
@pytest.mark.parametrize(("approved", "message"), [(True, None), (False, "declined")])
def test_a_dispatch_is_a_pause_and_then_a_decision(script, spans, approved, message):
    script(
        reply("tool_use", tool_use("confirm_dispatch", {"unit_id": "M556"})),
        reply("end_turn", text("Ok.")),
    )
    conversation = Conversation()
    conversation.state.incident = IncidentDraft("Medical Incident", "5th", "Fall.", None, 2)
    conversation.state.place = Place("c-1", "5TH / MARKET", "South of Market", 37.784, -122.408)

    assert run_turn(conversation, "Send M556.").outcome == "needs_confirmation"
    _, pause = spans()
    resolve_pending(conversation, approved)

    tool, _, decision = spans()[2:]
    assert pause.status.status_code is not StatusCode.ERROR
    assert decision.parent is None  # a trace of its own, in the same conversation
    assert decision.attributes["session.id"] == pause.attributes["session.id"]
    assert tool.status.status_code is not StatusCode.ERROR
    assert tool.attributes.get("langfuse.observation.status_message") == message
