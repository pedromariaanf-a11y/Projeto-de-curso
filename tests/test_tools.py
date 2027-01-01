"""Tests for the tools and their schemas (find_location is in test_places.py).

No model is called: each test hands the tool the dictionary the model would
send, as strict tool use guarantees it, and checks what the tool does with it.
"""

import json
from dataclasses import MISSING, fields, replace

import pytest

from secondsmatter import tools
from secondsmatter.coverage import load_zones
from secondsmatter.places import Place
from secondsmatter.schemas import INCIDENT_DRAFT_SCHEMA, IncidentDraft
from secondsmatter.tools import TOOLS, ConversationState, extract_incident, run_tool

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


# Break caught: place_id becomes optional again. The model then records the incident before the
# search has answered, and repeats the call without the place until the turn fails (D29).
def test_the_model_always_has_to_say_which_place_it_is():
    assert "place_id" in INCIDENT_DRAFT_SCHEMA["required"]
    assert INCIDENT_DRAFT_SCHEMA["properties"]["place_id"]["type"] == ["string", "null"]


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

    result = extract_incident({**COMPLETE_INPUT, field: None}, state)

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


# Break caught: an incident that no ambulance went to is replaced and nobody is told (D33). Or the note
# also comes with a plain correction, or after a dispatch, and the dispatcher is warned for nothing.
@pytest.mark.parametrize(
    ("changes", "sent", "noted"),
    [
        ({"place_id": "corner-2"}, (), True),
        ({"place_id": None}, (), True),
        ({"priority": 3}, (), False),
        ({"place_id": "corner-2"}, (("M556", CORNER.name),), False),
    ],
    ids=["another place", "a place not found yet", "only the priority", "after a dispatch"],
)
def test_an_incident_left_without_an_ambulance_is_pointed_out(changes, sent, noted):
    other = Place("corner-2", "16TH ST / MISSION ST", "Mission", 37.765, -122.42)
    state = ConversationState(offered={"corner-1": CORNER, "corner-2": other})
    extract_incident(COMPLETE_INPUT, state)
    state.sent = sent

    result = extract_incident({**COMPLETE_INPUT, **changes}, state)

    assert result["status"] == "recorded"
    assert (f"No ambulance was sent to {CORNER.name}" in result.get("note", "")) is noted


# --- The fleet tools ---------------------------------------------------------------

[WEST] = [centre for centre, _ in load_zones() if centre.name == "West of Twin Peaks"]


def ready_state(**changes):
    """A conversation whose incident is complete, in the west of the city."""
    draft = IncidentDraft(**{**COMPLETE_INPUT, "priority": 3, **changes})
    return ConversationState(incident=draft, place=WEST)


def ids(units):
    return [unit["unit_id"] for unit in units]


# Break caught: a tool answers with half an incident, so the model fills the rest by guessing.
@pytest.mark.parametrize(
    ("state", "missing"),
    [
        (ConversationState(), "incident"),
        (ConversationState(incident=IncidentDraft(**COMPLETE_INPUT)), "place"),
        (ready_state(priority=None), "priority"),
    ],
)
@pytest.mark.parametrize("name", ["list_available_units", "estimate_eta", "coverage_impact"])
def test_the_fleet_tools_say_what_the_incident_is_missing(name, state, missing):
    result = run_tool(name, {"unit_ids": ["M515"]}, state)

    assert result["status"] == "error"
    assert missing in result["error"]


# Break caught: a unit that is busy, or that the protocol does not allow, is listed, or the rule
# that justifies the list is not quoted (D9).
def test_the_list_has_only_free_and_eligible_units_the_closest_first():
    state = ready_state()

    result = run_tool("list_available_units", {}, state)

    kilometres = [unit["km_away"] for unit in result["units"]]
    assert kilometres == sorted(kilometres)
    assert result["units"][0]["unit_id"] == "AM102"
    assert {unit["unit_type"] for unit in result["units"]} == {"MEDIC", "PRIVATE"}
    assert not set(ids(result["units"])) & set(state.fleet.busy)
    assert result["protocol_rule"].startswith("Rule 3.")
    assert result["free_but_not_allowed"] == [{"unit_id": "AM213", "unit_type": "BLS"}]


# Break caught: an empty list comes without the reason, so the model invents one.
def test_an_empty_list_says_why():
    state = ready_state()
    everyone = [unit.unit_id for unit in state.fleet.free]

    result = run_tool("list_available_units", {"unavailable_units": everyone}, state)

    assert result["status"] == "none_available"
    assert result["reason"] and result["protocol_rule"]


