"""The map that the page opens: the free ambulances, the incident, and what the city loses if
one ambulance leaves (D34). It draws what the other modules worked out, and decides nothing.

The streets in the background come from an outside service (CARTO). Everything else is drawn
from our own data, so without that service the map only loses its background.
"""

import csv
from functools import lru_cache
from math import cos, log2, radians, sqrt
from urllib.parse import quote

import pydeck as pdk

from secondsmatter.coverage import PRIORITY_SHARE, THRESHOLD_MINUTES
from secondsmatter.eta import arrival_minutes
from secondsmatter.places import PLACES_FILE, Place
from secondsmatter.simulation import Fleet, send_unit

ROLE_COLORS = {"recommended": "#15803d", "alternative": "#2563eb", "comparison": "#64748b"}
OTHER_UNIT = "#94a3b8"
INCIDENT, PICKED = "#dc2626", "#f97316"
NOT_REACHED, SLOWER = [220, 38, 38, 105], [245, 158, 11, 80]  # red, green, blue, opacity

CITY_CENTRE = (37.757, -122.440)
CITY_ZOOM = 11.1  # the whole city in the window of the page
NARROWER = cos(radians(CITY_CENTRE[0]))  # a degree of longitude, next to one of latitude
METRES_PER_DEGREE = 111_320

CELL_METRES = 130  # from the centre of a painted hexagon to its corner
SLOWER_MINUTES = 0.5  # a smaller difference is not painted


# --- Where a click can land, and where the map is painted ---------------------


@lru_cache
def _corners() -> tuple[dict, ...]:
    """Every corner of the places list, also the ends of streets."""
    with open(PLACES_FILE, encoding="utf-8", newline="") as file:
        return tuple(
            {
                "name": row["name"],
                "neighborhood": row["neighborhood"],
                "latitude": float(row["latitude"]),
                "longitude": float(row["longitude"]),
            }
            for row in csv.DictReader(file)
            if row["kind"] == "corner"
        )


@lru_cache
def crossings() -> tuple[dict, ...]:
    """The corners a click can land on: two streets with a name, and one corner per spot."""
    spots = {}
    for corner in _corners():
        streets = corner["name"].split(" / ")
        if not any(street.split()[0] in ("END", "UNNAMED") for street in streets):
            spots.setdefault((corner["latitude"], corner["longitude"]), corner)
    return tuple(spots.values())


@lru_cache
def _cells() -> tuple[Place, ...]:
    """A honeycomb of points over the streets of the city, each one a place to drive to."""
    up = CELL_METRES * 1.5 / METRES_PER_DEGREE
    across = CELL_METRES * sqrt(3) / METRES_PER_DEGREE / NARROWER
    found = set()
    for corner in _corners():
        row = round(corner["latitude"] / up)
        column = round(corner["longitude"] / across - (row % 2) / 2)
        found |= {(row, column - 1), (row, column), (row, column + 1)}
    return tuple(
        Place("", "", "", row * up, (column + (row % 2) / 2) * across)  # odd rows are shifted
        for row, column in sorted(found)
    )


# --- What the city loses ------------------------------------------------------


def _waits(fleet: Fleet, cell: Place) -> dict[int, float]:
    """Priority -> minutes until the closest free ambulance reaches this cell."""
    return {
        priority: min(arrival_minutes(unit, cell, priority) for unit in fleet.free)
        for priority in PRIORITY_SHARE
    }


@lru_cache(maxsize=32)
def losses(fleet: Fleet, unit_id: str) -> list[dict]:
    """The cells that wait longer if this ambulance leaves, with the colour of each one.

    `uncovered` follows the coverage rate (D3): for some priority, the cell was reached within
    the threshold and no longer is.
    """
    fleet_after = send_unit(fleet, unit_id)
    if not fleet_after.free:
        return []
    painted = []
    for cell in _cells():
        now, after = _waits(fleet, cell), _waits(fleet_after, cell)
        uncovered = any(now[p] <= THRESHOLD_MINUTES < after[p] for p in PRIORITY_SHARE)
        added = sum(share * (after[p] - now[p]) for p, share in PRIORITY_SHARE.items())
        if uncovered or added >= SLOWER_MINUTES:
            painted.append({
                "latitude": cell.latitude,
                "longitude": cell.longitude,
                "uncovered": uncovered,
                "color": NOT_REACHED if uncovered else SLOWER,
            })
    return painted


# --- Drawing ------------------------------------------------------------------


def _icon(drawing: str, anchor: int) -> dict:
    """A drawing (SVG) as pydeck wants it. `anchor` is the height, from 0 to 128, of the point
    that sits on the coordinates."""
    svg = '<svg xmlns="http://www.w3.org/2000/svg" width="128" height="128" viewBox="0 0 64 64">'
    url = "data:image/svg+xml;charset=utf-8," + quote(f"{svg}{drawing}</svg>")
    return {"url": url, "width": 128, "height": 128, "anchorY": anchor}


def _ambulance(color: str) -> dict:
    """A white van with a cross, on a square of this colour."""
    return _icon(
        f'<rect x="3" y="3" width="58" height="58" rx="15" fill="{color}" stroke="#fff"'
        ' stroke-width="4"/>'
        '<path d="M11 21h26v24H11z M39 28h8l7 9v8H39z" fill="#fff"/>'
        f'<path d="M42 31h4l4 6h-8z M21.5 25h5v5h5v5h-5v5h-5v-5h-5v-5h5z" fill="{color}"/>'
        f'<g fill="#fff" stroke="{color}" stroke-width="2.5">'
        '<circle cx="20" cy="46" r="5"/><circle cx="45" cy="46" r="5"/></g>',
        anchor=64,
    )


