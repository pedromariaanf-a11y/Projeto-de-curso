"""Tests for the agent loop, with a fake model in place of the API.

The fake hands back replies written by hand, so each test controls exactly what
the "model" does and checks what our loop does with it. No key and no network:
these run on CI, which has neither. Whether the real model picks the right
tools is measured by the evaluation set (D15), not here.
"""

import json
from types import SimpleNamespace

import pytest

from secondsmatter.agent import Conversation, run_turn
from secondsmatter.llm import ModelError
from secondsmatter.schemas import IncidentDraft

INCIDENT = {
    "call_type": "Medical incident",
    "location_text": "Market St and 5th St",
    "summary": "Adult collapsed on the pavement.",
    "priority": 2,
}


def text(value):
    return SimpleNamespace(type="text", text=value)


def thinking():
    return SimpleNamespace(type="thinking", thinking="", signature="sig")


def tool_use(block_id, name, tool_input):
    return SimpleNamespace(type="tool_use", id=block_id, name=name, input=tool_input)


def reply(stop_reason, *blocks):
    return SimpleNamespace(stop_reason=stop_reason, content=list(blocks))


class FakeModel:
    """Stands in for llm.send: returns the scripted replies in order and records
    what it was sent. An exception in the script is raised instead of returned."""

    def __init__(self, *script):
        self.script = list(script)
        self.calls = []

    def __call__(self, messages, tools):
        self.calls.append({"messages": list(messages), "tools": tools})
        step = self.script.pop(0)
        if isinstance(step, Exception):
            raise step
        return step


def tool_results(message):
    """The tool_result blocks of a message, with their JSON content parsed."""
    return [{**block, "content": json.loads(block["content"])} for block in message["content"]]


def conversation_with_one_turn():
    """A conversation that already holds a completed turn and a recorded draft."""
    conversation = Conversation()
    run_turn(
        conversation,
        "Collapse at Market and 5th, priority 2.",
        send=FakeModel(
            reply("tool_use", tool_use("toolu_00", "extract_incident", INCIDENT)),
            reply("end_turn", text("Recorded.")),
        ),
    )
    return conversation


# Break caught: the simplest turn -- no tool -- is not stored, or its text is lost.
def test_text_answer_completes_the_turn():
    conversation = Conversation()

    result = run_turn(conversation, "Hello", send=FakeModel(reply("end_turn", text("Hi."))))

    assert result.outcome == "answered"
    assert result.text == "Hi."
    assert conversation.messages[0] == {"role": "user", "content": "Hello"}
    assert conversation.messages[1]["role"] == "assistant"
    assert len(conversation.messages) == 2


# Break caught: the tool is not run, the draft is not stored, or the result goes
# back under a different id than the call it answers.
def test_tool_call_runs_the_tool_and_answers_under_the_same_id():
    conversation = Conversation()
    model = FakeModel(
        reply("tool_use", tool_use("toolu_01", "extract_incident", INCIDENT)),
        reply("end_turn", text("Recorded.")),
    )

    result = run_turn(conversation, "Collapse at Market and 5th, priority 2.", send=model)

    assert result.outcome == "answered"
    assert conversation.state.incident == IncidentDraft(**INCIDENT)
    [answer] = tool_results(model.calls[1]["messages"][-1])
    assert answer["type"] == "tool_result"
    assert answer["tool_use_id"] == "toolu_01"
    assert answer["is_error"] is False
    assert answer["content"]["status"] == "recorded"


# Break caught: two tool calls in one reply are answered in two messages, or one
# answer is dropped. The API expects every answer in one message.
def test_parallel_tool_calls_are_answered_together_in_order():
    model = FakeModel(
        reply(
            "tool_use",
            tool_use("toolu_a", "extract_incident", INCIDENT),
            tool_use("toolu_b", "no_such_tool", {}),
        ),
        reply("end_turn", text("Done.")),
    )

    run_turn(Conversation(), "Two things.", send=model)

    answers = tool_results(model.calls[1]["messages"][-1])
    assert [a["tool_use_id"] for a in answers] == ["toolu_a", "toolu_b"]


