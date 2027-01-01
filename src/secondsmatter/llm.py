"""Access to the language model.

This is the only module that imports `anthropic`. Every layer above it calls
`send()`, so changing the provider, the request settings or the model touches
this file alone -- the layer rule of D12. The model id itself is one line in
`config.py` (D5).

Smoke check, to confirm a key and an environment work:

    uv run python -m secondsmatter.llm
"""

from functools import lru_cache

import anthropic
from anthropic.types import Message, MessageParam, ToolParam

from secondsmatter import tracing
from secondsmatter.config import get_settings
from secondsmatter.prompts import SYSTEM

# Room for the answer and for the thinking that precedes it: on Claude Haiku 5.5
# thinking is on by default, and its tokens count against this same limit.
MAX_TOKENS = 2048

# How much the model thinks before it answers. The model's own default is
# "medium"; the work we give it does not need that much, and "low" costs less.
EFFORT = "low"


class ModelError(Exception):
    """The model API could not be reached, or rejected the request.

    Not used for a refusal by the model: that arrives as a normal reply with
    `stop_reason == "refusal"`, and the agent loop handles it. The SDK's own
    exceptions stop here: the layers above catch this one and never import
    `anthropic` (D12). The message is written for the person using the
    application.
    """


@lru_cache(maxsize=1)
def _client() -> anthropic.Anthropic:
    """The API client, built once per process.

    Streamlit re-runs the whole script on every interaction, so building a
    client per call would be waste. The SDK reads ANTHROPIC_API_KEY from the
    environment itself, which is why the key never passes through our code.
    """
    # get_settings() loads the local .env into the environment as a side effect.
    # It must run BEFORE the client is built, or the SDK looks for the key too
    # early and does not find it.
    get_settings()
    # The SDK would also record a trace step of its own, so every request would be
    # counted twice: tracing.py already records it.
    return anthropic.Anthropic(open_telemetry=False)


def send(messages: list[MessageParam], tools: list[ToolParam]) -> Message:
    """Send one conversation, and the tools the model may ask for, and return the
    model's reply unchanged.

    The reply comes back raw, not unpacked, because the caller has to read
    `stop_reason` before it reads the content: a refusal arrives as an ordinary
    HTTP 200 with `stop_reason == "refusal"`, and `"max_tokens"` means the answer
    was cut off mid-sentence. Unpacking the text here would hide both.

    Transient failures -- a rate limit, a 5xx -- are retried twice by the SDK
    itself, which is the behaviour D11 describes, so we add no retry loop. What
    still fails after that is raised as ModelError.
    """
    model = get_settings().llm_model
    try:
        with tracing.model_call(model, messages) as step:
            reply = _client().messages.create(
                model=model,
                max_tokens=MAX_TOKENS,
                system=SYSTEM,
                tools=tools,
                messages=messages,
                output_config={"effort": EFFORT},
            )
            tracing.model_result(step, reply)
        return reply
    # Most specific first: AuthenticationError is a kind of APIStatusError, and
    # Python uses the first `except` that matches.
    except anthropic.AuthenticationError as error:
        raise ModelError("The API key is missing or invalid (see .env.example).") from error
    except anthropic.EnforcedSpendLimitReachedError as error:
        # A kind of RateLimitError, with the same 429, but no wait fixes this one.
        raise ModelError(
            "The model API has reached its spending limit, so waiting will not help."
        ) from error
    except anthropic.RateLimitError as error:
        raise ModelError(
            "The model API is receiving too many requests. Wait a minute before the next try."
        ) from error
    except anthropic.APIConnectionError as error:
        raise ModelError("Could not reach the model API. Check the network connection.") from error
    except anthropic.APIStatusError as error:
        raise ModelError(f"The model API rejected the request ({error.status_code}).") from error


def main() -> None:
    """Command line: `uv run python -m secondsmatter.llm`.

    Sends one short message and reports what came back. This is how each team
    member confirms that their key, their environment and the model id work,
    without starting the application.
    """
    try:
        reply = send([{"role": "user", "content": "Reply with the single word: ready."}], tools=[])
    except ModelError as error:
        raise SystemExit(str(error))

    print(f"model        {reply.model}")
    print(f"stop_reason  {reply.stop_reason}")
    print(f"tokens       in={reply.usage.input_tokens} out={reply.usage.output_tokens}")
    for block in reply.content:
        if block.type == "text" and block.text.strip():
            print(f"text         {block.text.strip()}")


if __name__ == "__main__":
    main()
