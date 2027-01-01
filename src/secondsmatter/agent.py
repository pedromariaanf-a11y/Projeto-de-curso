"""The agent loop: one dispatcher message in, one answer out.

The model decides whether to answer or to ask for a tool (D7). When it asks, we
run the tool, append the result and ask again; when it answers, the turn is
over. This file decides nothing about incidents or units -- it only moves
messages between the model and the tools.

Three rules shape it:

- The conversation only grows. Every reply from the model is stored exactly as
  it came, thinking blocks included, and nothing earlier is ever edited.
  Haiku 5.5 checks that its earlier reasoning still sits on the same messages,
  and may reject the request if it does not.
- A turn is all or nothing. If it does not end in a normal answer -- a refusal,
  a cut-off, too many rounds, an API failure, a fault of our own -- the
  conversation and its state go back to exactly how they were before the
  dispatcher's message. Removing the end of the conversation never touches what
  earlier reasoning rests on.
- A person confirms every dispatch (D4). The loop stops before confirm_dispatch
  runs, keeps the call in `Conversation.pending`, and `resolve_pending` goes on
  with what the person decided.
"""

import json
import logging
from dataclasses import dataclass, field, replace
from typing import Any
from uuid import uuid4

from secondsmatter import llm, tracing
from secondsmatter.llm import ModelError
from secondsmatter.schemas import DispatchRequest
from secondsmatter.tools import (
    NEEDS_CONFIRMATION,
    TOOLS,
    ConversationState,
    dispatch_problem,
    dispatch_request,
    run_tool,
)

logger = logging.getLogger(__name__)

# How many requests to the model one dispatcher message may cost. A normal turn
# takes two to four; the limit stops a model that keeps asking for tools from
# spending the budget without end.
MAX_ROUNDS = 8

# How each abnormal stop_reason is reported. Anything not listed is "unexpected".
_FAILED_STOPS = {"refusal": "refused", "max_tokens": "cut_off"}


@dataclass(frozen=True)
class PendingDispatch:
    """A call to confirm_dispatch that waits for a person. `answers` holds the results of
    the other tools of the same reply: the API wants all of them in one message."""

    call: Any
    request: DispatchRequest
    answers: list


@dataclass
class Conversation:
    """One conversation: the messages sent to the model, and what the tools have
    recorded along the way. `id` is random and groups its traces; it identifies
    no one. While `pending` is set, only a person's decision continues it."""

    messages: list = field(default_factory=list)
    state: ConversationState = field(default_factory=ConversationState)
    pending: PendingDispatch | None = None
    id: str = field(default_factory=lambda: uuid4().hex)


@dataclass(frozen=True)
class TurnResult:
    """How a turn ended.

    `outcome` is "answered", "needs_confirmation", "refused", "cut_off",
    "unexpected_stop", "too_many_steps", "model_error" or "internal_error" (a fault of our
    own). `text` is the answer when there is one, the reason for a model_error, and empty
    otherwise. Wording the other outcomes for the screen is the interface's job. `rounds` is
    how many requests to the model the turn made.
    """

    outcome: str
    text: str = ""
    rounds: int = 0


def run_turn(conversation: Conversation, user_text: str, send=llm.send) -> TurnResult:
    """Run one dispatcher message through the model and the tools.

    `send` is the function that talks to the model. The application leaves it as
    `llm.send`; the tests pass a fake, so the loop is tested without the API.
    The whole turn is one trace (D10), whatever way it ends.
    """
    if conversation.pending is not None:
        raise ValueError("A dispatch is waiting for a person to confirm or cancel it")
    with tracing.agent_turn(user_text, conversation.id) as turn:
        before = _save(conversation)
        conversation.messages.append({"role": "user", "content": user_text})
        result = _run_loop(conversation, before, send)
        tracing.end_turn(turn, result.outcome, result.rounds, result.text)
    return result


