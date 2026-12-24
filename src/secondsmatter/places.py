"""Places in San Francisco: what a caller says -> a real place and its neighborhood.

The model is bad at naming the neighborhood of an address, and wrong without saying so
(D29). So it does not try: it turns the caller's words into a search, `find_places()`
looks in the city's own lists, and the model picks one result or asks. The neighborhood
always comes from the list, never from the model.

The list is `data/sf_places.csv`, committed to Git, so the application needs no external
service. It is built from public DataSF datasets with:

    uv run python -m secondsmatter.places
"""

import csv
import re
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, replace
from difflib import SequenceMatcher, get_close_matches
from functools import lru_cache
from itertools import groupby
from math import cos, hypot, radians

import requests

from secondsmatter.data import DATA_DIR

PLACES_FILE = DATA_DIR / "sf_places.csv"
FIELDS = [
    "kind", "name", "neighborhood", "latitude", "longitude",
    # Only for a stretch of houses: its first and last number, and where the last one is.
    "number_from", "number_to", "latitude_to", "longitude_to",
]

# How alike two names must be, from 0 to 1, to be offered as a possible match.
SIMILAR_ENOUGH = 0.72
MAX_RESULTS = 6

# What a street loses when only its ending differs (24TH AVE for "24th Street"). Small, so
# that it still counts as the same name and is offered too: the model sometimes adds an
# ending nobody said, and the other street must not disappear because of it.
OTHER_ENDING = 0.01

# Two results in the same neighborhood and closer than this count as the same spot: the
# difference is about half a minute of driving, not worth a question to the dispatcher.
SAME_SPOT_KM = 0.3

# Street endings, written the way the city's lists write them.
ENDINGS = {
    "STREET": "ST", "AVENUE": "AVE", "AV": "AVE", "BOULEVARD": "BLVD", "DRIVE": "DR",
    "ROAD": "RD", "COURT": "CT", "PLACE": "PL", "LANE": "LN", "TERRACE": "TER",
    "HIGHWAY": "HWY", "ALLEY": "ALY", "CIRCLE": "CIR", "PLAZA": "PLZ",
}


@dataclass(frozen=True)
class Place:
    """One result of a search. `exact` is False when the name was only similar."""

    place_id: str
    name: str
    neighborhood: str
    latitude: float
    longitude: float
    exact: bool = True


def kilometres(lat_a: float, lon_a: float, lat_b: float, lon_b: float) -> float:
    """Straight-line distance. A degree of latitude is 111.2 km everywhere; a degree of
    longitude shrinks towards the poles, by the cosine of the latitude."""
    east_west = (lon_b - lon_a) * 111.2 * cos(radians((lat_a + lat_b) / 2))
    return hypot((lat_b - lat_a) * 111.2, east_west)


# --- Searching ---------------------------------------------------------------


def _clean(name: str) -> str:
    """One spelling for every name: capitals, no punctuation, "05TH" -> "5TH",
    "Street" -> "ST"."""
    words = re.findall(r"[A-Z0-9]+", name.upper().replace("'", ""))
    words = [re.sub(r"^0+(?=\d)", "", word) for word in words]
    return " ".join(ENDINGS.get(word, word) for word in words)


def _without_ending(street: str) -> str:
    """"MARKET ST" -> "MARKET", because callers rarely say the ending."""
    first, _, last = street.rpartition(" ")
    return first if first and last in ENDINGS.values() else street


class _Places:
    """The list in memory, arranged so that each kind of search is a lookup."""

    def __init__(self, rows: list[dict]):
        self.corners = defaultdict(list)  # {two streets} -> places
        self.houses = defaultdict(list)  # street -> (id, row of the stretch)
        self.names = []  # (clean name, place)
        self.streets = defaultdict(set)  # name without ending -> full names
        for index, row in enumerate(rows):
            kind, name, neighborhood = row["kind"], row["name"], row["neighborhood"]
            point = float(row["latitude"]), float(row["longitude"])
            place = Place(f"{kind}-{index}", name, neighborhood, *point)
            if kind == "corner":
                pair = [_clean(street) for street in name.split(" / ")]
                self.corners[frozenset(pair)].append(place)
            elif kind == "house":
                pair = [_clean(name)]
                self.houses[pair[0]].append((place.place_id, row))
            else:
                pair = []
                self.names.append((_clean(name), place))
            for street in pair:
                self.streets[_without_ending(street)].add(street)

    def similar_streets(self, said: str) -> dict[str, float]:
        """Full street names that may be what was said, with a score up to 1. "24th"
        scores 1 for both 24TH ST and 24TH AVE; "24th Street" scores 1 for the first and
        a little less for the second.

        A number is never "similar" to another: 15TH and 5TH differ by one letter and are
        different streets."""
        said = _clean(said)
        short = _without_ending(said)
        scores = {}
        for name in get_close_matches(short, self.streets, n=4, cutoff=SIMILAR_ENOUGH):
            if re.findall(r"\d+", name) != re.findall(r"\d+", short):
                continue
            score = SequenceMatcher(None, short, name).ratio()
            for street in self.streets[name]:
                same_ending = said in (short, street)
                scores[street] = score if same_ending else score - OTHER_ENDING
        return scores


