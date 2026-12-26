"""The simulated fleet, built from the small tables that are in Git."""

from collections import Counter

import pytest

from secondsmatter.simulation import SCENARIO, send_unit, start_fleet


# Break caught: the scenario loses or repeats units, or gives a type the wrong number.
def test_the_scenario_has_the_units_it_promises():
    fleet = start_fleet()

    free_by_type = Counter(unit.unit_type for unit in fleet.free)
    assert free_by_type == {unit_type: free for unit_type, (_, free) in SCENARIO.items()}

    everyone = [unit.unit_id for unit in fleet.free] + list(fleet.busy)
    assert len(everyone) == len(set(everyone)) == sum(on_duty for on_duty, _ in SCENARIO.values())


# Break caught: the demo or a test gives another fleet the next time it runs.
def test_the_same_seed_gives_the_same_fleet():
    start_fleet.cache_clear()
    first = start_fleet(1)
    start_fleet.cache_clear()

    assert start_fleet(1) == first
    assert start_fleet(2) != first


# Break caught: sending edits the earlier fleet, so agent.py can no longer undo a failed turn.
def test_sending_a_unit_makes_it_busy_and_leaves_the_earlier_fleet_as_it_was():
    before = start_fleet()
    unit = before.free[0]

    after = send_unit(before, unit.unit_id)

    assert unit not in after.free and unit.unit_id in after.busy
    assert len(after.free) == len(before.free) - 1
    assert unit in before.free and unit.unit_id not in before.busy


# Break caught: one ambulance is sent to two incidents, or one that does not exist is sent.
def test_only_a_free_unit_can_be_sent():
    fleet = start_fleet()

    with pytest.raises(ValueError, match="busy"):
        send_unit(fleet, fleet.busy[0])
    with pytest.raises(ValueError, match="not on duty"):
        send_unit(fleet, "M000")