def _pin(color: str) -> dict:
    """A pin with an exclamation mark, whose tip is on the place."""
    return _icon(
        f'<path d="M32 62C18 44 11 35 11 24a21 21 0 0 1 42 0c0 11-7 20-21 38z" fill="{color}"'
        ' stroke="#fff" stroke-width="4"/>'
        '<path d="M29 12h6l-1.2 15h-3.6z" fill="#fff"/>'
        '<circle cx="32" cy="33" r="3.4" fill="#fff"/>',
        anchor=124,
    )


def _units(fleet: Fleet, options, shown: str | None) -> list[dict]:
    """The free ambulances. The ones compared are larger, and have a colour and their minutes."""
    compared = {option.unit_id: option for option in options}
    units = []
    for unit in fleet.free:
        option, is_shown = compared.get(unit.unit_id), unit.unit_id == shown
        color = ROLE_COLORS[option.role] if option else OTHER_UNIT
        rgb = [int(color[i : i + 2], 16) for i in (1, 3, 5)]
        units.append({
            "name": unit.unit_id,
            "tip": (
                "Click to see what the city loses" if option
                else f"Free, {unit.unit_type}, {unit.neighborhood}"
            ),
            "compared": option is not None,
            "latitude": unit.latitude,
            "longitude": unit.longitude,
            "label": f"{unit.unit_id}  {option.eta_minutes:.1f} min" if option else "",
            "icon": _ambulance(color),
            "size": 50 if is_shown else 40 if option else 28,
            "line_color": [*rgb, 255 if is_shown else 140],
            "line_width": 5 if is_shown else 2,
        })
    return units


def _view(points: list[dict]) -> pdk.ViewState:
    """Frame these points, or the whole city when there are none."""
    if not points:
        return pdk.ViewState(latitude=CITY_CENTRE[0], longitude=CITY_CENTRE[1], zoom=CITY_ZOOM)
    latitudes = [point["latitude"] for point in points]
    longitudes = [point["longitude"] for point in points]
    # Degrees per pixel, so that the points fit in the middle 900 x 300 pixels of the window.
    degrees = max(
        (max(longitudes) - min(longitudes)) / 900,
        (max(latitudes) - min(latitudes)) / NARROWER / 300,
        1e-5,
    )
    return pdk.ViewState(
        latitude=(min(latitudes) + max(latitudes)) / 2,
        longitude=(min(longitudes) + max(longitudes)) / 2,
        zoom=min(log2(360 / 512 / degrees), 14),  # at zoom 0, the world is 512 pixels wide
    )


def draw(
    fleet: Fleet, place: Place | None, options, shown: str | None, picked: dict | None
) -> pdk.Deck:
    """The whole map. `options` are the ranked ambulances, `shown` the one whose absence is
    painted, and `picked` a corner clicked before, whose message was not sent yet.

    The page reads a click by the `id` of the layer: "crossings" or "units".
    """
    units = _units(fleet, options, shown)
    compared = [unit for unit in units if unit["compared"]]
    pins = []
    if place:
        pins.append({
            "latitude": place.latitude, "longitude": place.longitude, "icon": _pin(INCIDENT)
        })
    if picked:
        pins.append({**picked, "icon": _pin(PICKED)})
    lines = [
        {
            "from": [unit["longitude"], unit["latitude"]],
            "to": [place.longitude, place.latitude],
            "line_color": unit["line_color"],
            "line_width": unit["line_width"],
        }
        for unit in compared
    ]
    spots = [{**spot, "tip": "Click to use this place"} for spot in crossings()]

    at = {"get_position": "[longitude, latitude]"}
    layers = [  # from the bottom to the top
        pdk.Layer(
            "ColumnLayer", losses(fleet, shown) if shown else [], id="losses", **at,
            disk_resolution=6, angle=30, radius=CELL_METRES, coverage=0.97, extruded=False,
            get_fill_color="color",
        ),
        pdk.Layer(  # almost transparent: it only shows under the mouse
            "ScatterplotLayer", spots, id="crossings", **at, pickable=True,
            get_radius=60, radius_min_pixels=7, radius_max_pixels=16,
            get_fill_color=[255, 255, 255, 1], auto_highlight=True,
            highlight_color=[249, 115, 22, 200],
        ),
        pdk.Layer(
            "LineLayer", lines, id="lines", get_source_position="from",
            get_target_position="to", get_color="line_color", get_width="line_width",
        ),
        pdk.Layer(
            "IconLayer", units, id="units", **at, pickable=True, get_icon="icon", get_size="size"
        ),
        pdk.Layer("IconLayer", pins, id="pins", **at, get_icon="icon", get_size=50),
        pdk.Layer(
            "TextLayer", compared, id="labels", **at, get_text="label", get_size=14,
            get_color=[15, 23, 42], get_pixel_offset=[0, 36], font_weight=600,
            # String(): pydeck would read a plain text as the name of a field.
            font_family=pdk.types.String("Source Sans, sans-serif"),
            background=True, get_background_color=[255, 255, 255, 235],
            background_padding=[7, 4, 7, 4],
        ),
    ]
    # First the corner just clicked, then the ambulances compared, then the whole city.
    framed = pins[-1:] if picked else pins + compared if compared else []
    return pdk.Deck(
        layers=layers,
        initial_view_state=_view(framed),
        map_style=None,  # Streamlit's own, which follows the theme of the page
        tooltip={"html": "<b>{name}</b><br>{tip}", "style": {"fontSize": "13px"}},
    )
