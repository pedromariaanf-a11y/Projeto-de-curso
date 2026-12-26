"""What the city loses when a unit is sent: in a small city whose numbers were worked out by
hand, and with the real zone table and the simulated fleet."""

import pytest

from secondsmatter import coverage
from secondsmatter.coverage import coverage_impact, measure_coverage
from secondsmatter.eta import Ambulance
from secondsmatter.places import Place
from secondsmatter.simulation import Fleet, start_fleet

# Two neighborhoods 4 km apart. Three of every four incidents are in SOUTH.
SOUTH = Place("s", "SOUTH", "SOUTH", 37.70, -122.40)
NORTH = Place("n", "NORTH", "NORTH", 37.70 + 4 / 111.2, -122.40)
IN_SOUTH = Ambulance("M1", "MEDIC", SOUTH.latitude, SOUTH.longitude)
IN_NORTH = Ambulance("M2", "MEDIC", NORTH.latitude, NORTH.longitude)


@pytest.fixture
def small_city(monkeypatch):
    monkeypatch.setattr(coverage, "load_zones", lambda: ((SOUTH, 0.75), (NORTH, 0.25)))


# Break caught: a neighborhood stops weighing by its incidents, or a priority by its share.
def test_the_two_indicators_match_the_numbers_worked_out_by_hand(small_city):
    result = measure_coverage(Fleet(free=(IN_SOUTH,), busy=()))

    # Minutes to SOUTH (0 km): 2.64 for priority 3, 5.96 for priority 2.
    # Minutes to NORTH (4 km): 2.64 + 4 * 1.44 = 8.40, and 5.96 + 4 * 2.30 = 15.16.
    south = 0.53 * 2.64 + 0.47 * 5.96
    north = 0.53 * 8.40 + 0.47 * 15.16
    assert result.minutes_by_neighborhood == pytest.approx({"SOUTH": south, "NORTH": north})
    assert result.expected_minutes == pytest.approx(0.75 * south + 0.25 * north)
    # Only the priority 2 incidents of NORTH wait more than 10 minutes.
    assert result.rate == pytest.approx(0.75 + 0.25 * 0.53)


# Break caught: the last free unit crashes the application, or gets an invented waiting time.
def test_sending_the_last_free_unit_leaves_no_coverage_and_an_unknown_time(small_city):
    impact = coverage_impact(Fleet(free=(IN_SOUTH,), busy=()), "M1")

    assert impact.before.rate > 0
    assert impact.after.rate == 0
    assert impact.after.expected_minutes is None
    assert impact.minutes_lost is None
    assert impact.worst_neighborhood is None


# Break caught: a neighborhood is named as hit when no neighborhood waits longer.
def test_a_unit_with_another_beside_it_costs_nothing(small_city):
    twin = Ambulance("M3", "MEDIC", SOUTH.latitude, SOUTH.longitude)

    impact = coverage_impact(Fleet(free=(IN_SOUTH, twin, IN_NORTH), busy=()), "M1")

    assert impact.minutes_lost == 0
    assert impact.worst_neighborhood is None


# Break caught: the trade-off of the project is lost, or its cost counts one incident instead
# of all those that arrive (D19). For an incident in West of Twin Peaks these two units arrive
# 0.2 minutes apart, but only one of them leaves a hole in the city.
def test_the_only_unit_in_the_west_costs_far_more_than_the_other():
    fleet = start_fleet()

    west = coverage_impact(fleet, "AM102")
    other = coverage_impact(fleet, "M515")

    assert west.worst_neighborhood == "Sunset/Parkside"
    assert west.before.minutes_by_neighborhood["Sunset/Parkside"] == pytest.approx(4.4, abs=0.1)
    assert west.after.minutes_by_neighborhood["Sunset/Parkside"] == pytest.approx(13.9, abs=0.1)
    assert west.after.rate == pytest.approx(0.879, abs=0.002)
    assert west.minutes_lost == pytest.approx(11.9, abs=0.2)
    assert other.minutes_lost == pytest.approx(1.0, abs=0.2)


# Break caught: asking what a dispatch would cost already sends the unit.
def test_measuring_the_impact_does_not_change_the_fleet():
    fleet = start_fleet()
    free_before = fleet.free

    coverage_impact(fleet, "AM102")

    assert fleet.free == free_before
