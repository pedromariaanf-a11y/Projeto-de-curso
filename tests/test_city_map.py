"""The map: a click must lead to the place that was clicked, and the painted area must follow
the same rule as the coverage rate."""

import pytest

from secondsmatter import city_map
from secondsmatter.eta import Ambulance
from secondsmatter.places import Place, find_places
from secondsmatter.simulation import Fleet, start_fleet


def north_of_south(kilometres: float) -> Place:
    return Place("", "", "", 37.70 + kilometres / 111.2, -122.40)


# Break caught: the dispatcher clicks one corner and the assistant, which searches for the text
# that the click wrote, finds another one.
def test_the_name_of_a_clicked_place_leads_back_to_it():
    for spot in city_map.crossings()[::200]:
        street, cross_street = spot["name"].split(" / ")[:2]
        found = [(p.name, p.neighborhood) for p in find_places(street, cross_street)]

        assert (spot["name"], spot["neighborhood"]) in found


# Break caught: the filter for the ends of streets ("END 100 BLOCK OF") also takes out a real
# street that has those letters, and its corners cannot be clicked.
def test_only_the_ends_of_streets_cannot_be_clicked():
    streets = {street for spot in city_map.crossings() for street in spot["name"].split(" / ")}

    assert "CLARENDON AVE" in streets
    assert not [street for street in streets if street.startswith(("END", "UNNAMED"))]


# Break caught: the map says that an area is no longer reached in time when the coverage rate
# says that it is, or paints areas where nothing changes.
def test_the_painted_area_matches_the_numbers_worked_out_by_hand(monkeypatch):
    cells = [north_of_south(km) for km in (0, 1, 4)]
    monkeypatch.setattr(city_map, "_cells", lambda: cells)
    leaving, staying = (
        Ambulance(name, "MEDIC", place.latitude, place.longitude)
        for name, place in (("M1", north_of_south(0)), ("M2", north_of_south(2.5)))
    )

    painted = city_map.losses(Fleet(free=(leaving, staying), busy=()), "M1")

    # Priority 2 takes 5.96 min plus 2.30 per km. At 0 km it goes from 5.96 to 11.71: too late.
    # At 1 km, from 8.26 to 9.41: slower, still in time. At 4 km the other unit was closer.
    assert [(cell["latitude"], cell["uncovered"]) for cell in painted] == [
        (cells[0].latitude, True), (cells[1].latitude, False),
    ]


# Break caught: with a single ambulance left, opening the map crashes the page.
def test_the_last_free_unit_paints_nothing():
    [unit, *_] = start_fleet().free

    assert city_map.losses(Fleet(free=(unit,), busy=()), unit.unit_id) == []


# Break caught: a layer is renamed and the page, which reads a click by the layer's name,
# ignores every click without an error.
def test_places_and_ambulances_can_be_clicked():
    deck = city_map.draw(start_fleet(), place=None, options=(), shown=None, picked=None)

    layers = {layer.id: layer for layer in deck.layers}
    assert layers["crossings"].pickable and layers["units"].pickable
    assert len(layers["units"].data) == len(start_fleet().free)
