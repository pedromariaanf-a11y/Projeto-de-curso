"""Which ambulances are proposed, in which order and with which role: in a small city whose
numbers can be worked out by hand, and with the real tables and the simulated fleet."""

import pytest

from secondsmatter import coverage
from secondsmatter.eta import Ambulance
from secondsmatter.places import Place
from secondsmatter.ranking import rank_options
from secondsmatter.simulation import Fleet, start_fleet

# One street that runs north. Half of the incidents are at each end, 10 km apart.
KM = 1 / 111.2  # one kilometre, in degrees of latitude
SOUTH = Place("s", "SOUTH", "SOUTH", 37.70, -122.40)
NORTH = Place("n", "NORTH", "NORTH", 37.70 + 10 * KM, -122.40)
MEDICAL = "Medical Incident"


@pytest.fixture
def small_city(monkeypatch):
    monkeypatch.setattr(coverage, "load_zones", lambda: ((SOUTH, 0.5), (NORTH, 0.5)))


def unit(unit_id, km, unit_type="MEDIC"):
    """An ambulance this many kilometres north of SOUTH."""
    return Ambulance(unit_id, unit_type, SOUTH.latitude + km * KM, SOUTH.longitude)


def at(km):
    """The place of an incident this many kilometres north of SOUTH."""
    return Place("i", "HERE", "SOUTH", SOUTH.latitude + km * KM, SOUTH.longitude)


def fleet(*units):
    return Fleet(free=units, busy=())


def roles(options):
    return [(option.unit_id, option.role) for option in options]


# Two units stand together in the south (S1, S2), so the city loses nothing if one leaves.
# N1 is alone in the north: without it, the north waits for a unit 10 km away.
CITY = (unit("S1", 0), unit("S2", 0), unit("N1", 10))


# Break caught: the closest unit is always recommended, so the project loses its idea. N1 is
# 0.2 km closer (0.29 min for priority 3) and leaves the north empty.
def test_a_slightly_slower_unit_is_recommended_when_the_fastest_leaves_a_hole(small_city):
    options = rank_options(fleet(*CITY), at(5.1), MEDICAL, 3)

    assert roles(options) == [("S1", "recommended"), ("S2", "alternative"), ("N1", "alternative")]
    fastest, first = options[2], options[0]
    assert fastest.eta_minutes == pytest.approx(2.64 + 1.44 * 4.9, abs=0.01)
    assert first.extra_minutes == pytest.approx(1.44 * 0.2, abs=0.01)
    assert (first.minutes_lost, fastest.extra_minutes) == (0, 0)
    assert fastest.minutes_lost > 1


# Break caught: this patient waits longer than the protocol accepts, because the others gain a
# lot. At 5.4 km, S1 is 0.8 km farther than N1: 1.15 min with priority 3 (accepts 1) and
# 1.84 with priority 2 (accepts 2). The same units and place, and the answer changes.
def test_the_priority_decides_how_much_later_a_unit_may_arrive(small_city):
    urgent = rank_options(fleet(*CITY), at(5.4), MEDICAL, 3)
    other = rank_options(fleet(*CITY), at(5.4), MEDICAL, 2)

    assert roles(urgent) == [("N1", "recommended"), ("S1", "comparison"), ("S2", "comparison")]
    assert "accepts at most 1.0" in urgent[1].reason
    assert other[0].unit_id == "S1"


# Break caught: the reason reads "arrives 1.0 min after, accepts at most 1.0". S1 is 0.72 km
# farther than N1, which is 1.04 min.
def test_a_unit_just_over_the_limit_gets_a_reason_that_makes_sense(small_city):
    options = rank_options(fleet(*CITY), at(5.36), MEDICAL, 3)

    assert options[1].role == "comparison"
    assert "1.04 min after" in options[1].reason


# Break caught: a slower unit is proposed although only the fastest meets the target. N1 is
# 6.4 km away (11.86 min) and S1 6.6 km (12.14), just over the 12 minutes of priority 3.
def test_an_alternative_must_also_meet_the_target(small_city):
    units = (unit("N1", 6.4), unit("S1", -6.6), unit("S2", -6.6))

    options = rank_options(fleet(*units), at(0), MEDICAL, 3)

    assert roles(options)[0] == ("N1", "recommended")
    assert {option.role for option in options[1:]} == {"comparison"}


# Break caught: the service is already late for this patient, and is made later for others (D19).
def test_when_the_fastest_misses_the_target_no_slower_unit_is_proposed(small_city):
    far = at(-10)

    options = rank_options(fleet(unit("S1", 0), unit("S2", 0.1), unit("S3", 0.1)), far, MEDICAL, 3)

    assert roles(options) == [("S1", "recommended"), ("S2", "comparison"), ("S3", "comparison")]
    assert "target" in options[0].reason


# Break caught: a unit the protocol does not allow is proposed because it is the closest. A BLS
# may go to a priority 2 medical incident, not to a priority 3 one (Rules 2 and 3).
def test_a_unit_that_is_not_eligible_is_never_an_option(small_city):
    units = (unit("B1", 0, "BLS"), unit("M1", 3), unit("M2", 10))

    urgent = rank_options(fleet(*units), at(0), MEDICAL, 3)
    other = rank_options(fleet(*units), at(0), MEDICAL, 2)

    assert [option.unit_id for option in urgent] == ["M1", "M2"]
    assert "B1" in [option.unit_id for option in other]
    assert urgent[0].protocol_rule.startswith("Rule 3.")


# Break caught: the last free unit crashes the ranking, because what the city loses is unknown.
def test_the_last_free_unit_is_still_an_option(small_city):
    [only] = rank_options(fleet(unit("M1", 0)), at(0), MEDICAL, 3)

    assert (only.role, only.minutes_lost, only.expected_response_after) == ("recommended", None, None)
    assert only.coverage_after == 0


def test_no_eligible_unit_gives_no_options(small_city):
    assert rank_options(fleet(unit("B1", 0, "BLS")), at(0), MEDICAL, 3) == ()


# Break caught: the demonstration of the project stops working with the real tables. In West of
# Twin Peaks AM102 is the fastest, and it is the only unit in the west of the city.
def test_the_demonstration_case():
    [west] = [centre for centre, _ in coverage.load_zones() if centre.name == "West of Twin Peaks"]

    options = rank_options(start_fleet(), west, MEDICAL, 3)

    assert roles(options) == [
        ("M515", "recommended"), ("M584", "alternative"), ("AM102", "alternative")
    ]
