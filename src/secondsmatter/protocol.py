"""Reads the protocol document: which ambulances may be sent to an incident, the target time,
and how much later an alternative may arrive (D9, D24).

The rules live in `data/protocol.md`, not here. This module only knows the three forms of
sentence a rule can take. The document is synthetic: the team wrote it for this simulation.
"""

import re
from dataclasses import dataclass
from functools import lru_cache

from secondsmatter.data import AMBULANCE_TYPES, DATA_DIR
from secondsmatter.schemas import CALL_TYPES, PRIORITY_CODES

PROTOCOL_PATH = DATA_DIR / "protocol.md"

# The forms a rule can take. Names are written between backticks in the document.
_ELIGIBLE = re.compile(r"For (.+?)(?: with priority (\d+))?, the eligible units are (.+)\.")
_TARGET = re.compile(r"With priority (\d+), the target time is (\d+) minutes\.")
_CEILING = re.compile(
    r"With priority (\d+), an alternative may arrive at most (\d+) minutes? "
    r"after the fastest eligible unit\."
)


@dataclass(frozen=True)
class IncidentRules:
    """What the protocol says about one incident, with the text of each rule, to be quoted."""

    unit_types: tuple[str, ...]
    eligibility_rule: str
    target_minutes: int
    target_rule: str
    ceiling_minutes: int
    ceiling_rule: str


def rules_for(call_type: str, priority: int) -> IncidentRules:
    """The rules for this incident. Raises ValueError if the call type or the priority is
    not one the protocol knows."""
    rules = _load().get((call_type, priority))
    if rules is None:
        raise ValueError(f"No rule for call type {call_type!r} with priority {priority!r}")
    return rules


@lru_cache
def _load() -> dict[tuple[str, int], IncidentRules]:
    return parse_protocol(PROTOCOL_PATH.read_text(encoding="utf-8"))


def parse_protocol(document: str) -> dict[tuple[str, int], IncidentRules]:
    """The rules for every call type and priority. Raises ValueError, saying what is wrong,
    if a rule cannot be read or if any incident would have no rule, or two."""
    eligible, any_other, targets, ceilings = {}, [], {}, {}

    for text, sentence in _numbered_rules(document):
        if found := _ELIGIBLE.fullmatch(sentence):
            who, priority, units = found.groups()
            answer = (_names(units, AMBULANCE_TYPES, text), text)
            if who == "any other incident" and priority is None:
                any_other.append(answer)
                continue
            for call_type in _names(who, CALL_TYPES, text):
                for code in [int(priority)] if priority else PRIORITY_CODES:
                    _add(eligible, (call_type, code), answer, text)
        elif found := _TARGET.fullmatch(sentence):
            _add(targets, int(found[1]), (int(found[2]), text), text)
        elif found := _CEILING.fullmatch(sentence):
            _add(ceilings, int(found[1]), (int(found[2]), text), text)
        else:
            raise ValueError(f"The protocol has a rule we cannot read: {text}")

    if len(any_other) != 1 or not set(targets) == set(ceilings) == set(PRIORITY_CODES):
        raise ValueError(
            "The protocol needs one rule for any other incident and, for each priority, one "
            "target time and one limit for an alternative"
        )
    return {
        (call_type, priority): IncidentRules(
            *eligible.get((call_type, priority), any_other[0]),
            *targets[priority],
            *ceilings[priority],
        )
        for call_type in CALL_TYPES
        for priority in PRIORITY_CODES
    }


def _numbered_rules(document: str) -> list[tuple[str, str]]:
    """Each rule as the text to quote ("Rule 1. For ...") and its sentence alone. A rule is
    a paragraph that starts with its number in bold."""
    rules = []
    for paragraph in re.split(r"\n\s*\n", document):
        found = re.fullmatch(r"\*\*Rule (\d+)\.\*\* (.+)", " ".join(paragraph.split()))
        if found:
            number, sentence = int(found[1]), found[2]
            if number != len(rules) + 1:
                raise ValueError(f"The protocol jumps to Rule {number}: is one missing?")
            rules.append((f"Rule {number}. {sentence.replace('`', '')}", sentence))
    return rules


def _names(text: str, known: tuple[str, ...], rule: str) -> tuple[str, ...]:
    """The names between backticks, each of which must be a known one."""
    names = tuple(re.findall(r"`([^`]+)`", text))
    if not names or not set(names) <= set(known):
        raise ValueError(f"The protocol names something unknown: {rule}")
    return names


def _add(table: dict, key, value, rule: str) -> None:
    if key in table:
        raise ValueError(f"The protocol has two rules for the same case: {rule}")
    table[key] = value
