"""Streamlit interface for SecondsMatter.

This file only renders the page and calls the application layers in
`src/secondsmatter/`. It must not build prompts or make dispatch decisions.
"""

import sys
from pathlib import Path

import streamlit as st

# Always use the code in this repository. The deployed app kept an older installed copy of
# the package when only the code had changed, so a new page met old modules (D13).
sys.path.insert(0, str(Path(__file__).parent / "src"))

from secondsmatter.agent import Conversation, resolve_pending, run_turn
from secondsmatter.config import get_settings, password_matches

# How each failed turn is worded on screen. The agent has already undone the
# turn (D21), so the dispatcher can simply send the message again.
FAILED_TURN_MESSAGES = {
    "refused": "The assistant declined to answer this message.",
    "cut_off": "The answer was too long and was cut off.",
    "too_many_steps": "The assistant took too many steps without answering.",
    "unexpected_stop": "The assistant stopped unexpectedly.",
}

# How each role of an option is worded on screen. The roles are set by our code (D32).
ROLE_LABELS = {
    "recommended": ":green-badge[Recommended]",
    "alternative": ":blue-badge[Alternative]",
    "comparison": ":gray-badge[Only to compare]",
}

# In pixels. The chat scrolls inside a box of this height, so that the page itself never jumps.
# With it, the message box still fits in a browser window 700 pixels high.
CHAT_HEIGHT = 320

st.set_page_config(page_title="SecondsMatter", page_icon="🚑", layout="wide")

settings = get_settings()


def start_conversation() -> None:
    """Forget the current conversation and its draft.

    Streamlit re-runs this whole script on every interaction; st.session_state
    is what survives between runs, one per browser session. `transcript` holds
    only what the screen shows (who said it, and the text), so the page never
    has to read the API's message format, with its thinking and tool blocks.
    """
    st.session_state.conversation = Conversation()
    st.session_state.transcript = []


def show_option(option) -> None:
    """One ranked ambulance: its role, its two costs in minutes, and why it has that role."""
    with st.container(border=True):
        st.markdown(f"**{option.unit_id}** ({option.unit_type}) {ROLE_LABELS[option.role]}")
        lost = "unknown" if option.minutes_lost is None else f"{option.minutes_lost:.1f} min"
        st.markdown(
            f"Arrives in **{option.eta_minutes:.1f} min**  \n"
            f"The other incidents lose **{lost}**  \n"
            f"City covered within 10 min if it leaves: **{option.coverage_after:.0%}**"
        )
        st.caption(option.reason)


def show_request(request) -> None:
    """The dispatch that waits for the dispatcher: which ambulance, how long, at what cost."""
    lost = "unknown" if request.minutes_lost is None else f"{request.minutes_lost:.1f} min"
    st.markdown(
        f"**Send {request.unit_id} ({request.unit_type}) to {request.place}?**  \n"
        f"Arrives in **{request.eta_minutes:.1f} min** (estimate)  \n"
        f"The other incidents lose **{lost}** (estimate)  \n"
        f"City covered within 10 min: from **{request.coverage_before:.0%}** to "
        f"**{request.coverage_after:.0%}** (estimate)"
    )
    st.caption("Only the simulation changes. No real vehicle is sent.")


@st.dialog("Confirm the simulated dispatch", dismissible=False)
def ask_to_confirm(pending) -> None:
    """The question of a waiting dispatch (D4), in a window that only a button closes.

    A click here re-runs this function alone, with the same `pending`. If that question is no
    longer open (a double click, or a new conversation), the page is drawn again without it.
    """
    if st.session_state.conversation.pending is not pending:
        st.rerun()

    show_request(pending.request)
    confirm_column, cancel_column = st.columns(2)
    confirmed = confirm_column.button("Confirm", type="primary", width="stretch")
    cancelled = cancel_column.button("Cancel", width="stretch")
    if not (confirmed or cancelled):
        return

    # Read before the turn: after a second click, the next use of `st` stops this run, and the
    # answer must already be saved by then.
    transcript = st.session_state.transcript
    with st.spinner("The assistant is working..."):
        result = resolve_pending(st.session_state.conversation, approved=confirmed)
        if result.outcome in ("answered", "needs_confirmation"):
            decision = "Confirmed" if confirmed else "Cancelled"
            transcript += [
                ("user", f"_{decision}: send {pending.request.unit_id} (simulated)_"),
                ("assistant", result.text or "_The assistant returned no text._"),
            ]
            st.rerun()

    reason = result.text or FAILED_TURN_MESSAGES.get(
        result.outcome, "The assistant could not answer."
    )
    st.error(f"Nothing was sent. {reason} You can decide again, or start over.")
    # The window covers the button of the sidebar, and without the model nothing else closes it.
    st.button("New conversation", key="start_over", on_click=start_conversation)


if "conversation" not in st.session_state:
    start_conversation()

st.header(
    "SecondsMatter :small[:gray[Decision-support prototype for emergency resource planning "
    "and dispatch]]",
    anchor=False,
)

# EU AI Act Art. 50: users must know they are interacting with an AI system.
st.warning(
    "**You are interacting with an AI system, in an academic simulation.** Its answers can be "
    "wrong, and a human stays in control of every simulated decision. This NOVA IMS student "
    "prototype sends no real dispatch instructions and does not assess clinical priority. Fleet "
    "availability is simulated. Do not enter personal or patient data."
)

