# Tools

The team-written functions the agent can ask to run, as the course requires: purpose,
parameters, return value and failures for each one. The code is in
`src/secondsmatter/tools.py`; each tool there has two halves, the definition the model
reads and the Python function the agent loop runs.

Three rules hold for every tool:

- **The model never runs code.** It asks for a tool by name, with input that strict tool
  use guarantees matches the tool's schema (D20). Our code runs the function and sends the
  result back.
- **A tool never raises into the conversation** (D11). A failure is returned as a result
  with `"status": "error"` and a message the model can act on. If a tool breaks
  unexpectedly, `run_tool()` takes back what it had changed and returns an error too, with
  the type of the exception in `exception`.
- **Only the tools in `TOOLS` are offered**, the same list on every request, and
  `run_tool()` runs one by name. A name with no function behind it comes back as
  `{"status": "error", "error": "Unknown tool: <name>"}`, sent to the model as an error
  result (`is_error: true`).

A tool is added here in the same change that adds it to the code.

---

## `find_location`

**Purpose.** Turn what was said about a location into a real San Francisco place and its
neighborhood (D29). The code is in `places.py`; it searches `data/sf_places.csv`.

**Writes state:** yes — adds the results to `ConversationState.offered`, so that only a place
that was offered can be recorded. It acts on nothing.

**Parameters** (schema `FIND_LOCATION_SCHEMA`, strict; all optional, in one of three forms):

| Form | Parameters |
|---|---|
| A corner | `street`, `cross_street` |
| An address | `street`, `house_number` |
| A building, a park or a neighborhood | `place_name` |

**Returns**, when something fits, at most six candidates, best first:

```json
{
  "status": "found",
  "candidates": [
    {"place_id": "corner-812", "place": "5TH ST / MARKET ST", "neighborhood": "South of Market", "match": "exact"}
  ],
  "note": "Use a candidate only if it clearly is the place that was said. ..."
}
```

`match` is `"exact"` or `"similar"`. If a name fits, places that are only spelled like
it are left out; a street with the same name and another ending (24th Street, 24th Avenue)
is always offered too. Results in the same neighborhood and within 300 m of each other are returned once,
so more than one candidate means that what was said is ambiguous. The `note` tells the model
to use a single match without asking, except a place name that is only similar.

**Failures.**

| Cause | Result |
|---|---|
| Nothing on the list fits | `{"status": "not_found", "note": "..."}`: try another spelling once, then ask |
| A street alone, or nothing at all | `{"status": "error", "error": "Give street with cross_street or house_number, or give place_name."}` |

**Limits.** Private places (a stadium, a shop) are not on the city's lists. A house number
is checked against the first and last number of its stretch of street, not house by house, and
its position is estimated between those two (typically 17 m off, 310 m at worst in 99 of 100).

**Tests:** `tests/test_places.py`.

## `extract_incident`

**Purpose.** Record the incident the dispatcher is describing as a structured draft, in the
conversation state, where later tools read it. Called again on a correction; the new draft
replaces the old one.

**Writes state:** yes — `ConversationState.incident`, and `ConversationState.place`, the place
it was matched to.

**Parameters** (schema `INCIDENT_DRAFT_SCHEMA` in `schemas.py`, strict):

| Name | Type | Required | Meaning |
|---|---|---|---|
| `call_type` | string, one of 30 | yes | The type on the list (`CALL_TYPES`) that fits what was described; `Other` if none does (D31). |
| `location_text` | string | yes | The location exactly as written. |
| `place_id` | string or `null` | yes | The id of the place `find_location` returned for it. `null` when none clearly fits. Required, so that the model waits for the search (D29). |
| `summary` | string | yes | One short sentence. No names or other personal details. |
| `priority` | integer, `2` or `3` | no | Only if the dispatcher stated it. A label, not a severity: what the codes mean is unconfirmed (`docs/DATA.md`). |

**Returns**, on success:

```json
{
  "status": "recorded",
  "incident": {"call_type": "...", "location_text": "...", "summary": "...", "place_id": "corner-812", "priority": 2},
  "place": "5TH ST / MARKET ST",
  "neighborhood": "South of Market",
  "missing": []
}
```

When no priority was stated, `"priority": null`, `"missing": ["priority"]`, and a `"note"`
telling the model to ask the dispatcher rather than infer it (D18). In the same way, when
`place_id` is `null`, `"place": null` and `"missing": ["place"]` (D29).

When the place changes and no ambulance went to the earlier one, the `note` says so: if this is another
incident and not a correction, the model has to tell the dispatcher that the earlier one was left
without an ambulance (D33).

**Failures.**

| Cause | Result | State |
|---|---|---|
| A required field missing or blank | `{"status": "error", "error": "Missing required field: <name>"}` | earlier draft kept |
| `call_type` not on the list | `{"status": "error", "error": "Field call_type is not on the list: <value>"}` | earlier draft kept |
| `priority` not 2 or 3 | `{"status": "error", "error": "Field priority must be one of (2, 3), got <value>"}` | earlier draft kept |
| `place_id` not returned by `find_location` in this conversation | `{"status": "error", "error": "Unknown place_id. ..."}` | earlier draft kept |