@lru_cache(maxsize=1)
def _places() -> _Places:
    """The list, read once per process."""
    with open(PLACES_FILE, encoding="utf-8", newline="") as file:
        return _Places(list(csv.DictReader(file)))


def _house(place_id: str, stretch: dict, number: int) -> Place | None:
    """The house with this number, if it is in the stretch. Its position is estimated from
    those of the first and last house, in proportion to the number."""
    first, last = int(stretch["number_from"]), int(stretch["number_to"])
    # One stretch holds only odd or only even numbers: one side of the street.
    if not first <= number <= last or number % 2 != first % 2:
        return None
    part = (number - first) / (last - first) if last > first else 0
    latitude, longitude = (
        float(stretch[axis]) + part * (float(stretch[f"{axis}_to"]) - float(stretch[axis]))
        for axis in ("latitude", "longitude")
    )
    return Place(
        f"{place_id}-{number}", f"{number} {stretch['name']}", stretch["neighborhood"],
        latitude, longitude,
    )


def _without_repeats(places: list[Place]) -> list[Place]:
    """Drop a place that is the same spot as a better one already in the list."""
    kept = []
    for place in places:
        if not any(
            place.neighborhood == other.neighborhood
            and kilometres(place.latitude, place.longitude, other.latitude, other.longitude)
            <= SAME_SPOT_KM
            for other in kept
        ):
            kept.append(place)
    return kept


def find_places(
    street: str = "", cross_street: str = "", house_number: int | None = None, name: str = ""
) -> list[Place]:
    """Places that fit, best first: a corner (two streets), a house number on a street,
    or the name of a building, a park or a neighborhood.

    When a name fits, results that are only spelled like it are left out. Results at the same spot
    are returned once, so several results mean several different places, and somebody has
    to be asked.
    """
    places = _places()
    scored = []  # (score, place)

    if street and cross_street:
        crossing = places.similar_streets(cross_street)
        for one, score in places.similar_streets(street).items():
            for other, other_score in crossing.items():
                for place in places.corners.get(frozenset((one, other)), []):
                    scored.append((min(score, other_score), place))
    elif street and house_number is not None:
        for full_name, score in places.similar_streets(street).items():
            for place_id, stretch in places.houses.get(full_name, []):
                if place := _house(place_id, stretch, house_number):
                    scored.append((score, place))
    elif name:
        said = _clean(name)
        words = set(said.split())
        for clean_name, place in places.names:
            shared = len(words & set(clean_name.split())) / max(len(words), 1)
            score = max(SequenceMatcher(None, said, clean_name).ratio(), 0.95 * shared)
            if score >= SIMILAR_ENOUGH:
                scored.append((score, place))

    scored.sort(key=lambda item: (-item[0], len(item[1].name), item[1].place_id))
    same_name = [item for item in scored if item[0] >= 1 - OTHER_ENDING]
    results = [replace(place, exact=score == 1) for score, place in same_name or scored]
    return _without_repeats(results)[:MAX_RESULTS]


# --- Building the list -------------------------------------------------------

_API = "https://data.sf.gov/resource/{}.json"


def _fetch(dataset: str, **query) -> list[dict]:
    response = requests.get(
        _API.format(dataset), params={f"${key}": value for key, value in query.items()}, timeout=60
    )
    response.raise_for_status()
    return response.json()


def _inside(ring: list, x: float, y: float) -> bool:
    """Is the point inside the outline? Draw a line from the point to the right and count
    the borders it crosses: an odd count means inside (the "ray casting" method)."""
    crossed = False
    for (x1, y1), (x2, y2) in zip(ring, ring[1:] + ring[:1]):
        if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1:
            crossed = not crossed
    return crossed


