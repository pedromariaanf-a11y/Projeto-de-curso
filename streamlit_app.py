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

from secondsmatter import city_map, prompts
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
# With these, the message box and the map still fit in a browser window 700 pixels high.
CHAT_HEIGHT = 370
MAP_HEIGHT = 420

st.set_page_config(
    page_title="SecondsMatter", page_icon="🚑", layout="wide", initial_sidebar_state="collapsed"
)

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
    st.session_state.to_send = None  # the message that the next run gives to the assistant
    st.session_state.picked = None  # the place picked on the map whose message was not sent yet
    st.session_state.shown = None  # the ambulance whose absence the map paints
    st.session_state.map_version = st.session_state.get("map_version", 0) + 1


def message_sent() -> None:
    """Runs before the page is drawn again, so that the page is drawn already closed."""
    st.session_state.to_send = st.session_state.message


def send_clicked(unit_id: str) -> None:
    """The button only writes the sentence. The assistant still has to ask for the dispatch, and
    a person to confirm it (D4)."""
    st.session_state.to_send = prompts.SEND_UNIT.format(unit_id=unit_id)


def map_clicked() -> None:
    """A place goes to the message box, for the dispatcher to complete and send. A compared
    ambulance becomes the one whose absence is painted."""
    state = st.session_state
    clicked = state[f"map_{state.map_version}"].selection.objects
    state.map_version += 1  # a new map, because Streamlit fades all that was not clicked
    if places := clicked.get("crossings"):
        state.picked = places[0]
        state.message = prompts.PLACE_PICKED.format(**places[0])
    elif (units := clicked.get("units")) and units[0]["compared"]:
        state.shown = units[0]["name"]


def show_option(option, closed: bool) -> None:
    """One ranked ambulance: its role, its two costs in minutes, why it has that role, and the
    button that asks for it."""
    lost = "unknown" if option.minutes_lost is None else f"{option.minutes_lost:.1f} min"
    text, button = st.columns([4, 1], vertical_alignment="center", gap="small")
    text.markdown(
        f"**{option.unit_id}** ({option.unit_type}) {ROLE_LABELS[option.role]}  \n"
        f"Arrives in **{option.eta_minutes:.1f} min**, the others lose **{lost}**  \n"
        f":small[:gray[{option.reason}]]",
        help=f"City covered within 10 min if it leaves: **{option.coverage_after:.0%}**",
    )
    button.button(
        "Send",
        key=f"send_{option.unit_id}",
        type="primary" if option.role == "recommended" else "secondary",
        on_click=send_clicked,
        args=(option.unit_id,),
        disabled=closed,
        width="stretch",
    )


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


@st.dialog("Map of San Francisco", width="large")
def show_map(picked) -> None:
    """The city in a window (D34). Picking a place writes it in the message box and closes the
    window.

    A click here re-runs this function alone, with the same `picked`. If another place was
    picked since, the whole page is drawn again, without the window.
    """
    if st.session_state.picked is not picked:
        st.rerun()

    state = st.session_state.conversation.state
    compared = [option.unit_id for option in state.options]
    if st.session_state.shown not in compared:
        st.session_state.shown = compared[0] if compared else None
    shown = st.session_state.shown
    if shown:
        st.markdown(
            f"If **{shown}** leaves: 🟥 no longer reached within {city_map.THRESHOLD_MINUTES} min, "
            f"🟨 at least {city_map.SLOWER_MINUTES} min slower. Click another of the ambulances "
            "compared, or a place for a new message."
        )
    else:
        st.markdown(
            "Click where the incident is. The place goes to the message box, and you say the rest."
        )
    st.pydeck_chart(
        city_map.draw(state.usable_fleet, state.place, state.options, shown, picked),
        height=MAP_HEIGHT,
        on_select=map_clicked,
        key=f"map_{st.session_state.map_version}",
        alt="Map of San Francisco with the incident and the free ambulances",
    )
    st.caption(
        "**Simulated:** the ambulances and where they are. **Estimated:** the minutes and the "
        "painted areas. The lines are not routes."
    )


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
    # The window covers the button of the page, and without the model nothing else closes it.
    st.button("New conversation", key="start_over", on_click=start_conversation)


if "map_version" not in st.session_state:
    start_conversation()

