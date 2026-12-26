"""The tools: team-written functions the model can ask us to run.

The model never runs code. It answers "call extract_incident with these
values"; our agent loop runs the function and sends the result back. Each tool
therefore has two halves here: the definition the model reads, and the Python
function we run. Every tool is documented in docs/TOOLS.md.

A tool never raises into the conversation (D11): a failure comes back as a
result with "status": "error", worded so the model can act on it.
"""

from dataclasses import asdict, dataclass, field

from secondsmatter.places import Place, find_places
from secondsmatter.schemas import FIND_LOCATION_SCHEMA, INCIDENT_DRAFT_SCHEMA, IncidentDraft
from secondsmatter.simulation import Fleet, start_fleet


@dataclass
class ConversationState:
    """What is known in one conversation. Tools write here and later tools read
    from here. A tool puts a new value in a field and never edits the old one, so
    that agent.py can undo a turn by keeping the earlier values.

    `place` is where the incident is, or None while that is not known. `offered`
    holds every place find_location has returned, by id. `fleet` is the simulated
    fleet of this conversation, which every conversation starts equal.
    """

    incident: IncidentDraft | None = None
    place: Place | None = None
    offered: dict[str, Place] = field(default_factory=dict)
    fleet: Fleet = field(default_factory=start_fleet)


FIND_LOCATION_TOOL = {
    "name": "find_location",
    "description": (
        "Search the official list of San Francisco corners, addresses, public buildings, "
        "parks and neighborhoods. Call it before extract_incident whenever a location is "
        "given or corrected. Give street and cross_street for a corner, street and "
        "house_number for an address, or place_name for anything with a name. If nothing "
        "fits, search again with another spelling or another part of what was said."
    ),
    "strict": True,
    "input_schema": FIND_LOCATION_SCHEMA,
}


def find_location(tool_input: dict, state: ConversationState) -> dict:
    """Search for the place that was said, and remember what was offered (D29).

    Returns the result the model reads next:
    - "found": the candidates, best first, each with its id and neighborhood, and
      whether the name is exact or only similar.
    - "not_found": nothing fits, so the model should try again or ask.
    - "error": the search was incomplete, for example a street with nothing else.
    """
    street = (tool_input.get("street") or "").strip()
    cross_street = (tool_input.get("cross_street") or "").strip()
    name = (tool_input.get("place_name") or "").strip()
    house_number = tool_input.get("house_number")
    if not name and not (street and (cross_street or house_number is not None)):
        return {
            "status": "error",
            "error": "Give street with cross_street or house_number, or give place_name.",
        }

    found = find_places(street, cross_street, house_number, name)
    if not found:
        return {
            "status": "not_found",
            "note": (
                "No such place on the list. Try another spelling once, then ask the "
                "dispatcher for the nearest corner. Do not guess the neighborhood."
            ),
        }

    state.offered = {**state.offered, **{place.place_id: place for place in found}}
    if len(found) == 1 and (found[0].exact or not name):
        # One street name that is only similar is a spelling mistake. One place name that
        # is only similar can be another place: "Oracle Park" is like "Allyne Park".
        note = (
            "This is the only match, so use it without asking, and say which place it is. "
            "The dispatcher will correct it if it is wrong."
        )
    else:
        note = (
            "Use a candidate only if it clearly is the place that was said. If several "
            "fit equally, or none does, ask the dispatcher which one. If they differ only "
            "in the ending (ST or AVE), use one only if the dispatcher wrote that ending."
        )
    return {
        "status": "found",
        "candidates": [
            {
                "place_id": place.place_id,
                "place": place.name,
                "neighborhood": place.neighborhood,
                "match": "exact" if place.exact else "similar",
            }
            for place in found
        ],
        "note": note,
    }


EXTRACT_INCIDENT_TOOL = {
    "name": "extract_incident",
    "description": (
        "Record the incident the dispatcher is describing, as a structured draft. "
        "Call it when the dispatcher describes a new incident, and again when they "
        "correct one: the new draft replaces the old, so send every field again. "
        "Record only what the dispatcher said. The result lists any field still missing; ask the "
        "dispatcher for it rather than guessing."
    ),
    # Strict tool use (D20): the API guarantees the input matches input_schema.
    "strict": True,
    "input_schema": INCIDENT_DRAFT_SCHEMA,
}


def extract_incident(tool_input: dict, state: ConversationState) -> dict:
    """Store the draft in the conversation state and report what is missing.

    Returns the result the model reads next:
    - "recorded": the draft, the place it was matched to, and what is still
      missing: the place, the priority, or both. Each comes with a note telling
      the model to ask. Inferring a priority is a clinical judgement the project
      does not make (D18), and a guessed place would make every arrival time
      wrong (D29).
    - "error": what was wrong. The earlier draft, if any, is kept.

    The model may only use a place_id that find_location returned in this
    conversation, so it cannot invent a place.
    """
    try:
        draft = IncidentDraft.from_input(tool_input)
    except ValueError as problem:
        return {"status": "error", "error": str(problem)}

    if draft.place_id is not None and draft.place_id not in state.offered:
        return {
            "status": "error",
            "error": "Unknown place_id. Call find_location and use an id it returns.",
        }

    state.incident = draft
    state.place = state.offered.get(draft.place_id)

    missing, notes = [], []
    if state.place is None:
        missing.append("place")
        notes.append(
            "The location is not matched to a real place. Use find_location, or ask the "
            "dispatcher for the nearest corner; do not guess the neighborhood."
        )
    if draft.priority is None:
        missing.append("priority")
        notes.append(
            "Priority was not stated. Ask the dispatcher for it; do not infer it "
            "from the description."
        )
    result = {
        "status": "recorded",
        "incident": asdict(draft),
        "place": state.place.name if state.place else None,
        "neighborhood": state.place.neighborhood if state.place else None,
        "missing": missing,
    }
    if notes:
        result["note"] = " ".join(notes)
    return result


# Every tool the model is offered, in a fixed order. Built once and sent unchanged
# on every request: Haiku 5.5 checks that the tools did not change under its
# earlier reasoning, and may reject the request if they did.
TOOLS = [FIND_LOCATION_TOOL, EXTRACT_INCIDENT_TOOL]

# The Python function behind each tool name.
_FUNCTIONS = {"find_location": find_location, "extract_incident": extract_incident}


def run_tool(name: str, tool_input: dict, state: ConversationState) -> dict:
    """Run the tool the model asked for, by name.

    A name with no function behind it is answered, not raised (D11): the model
    learns the tool does not exist and can answer differently.
    """
    function = _FUNCTIONS.get(name)
    if function is None:
        return {"status": "error", "error": f"Unknown tool: {name}"}
    return function(tool_input, state)
