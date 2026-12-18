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

## `extract_incident`

**Purpose.** Record the incident the dispatcher is describing as a structured draft, in the
conversation state, where later tools read it. Called again on a correction; the new draft
replaces the old one.

**Writes state:** yes — `ConversationState.incident`.

**Parameters** (schema `INCIDENT_DRAFT_SCHEMA` in `schemas.py`, strict):

| Name | Type | Required | Meaning |
|---|---|---|---|
| `call_type` | string | yes | The kind of incident, in the dispatcher's own words. |
| `location_text` | string | yes | The location exactly as written. Not geocoded. |
| `summary` | string | yes | One short sentence. No names or other personal details. |
| `priority` | integer, `2` or `3` | no | Only if the dispatcher stated it. A label, not a severity: what the codes mean is unconfirmed (`docs/DATA.md`). |

**Returns**, on success:

```json
{
  "status": "recorded",
  "incident": {"call_type": "...", "location_text": "...", "summary": "...", "priority": 2},
  "missing": []
}
```

When no priority was stated, `"priority": null`, `"missing": ["priority"]`, and a `"note"`
telling the model to ask the dispatcher rather than infer it (D18).

**Failures.**

| Cause | Result | State |
|---|---|---|
| A required field missing or blank | `{"status": "error", "error": "Missing required field: <name>"}` | earlier draft kept |
| `priority` not 2 or 3 | `{"status": "error", "error": "Field priority must be one of (2, 3), got <value>"}` | earlier draft kept |

Strict tool use should make both impossible; the checks stay because every later decision
reads the draft.

**Tests:** `tests/test_tools.py`.