# Break caught: a unit the dispatcher said is out of service is still proposed or counted in the
# coverage, is forgotten at the next call, or is taken off the simulated fleet (D8).
def test_a_unit_out_of_service_is_left_out_until_it_is_back():
    state = ready_state()
    fleet_before = state.fleet

    listed = run_tool("list_available_units", {"unavailable_units": ["m515"]}, state)
    again = run_tool("list_available_units", {}, state)
    impact = run_tool("coverage_impact", {"unit_ids": ["AM102"]}, state)
    refused = run_tool("estimate_eta", {"unit_ids": ["M515"]}, state)

    assert "M515" not in ids(listed["units"]) + ids(again["units"]) + ids(impact["ranked_options"])
    assert "out of service" in refused["error"]
    assert state.fleet is fleet_before

    back = run_tool("list_available_units", {"unavailable_units": []}, state)
    assert "M515" in ids(back["units"])


# Break caught: the model lists the unit it has just sent, and the page says "Out of service, as you
# said" about a unit the dispatcher never mentioned. Seen with the real model (D33).
def test_a_unit_already_sent_is_not_out_of_service():
    state = ready_state()
    run_tool("confirm_dispatch", {"unit_id": "M515"}, state, confirmed=True)

    result = run_tool("list_available_units", {"unavailable_units": ["M515", "M584"]}, state)

    assert result["out_of_service"] == ["M584"]
    assert state.unavailable == ("M584",)


# Break caught: the minutes or the accepted delay differ from the ones the ranking uses, or a
# unit the protocol does not allow is timed without saying so.
def test_the_arrival_times_come_with_what_the_protocol_accepts():
    result = run_tool("estimate_eta", {"unit_ids": ["M515", "AM102", "AM213"]}, ready_state())

    slower, fastest, not_allowed = result["units"]
    assert (fastest["minutes"], fastest["minutes_after_fastest"]) == (7.3, 0)
    assert slower["minutes_after_fastest"] == pytest.approx(0.1, abs=0.05)
    assert slower["eligible"] and slower["meets_target"]
    assert not_allowed["eligible"] is False
    assert result["accepted_delay_minutes"] == 1
    assert result["target_rule"].startswith("Rule 5.")


# Break caught: the ranking depends on which units the model asked about, or the screen shows
# other options than the ones the model was given.
def test_the_options_are_ranked_by_our_code_whatever_the_model_asked():
    state = ready_state()

    result = run_tool("coverage_impact", {"unit_ids": ["AM102"]}, state)

    [asked] = result["units"]
    assert asked["worst_neighborhood"] == "Sunset/Parkside"
    assert asked["coverage_percent_after"] < result["coverage_percent_before"]
    assert ids(result["ranked_options"]) == ["M515", "M584", "AM102"]
    assert [option.unit_id for option in state.options] == ["M515", "M584", "AM102"]
    json.dumps(result)  # the agent sends it as JSON


# Break caught: the options of an earlier place stay on screen after a correction.
@pytest.mark.parametrize(
    ("name", "tool_input"),
    [("extract_incident", {**COMPLETE_INPUT, "place_id": None}), ("list_available_units", {})],
)
def test_options_are_forgotten_when_they_may_be_out_of_date(name, tool_input):
    state = ready_state()
    run_tool("coverage_impact", {"unit_ids": ["AM102"]}, state)
    assert state.options

    run_tool(name, tool_input, state)

    assert state.options == ()


# Break caught: a unit that cannot be sent gets numbers, or the error does not name it.
@pytest.mark.parametrize("name", ["estimate_eta", "coverage_impact"])
@pytest.mark.parametrize(("unit_ids", "problem"), [(["M000"], "M000"), ([], "unit_ids")])
def test_units_that_cannot_be_measured_are_named_in_the_error(name, unit_ids, problem):
    result = run_tool(name, {"unit_ids": unit_ids}, ready_state())

    assert result["status"] == "error"
    assert problem in result["error"]


def test_a_busy_unit_is_reported_as_busy():
    state = ready_state()

    result = run_tool("estimate_eta", {"unit_ids": [state.fleet.busy[0]]}, state)

    assert "busy" in result["error"]


# Break caught: an unexpected failure in a tool escapes and ends the conversation (D11), or the unit
# stays busy while the model is told that nothing changed. Here the tool breaks after sending it.
def test_a_tool_that_breaks_returns_an_error_and_changes_nothing(monkeypatch):
    def broken(value):
        raise KeyError("a fault in our code")

    monkeypatch.setattr(tools, "_rounded", broken)
    state = ready_state()
    before = replace(state)

    result = run_tool("confirm_dispatch", {"unit_id": "M515"}, state, confirmed=True)

    assert result["status"] == "error"
    assert state == before
