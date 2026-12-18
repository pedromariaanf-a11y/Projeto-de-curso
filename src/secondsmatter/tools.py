"""The tools: team-written functions the model can ask us to run.

The model never runs code. It answers "call extract_incident with these
values"; our agent loop runs the function and sends the result back. Each tool
therefore has two halves here: the definition the model reads, and the Python
function we run. Every tool is documented in docs/TOOLS.md.

A tool never raises into the conversation (D11): a failure comes back as a
result with "status": "error", worded so the model can act on it.
"""

from dataclasses import asdict, dataclass

from secondsmatter.schemas import INCIDENT_DRAFT_SCHEMA, IncidentDraft


@dataclass
class ConversationState:
    """What is known in one conversation. Tools write here and later tools read
    from here. Not frozen, because a conversation changes as it goes."""

    incident: IncidentDraft | None = None


EXTRACT_INCIDENT_TOOL = {
    "name": "extract_incident",
    "description": (
        "Record the incident the dispatcher is describing, as a structured draft. "
        "Call it when the dispatcher describes a new incident, and again when they "
        "correct one: the new draft replaces the old. Record only what the "
        "dispatcher said. The result lists any field still missing; ask the "
        "dispatcher for it rather than guessing."
    ),
    # Strict tool use (D20): the API guarantees the input matches input_schema.
    "strict": True,
    "input_schema": INCIDENT_DRAFT_SCHEMA,
}


def extract_incident(tool_input: dict, state: ConversationState) -> dict:
    """Store the draft in the conversation state and report what is missing.

    Returns the result the model reads next:
    - "recorded": the draft, and the fields still missing (only `priority` can
      be, since the others are required). A missing priority comes with a note
      telling the model to ask, because inferring it is a clinical judgement
      the project does not make (D18).
    - "error": what was wrong. The earlier draft, if any, is kept.
    """
    try:
        draft = IncidentDraft.from_input(tool_input)
    except ValueError as problem:
        return {"status": "error", "error": str(problem)}

    state.incident = draft

    result = {"status": "recorded", "incident": asdict(draft), "missing": []}
    if draft.priority is None:
        result["missing"].append("priority")
        result["note"] = (
            "Priority was not stated. Ask the dispatcher for it; do not infer it "
            "from the description."
        )
    return result


# Every tool the model is offered, in a fixed order. Built once and sent unchanged
# on every request: Haiku 5.5 checks that the tools did not change under its
# earlier reasoning, and may reject the request if they did.
TOOLS = [EXTRACT_INCIDENT_TOOL]

# The Python function behind each tool name.
_FUNCTIONS = {"extract_incident": extract_incident}


def run_tool(name: str, tool_input: dict, state: ConversationState) -> dict:
    """Run the tool the model asked for, by name.

    A name with no function behind it is answered, not raised (D11): the model
    learns the tool does not exist and can answer differently.
    """
    function = _FUNCTIONS.get(name)
    if function is None:
        return {"status": "error", "error": f"Unknown tool: {name}"}
    return function(tool_input, state)