with st.sidebar:
    st.subheader("Status")
    st.write(f"Model: `{settings.llm_model}`")
    if settings.has_api_key:
        st.success("Model credentials configured")
    else:
        st.error("ANTHROPIC_API_KEY is not set (see `.env.example`)")
    if not settings.has_app_password:
        st.error("APP_PASSWORD is not set, so the chat stays closed (see `.env.example`)")
    st.button("New conversation", on_click=start_conversation)

# The chat opens only when both secrets are configured (D26). A deployment that
# forgot the password therefore stays closed instead of open to the public.
chat_ready = settings.has_api_key and settings.has_app_password

# The password is asked once per browser session. st.stop() ends the script
# here, so without the password the chat is never drawn, not merely hidden.
if chat_ready and not st.session_state.get("unlocked"):
    with st.form("password"):
        attempt = st.text_input("Password", type="password")
        if st.form_submit_button("Open the assistant"):
            if password_matches(attempt):
                st.session_state.unlocked = True
                st.rerun()
            st.error("Wrong password.")
    st.stop()

chat_column, draft_column = st.columns([3, 2])

with chat_column:
    chat_box = st.container(height=CHAT_HEIGHT)

with chat_box:
    st.caption(
        "Describe a simulated incident: what happened, where, and its priority. For example: "
        "_Adult collapsed at Market and 5th, not responding. Priority 2._"
    )
    for role, text in st.session_state.transcript:
        with st.chat_message(role):
            st.markdown(text)

# While a dispatch waits, the only way on is to confirm or cancel it (D4).
pending = st.session_state.conversation.pending

if not chat_ready:
    hint = "The assistant is not configured (see the sidebar)."
elif pending is not None:
    hint = "Confirm or cancel the dispatch first."
else:
    hint = "Describe an incident (simulated)"
# One message at a time: a second one would start another run of this script, and both would
# change the same conversation at once.
message = chat_column.chat_input(
    hint, disabled=not chat_ready or pending is not None, submit_mode="disable"
)

if pending is not None:
    ask_to_confirm(pending)
elif message:
    with chat_box:
        with st.chat_message("user"):
            st.markdown(message)
        with st.chat_message("assistant"):
            with st.spinner("The assistant is working..."):
                result = run_turn(st.session_state.conversation, message)

            if result.outcome == "needs_confirmation":
                st.session_state.transcript.append(("user", message))
                if result.text:
                    st.session_state.transcript.append(("assistant", result.text))
                st.rerun()  # opens the window, and closes the message box
            elif result.outcome == "answered":
                answer = result.text or "_The assistant returned no text._"
                st.markdown(answer)
                st.session_state.transcript += [("user", message), ("assistant", answer)]
            else:
                reason = result.text or FAILED_TURN_MESSAGES.get(
                    result.outcome, "The assistant could not answer."
                )
                st.error(f"Message not processed. {reason} You can send it again.")

# Drawn after the turn, so it shows what the turn just recorded.
with draft_column:
    state = st.session_state.conversation.state
    if state.options:
        st.subheader("Ambulances to compare")
        st.caption(
            "Ranked by the application, not by the AI. A slower ambulance is proposed only if it "
            f"arrives at most {state.options[0].accepted_delay:.1f} min after the fastest."
        )
        for option in state.options:
            show_option(option)
        st.caption(
            f"**From the protocol (synthetic):** {state.options[0].protocol_rule}  \n"
            "**Estimated:** the arrival, from the trips of 2025, without hills, streets or "
            "traffic; and what the others lose in the 70 minutes the ambulance is away, an upper "
            "estimate.  \n"
            "**Simulated:** which ambulances are free and where they are."
        )

    st.subheader("Incident draft")
    st.caption("Recorded by the assistant from what you wrote.")
    draft = state.incident
    if draft is None:
        st.write("No incident recorded yet.")
    else:
        st.markdown(f"**Call type:** {draft.call_type}")
        st.markdown(f"**Location, as written:** {draft.location_text}")
        if state.place is None:
            st.warning("**Place:** not found yet. The assistant asks for it; it never guesses it.")
        else:
            st.markdown(f"**Place matched:** {state.place.name}")
            st.markdown(f"**Neighborhood:** {state.place.neighborhood}")
        st.markdown(f"**Summary:** {draft.summary}")
        if draft.priority is None:
            st.warning("**Priority:** not stated. The assistant asks for it; it never infers it.")
        else:
            st.markdown(f"**Priority:** {draft.priority} (as stated by the dispatcher)")

    st.subheader("Simulated fleet")
    fleet = state.usable_fleet
    st.markdown(
        f"**{len(fleet.free)}** ambulances free, **{len(fleet.busy)}** busy. "
        f"City covered within 10 min (estimate): **{state.coverage.rate:.0%}**"
    )
    for unit_id, place in state.sent:
        st.markdown(f":green-badge[Sent in the simulation] **{unit_id}** to {place}")
    if state.unavailable:
        st.markdown(f"**Out of service, as you said:** {', '.join(state.unavailable)}")
    with st.expander("Where the free ambulances are"):
        for unit in fleet.free:
            st.markdown(f"`{unit.unit_id}` {unit.unit_type}, {unit.neighborhood}")