# Break caught: the model's reply is rebuilt, filtered or stripped of its thinking
# block before it is stored. Haiku 5.5 checks that earlier turns come back exactly
# as it wrote them, and may reject the next request if they do not.
def test_model_reply_is_stored_exactly_as_returned():
    conversation = Conversation()
    first = reply("tool_use", thinking(), tool_use("toolu_01", "extract_incident", INCIDENT))

    run_turn(conversation, "Collapse.", send=FakeModel(first, reply("end_turn", text("Ok."))))

    assert conversation.messages[1]["content"] is first.content


# Break caught: a turn that did not end normally is kept, half-finished, in the
# conversation, or the draft its tool call recorded survives while the messages
# that explain it are gone.
@pytest.mark.parametrize(
    ("stop_reason", "outcome"),
    [("refusal", "refused"), ("max_tokens", "cut_off"), ("pause_turn", "unexpected_stop")],
)
def test_turn_that_does_not_end_normally_is_undone(stop_reason, outcome):
    conversation = conversation_with_one_turn()
    messages_before = list(conversation.messages)
    draft_before = conversation.state.incident
    moved = {**INCIDENT, "location_text": "Mission St and 16th St"}

    result = run_turn(
        conversation,
        "Actually it is Mission and 16th.",
        send=FakeModel(
            reply("tool_use", tool_use("toolu_02", "extract_incident", moved)),
            reply(stop_reason, text("partial")),
        ),
    )

    assert result.outcome == outcome
    assert conversation.messages == messages_before
    assert conversation.state.incident is draft_before


# Break caught: a model that keeps asking for tools makes the loop run (and spend)
# without end. The sixth request must never be sent.
def test_loop_stops_after_five_rounds_and_undoes_the_turn():
    conversation = conversation_with_one_turn()
    messages_before = list(conversation.messages)
    draft_before = conversation.state.incident
    endless = [
        reply("tool_use", tool_use(f"toolu_{n}", "extract_incident", INCIDENT)) for n in range(10)
    ]
    model = FakeModel(*endless)

    result = run_turn(conversation, "Again.", send=model)

    assert result.outcome == "too_many_steps"
    assert len(model.calls) == 5
    assert conversation.messages == messages_before
    assert conversation.state.incident is draft_before


# Break caught: a request for a tool that does not exist crashes the turn instead
# of telling the model, which can then answer differently (D11).
def test_unknown_tool_is_reported_to_the_model_as_an_error():
    model = FakeModel(
        reply("tool_use", tool_use("toolu_01", "teleport_ambulance", {})),
        reply("end_turn", text("I cannot do that.")),
    )

    result = run_turn(Conversation(), "Teleport unit 12.", send=model)

    assert result.outcome == "answered"
    [answer] = tool_results(model.calls[1]["messages"][-1])
    assert answer["is_error"] is True
    assert answer["content"]["status"] == "error"


# Break caught: a lost connection or a rejected key crashes the application, or
# leaves the half-done turn and its draft behind.
def test_model_error_undoes_the_turn_and_reports_why():
    conversation = conversation_with_one_turn()
    messages_before = list(conversation.messages)
    draft_before = conversation.state.incident
    moved = {**INCIDENT, "location_text": "Mission St and 16th St"}

    result = run_turn(
        conversation,
        "Actually it is Mission and 16th.",
        send=FakeModel(
            reply("tool_use", tool_use("toolu_02", "extract_incident", moved)),
            ModelError("Could not reach the model API."),
        ),
    )

    assert result.outcome == "model_error"
    assert result.text == "Could not reach the model API."
    assert conversation.messages == messages_before
    assert conversation.state.incident is draft_before


# Break caught: each message is sent alone, so the model forgets what was said
# before (component 2: a conversation that uses earlier context).
def test_second_turn_sends_the_whole_earlier_conversation():
    conversation = conversation_with_one_turn()
    earlier = list(conversation.messages)
    model = FakeModel(reply("end_turn", text("It is at Market and 5th.")))

    run_turn(conversation, "Where was it again?", send=model)

    sent = model.calls[0]["messages"]
    assert sent[: len(earlier)] == earlier
    assert sent[-1] == {"role": "user", "content": "Where was it again?"}