title_column, new_column = st.columns([5, 1], vertical_alignment="center")
title_column.subheader(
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

new_column.button("New conversation", on_click=start_conversation, width="stretch")

conversation, transcript = st.session_state.conversation, st.session_state.transcript
state, pending = conversation.state, conversation.pending

# One turn at a time: a second one would start another run of this script, and both would change
# the same conversation at once. So the page is first drawn with everything that starts a turn
# closed, then the turn runs, at the end of this file, and then the page is drawn again.
to_send, st.session_state.to_send = st.session_state.to_send, None
# While a dispatch waits, the only way on is to confirm or cancel it (D4).
closed = not chat_ready or pending is not None or to_send is not None

chat_column, side_column = st.columns([3, 2])

with chat_column:
    chat_box = st.container(height=CHAT_HEIGHT)
    with chat_box:
        st.caption(
            "Describe a simulated incident: what happened, where, and its priority. For example: "
            "_Adult collapsed at Market and 5th, not responding. Priority 2._"
        )
        for role, text in transcript:
            if role == "error":
                st.error(text)
            else:
                with st.chat_message(role):
                    st.markdown(text)

    if not chat_ready:
        hint = "The assistant is not configured (see the sidebar)."
    elif pending is not None:
        hint = "Confirm or cancel the dispatch first."
    else:
        hint = "Describe an incident (simulated)"
    message_column, map_column = st.columns([5, 1], vertical_alignment="center", gap="small")
    message_column.chat_input(
        hint, key="message", on_submit=message_sent, disabled=closed, submit_mode="disable"
    )
    map_opened = map_column.button(
        "Map",
        icon=":material/map:",
        help="Pick the place of the incident, or see what the city loses with each ambulance",
        disabled=closed,
        width="stretch",
    )

with side_column:
    draft = state.incident
    if draft is None:
        st.markdown("**No incident recorded yet**  \nDescribe it, or pick the place on the map.")
    else:
        place = f"{state.place.name}, {state.place.neighborhood}" if state.place else "Incident"
        priority = "" if draft.priority is None else f", priority {draft.priority} (as you stated)"
        st.markdown(f"**{place}**  \n{draft.call_type}{priority}")
        if state.place is None:
            st.warning("**Place:** not found yet. The assistant asks for it; it never guesses it.")
        if draft.priority is None:
            st.warning("**Priority:** not stated. The assistant asks for it; it never infers it.")

    if state.options:
        with st.container(border=True, gap="small"):
            for option in state.options:
                show_option(option, closed)
        st.caption(
            "Ranked by the application, not by the AI. A slower ambulance is proposed only if it "
            f"arrives at most {state.options[0].accepted_delay:.1f} min after the fastest.  \n"
            f"**From the protocol (synthetic):** {state.options[0].protocol_rule}  \n"
            "**Estimated:** the arrival, from the trips of 2025, without hills, streets or "
            "traffic; and what the others lose in the 70 minutes the ambulance is away, an upper "
            "estimate.  \n"
            "**Simulated:** which ambulances are free and where they are."
        )

    for unit_id, sent_to in state.sent:
        st.markdown(f":green-badge[Sent in the simulation] **{unit_id}** to {sent_to}")
    if state.unavailable:
        st.markdown(f"**Out of service, as you said:** {', '.join(state.unavailable)}")
    fleet = state.usable_fleet
    st.markdown(
        f"**Simulated fleet:** {len(fleet.free)} ambulances free, {len(fleet.busy)} busy. "
        f"City covered within 10 min (estimate): **{state.coverage.rate:.0%}**"
    )
    if draft is not None:
        with st.expander("What the assistant recorded from your words"):
            st.markdown(f"**Location, as written:** {draft.location_text}")
            st.markdown(f"**Summary:** {draft.summary}")
    with st.expander("Where the free ambulances are"):
        for unit in fleet.free:
            st.markdown(f"`{unit.unit_id}` {unit.unit_type}, {unit.neighborhood}")

if pending is not None:
    ask_to_confirm(pending)
elif map_opened:
    show_map(st.session_state.picked)
elif to_send:
    st.session_state.picked = None
    with chat_box:
        with st.chat_message("user"):
            st.markdown(to_send)
        with st.chat_message("assistant"), st.spinner("The assistant is working..."):
            result = run_turn(conversation, to_send)
            # Saved before the next use of `st`, which stops this run if a new one has started.
            transcript.append(("user", to_send))
            if result.outcome == "answered":
                answer = result.text or "_The assistant returned no text._"
                transcript.append(("assistant", answer))
            elif result.outcome == "needs_confirmation":
                if result.text:
                    transcript.append(("assistant", result.text))
            else:
                reason = result.text or FAILED_TURN_MESSAGES.get(
                    result.outcome, "The assistant could not answer."
                )
                transcript.append(
                    ("error", f"Message not processed. {reason} You can send it again.")
                )
    st.rerun()  # the page again, open, with what the turn recorded
