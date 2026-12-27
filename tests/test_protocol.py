"""The protocol document in Git, and what happens when someone edits it."""

import pytest

from secondsmatter.protocol import PROTOCOL_PATH, parse_protocol, rules_for
from secondsmatter.schemas import CALL_TYPES, PRIORITY_CODES
from secondsmatter.simulation import SCENARIO

DOCUMENT = PROTOCOL_PATH.read_text(encoding="utf-8")
FIRE = "Structure Fire / Smoke in Building"


# Break caught: a rule is applied to the wrong call type or priority, or quoted under another one.
@pytest.mark.parametrize(
    ("call_type", "priority", "unit_types", "rule"),
    [
        (FIRE, 3, {"MEDIC"}, "Rule 1."),
        ("Medical Incident", 2, {"MEDIC", "PRIVATE", "BLS"}, "Rule 2."),
        ("Medical Incident", 3, {"MEDIC", "PRIVATE"}, "Rule 3."),
        ("Traffic Collision", 3, {"MEDIC", "PRIVATE"}, "Rule 4."),
    ],
)
def test_each_incident_gets_its_own_rule(call_type, priority, unit_types, rule):
    rules = rules_for(call_type, priority)

    assert set(rules.unit_types) == unit_types
    assert rules.eligibility_rule.startswith(rule)


# Break caught: the numbers of the two priorities are swapped, or one is read from another rule.
def test_the_target_time_and_the_ceiling_depend_on_the_priority():
    faster, slower = rules_for("Medical Incident", 3), rules_for("Medical Incident", 2)

    assert (faster.target_minutes, slower.target_minutes) == (12, 22)
    assert (faster.ceiling_minutes, slower.ceiling_minutes) == (1, 2)
    assert "12 minutes" in faster.target_rule
    assert "2 minutes" in slower.ceiling_rule


# Break caught: an incident the model can record has no ambulance that may be sent to it.
def test_every_incident_has_an_eligible_unit_type_of_the_fleet():
    for call_type in CALL_TYPES:
        for priority in PRIORITY_CODES:
            unit_types = rules_for(call_type, priority).unit_types
            assert unit_types and set(unit_types) <= set(SCENARIO), (call_type, priority)


# Break caught: eligibility moves into the code, so the document could be deleted and the
# application would still work (D9).
def test_changing_the_document_changes_the_rule():
    edited = DOCUMENT.replace("the eligible units are `MEDIC`.", "the eligible units are `BLS`.")

    assert parse_protocol(edited)[FIRE, 3].unit_types == ("BLS",)


# Break caught: a rule that was edited badly is skipped in silence, and another one is applied
# in its place. Each case is one mistake a person could make in the document.
@pytest.mark.parametrize(
    ("written", "mistake"),
    [
        ("the eligible units are `MEDIC`.", "send a `MEDIC`."),  # a sentence we cannot read
        ("**Rule 3.**", "**Rule 3**"),  # no longer recognised as a rule
        ("**Rule 3.**", "Rule 3."),  # the same, and without the bold
        ("`Structure Fire / Smoke in Building`", "`Structure Fire`"),  # not a call type
        ("the eligible units are `MEDIC`.", "the eligible units are `TRUCK`."),  # not an ambulance
        ("With priority 2, the target", "With priority 3, the target"),  # one twice, one missing
        ("With priority 2, an alternative", "With priority 3, an alternative"),  # the same
        ("With priority 2, an alternative", "An alternative"),  # which priority is it?
        ("For any other incident", "For `Alarms`"),  # leaves incidents without a rule
        ("with priority 3, the eligible", "with priority 2, the eligible"),  # two rules for one
    ],
)
def test_a_badly_edited_document_is_refused(written, mistake):
    assert written in DOCUMENT

    with pytest.raises(ValueError):
        parse_protocol(DOCUMENT.replace(written, mistake))


# Break caught: a call type that is not on the list crashes with an error nobody can read.
def test_an_unknown_call_type_is_named_in_the_error():
    with pytest.raises(ValueError, match="Car crash"):
        rules_for("Car crash", 3)