Strict tool use should make the first three impossible; the checks stay because every later
decision reads the draft. The last is the one that stops an invented place.

**Tests:** `tests/test_tools.py`.

## The fleet tools

The next three only read the simulated fleet. All of them need a complete incident, and return
the same errors when they cannot answer:

| Cause | Result |
|---|---|
| No incident, no place or no priority | `{"status": "error", "error": "..."}`, saying which one is missing and to ask for it |
| `unit_ids` empty, or a unit that is busy, out of service or not on duty | `{"status": "error", "error": "M515 is busy."}` |

Every number is an estimate over a simulated fleet. **Tests:** `tests/test_tools.py`.

### `list_available_units`

**Purpose.** The ambulances that are free **and** that the protocol allows for this incident, the
closest first, with the rule that allows them (D9).

**Writes state:** yes — `ConversationState.unavailable`, the units the dispatcher said are out of
service, and it empties `options`. The fleet does not change (D8).

**Parameters** (`LIST_UNITS_SCHEMA`, strict): `unavailable_units`, a list of unit ids, optional.
Every unit that is out of service now; an empty list means that all are back. Left out, the
earlier list is kept. A busy unit in it is ignored: it cannot be sent anyway.

**Returns:**

```json
{
  "status": "ok",
  "units": [{"unit_id": "AM102", "unit_type": "PRIVATE", "neighborhood": "Sunset/Parkside", "km_away": 3.2}],
  "protocol_rule": "Rule 3. For Medical Incident or Other with priority 3, ...",
  "out_of_service": [],
  "free_but_not_allowed": [{"unit_id": "AM213", "unit_type": "BLS"}],
  "note": "..."
}
```

**Failures.** With no unit to list, `"status": "none_available"` and a `"reason"`: none is free, or
the protocol allows none of those that are. An id in `unavailable_units` that is not on duty is an
error, and the earlier list is kept.

### `estimate_eta`

**Purpose.** Minutes until each unit reaches the incident (D27), beside what the protocol accepts.

**Writes state:** no.

**Parameters** (`UNIT_IDS_SCHEMA`, strict): `unit_ids`, a list of unit ids, required.

**Returns** for each unit `minutes`, `minutes_after_fastest` (after the fastest allowed unit),
`meets_target` and `eligible`; and for the incident `accepted_delay_minutes`, `target_rule` and
`delay_rule`. A unit that the protocol does not allow is timed too, with `"eligible": false`.

### `coverage_impact`

**Purpose.** What the rest of the city loses if each unit is sent (D3), and the ranked options
for the incident (D19, D32).

**Writes state:** yes — `ConversationState.options`, which the interface shows.

**Parameters** (`UNIT_IDS_SCHEMA`, strict): `unit_ids`, a list of unit ids, required.

**Returns:**

- `coverage_percent_before` and `expected_minutes_before`, for the city now;
- `units`: for each one asked about, the same two numbers after it leaves,
  `minutes_lost_by_others` and `worst_neighborhood`;
- `ranked_options`: at most three, each with its `role`, its numbers and a `reason`. `ranking.py`
  compares every allowed unit, not only those asked about, so the model cannot change the order.

`minutes_lost_by_others` is `null` when no other unit would be free, because the wait is unknown.
**Tests of the ranking:** `tests/test_ranking.py`.

## `confirm_dispatch`

**Purpose.** Send one ambulance to the incident, in the simulation, after a person confirms (D4).

**Writes state:** yes — the only tool that changes the fleet (D8). The unit becomes busy, it is added
to `ConversationState.sent`, and `options` is emptied, because the ranking counted on it.

**Parameters** (`CONFIRM_DISPATCH_SCHEMA`, strict): `unit_id`, required. The one unit that the
dispatcher asked to send.

**How it runs.** The agent loop checks the request with `dispatch_problem()`. If it is possible, the
loop stops, the call waits in `Conversation.pending`, and the page shows the unit, its minutes and its
cost, with Confirm and Cancel. `resolve_pending()` then runs the tool, or tells the model that it was
declined. `run_tool()` refuses this tool without `confirmed=True`, which only `resolve_pending()` passes.

**Returns** `"status": "sent_in_simulation"` with `unit_id`, `place`, `minutes`,
`coverage_percent_before`, `coverage_percent_after` and a `note` that no real vehicle was sent. When the
person cancels, the tool does not run, and the model receives `{"status": "declined", "note": "..."}`.

**Failures.** All of them come back without asking the person:

| Cause | Result |
|---|---|
| Incident incomplete, or the unit is busy, out of service or not on duty | The same errors as the fleet tools |
| The protocol does not allow the unit | `{"status": "error", "error": "AM213 is a BLS, which may not go. Rule 1. ..."}` |
| A second dispatch in the same reply | `{"status": "error", "error": "Not sent. The dispatcher confirms one dispatch at a time."}` |

**Tests:** `tests/test_agent.py`, `tests/test_tracing.py`.
