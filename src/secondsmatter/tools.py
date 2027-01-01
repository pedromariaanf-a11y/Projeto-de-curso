"""The tools: team-written functions the model can ask us to run.

The model never runs code. It answers "call extract_incident with these
values"; our agent loop runs the function and sends the result back. Each tool
therefore has two halves here: the definition the model reads, and the Python
function we run. Every tool is documented in docs/TOOLS.md.

A tool never raises into the conversation (D11): a failure comes back as a
result with "status": "error", worded so the model can act on it.
"""

import logging
from dataclasses import asdict, dataclass, field

from secondsmatter import coverage
from secondsmatter.data import kilometres
from secondsmatter.eta import arrival_minutes
from secondsmatter.places import Place, find_places
from secondsmatter.protocol import rules_for
from secondsmatter.ranking import accepted_delay, eligible_arrivals, rank_options
from secondsmatter.schemas import (
    CONFIRM_DISPATCH_SCHEMA,
    FIND_LOCATION_SCHEMA,
    INCIDENT_DRAFT_SCHEMA,
    LIST_UNITS_SCHEMA,
    UNIT_IDS_SCHEMA,
    DispatchRecommendation,
    DispatchRequest,
    IncidentDraft,
)
from secondsmatter.simulation import Fleet, send_unit, start_fleet

logger = logging.getLogger(__name__)