def _house_stretches(addresses: list[dict]) -> list[dict]:
    """220,000 addresses -> a few thousand stretches: on one side of one street, the
    first and last house of each run in the same neighborhood."""
    sides = defaultdict(set)
    for row in addresses:
        number, street = row.get("address_number"), row.get("street_full_street_name")
        if street and row.get("nhood") and number and number.isdigit():
            point = float(row["latitude"]), float(row["longitude"])
            sides[(_clean(street), int(number) % 2)].add((int(number), row["nhood"], *point))

    stretches = []
    for (street, _), houses in sorted(sides.items()):
        for neighborhood, run in groupby(sorted(houses), key=lambda house: house[1]):
            run = list(run)
            first, last = run[0], run[-1]
            stretches.append(
                dict(
                    kind="house", name=street, neighborhood=neighborhood,
                    number_from=first[0], latitude=first[2], longitude=first[3],
                    number_to=last[0], latitude_to=last[2], longitude_to=last[3],
                )
            )
    return stretches


def build() -> int:
    """Download the city's lists and write PLACES_FILE. Returns the number of rows."""
    pages = range(0, 250_000, 50_000)
    with ThreadPoolExecutor(5) as pool:
        areas = pool.submit(_fetch, "j2bu-swwd", limit=100)
        corners = pool.submit(_fetch, "jfxm-zeee", limit=50_000)
        landmarks = pool.submit(_fetch, "97yj-54sx", limit=5_000)
        buildings = pool.submit(
            _fetch, "nc68-ngbr", where="city='San Francisco'", limit=5_000
        )
        parks = pool.submit(_fetch, "gtr9-ntp6", limit=5_000)
        address_columns = "address_number,street_full_street_name,nhood"
        address_pages = [
            pool.submit(
                _fetch, "ramy-di5m", group=address_columns,
                select=f"{address_columns},avg(latitude) as latitude,avg(longitude) as longitude",
                order=address_columns, limit=50_000, offset=offset,
            )
            for offset in pages
        ]
    addresses = [row for page in address_pages for row in page.result()]
    if len(address_pages[-1].result()) == 50_000:
        raise RuntimeError("More addresses than expected: raise the number of pages")

    shapes = [
        (area["nhood"], polygon)
        for area in areas.result()
        for polygon in area["the_geom"]["coordinates"]
    ]

    def neighborhood_at(longitude, latitude) -> str | None:
        x, y = float(longitude), float(latitude)
        for name, (outline, *holes) in shapes:
            if _inside(outline, x, y) and not any(_inside(hole, x, y) for hole in holes):
                return name
        return None  # outside the city's neighborhoods

    rows = []

    def add(kind: str, name: str, longitude, latitude) -> None:
        if zone := neighborhood_at(longitude, latitude):
            rows.append(
                dict(kind=kind, name=" ".join(name.split()), neighborhood=zone,
                     latitude=float(latitude), longitude=float(longitude))
            )

    for row in corners.result():
        if row.get("latitude") and row.get("street_name_1") and row.get("street_name_2"):
            streets = sorted(_clean(row[key]) for key in ("street_name_1", "street_name_2"))
            add("corner", " / ".join(streets), row["longitude"], row["latitude"])
    for row in landmarks.result():
        if row.get("name") and row.get("the_geom"):
            point = row["the_geom"]["coordinates"]
            while isinstance(point[0], list):  # an outline: its first point is enough
                point = point[0]
            add("place", row["name"], *point[:2])
    for source, key in ((buildings.result(), "common_name"), (parks.result(), "property_name")):
        for row in source:
            if row.get(key) and row.get("latitude"):
                add("place", row[key], row["longitude"], row["latitude"])

    # The centre of a neighborhood is the average position of its corners.
    for zone in sorted({name for name, _ in shapes}):
        inside = [r for r in rows if r["kind"] == "corner" and r["neighborhood"] == zone]
        centre = {
            axis: sum(row[axis] for row in inside) / len(inside)
            for axis in ("latitude", "longitude")
        }
        rows.append(dict(kind="neighborhood", name=zone, neighborhood=zone, **centre))

    # The city lists a corner once per order of its streets, and often once per lane.
    rows.sort(key=lambda row: (row["kind"], row["name"], row["latitude"], row["longitude"]))
    kept = []
    for row in rows:
        last = kept[-1] if kept else None
        if last and all(row[key] == last[key] for key in ("kind", "name", "neighborhood")):
            here, there = ((r["latitude"], r["longitude"]) for r in (row, last))
            if kilometres(*here, *there) <= SAME_SPOT_KM:
                continue
        kept.append(row)
    rows = kept + _house_stretches(addresses)
    for row in rows:  # five decimals are about one metre
        for key in ("latitude", "longitude", "latitude_to", "longitude_to"):
            if key in row:
                row[key] = round(row[key], 5)

    PLACES_FILE.parent.mkdir(parents=True, exist_ok=True)
    with open(PLACES_FILE, "w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, FIELDS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    return len(rows)


if __name__ == "__main__":
    print(f"{build():,} rows written to {PLACES_FILE}")
