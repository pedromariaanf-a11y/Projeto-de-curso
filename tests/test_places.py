"""Tests for the location search, on the real list the application ships with."""

import pytest

from secondsmatter.places import find_places
from secondsmatter.tools import ConversationState, find_location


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


# Break caught: the dispatcher is asked to choose between two records of one corner
# ("CHANNEL" and "CHANNEL ST"), or a spelling mistake in a street needs a confirmation.
@pytest.mark.parametrize(("street", "cross_street"), [("3rd", "Channel"), ("Gough", "Suter")])
def test_no_question_when_only_one_spot_fits(street, cross_street):
    result = find_location({"street": street, "cross_street": cross_street}, ConversationState())

    assert len(result["candidates"]) == 1
    assert "without asking" in result["note"]


# Break caught: a misspelled or ambiguous location looks certain, so the assistant picks
# one instead of checking, and every arrival time is for the wrong place.
def test_doubt_is_visible():
    assert not any(place.exact for place in find_places("Gough", "Suter"))

    # Also with an ending: the model sometimes adds one that nobody said.
    for said in ("24th", "24th Street"):
        both = find_places(said, house_number=1300)
        assert {place.name for place in both} == {"1300 24TH ST", "1300 24TH AVE"}

    # A stadium that is not on the list, and a park that is only spelled like it.
    other = find_location({"place_name": "Oracle Park"}, ConversationState())
    assert "without asking" not in other["note"]


# Break caught: a location that does not exist comes back as the nearest thing to it.
def test_a_place_that_does_not_exist_is_not_found():
    assert find_places("Market", house_number=99999) == []
    assert find_places("Atlantis", "Market") == []
    assert find_places("55th", "Market") == []  # not 5th, one letter away