@dataclass
class ConversationState:
    """What is known in one conversation. Tools write here and later tools read
    from here. A tool puts a new value in a field and never edits the old one, so
    that agent.py can undo a turn by keeping the earlier values.

    `place` is where the incident is, or None while that is not known. `offered`
    holds every place find_location has returned, by id. `fleet` is the simulated
    fleet of this conversation, which every conversation starts equal.
    `unavailable` holds the units the dispatcher said cannot be sent, and `options`
    the ranked units on screen, empty until coverage_impact ranks them. `sent` holds
    the units sent in the simulation, each with the name of the place.
    """

    incident: IncidentDraft | None = None
    place: Place | None = None
    offered: dict[str, Place] = field(default_factory=dict)
    fleet: Fleet = field(default_factory=start_fleet)
    unavailable: tuple[str, ...] = ()
    options: tuple[DispatchRecommendation, ...] = ()
    sent: tuple[tuple[str, str], ...] = ()

    @property
    def usable_fleet(self) -> Fleet:
        """The fleet without the units the dispatcher said are out of service."""
        free = tuple(unit for unit in self.fleet.free if unit.unit_id not in self.unavailable)
        return Fleet(free, self.fleet.busy)

    @property
    def coverage(self) -> coverage.Coverage:
        """How well the city is covered now."""
        return coverage.measure_coverage(self.usable_fleet)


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
      wrong (D29). Another note comes when the place changes and no ambulance went
      to the earlier one, which may be another incident (D33).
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

    earlier = state.place
    state.incident = draft
    state.place = state.offered.get(draft.place_id)
    state.options = ()  # ranked for the earlier incident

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
    # Our code cannot tell a correction from another incident, so the model is told to look.
    served = {place_name for _, place_name in state.sent}
    if earlier is not None and earlier.place_id != draft.place_id and earlier.name not in served:
        notes.append(
            f"No ambulance was sent to {earlier.name}. If this is another incident and not a "
            "correction, tell the dispatcher that the earlier one was left without an ambulance."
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


def _incident_problem(state: ConversationState) -> str | None:
    """What the fleet tools still need to know about the incident, or None if nothing."""
    if state.incident is None:
        return "No incident is recorded. Record it with extract_incident first."
    if state.place is None:
        return "The place of the incident is not known. Use find_location, or ask the dispatcher."
    if state.incident.priority is None:
        return "The priority was not stated. Ask the dispatcher for it; never infer it."
    return None


def _units_problem(unit_ids: list[str], state: ConversationState) -> str | None:
    """Why these units cannot be measured, or None if all of them are free."""
    if not unit_ids:
        return "Give at least one unit in unit_ids."
    free = {unit.unit_id for unit in state.usable_fleet.free}
    for unit_id in unit_ids:
        if unit_id in state.unavailable:
            return f"{unit_id} is out of service, as the dispatcher said."
        if unit_id in state.fleet.busy:
            return f"{unit_id} is busy."
        if unit_id not in free:
            return f"{unit_id} is not on duty. Use an id from list_available_units."
    return None


def _unit_ids(names: list[str]) -> list[str]:
    """The ids as the fleet writes them, each one once, in the order they were given."""
    return list(dict.fromkeys(name.strip().upper() for name in names))


def _rounded(value: float | None) -> float | None:
    """One decimal for the model to read. The calculations use the exact values."""
    return None if value is None else round(float(value), 1)


LIST_AVAILABLE_UNITS_TOOL = {
    "name": "list_available_units",
    "description": (
        "List the ambulances that are free and that the protocol allows for the recorded "
        "incident, the closest first, with the rule that allows them. Call it when the incident "
        "has a place and a priority, and again when the dispatcher says that a unit cannot be "
        "sent, or can again. The units and where they are is simulated."
    ),
    "strict": True,
    "input_schema": LIST_UNITS_SCHEMA,
}


def list_available_units(tool_input: dict, state: ConversationState) -> dict:
    """The free units that may go to the recorded incident (D9).

    Returns "ok" with the units, "none_available" with the reason, or "error". It
    remembers which units the dispatcher said are out of service, but the fleet
    does not change: only a confirmed dispatch does that (D8).
    """
    if problem := _incident_problem(state):
        return {"status": "error", "error": problem}

    if tool_input.get("unavailable_units") is not None:
        unavailable = _unit_ids(tool_input["unavailable_units"])
        on_duty = {unit.unit_id for unit in state.fleet.free} | set(state.fleet.busy)
        if unknown := [unit_id for unit_id in unavailable if unit_id not in on_duty]:
            return {"status": "error", "error": f"Not on duty: {', '.join(unknown)}."}
        # A busy unit is left out anyway, and the page would say that the dispatcher said so.
        state.unavailable = tuple(u for u in unavailable if u not in state.fleet.busy)
    state.options = ()  # ranked with the units that were free before

    incident, place = state.incident, state.place
    rules = rules_for(incident.call_type, incident.priority)
    fleet = state.usable_fleet
    arrivals = eligible_arrivals(fleet, place, rules, incident.priority)
    result = {
        "protocol_rule": rules.eligibility_rule,
        "out_of_service": list(state.unavailable),
        "free_but_not_allowed": [
            {"unit_id": unit.unit_id, "unit_type": unit.unit_type}
            for unit in fleet.free
            if unit.unit_type not in rules.unit_types
        ],
    }
    if not arrivals:
        reason = (
            "No ambulance is free."
            if not fleet.free
            else "The protocol does not allow any of the ambulances that are free."
        )
        return {"status": "none_available", "reason": reason, **result}
    return {
        "status": "ok",
        "units": [
            {
                "unit_id": unit.unit_id,
                "unit_type": unit.unit_type,
                "neighborhood": unit.neighborhood,
                "km_away": _rounded(
                    kilometres(unit.latitude, unit.longitude, place.latitude, place.longitude)
                ),
            }
            for _, unit in arrivals
        ],
        **result,
        "note": "Next, estimate_eta and coverage_impact for the closest units.",
    }


ESTIMATE_ETA_TOOL = {
    "name": "estimate_eta",
    "description": (
        "Estimate the minutes until each of these free ambulances reaches the recorded "
        "incident, how much later than the fastest allowed one that is, and how much later the "
        "protocol accepts for this incident. Give several units in one call."
    ),
    "strict": True,
    "input_schema": UNIT_IDS_SCHEMA,
}


def estimate_eta(tool_input: dict, state: ConversationState) -> dict:
    """Minutes from each unit to the incident (D27), beside what the protocol accepts.

    A unit the protocol does not allow is timed too, and marked: the dispatcher may
    ask about it. Returns "ok", or "error" naming the unit that cannot be measured.
    """
    unit_ids = _unit_ids(tool_input.get("unit_ids") or [])
    if problem := _incident_problem(state) or _units_problem(unit_ids, state):
        return {"status": "error", "error": problem}

    incident = state.incident
    rules = rules_for(incident.call_type, incident.priority)
    fleet = state.usable_fleet
    arrivals = eligible_arrivals(fleet, state.place, rules, incident.priority)
    fastest = arrivals[0][0] if arrivals else None
    by_id = {unit.unit_id: unit for unit in fleet.free}

    units = []
    for unit_id in unit_ids:
        minutes = arrival_minutes(by_id[unit_id], state.place, incident.priority)
        units.append(
            {
                "unit_id": unit_id,
                "minutes": _rounded(minutes),
                "minutes_after_fastest": None if fastest is None else _rounded(minutes - fastest),
                "meets_target": minutes <= rules.target_minutes,
                "eligible": by_id[unit_id].unit_type in rules.unit_types,
            }
        )
    return {
        "status": "ok",
        "units": units,
        "accepted_delay_minutes": None
        if fastest is None
        else _rounded(accepted_delay(fastest, rules)),
        "target_rule": rules.target_rule,
        "delay_rule": rules.ceiling_rule,
        "note": "Estimates in a simulation: they ignore hills, streets and traffic.",
    }


COVERAGE_IMPACT_TOOL = {
    "name": "coverage_impact",
    "description": (
        "Measure what the rest of the city loses if each of these free ambulances is sent, and "
        "rank the options for the recorded incident. The ranking always compares every allowed "
        "unit, and is shown to the dispatcher. Call it before proposing any unit."
    ),
    "strict": True,
    "input_schema": UNIT_IDS_SCHEMA,
}


def coverage_impact(tool_input: dict, state: ConversationState) -> dict:
    """What sending each unit costs the others (D3), and the ranked options (D19, D32).

    The ranking looks at every eligible unit, not only at the ones the model asked
    about, so the model cannot change it. It goes into the state, for the screen.
    Returns "ok", or "error" naming the unit that cannot be measured.
    """
    unit_ids = _unit_ids(tool_input.get("unit_ids") or [])
    if problem := _incident_problem(state) or _units_problem(unit_ids, state):
        return {"status": "error", "error": problem}

    fleet, incident = state.usable_fleet, state.incident
    units = []
    for unit_id in unit_ids:
        impact = coverage.coverage_impact(fleet, unit_id)
        units.append(
            {
                "unit_id": unit_id,
                "coverage_percent_after": _rounded(100 * impact.after.rate),
                "expected_minutes_after": _rounded(impact.after.expected_minutes),
                "minutes_lost_by_others": _rounded(impact.minutes_lost),
                "worst_neighborhood": impact.worst_neighborhood,
            }
        )

    state.options = rank_options(fleet, state.place, incident.call_type, incident.priority)
    return {
        "status": "ok",
        "coverage_percent_before": _rounded(100 * impact.before.rate),
        "expected_minutes_before": _rounded(impact.before.expected_minutes),
        "units": units,
        "ranked_options": [
            {
                "unit_id": option.unit_id,
                "role": option.role,
                "minutes": _rounded(option.eta_minutes),
                "coverage_percent_after": _rounded(100 * option.coverage_after),
                "minutes_lost_by_others": _rounded(option.minutes_lost),
                "reason": option.reason,
            }
            for option in state.options
        ],
        "note": (
            "Propose ranked_options in this order, with these roles. The dispatcher sees them on "
            "screen and may choose any of them. minutes_lost_by_others adds up all the incidents "
            "expected in the 70 minutes the unit is away: an upper estimate, in a simulation."
        ),
    }


CONFIRM_DISPATCH_TOOL = {
    "name": "confirm_dispatch",
    "description": (
        "Ask to send one ambulance to the recorded incident, in the simulation. Call it only "
        "when the dispatcher says to send a unit. It does not send by itself: the page asks the "
        "dispatcher to confirm, and the result says whether the unit was sent or declined."
    ),
    "strict": True,
    "input_schema": CONFIRM_DISPATCH_SCHEMA,
}


def dispatch_problem(tool_input: dict, state: ConversationState) -> str | None:
    """Why this unit cannot be sent to the incident, or None if it can. Checked before a
    person is asked, and again when the tool runs."""
    unit_ids = _unit_ids([tool_input.get("unit_id") or ""])
    if problem := _incident_problem(state) or _units_problem(unit_ids, state):
        return problem
    rules = rules_for(state.incident.call_type, state.incident.priority)
    [unit] = [unit for unit in state.fleet.free if unit.unit_id == unit_ids[0]]
    if unit.unit_type not in rules.unit_types:
        return f"{unit.unit_id} is a {unit.unit_type}, which may not go. {rules.eligibility_rule}"
    return None


def dispatch_request(tool_input: dict, state: ConversationState) -> DispatchRequest:
    """What the person who confirms has to see. Only for a unit without a dispatch_problem."""
    [unit_id] = _unit_ids([tool_input["unit_id"]])
    fleet = state.usable_fleet
    [unit] = [unit for unit in fleet.free if unit.unit_id == unit_id]
    impact = coverage.coverage_impact(fleet, unit_id)
    return DispatchRequest(
        unit_id=unit_id,
        unit_type=unit.unit_type,
        place=state.place.name,
        eta_minutes=arrival_minutes(unit, state.place, state.incident.priority),
        minutes_lost=impact.minutes_lost,
        coverage_before=impact.before.rate,
        coverage_after=impact.after.rate,
    )


def confirm_dispatch(tool_input: dict, state: ConversationState) -> dict:
    """Mark the unit as busy. The only tool that changes the simulated fleet (D8).

    `run_tool` refuses to call it without a person's confirmation. Returns
    "sent_in_simulation", or "error" with the reason.
    """
    if problem := dispatch_problem(tool_input, state):
        return {"status": "error", "error": problem}

    request = dispatch_request(tool_input, state)
    state.fleet = send_unit(state.fleet, request.unit_id)
    state.sent = (*state.sent, (request.unit_id, request.place))
    state.options = ()  # ranked with a unit that is now busy
    return {
        "status": "sent_in_simulation",
        "unit_id": request.unit_id,
        "place": request.place,
        "minutes": _rounded(request.eta_minutes),
        "coverage_percent_before": _rounded(100 * request.coverage_before),
        "coverage_percent_after": _rounded(100 * request.coverage_after),
        "note": "The dispatcher confirmed. Only the simulation changed: no real vehicle was sent.",
    }


# Every tool the model is offered, in a fixed order. Built once and sent unchanged
# on every request: Haiku 5.5 checks that the tools did not change under its
# earlier reasoning, and may reject the request if they did.
TOOLS = [
    FIND_LOCATION_TOOL,
    EXTRACT_INCIDENT_TOOL,
    LIST_AVAILABLE_UNITS_TOOL,
    ESTIMATE_ETA_TOOL,
    COVERAGE_IMPACT_TOOL,
    CONFIRM_DISPATCH_TOOL,
]

# The Python function behind each tool name.
_FUNCTIONS = {
    "find_location": find_location,
    "extract_incident": extract_incident,
    "list_available_units": list_available_units,
    "estimate_eta": estimate_eta,
    "coverage_impact": coverage_impact,
    "confirm_dispatch": confirm_dispatch,
}

# The tools that only run after a person confirms.
NEEDS_CONFIRMATION = {"confirm_dispatch"}


def run_tool(
    name: str, tool_input: dict, state: ConversationState, confirmed: bool = False
) -> dict:
    """Run the tool the model asked for, by name. It never raises (D11).

    `confirmed` is True only when a person has just confirmed this call. Without it, a tool
    in NEEDS_CONFIRMATION is refused here too, whatever the agent loop does.

    A name with no function behind it is answered: the model learns the tool does not
    exist and can answer differently. So is a tool that breaks. What it had changed is
    taken back, and the log keeps the details, so that the fault can be found.
    """
    function = _FUNCTIONS.get(name)
    if function is None:
        return {"status": "error", "error": f"Unknown tool: {name}"}

    before = dict(vars(state))  # what to go back to if the tool breaks
    try:
        if name in NEEDS_CONFIRMATION and not confirmed:
            return {
                "status": "error",
                "error": dispatch_problem(tool_input, state)
                or "Not sent. The dispatcher confirms one dispatch at a time.",
            }
        return function(tool_input, state)
    except Exception as error:
        logger.exception("The tool %s broke", name)
        vars(state).update(before)
        return {
            "status": "error",
            "error": (
                "The application failed while running this tool: there is no result, and nothing "
                "changed. Do not repeat the call or guess the result. Tell the dispatcher what "
                "could not be done."
            ),
            "exception": type(error).__name__,
        }
