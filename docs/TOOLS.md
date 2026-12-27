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
  with `"status": "error"` and a message the model can act on.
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
| `place_id` | string | no | The id of the place `find_location` returned for it. Left out when none clearly fits. |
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
telling the model to ask the dispatcher rather than infer it (D18). In the same way, with no
`place_id`, `"place": null` and `"missing": ["place"]` (D29).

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