def resolve_pending(conversation: Conversation, approved: bool, send=llm.send) -> TurnResult:
    """Go on after a person confirmed or cancelled the dispatch that was waiting.

    The only place that runs a tool with `confirmed=True`. The model is told what
    was decided and answers. If that fails, everything goes back to the question,
    the unit included, so the person can decide again (D21).
    """
    pending = conversation.pending
    if pending is None:
        raise ValueError("No dispatch is waiting for a decision")

    with tracing.agent_turn("Confirmed" if approved else "Cancelled", conversation.id) as turn:
        before = _save(conversation)
        conversation.pending = None
        decision = _answer(pending.call, conversation.state, approved)
        conversation.messages.append({"role": "user", "content": [*pending.answers, decision]})
        result = _run_loop(conversation, before, send)
        tracing.end_turn(turn, result.outcome, result.rounds, result.text)
    return result


def _save(conversation: Conversation) -> tuple:
    """What to go back to if the turn fails. A shallow copy of the state is enough,
    because the tools replace its values and never edit them."""
    return len(conversation.messages), replace(conversation.state), conversation.pending


def _run_loop(conversation: Conversation, before: tuple, send) -> TurnResult:
    """Ask the model, run the tools it asks for, and repeat until the turn ends or a
    dispatch needs a person. A turn that fails, for any reason, goes back to `before`."""
    rounds = 0

    def undo(outcome: str, text: str = "") -> TurnResult:
        saved_length, conversation.state, conversation.pending = before
        del conversation.messages[saved_length:]
        return TurnResult(outcome, text, rounds)

    try:
        for rounds in range(1, MAX_ROUNDS + 1):
            reply = send(conversation.messages, TOOLS)
            conversation.messages.append({"role": "assistant", "content": reply.content})

            if reply.stop_reason == "end_turn":
                return TurnResult("answered", _text_of(reply), rounds)
            if reply.stop_reason != "tool_use":
                return undo(_FAILED_STOPS.get(reply.stop_reason, "unexpected_stop"))

            # A dispatch goes last, so that a person sees it with everything else up to date.
            calls = [block for block in reply.content if block.type == "tool_use"]
            calls.sort(key=lambda call: call.name in NEEDS_CONFIRMATION)
            answers, waiting = [], None
            for call in calls:
                if (
                    call.name in NEEDS_CONFIRMATION
                    and waiting is None
                    and dispatch_problem(call.input, conversation.state) is None
                ):
                    waiting = call
                else:
                    answers.append(_answer(call, conversation.state))

            if waiting is not None:
                request = dispatch_request(waiting.input, conversation.state)
                conversation.pending = PendingDispatch(waiting, request, answers)
                return TurnResult("needs_confirmation", _text_of(reply), rounds)

            # Every tool call of this reply is answered in ONE message.
            conversation.messages.append({"role": "user", "content": answers})

        return undo("too_many_steps")
    except ModelError as error:
        return undo("model_error", str(error))
    except Exception:
        logger.exception("A fault in the application: the turn was undone")
        return undo("internal_error")


def _answer(call, state: ConversationState, approved: bool | None = None) -> dict:
    """Run one tool call and wrap its result the way the API expects it back.

    `approved` is what a person decided about this call, or None if nobody was asked.
    A call that was not approved is not run."""
    with tracing.tool_call(call.name, call.id, call.input) as step:
        if approved is False:
            result = {
                "status": "declined",
                "note": "The dispatcher cancelled it. Nothing was sent and nothing changed.",
            }
        else:
            result = run_tool(call.name, call.input, state, confirmed=approved is True)
        tracing.tool_result(step, result)
    return {
        "type": "tool_result",
        "tool_use_id": call.id,
        "content": json.dumps(result),
        "is_error": result.get("status") == "error",
    }


def _text_of(reply) -> str:
    """The visible text of a reply; thinking and tool blocks are not shown."""
    return "\n".join(block.text for block in reply.content if block.type == "text").strip()
