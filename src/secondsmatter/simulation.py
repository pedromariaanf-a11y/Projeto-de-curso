"""The simulated fleet: which ambulances are on duty, where the free ones are, and what
changes when one is sent.

The identifiers and types are real units of 2025. How many are on duty and free is an
estimate from the same data. Which ones are free, and where each one is, is SIMULATED: the
source has no shifts, availability or vehicle positions (D30). The reasoning is in
`notebooks/03_fleet_exploration.ipynb`.
"""

import random
from dataclasses import dataclass
from functools import lru_cache

import pandas as pd

from secondsmatter.data import DATA_DIR
from secondsmatter.eta import Ambulance

# Unit type -> (on duty, free): the medians at 15:00 over the days of 2025.
SCENARIO = {"MEDIC": (26, 9), "PRIVATE": (10, 3), "BLS": (3, 1)}

# The number the random draws start from. The same one always gives the same fleet.
SEED = 2025


@dataclass(frozen=True)
class Fleet:
    """The units on duty at one moment. Frozen: a change makes a new Fleet.

    A busy unit is only an identifier, because where it is now is not known.
    """

    free: tuple[Ambulance, ...]
    busy: tuple[str, ...]


@lru_cache
def start_fleet(seed: int = SEED) -> Fleet:
    """The fleet every conversation starts with. Built once per process and then shared,
    which is safe because a Fleet is never edited."""
    units = pd.read_csv(DATA_DIR / "sf_fleet.csv")  # the most used first
    zones = pd.read_csv(DATA_DIR / "sf_zones.csv")
    places = pd.read_csv(DATA_DIR / "sf_places.csv")

    # On duty: the most used units of each type. Free: some of them, at random.
    rng = random.Random(seed)
    free, busy = [], []
    for unit_type, (on_duty, how_many_free) in SCENARIO.items():
        chosen = list(units.loc[units["unit_type"] == unit_type, "unit_id"].head(on_duty))
        free_ids = rng.sample(chosen, how_many_free)
        free += [(unit_id, unit_type) for unit_id in free_ids]
        busy += [unit_id for unit_id in chosen if unit_id not in free_ids]

    # Where each free unit is: a neighborhood, where one with twice the incidents has twice
    # the chance, and then any street corner in it. The draw starts again from the seed, so
    # the positions do not depend on which units were chosen above.
    corners = places[places["kind"] == "corner"].groupby("neighborhood")
    rng = random.Random(seed)
    neighborhoods = rng.choices(
        list(zones["neighborhood"]), weights=list(zones["incidents"]), k=len(free)
    )
    ambulances = []
    for (unit_id, unit_type), neighborhood in zip(free, neighborhoods):
        in_zone = corners.get_group(neighborhood)
        corner = in_zone.iloc[rng.randrange(len(in_zone))]
        ambulances.append(
            Ambulance(
                unit_id,
                unit_type,
                float(corner["latitude"]),
                float(corner["longitude"]),
                neighborhood,
            )
        )
    return Fleet(tuple(ambulances), tuple(busy))


def send_unit(fleet: Fleet, unit_id: str) -> Fleet:
    """A new fleet in which this unit is busy; the one received does not change.

    The unit stays busy until the conversation ends. Raises ValueError if it is not free.
    """
    if unit_id in fleet.busy:
        raise ValueError(f"{unit_id} is busy")
    if unit_id not in [unit.unit_id for unit in fleet.free]:
        raise ValueError(f"{unit_id} is not on duty")
    return Fleet(
        free=tuple(unit for unit in fleet.free if unit.unit_id != unit_id),
        busy=fleet.busy + (unit_id,),
    )
