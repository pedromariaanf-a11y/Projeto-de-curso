"""Tests for the IncidentDraft schema and the extract_incident tool.

No model is called: each test hands the tool the dictionary the model would
send, as strict tool use guarantees it, and checks what the tool does with it.
"""

from dataclasses import MISSING, fields

import pytest

from secondsmatter.schemas import INCIDENT_DRAFT_SCHEMA, IncidentDraft
from secondsmatter.tools import (
    EXTRACT_INCIDENT_TOOL,
    TOOLS,
    ConversationState,
    extract_incident,
    run_tool,
)

# Keywords the API rejects with a 400 in strict mode (structured outputs,
# "JSON Schema limitations").
UNSUPPORTED_KEYWORDS = {"minimum", "maximum", "minLength", "maxLength", "multipleOf", "oneOf", "not"}

COMPLETE_INPUT = {
    "call_type": "Medical incident",
    "location_text": "Market St and 5th St",
    "summary": "Adult collapsed on the pavement, not responding.",
    "priority": 2,
}


def _object_nodes(schema):
    """Every object in a JSON Schema, the top one included."""
    if schema.get("type") == "object":
        yield schema
    for child in schema.get("properties", {}).values():
        yield from _object_nodes(child)


def _keywords(schema):
    """Every keyword used anywhere in a JSON Schema."""
    yield from schema.keys()
    for child in schema.get("properties", {}).values():
        yield from _keywords(child)


# Breaks caught: a field gets `minimum` or `maxLength`, an object loses
# `additionalProperties: false`, a required field is misspelled, or the tool
# stops being strict. Any of these makes the API reject every request.
def test_tool_definition_is_accepted_by_strict_mode():
    schema = EXTRACT_INCIDENT_TOOL["input_schema"]

    assert EXTRACT_INCIDENT_TOOL["strict"] is True
    for node in _object_nodes(schema):
        assert node.get("additionalProperties") is False
        assert set(node.get("required", [])) <= set(node["properties"])
    assert UNSUPPORTED_KEYWORDS.isdisjoint(_keywords(schema))


# Break caught: a field is added to, renamed in, or made optional in only one
# of the two descriptions of the draft (the schema the API reads, and the
# dataclass our code reads).
def test_schema_and_dataclass_describe_the_same_fields():
    dataclass_fields = {f.name for f in fields(IncidentDraft)}
    dataclass_required = {f.name for f in fields(IncidentDraft) if f.default is MISSING}

    assert set(INCIDENT_DRAFT_SCHEMA["properties"]) == dataclass_fields
    assert set(INCIDENT_DRAFT_SCHEMA["required"]) == dataclass_required


# Break caught: the tool stops writing the draft into the conversation state,
# which is what later tools will read.
def test_complete_input_is_recorded_with_nothing_missing():
    state = ConversationState()

    result = extract_incident(COMPLETE_INPUT, state)

    assert result["status"] == "recorded"
    assert result["missing"] == []
    assert state.incident == IncidentDraft(
        call_type="Medical incident",
        location_text="Market St and 5th St",
        summary="Adult collapsed on the pavement, not responding.",
        priority=2,
    )


# Break caught: a draft without a stated priority is rejected (the dispatcher
# loses what they typed), or accepted silently (nothing tells the model to ask
# for it instead of inferring it, which D18 forbids).
def test_missing_priority_is_recorded_and_flagged():
    state = ConversationState()
    without_priority = {k: v for k, v in COMPLETE_INPUT.items() if k != "priority"}

    result = extract_incident(without_priority, state)

    assert result["status"] == "recorded"
    assert result["missing"] == ["priority"]
    assert "note" in result
    assert state.incident is not None
    assert state.incident.priority is None


# Break caught: invalid input raises and ends the conversation (D11), returns an
# error that does not say what is wrong, or overwrites a good earlier draft.
@pytest.mark.parametrize(
    ("bad_input", "field"),
    [
        ({k: v for k, v in COMPLETE_INPUT.items() if k != "location_text"}, "location_text"),
        ({**COMPLETE_INPUT, "location_text": "   "}, "location_text"),
        ({**COMPLETE_INPUT, "priority": 1}, "priority"),
    ],
)
def test_invalid_input_returns_an_error_and_keeps_the_earlier_draft(bad_input, field):
    state = ConversationState()
    extract_incident(COMPLETE_INPUT, state)
    earlier = state.incident

    result = extract_incident(bad_input, state)

    assert result["status"] == "error"
    assert field in result["error"]
    assert state.incident is earlier


# Break caught: a correction later in the conversation is ignored, so the
# dispatcher keeps seeing the first address.
def test_second_call_replaces_the_draft():
    state = ConversationState()
    extract_incident(COMPLETE_INPUT, state)

    extract_incident({**COMPLETE_INPUT, "location_text": "Mission St and 16th St"}, state)

    assert state.incident.location_text == "Mission St and 16th St"


# Break caught: extract_incident is left out of TOOLS, so the model never sees it;
# or a tool is offered but no function is wired to its name, so every call to it
# would come back "unknown tool".
def test_every_offered_tool_can_be_run():
    assert "extract_incident" in [tool["name"] for tool in TOOLS]
    for tool in TOOLS:
        result = run_tool(tool["name"], COMPLETE_INPUT, ConversationState())
        assert "Unknown tool" not in result.get("error", "")
