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
from anthropic.types import Message, MessageParam

from secondsmatter.config import get_settings
from secondsmatter.prompts import SYSTEM

# Room for the answer and for the thinking that precedes it: on Claude Haiku 5.5
# thinking is on by default, and its tokens count against this same limit.
MAX_TOKENS = 2048

# How much the model thinks before it answers. The model's own default is
# "medium"; the work we give it does not need that much, and "low" costs less.
EFFORT = "low"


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
    return anthropic.Anthropic()


def send(messages: list[MessageParam]) -> Message:
    """Send one conversation to the model and return its reply unchanged.

    The reply comes back raw, not unpacked, because the caller has to read
    `stop_reason` before it reads the content: a refusal arrives as an ordinary
    HTTP 200 with `stop_reason == "refusal"`, and `"max_tokens"` means the answer
    was cut off mid-sentence. Unpacking the text here would hide both.

    Transient failures -- a rate limit, a 5xx -- are retried twice by the SDK
    itself, which is the behaviour D11 describes, so we add no retry loop.
    """
    return _client().messages.create(
        model=get_settings().llm_model,
        max_tokens=MAX_TOKENS,
        system=SYSTEM,
        messages=messages,
        output_config={"effort": EFFORT},
    )


def main() -> None:
    """Command line: `uv run python -m secondsmatter.llm`.

    Sends one short message and reports what came back. This is how each team
    member confirms that their key, their environment and the model id work,
    without starting the application.
    """
    try:
        reply = send([{"role": "user", "content": "Reply with the single word: ready."}])
    except anthropic.AuthenticationError:
        raise SystemExit("ANTHROPIC_API_KEY is missing or invalid (see .env.example).")
    except anthropic.APIConnectionError:
        raise SystemExit("Could not reach the API. Check the network connection.")
    except anthropic.APIStatusError as error:
        raise SystemExit(f"The API rejected the request: {error.status_code} {error.message}")

    print(f"model        {reply.model}")
    print(f"stop_reason  {reply.stop_reason}")
    print(f"tokens       in={reply.usage.input_tokens} out={reply.usage.output_tokens}")
    for block in reply.content:
        if block.type == "text" and block.text.strip():
            print(f"text         {block.text.strip()}")


if __name__ == "__main__":
    main()
