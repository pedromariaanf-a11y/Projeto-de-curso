"""Tests for the agent loop, with a fake model in place of the API.

The fake hands back replies written by hand, so each test controls exactly what
the "model" does and checks what our loop does with it. No key and no network:
these run on CI, which has neither. Whether the real model picks the right
tools is measured by the evaluation set (D15), not here.
"""

import json
from dataclasses import replace
from types import SimpleNamespace

import pytest

from secondsmatter import agent
from secondsmatter.agent import MAX_ROUNDS, Conversation, resolve_pending, run_turn
from secondsmatter.llm import ModelError
from secondsmatter.places import Place
from secondsmatter.schemas import IncidentDraft
from secondsmatter.tools import run_tool

INCIDENT = {
    "call_type": "Medical Incident",
    "location_text": "Market St and 5th St",
    "summary": "Adult collapsed on the pavement.",
    "place_id": None,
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
            reply("tool_use", tool_use("toolu_01", "find_location", {"place_name": "City Hall"})),
            reply("tool_use", tool_use("toolu_02", "extract_incident", moved)),
            reply(stop_reason, text("partial")),
        ),
    )

    assert result.outcome == outcome
    assert conversation.messages == messages_before
    assert conversation.state.incident is draft_before
    assert conversation.state.offered == {}


# Break caught: a model that keeps asking for tools makes the loop run (and spend)
# without end. The request after the last allowed one must never be sent.
def test_loop_stops_at_the_round_limit_and_undoes_the_turn():
    conversation = conversation_with_one_turn()
    messages_before = list(conversation.messages)
    draft_before = conversation.state.incident
    endless = [
        reply("tool_use", tool_use(f"toolu_{n}", "extract_incident", INCIDENT)) for n in range(MAX_ROUNDS + 5)
    ]
    model = FakeModel(*endless)

    result = run_turn(conversation, "Again.", send=model)

    assert result.outcome == "too_many_steps"
    assert len(model.calls) == MAX_ROUNDS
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


# --- Confirming a dispatch: the loop stops, and a person decides (D4, D8) ----------


def ready_conversation():
    """A conversation whose incident is complete, at 5th and Market, with priority 2."""
    conversation = conversation_with_one_turn()
    conversation.state.place = Place(
        "corner-1", "5TH ST / MARKET ST", "South of Market", 37.784, -122.408
    )
    return conversation


def ask_to_send(conversation, *other_calls, unit_id="M556"):
    """The dispatcher asks for a unit, and the model calls confirm_dispatch."""
    call = tool_use("toolu_send", "confirm_dispatch", {"unit_id": unit_id})
    model = FakeModel(reply("tool_use", *other_calls, call), reply("end_turn", text("Ok.")))
    return run_turn(conversation, f"Send {unit_id}.", send=model), model


# Break caught: the unit is sent because the model asked, without a person. This is the
# central safety property of the project.
def test_the_loop_stops_before_a_dispatch_and_nothing_changes():
    conversation = ready_conversation()
    fleet_before = conversation.state.fleet

    result, model = ask_to_send(conversation)

    assert result.outcome == "needs_confirmation"
    assert len(model.calls) == 1  # the model was not asked again
    assert conversation.state.fleet is fleet_before
    assert conversation.pending.request.unit_id == "M556"
    assert conversation.messages[-1]["role"] == "assistant"  # the call still has no answer


# Break caught: another path to the tool sends a unit that nobody confirmed.
def test_the_tool_itself_refuses_without_a_confirmation():
    state = ready_conversation().state
    fleet_before = state.fleet

    result = run_tool("confirm_dispatch", {"unit_id": "M556"}, state)

    assert result["status"] == "error"
    assert state.fleet is fleet_before


# Break caught: a person is asked to confirm something that cannot be done. AM213 is a BLS, which
# may not go to a building on fire (Rule 1).
@pytest.mark.parametrize(
    ("unit_id", "call_type", "problem"),
    [
        ("M000", "Medical Incident", "not on duty"),
        ("AM213", "Structure Fire / Smoke in Building", "Rule 1."),
    ],
)
def test_an_impossible_dispatch_is_answered_without_asking_anyone(unit_id, call_type, problem):
    conversation = ready_conversation()
    conversation.state.incident = replace(conversation.state.incident, call_type=call_type)

    result, model = ask_to_send(conversation, unit_id=unit_id)

    assert result.outcome == "answered"
    assert conversation.pending is None
    [answer] = tool_results(model.calls[1]["messages"][-1])
    assert problem in answer["content"]["error"]


# Break caught: a message sent while a dispatch waits leaves the call without an answer, and the
# API rejects every request after it.
def test_no_message_is_accepted_while_a_dispatch_waits():
    conversation = ready_conversation()
    ask_to_send(conversation)
    messages_before = list(conversation.messages)

    with pytest.raises(ValueError, match="waiting"):
        run_turn(conversation, "Hello?", send=FakeModel())

    assert conversation.messages == messages_before


