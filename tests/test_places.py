"""Tests for the location search, on the real list the application ships with."""

import pytest

from secondsmatter.places import find_places


# Break caught: the same corner is found or not depending on how it was written, or the
# list the deployed app needs is missing from Git.
@pytest.mark.parametrize(
    ("street", "cross_street"),
    [("Market St", "5th St"), ("5th", "market"), ("05TH STREET", "Market Street")],
)
def test_a_corner_is_found_however_it_is_written(street, cross_street):
    [place] = find_places(street, cross_street)

    assert (place.name, place.neighborhood) == ("5TH ST / MARKET ST", "South of Market")
    assert place.exact


# Break caught: a misspelled or ambiguous location looks certain, so the assistant picks
# one instead of checking, and every arrival time is for the wrong place.
def test_doubt_is_visible():
    assert not any(place.exact for place in find_places("Gough", "Suter"))

    both = find_places("24th", house_number=1300)
    assert {place.name for place in both} == {"1300 24TH ST", "1300 24TH AVE"}


# Break caught: a location that does not exist comes back as the nearest thing to it.
def test_a_place_that_does_not_exist_is_not_found():
    assert find_places("Market", house_number=99999) == []
    assert find_places("Atlantis", "Market") == []
