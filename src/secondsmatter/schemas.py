"""The shape of the answers our code acts on.

D6 says every answer the code acts on is schema-bound. This module holds the
first one, the incident draft, written twice on purpose:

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

INCIDENT_DRAFT_SCHEMA = {
    "type": "object",
    "properties": {
        "call_type": {
            "type": "string",
            "description": "The kind of incident, in the dispatcher's own words.",
        },
        "location_text": {
            "type": "string",
            "description": "The location exactly as the dispatcher wrote it.",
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
    "required": ["call_type", "location_text", "summary"],
    "additionalProperties": False,
}


@dataclass(frozen=True)
class IncidentDraft:
    """One incident as the dispatcher described it. Frozen: a correction makes a
    new draft rather than editing this one."""

    call_type: str
    location_text: str
    summary: str
    priority: int | None = None

    @classmethod
    def from_input(cls, data: dict) -> "IncidentDraft":
        """Build a draft from a tool input, or raise ValueError naming the problem.

        Strict tool use should make these checks redundant. They stay because
        the draft feeds every later decision, and a wrong value caught here is
        cheaper than one caught by a dispatcher.
        """
        for name in INCIDENT_DRAFT_SCHEMA["required"]:
            value = data.get(name)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"Missing required field: {name}")

        priority = data.get("priority")
        if priority is not None and priority not in PRIORITY_CODES:
            raise ValueError(f"Field priority must be one of {PRIORITY_CODES}, got {priority!r}")

        return cls(
            call_type=data["call_type"],
            location_text=data["location_text"],
            summary=data["summary"],
            priority=priority,
        )