# Break caught: a confirmed dispatch does not make the unit busy, or its result does not go back
# under the id of the call, so the API rejects the next request.
def test_a_confirmed_dispatch_makes_the_unit_busy_and_tells_the_model():
    conversation = ready_conversation()
    listing = tool_use("toolu_list", "list_available_units", {})
    ask_to_send(conversation, listing)
    model = FakeModel(reply("end_turn", text("M556 was sent in the simulation.")))

    result = resolve_pending(conversation, approved=True, send=model)

    assert result.outcome == "answered"
    assert "M556" in conversation.state.fleet.busy
    assert conversation.state.sent == (("M556", "5TH ST / MARKET ST"),)
    assert conversation.pending is None
    answers = tool_results(model.calls[0]["messages"][-1])
    assert {answer["tool_use_id"] for answer in answers} == {"toolu_list", "toolu_send"}
    assert answers[-1]["content"]["status"] == "sent_in_simulation"


# Break caught: Cancel sends the unit anyway, or the model is not told and says that it went.
def test_a_cancelled_dispatch_sends_nothing_and_tells_the_model():
    conversation = ready_conversation()
    fleet_before = conversation.state.fleet
    ask_to_send(conversation)
    model = FakeModel(reply("end_turn", text("Nothing was sent.")))

    result = resolve_pending(conversation, approved=False, send=model)

    assert result.outcome == "answered"
    assert conversation.state.fleet is fleet_before
    assert conversation.state.sent == ()
    assert conversation.pending is None
    [answer] = tool_results(model.calls[0]["messages"][-1])
    assert answer["content"]["status"] == "declined"
    assert answer["is_error"] is False


# Break caught: the API fails after Confirm, and the unit stays busy while the page says that
# nothing happened; or the question is lost and the conversation cannot go on.
def test_a_failure_after_confirming_goes_back_to_the_question():
    conversation = ready_conversation()
    fleet_before = conversation.state.fleet
    ask_to_send(conversation)
    messages_before, pending = list(conversation.messages), conversation.pending

    failed = resolve_pending(conversation, True, send=FakeModel(ModelError("No network.")))

    assert failed.outcome == "model_error"
    assert conversation.state.fleet is fleet_before
    assert conversation.messages == messages_before
    assert conversation.pending is pending

    again = resolve_pending(conversation, True, send=FakeModel(reply("end_turn", text("Sent."))))
    assert again.outcome == "answered"
    assert "M556" in conversation.state.fleet.busy


# Break caught: the next incident of a conversation starts with the whole fleet again, so what the
# first dispatch cost is never seen; or its own dispatch replaces the first (D33).
def test_the_next_incident_is_compared_without_the_unit_already_sent():
    conversation = ready_conversation()
    nearby = Place("corner-2", "4TH ST / MARKET ST", "South of Market", 37.786, -122.406)
    conversation.state.offered = {"corner-2": nearby}
    ask_to_send(conversation)
    resolve_pending(conversation, True, send=FakeModel(reply("end_turn", text("Sent."))))

    second = {**INCIDENT, "location_text": "Market St and 4th St", "place_id": "corner-2"}
    model = FakeModel(
        reply("tool_use", tool_use("toolu_next", "extract_incident", second)),
        reply("tool_use", tool_use("toolu_rank", "coverage_impact", {"unit_ids": ["M510"]})),
        reply("end_turn", text("M510 is recommended.")),
    )
    run_turn(conversation, "Another collapse at Market and 4th, priority 2.", send=model)
    offered = [option.unit_id for option in conversation.state.options]
    ask_to_send(conversation, unit_id="M510")
    resolve_pending(conversation, True, send=FakeModel(reply("end_turn", text("Sent."))))

    assert offered and "M556" not in offered
    assert conversation.state.sent == (("M556", "5TH ST / MARKET ST"), ("M510", nearby.name))


# Break caught: two dispatches in one reply are both sent with a single confirmation.
def test_one_confirmation_sends_one_unit():
    conversation = ready_conversation()
    ask_to_send(conversation, tool_use("toolu_other", "confirm_dispatch", {"unit_id": "M510"}))
    assert conversation.pending.request.unit_id == "M510"

    resolve_pending(conversation, True, send=FakeModel(reply("end_turn", text("Sent."))))

    assert [unit_id for unit_id, _ in conversation.state.sent] == ["M510"]
    assert "M556" not in conversation.state.fleet.busy


# Break caught: a fault in our own code, outside a tool, crashes the page and leaves a call without
# an answer in the conversation, so the API rejects every message after it.
def test_an_unexpected_failure_undoes_the_turn(monkeypatch):
    def broken(tool_input, state):
        raise KeyError("a fault in our code")

    monkeypatch.setattr(agent, "dispatch_request", broken)
    conversation = ready_conversation()
    messages_before, state_before = list(conversation.messages), replace(conversation.state)

    result, _ = ask_to_send(conversation)

    assert result.outcome == "internal_error"
    assert conversation.messages == messages_before
    assert conversation.state == state_before
    assert conversation.pending is None
