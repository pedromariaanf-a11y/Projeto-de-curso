"""What sending an ambulance leaves behind: how well the free units cover the city, before
and after one of them goes (D3).

Every number is an ESTIMATE over a simulated fleet, never a real performance figure. The
arrival times come from `eta.py`, and a neighborhood is represented by its centre.
"""

from dataclasses import dataclass
from functools import lru_cache

import pandas as pd

from secondsmatter.data import DATA_DIR
from secondsmatter.eta import arrival_minutes
from secondsmatter.places import Place
from secondsmatter.simulation import Fleet, send_unit

# An incident is covered if a free unit can reach it within this time (D3).
THRESHOLD_MINUTES = 10

# Priority -> share of the 2025 incidents that received an ambulance. Nobody knows the
# priority of the next incident, so each one counts by how common it was.
PRIORITY_SHARE = {3: 0.53, 2: 0.47}

# Incidents that need an ambulance in the 70 minutes a unit is away, from 15:00, on an average
# day of 2025. An UPPER ESTIMATE of what its absence touches: it assumes that no other unit
# is sent or becomes free meanwhile (D19, `notebooks/03_fleet_exploration.ipynb`).
INCIDENTS_WHILE_AWAY = 23.5


@dataclass(frozen=True)
class Coverage:
    """How well the free units cover the city at one moment."""

    rate: float  # share of incidents reached within the threshold, from 0 to 1
    expected_minutes: float | None  # average over the city; None when no unit is free
    minutes_by_neighborhood: dict[str, float]  # empty when no unit is free


@dataclass(frozen=True)
class Impact:
    """The coverage before and after sending one unit, and what the difference costs."""

    before: Coverage
    after: Coverage
    # Minutes added to all the incidents that arrive while the unit is away, together.
    # None when no unit is left, because the wait is then unknown.
    minutes_lost: float | None
    # Where the wait grows the most. None when it grows nowhere, or no unit is left.
    worst_neighborhood: str | None


@lru_cache
def load_zones() -> tuple[tuple[Place, float], ...]:
    """The centre of each neighborhood, with its share of the city's incidents."""
    zones = pd.read_csv(DATA_DIR / "sf_zones.csv")
    total = zones["incidents"].sum()
    return tuple(
        (Place(z.neighborhood, z.neighborhood, z.neighborhood, z.latitude, z.longitude),
         z.incidents / total)
        for z in zones.itertuples()
    )


def measure_coverage(fleet: Fleet) -> Coverage:
    """The coverage rate and the expected response time with the units that are free now."""
    if not fleet.free:
        return Coverage(rate=0.0, expected_minutes=None, minutes_by_neighborhood={})

    rate, expected, by_neighborhood = 0.0, 0.0, {}
    for centre, incident_share in load_zones():
        minutes = 0.0
        for priority, priority_share in PRIORITY_SHARE.items():
            closest = min(arrival_minutes(unit, centre, priority) for unit in fleet.free)
            minutes += priority_share * closest
            if closest <= THRESHOLD_MINUTES:
                rate += incident_share * priority_share
        expected += incident_share * minutes
        by_neighborhood[centre.neighborhood] = minutes
    return Coverage(rate, expected, by_neighborhood)


def coverage_impact(fleet: Fleet, unit_id: str) -> Impact:
    """What the city loses if this unit is sent. It only measures: the fleet received does
    not change. Raises ValueError if the unit is not free."""
    before = measure_coverage(fleet)
    after = measure_coverage(send_unit(fleet, unit_id))
    if after.expected_minutes is None:
        return Impact(before, after, minutes_lost=None, worst_neighborhood=None)

    added = {
        name: minutes - before.minutes_by_neighborhood[name]
        for name, minutes in after.minutes_by_neighborhood.items()
    }
    worst = max(added, key=added.get)
    return Impact(
        before,
        after,
        minutes_lost=(after.expected_minutes - before.expected_minutes) * INCIDENTS_WHILE_AWAY,
        worst_neighborhood=worst if added[worst] > 0 else None,
    )
