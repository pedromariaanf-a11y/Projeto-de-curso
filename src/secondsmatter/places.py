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
from dataclasses import dataclass
from difflib import SequenceMatcher, get_close_matches
from functools import lru_cache

import requests

from secondsmatter.data import DATA_DIR

PLACES_FILE = DATA_DIR / "sf_places.csv"
FIELDS = ["kind", "name", "number_from", "number_to", "neighborhood"]

# How alike two names must be, from 0 to 1, to be offered as a possible match.
SIMILAR_ENOUGH = 0.72
MAX_RESULTS = 6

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
    exact: bool = True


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
        self.houses = defaultdict(list)  # street -> (id, from, to, neighborhood)
        self.names = []  # (clean name, place)
        self.streets = defaultdict(set)  # name without ending -> full names
        for index, row in enumerate(rows):
            kind, name, neighborhood = row["kind"], row["name"], row["neighborhood"]
            place = Place(f"{kind}-{index}", name, neighborhood)
            if kind == "corner":
                pair = [_clean(street) for street in name.split(" / ")]
                self.corners[frozenset(pair)].append(place)
            elif kind == "house":
                pair = [_clean(name)]
                numbers = (int(row["number_from"]), int(row["number_to"]))
                self.houses[pair[0]].append((place.place_id, *numbers, neighborhood))
            else:
                pair = []
                self.names.append((_clean(name), place))
            for street in pair:
                self.streets[_without_ending(street)].add(street)

    def similar_streets(self, said: str) -> dict[str, float]:
        """Full street names that may be what was said, with a score up to 1. "24th"
        scores 1 for both 24TH ST and 24TH AVE; "24th Street" only for the first."""
        said = _clean(said)
        short = _without_ending(said)
        scores = {}
        for name in get_close_matches(short, self.streets, n=4, cutoff=SIMILAR_ENOUGH):
            score = SequenceMatcher(None, short, name).ratio()
            for street in self.streets[name]:
                same_ending = said in (short, street)
                scores[street] = score if same_ending else score - 0.1
        return scores


@lru_cache(maxsize=1)
def _places() -> _Places:
    """The list, read once per process."""
    with open(PLACES_FILE, encoding="utf-8", newline="") as file:
        return _Places(list(csv.DictReader(file)))


def find_places(
    street: str = "", cross_street: str = "", house_number: int | None = None, name: str = ""
) -> list[Place]:
    """Places that fit, best first: a corner (two streets), a house number on a street,
    or the name of a building, a park or a neighborhood.

    When something fits exactly, only exact results are returned. Several exact results
    mean that what was said is ambiguous, and somebody has to be asked.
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
            for place_id, first, last, neighborhood in places.houses.get(full_name, []):
                # One stretch holds only odd or only even numbers: one side of the street.
                if first <= house_number <= last and house_number % 2 == first % 2:
                    place = Place(
                        f"{place_id}-{house_number}", f"{house_number} {full_name}", neighborhood
                    )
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
    exact = [place for score, place in scored if score == 1]
    if exact:
        return exact[:MAX_RESULTS]
    return [
        Place(place.place_id, place.name, place.neighborhood, exact=False)
        for _, place in scored[:MAX_RESULTS]
    ]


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
    first and last number of each run of houses in the same neighborhood."""
    sides = defaultdict(set)
    for row in addresses:
        number, street = row.get("address_number"), row.get("street_full_street_name")
        if street and row.get("nhood") and number and number.isdigit():
            sides[(_clean(street), int(number) % 2)].add((int(number), row["nhood"]))

    stretches = []
    for (street, _), houses in sorted(sides.items()):
        start = previous = None
        for number, neighborhood in sorted(houses):
            if start and neighborhood == start[1]:
                previous = number
                continue
            if start:
                stretches.append((street, start[0], previous, start[1]))
            start, previous = (number, neighborhood), number
        stretches.append((street, start[0], previous, start[1]))
    return [
        dict(kind="house", name=s, number_from=a, number_to=b, neighborhood=n)
        for s, a, b, n in stretches
    ]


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
                _fetch, "ramy-di5m", select=address_columns, group=address_columns,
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

    found = {(name, "neighborhood", name) for name, _ in shapes}
    for row in corners.result():
        if row.get("latitude") and row.get("street_name_1") and row.get("street_name_2"):
            streets = sorted(_clean(row[key]) for key in ("street_name_1", "street_name_2"))
            zone = neighborhood_at(row["longitude"], row["latitude"])
            found.add((" / ".join(streets), "corner", zone))
    for row in landmarks.result():
        if row.get("name") and row.get("the_geom"):
            point = row["the_geom"]["coordinates"]
            while isinstance(point[0], list):  # an outline: its first point is enough
                point = point[0]
            found.add((" ".join(row["name"].split()), "place", neighborhood_at(*point[:2])))
    for rows, key in ((buildings.result(), "common_name"), (parks.result(), "property_name")):
        for row in rows:
            if row.get(key) and row.get("latitude"):
                zone = neighborhood_at(row["longitude"], row["latitude"])
                found.add((" ".join(row[key].split()), "place", zone))

    rows = [
        dict(kind=kind, name=name, number_from="", number_to="", neighborhood=zone)
        for name, kind, zone in sorted(found, key=str)
        if zone
    ] + _house_stretches(addresses)

    PLACES_FILE.parent.mkdir(parents=True, exist_ok=True)
    with open(PLACES_FILE, "w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, FIELDS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    return len(rows)


if __name__ == "__main__":
    print(f"{build():,} rows written to {PLACES_FILE}")
