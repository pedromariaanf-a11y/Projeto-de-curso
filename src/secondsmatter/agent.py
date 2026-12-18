"""The agent loop: one dispatcher message in, one answer out.

The model decides whether to answer or to ask for a tool (D7). When it asks, we
run the tool, append the result and ask again; when it answers, the turn is
over. This file decides nothing about incidents or units -- it only moves
messages between the model and the tools.

Two rules shape it:

- The conversation only grows. Every reply from the model is stored exactly as
  it came, thinking blocks included, and nothing earlier is ever edited.
  Haiku 5.5 checks that its earlier reasoning still sits on the same messages,
  and may reject the request if it does not.
- A turn is all or nothing. If it does not end in a normal answer -- a refusal,
  a cut-off, too many rounds, an API failure -- the conversation and its state
  go back to exactly how they were before the dispatcher's message. Removing
  the end of the conversation never touches what earlier reasoning rests on.
"""

import json
from dataclasses import dataclass, field

from secondsmatter import llm
from secondsmatter.llm import ModelError
from secondsmatter.tools import TOOLS, ConversationState, run_tool

# How many requests to the model one dispatcher message may cost. A normal turn
# takes one or two; the limit stops a model that keeps asking for tools from
# spending the budget without end.
MAX_ROUNDS = 5

# How each abnormal stop_reason is reported. Anything not listed is "unexpected".
_FAILED_STOPS = {"refusal": "refused", "max_tokens": "cut_off"}


@dataclass
class Conversation:
    """One conversation: the messages sent to the model, and what the tools have
    recorded along the way."""

    messages: list = field(default_factory=list)
    state: ConversationState = field(default_factory=ConversationState)


@dataclass(frozen=True)
class TurnResult:
    """How a turn ended.

    `outcome` is "answered", "refused", "cut_off", "unexpected_stop",
    "too_many_steps" or "model_error". `text` is the answer when there is one,
    the reason for a model_error, and empty otherwise. Wording the other
    outcomes for the screen is the interface's job.
    """

    outcome: str
    text: str = ""


def run_turn(conversation: Conversation, user_text: str, send=llm.send) -> TurnResult:
    """Run one dispatcher message through the model and the tools.

    `send` is the function that talks to the model. The application leaves it as
    `llm.send`; the tests pass a fake, so the loop is tested without the API.
    """
    # What to go back to if the turn fails. The draft is frozen, so keeping a
    # reference to it is a complete copy.
    saved_length = len(conversation.messages)
    saved_incident = conversation.state.incident

    def undo(outcome: str, text: str = "") -> TurnResult:
        del conversation.messages[saved_length:]
        conversation.state.incident = saved_incident
        return TurnResult(outcome, text)

    conversation.messages.append({"role": "user", "content": user_text})

    for _ in range(MAX_ROUNDS):
        try:
            reply = send(conversation.messages, TOOLS)
        except ModelError as error:
            return undo("model_error", str(error))

        conversation.messages.append({"role": "assistant", "content": reply.content})

        if reply.stop_reason == "end_turn":
            return TurnResult("answered", _text_of(reply))
        if reply.stop_reason != "tool_use":
            return undo(_FAILED_STOPS.get(reply.stop_reason, "unexpected_stop"))

        # Every tool call of this reply is answered in ONE message, in order.
        conversation.messages.append(
            {
                "role": "user",
                "content": [
                    _answer(block, conversation.state)
                    for block in reply.content
                    if block.type == "tool_use"
                ],
            }
        )

    return undo("too_many_steps")


def _answer(call, state: ConversationState) -> dict:
    """Run one tool call and wrap its result the way the API expects it back."""
    result = run_tool(call.name, call.input, state)
    return {
        "type": "tool_result",
        "tool_use_id": call.id,
        "content": json.dumps(result),
        "is_error": result.get("status") == "error",
    }


def _text_of(reply) -> str:
    """The visible text of a reply; thinking and tool blocks are not shown."""
    return "\n".join(block.text for block in reply.content if block.type == "text").strip()
