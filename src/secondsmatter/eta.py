"""How long an ambulance takes to reach a place.

Every arrival time in the application comes from `arrival_minutes()`. It receives the
ambulance and the place, so the formula inside it can be exchanged for a navigation
service without changing anything that calls it (D27).
"""

from dataclasses import dataclass

from secondsmatter.data import kilometres
from secondsmatter.places import Place

# Priority -> (fixed minutes, minutes per kilometre), measured on trips of 2025 by
# `uv run python -m secondsmatter.data 2025`, which prints these numbers. The priority is
# the one the dispatcher states; the numbers only say how fast such trips were.
TRAVEL_TIME = {
    3: (2.64, 1.44),
    2: (5.96, 2.30),
}


@dataclass(frozen=True)
class Ambulance:
    """One unit of the simulated fleet and where it is now. The neighborhood is only for
    people to read: every calculation uses the coordinates."""

    unit_id: str
    unit_type: str
    latitude: float
    longitude: float
    neighborhood: str = ""


def arrival_minutes(ambulance: Ambulance, place: Place, priority: int) -> float:
    """Estimated minutes from dispatch to arrival: a fixed part, plus a part that grows
    with the straight-line distance. It knows nothing of hills, streets or traffic."""
    fixed, per_km = TRAVEL_TIME[priority]
    distance = kilometres(
        ambulance.latitude, ambulance.longitude, place.latitude, place.longitude
    )
    return fixed + per_km * distance
