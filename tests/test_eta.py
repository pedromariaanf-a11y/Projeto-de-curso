import pytest

from secondsmatter.eta import TRAVEL_TIME, Ambulance, arrival_minutes
from secondsmatter.places import Place


# Break caught: the distance or the priority stops counting, or the units are mixed up.
@pytest.mark.parametrize("priority", [2, 3])
def test_arrival_is_the_fixed_part_plus_the_distance(priority):
    ambulance = Ambulance("M1", "MEDIC", 37.70, -122.40)
    here = Place("a", "HERE", "Mission", 37.70, -122.40)
    two_km_north = Place("b", "NORTH", "Mission", 37.70 + 2 / 111.2, -122.40)
    fixed, per_km = TRAVEL_TIME[priority]

    assert arrival_minutes(ambulance, here, priority) == fixed
    assert arrival_minutes(ambulance, two_km_north, priority) == pytest.approx(fixed + 2 * per_km)
