"""Which ambulances to propose for an incident, and in which order (D19, D32).

Our code decides this, never the model. Two numbers are compared, both in minutes: how long
this patient waits, and how much the incidents that arrive while the unit is away lose.
The protocol says which units may go and how much later than the fastest one may arrive.
"""

from secondsmatter.coverage import coverage_impact
from secondsmatter.eta import Ambulance, arrival_minutes
from secondsmatter.places import Place
from secondsmatter.protocol import IncidentRules, rules_for
from secondsmatter.schemas import DispatchRecommendation
from secondsmatter.simulation import Fleet

MAX_OPTIONS = 3


def eligible_arrivals(
    fleet: Fleet, place: Place, rules: IncidentRules, priority: int
) -> list[tuple[float, Ambulance]]:
    """The free units the protocol allows, each with its minutes to the place, fastest first."""
    arrivals = [
        (arrival_minutes(unit, place, priority), unit)
        for unit in fleet.free
        if unit.unit_type in rules.unit_types
    ]
    return sorted(arrivals, key=lambda arrival: (arrival[0], arrival[1].unit_id))


def accepted_delay(fastest_minutes: float, rules: IncidentRules) -> float:
    """How many minutes after the fastest unit another may arrive at this incident: the limit
    of its priority, or less if the target time would be missed. 0 if the fastest misses it."""
    return max(0.0, min(rules.ceiling_minutes, rules.target_minutes - fastest_minutes))


def rank_options(
    fleet: Fleet, place: Place, call_type: str, priority: int
) -> tuple[DispatchRecommendation, ...]:
    """At most three units, the recommended one first. Empty if no eligible unit is free.

    The fastest is always among them. A slower one is proposed only if it arrives within the
    accepted delay and its total is lower: the minutes this patient waits plus the minutes the
    others lose. The places left are filled with the next fastest, only to compare.
    """
    rules = rules_for(call_type, priority)
    arrivals = eligible_arrivals(fleet, place, rules, priority)
    if not arrivals:
        return ()

    impacts = {unit.unit_id: coverage_impact(fleet, unit.unit_id) for _, unit in arrivals}

    def lost(unit: Ambulance) -> float:
        # Unknown only for the last free unit, which has no other to be compared with.
        return impacts[unit.unit_id].minutes_lost or 0.0

    def total(arrival: tuple[float, Ambulance]) -> float:
        return arrival[0] + lost(arrival[1])

    fastest = arrivals[0]
    accepted = accepted_delay(fastest[0], rules)
    better = [
        arrival
        for arrival in arrivals[1:]
        if arrival[0] - fastest[0] <= accepted and total(arrival) < total(fastest)
    ]
    proposed = sorted(better, key=total)[: MAX_OPTIONS - 1] + [fastest]
    others = [arrival for arrival in arrivals if arrival not in proposed]
    chosen = (proposed + others)[:MAX_OPTIONS]

    options = []
    for arrival in chosen:
        minutes, unit = arrival
        extra = minutes - fastest[0]
        if arrival is chosen[0]:
            role = "recommended"
        else:
            role = "alternative" if arrival in proposed else "comparison"

        if arrival is fastest and fastest[0] > rules.target_minutes:
            reason = (
                f"The fastest, and it already misses the target of {rules.target_minutes} min, "
                "so no slower unit is proposed."
            )
        elif arrival is fastest and role == "recommended":
            reason = "The fastest, and no other unit in time costs less in total."
        elif arrival is fastest:
            more = lost(unit) - lost(chosen[0][1])
            reason = f"The fastest, but the other incidents lose {more:.1f} min more."
        elif role != "comparison":
            saved = lost(fastest[1]) - lost(unit)
            reason = (
                f"Arrives {extra:.1f} min after the fastest, and saves the other incidents "
                f"{saved:.1f} min."
            )
        elif extra > accepted:
            # Two decimals when one would read as "1.0 after, accepts at most 1.0".
            digits = 1 if round(extra, 1) > round(accepted, 1) else 2
            reason = (
                f"Arrives {extra:.{digits}f} min after the fastest; this incident accepts at "
                f"most {accepted:.1f}."
            )
        else:
            saved = max(0.0, lost(fastest[1]) - lost(unit))
            reason = (
                f"Arrives {extra:.1f} min after the fastest, and would save the other incidents "
                f"only {saved:.1f} min."
            )

        impact = impacts[unit.unit_id]
        options.append(
            DispatchRecommendation(
                unit_id=unit.unit_id,
                unit_type=unit.unit_type,
                role=role,
                reason=reason,
                eta_minutes=minutes,
                extra_minutes=extra,
                accepted_delay=accepted,
                coverage_after=impact.after.rate,
                expected_response_after=impact.after.expected_minutes,
                minutes_lost=impact.minutes_lost,
                protocol_rule=rules.eligibility_rule,
            )
        )
    return tuple(options)
