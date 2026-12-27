"""Tests for the IncidentDraft schema and the extract_incident tool.

No model is called: each test hands the tool the dictionary the model would
send, as strict tool use guarantees it, and checks what the tool does with it.
"""

from dataclasses import MISSING, fields

import pytest

from secondsmatter.places import Place
from secondsmatter.schemas import INCIDENT_DRAFT_SCHEMA, IncidentDraft
from secondsmatter.tools import TOOLS, ConversationState, extract_incident

# Keywords the API rejects with a 400 in strict mode (structured outputs,
# "JSON Schema limitations").
UNSUPPORTED_KEYWORDS = {"minimum", "maximum", "minLength", "maxLength", "multipleOf", "oneOf", "not"}

COMPLETE_INPUT = {
    "call_type": "Medical Incident",
    "location_text": "Market St and 5th St",
    "summary": "Adult collapsed on the pavement, not responding.",
    "place_id": "corner-1",
    "priority": 2,
}

CORNER = Place("corner-1", "5TH ST / MARKET ST", "South of Market", 37.784, -122.408)


def searched_state():
    """A conversation in which find_location has already returned the corner."""
    return ConversationState(offered={"corner-1": CORNER})


# Breaks caught: a field gets `minimum` or `maxLength`, the schema loses
# `additionalProperties: false`, or the tool stops being strict. Any of these
# makes the API reject every request.
@pytest.mark.parametrize("tool", TOOLS, ids=lambda tool: tool["name"])
def test_tool_definition_is_accepted_by_strict_mode(tool):
    schema = tool["input_schema"]

    assert tool["strict"] is True
    assert schema["additionalProperties"] is False
    for field in schema["properties"].values():
        assert UNSUPPORTED_KEYWORDS.isdisjoint(field)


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
    state = searched_state()

    result = extract_incident(COMPLETE_INPUT, state)

    assert result["status"] == "recorded"
    assert result["missing"] == []
    assert state.incident == IncidentDraft(
        call_type="Medical Incident",
        location_text="Market St and 5th St",
        summary="Adult collapsed on the pavement, not responding.",
        place_id="corner-1",
        priority=2,
    )
    assert state.place == CORNER


# Break caught: a draft without a stated priority is rejected (the dispatcher
# loses what they typed), or accepted silently (nothing tells the model to ask
# for it instead of inferring it, which D18 forbids). The same for the place (D29).
@pytest.mark.parametrize(("field", "missing"), [("priority", "priority"), ("place_id", "place")])
def test_what_was_not_stated_is_recorded_and_flagged(field, missing):
    state = searched_state()
    incomplete = {k: v for k, v in COMPLETE_INPUT.items() if k != field}

    result = extract_incident(incomplete, state)

    assert result["status"] == "recorded"
    assert result["missing"] == [missing]
    assert "note" in result
    assert getattr(state.incident, field) is None


# Break caught: invalid input raises and ends the conversation (D11), returns an
# error that does not say what is wrong, or overwrites a good earlier draft. The last
# case is a place the model invented: find_location never returned it.
@pytest.mark.parametrize(
    ("bad_input", "field"),
    [
        ({k: v for k, v in COMPLETE_INPUT.items() if k != "location_text"}, "location_text"),
        ({**COMPLETE_INPUT, "location_text": "   "}, "location_text"),
        ({**COMPLETE_INPUT, "priority": 1}, "priority"),
        ({**COMPLETE_INPUT, "call_type": "Car crash"}, "call_type"),
        ({**COMPLETE_INPUT, "place_id": "corner-999"}, "place_id"),
    ],
)
def test_invalid_input_returns_an_error_and_keeps_the_earlier_draft(bad_input, field):
    state = searched_state()
    extract_incident(COMPLETE_INPUT, state)
    earlier = state.incident

    result = extract_incident(bad_input, state)

    assert result["status"] == "error"
    assert field in result["error"]
    assert state.incident is earlier
