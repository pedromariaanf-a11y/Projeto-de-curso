"""The shape of the answers our code acts on.

D6 says every answer the code acts on is schema-bound. This module holds the
input of each tool, and the recommendation, which our code fills and the model only
reads (D32). The incident draft is written twice on purpose:

- `INCIDENT_DRAFT_SCHEMA` is the JSON Schema the API reads. With strict tool use
  (D20) the model's tool input is guaranteed to match it.
- `IncidentDraft` is the same draft as a Python object, the form our code reads.

The two must list the same fields; `tests/test_tools.py` fails if they drift.
The schema is written by hand, not generated, so the rules strict mode needs
(`additionalProperties: false`, no `minimum` or `maxLength`) are in plain view.
"""

from dataclasses import dataclass

# The two priority codes present in the 2025 data. What each one means is not
# confirmed (docs/DATA.md), so a priority is a label, never a severity.
PRIORITY_CODES = (2, 3)

# Every call type in the 2025 data, the most common first. The model chooses one of them, so
# that the protocol's rules, which use the same names, can be applied (D31).
CALL_TYPES = (
    "Medical Incident",
    "Alarms",
    "Other",
    "Citizen Assist / Service Call",
    "Outside Fire",
    "Traffic Collision",
    "Structure Fire / Smoke in Building",
    "Electrical Hazard",
    "Elevator / Escalator Rescue",
    "Gas Leak (Natural and LP Gases)",
    "Smoke Investigation (Outside)",
    "Vehicle Fire",
    "Water Rescue",
    "Odor (Strange / Unknown)",
    "Fuel Spill",
    "Administrative",
    "HazMat",
    "Extrication / Entrapped (Machinery, Vehicle)",
    "Explosion",
    "Industrial Accidents",
    "Mutual Aid / Assist Outside Agency",
    "Train / Rail Incident",
    "High Angle Rescue",
    "Confined Space / Structure Collapse",
    "Watercraft in Distress",
    "Assist Police",
    "Marine Fire",
    "Suspicious Package",
    "Aircraft Emergency",
    "Train / Rail Fire",
)

FIND_LOCATION_SCHEMA = {
    "type": "object",
    "properties": {
        "street": {
            "type": "string",
            "description": (
                "One street. Write numbered streets with digits (5th, not fifth), and "
                "include Street, Avenue and so on only if it was said."
            ),
        },
        "cross_street": {
            "type": "string",
            "description": "The other street, when the location is a corner.",
        },
        "house_number": {
            "type": "integer",
            "description": "The number on `street`, when the location is an address.",
        },
        "place_name": {
            "type": "string",
            "description": (
                "The name of a building, a park or a neighborhood, instead of a street."
            ),
        },
    },
    "additionalProperties": False,
}

INCIDENT_DRAFT_SCHEMA = {
    "type": "object",
    "properties": {
        "call_type": {
            "type": "string",
            "enum": list(CALL_TYPES),
            "description": (
                "The type on this list that fits what the dispatcher described. It says what "
                "kind of incident it is, not how serious. Use Other only if none fits."
            ),
        },
        "location_text": {
            "type": "string",
            "description": "The location exactly as the dispatcher wrote it.",
        },
        # Required, so that the model cannot record the incident before the search answers (D29).
        "place_id": {
            "type": ["string", "null"],
            "description": (
                "The place_id of the place find_location returned for this location. "
                "Use null if no result clearly is the place that was said."
            ),
        },
        "summary": {
            "type": "string",
            "description": (
                "One short sentence on what was reported. "
                "Never include names or other personal details."
            ),
        },
        "priority": {
            "type": "integer",
            "enum": list(PRIORITY_CODES),
            "description": (
                "Only if the dispatcher stated it in words. "
                "Leave it out otherwise: never infer it from the description."
            ),
        },
    },
    "required": ["call_type", "location_text", "summary", "place_id"],
    "additionalProperties": False,
}

LIST_UNITS_SCHEMA = {
    "type": "object",
    "properties": {
        "unavailable_units": {
            "type": "array",
            "items": {"type": "string"},
            "description": (
                "Only when the dispatcher says that a unit cannot be sent, or can again: every "
                "unit that is out of service now, or an empty list if none is. Leave it out "
                "otherwise, and the earlier list is kept."
            ),
        },
    },
    "additionalProperties": False,
}

# The input of estimate_eta and of coverage_impact.
UNIT_IDS_SCHEMA = {
    "type": "object",
    "properties": {
        "unit_ids": {
            "type": "array",
            "items": {"type": "string"},
            "description": "One or more unit ids that list_available_units returned.",
        },
    },
    "required": ["unit_ids"],
    "additionalProperties": False,
}

CONFIRM_DISPATCH_SCHEMA = {
    "type": "object",
    "properties": {
        "unit_id": {
            "type": "string",
            "description": "The one unit the dispatcher asked to send.",
        },
    },
    "required": ["unit_id"],
    "additionalProperties": False,
}


@dataclass(frozen=True)
class IncidentDraft:
    """One incident as the dispatcher described it. Frozen: a correction makes a
    new draft rather than editing this one."""

    call_type: str
    location_text: str
    summary: str
    place_id: str | None  # None while the place is not known
    priority: int | None = None

    @classmethod
    def from_input(cls, data: dict) -> "IncidentDraft":
        """Build a draft from a tool input, or raise ValueError naming the problem.

        Strict tool use should make these checks redundant. They stay because
        the draft feeds every later decision, and a wrong value caught here is
        cheaper than one caught by a dispatcher.
        """
        for name in ("call_type", "location_text", "summary"):
            value = data.get(name)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"Missing required field: {name}")

        if data["call_type"] not in CALL_TYPES:
            raise ValueError(f"Field call_type is not on the list: {data['call_type']!r}")

        priority = data.get("priority")
        if priority is not None and priority not in PRIORITY_CODES:
            raise ValueError(f"Field priority must be one of {PRIORITY_CODES}, got {priority!r}")

        return cls(
            call_type=data["call_type"],
            location_text=data["location_text"],
            summary=data["summary"],
            place_id=data.get("place_id"),
            priority=priority,
        )


@dataclass(frozen=True)
class DispatchRecommendation:
    """One ambulance shown to the dispatcher. Every value comes from `ranking.py` (D32).

    `role` is "recommended", "alternative" (also worth it, or the fastest) or "comparison"
    (not worth it, and `reason` says why). `minutes_lost` and `expected_response_after` are
    None when no other unit would be free, because the wait is then unknown.
    """

    unit_id: str
    unit_type: str
    role: str
    reason: str
    eta_minutes: float
    extra_minutes: float  # after the fastest eligible unit
    accepted_delay: float  # how large extra_minutes may be for this incident
    coverage_after: float  # share of incidents reached in time, from 0 to 1
    expected_response_after: float | None
    minutes_lost: float | None  # by the incidents that arrive while the unit is away
    protocol_rule: str


@dataclass(frozen=True)
class DispatchRequest:
    """A dispatch that waits for a person: what the page shows beside Confirm and Cancel."""

    unit_id: str
    unit_type: str
    place: str
    eta_minutes: float
    minutes_lost: float | None  # as in DispatchRecommendation
    coverage_before: float
    coverage_after: float
