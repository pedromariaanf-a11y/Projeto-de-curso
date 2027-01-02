# Development Status

_Last updated: 2027-01-02. Final submission: 3 Jan 2027, 23:59._

What works, what is missing and what comes next. Course requirements are in
`docs/COURSE.md`, data notes in `docs/DATA.md`, and every choice with the alternatives it
beat in `docs/DECISIONS.md` (the D numbers below).

## Required components

| Component | Status |
|---|---|
| 1. AI integration | **Working.** The model fills a validated `IncidentDraft` (D20) |
| 2. Conversational agent | **Working.** A multi-turn chat that chains up to five tools in one message, and recomputes when something changes |
| 3. Tools | **Working**, all six (`docs/TOOLS.md`) |
| 4. Documents | **Working.** The protocol decides which ambulances may be sent, and its rule is quoted (D9, D24) |
| 5. Layered architecture | **Built.** Every module exists |
| 6. Tracing | **Working**, also on the deployed app. The traces of a failure we found and of its fix are in D29 |

Also missing: the evaluation set (recommended, not required).

## Done

- **Architecture documentation (`docs/ARCHITECTURE.md`):** the seven layers, request and confirmed-dispatch flows, model vs. deterministic code responsibilities, state/data boundaries, tracing, and key trade-offs.

- **Deployed app:** https://secondsmatter.streamlit.app/, behind a password (D26).
- **Chat** (`streamlit_app.py`, `agent.py`, `llm.py`, `prompts.py`): a conversation with the
  real model, with the incident draft beside it. A turn that fails, for any reason, is undone
  and can be sent again (D21). A tool that breaks is reported to the model (D11). The message
  box closes while an answer is being written, so a second message cannot mix with the first.
- **Location search** (`places.py`): finds the real place and its neighborhood from what the
  caller said, or asks (D29).
- **Arrival time** (`eta.py`): a formula measured from the 2025 data (D27).
- **Data** (`data.py`): the 2025 incident and response tables, built locally, and the fleet and
  zone tables, which are in Git (D23).
- **Simulated fleet** (`simulation.py`): 39 units on duty, 13 of them free, the same in
  every conversation; sending one makes it busy (D30).
- **Coverage** (`coverage.py`): the coverage rate and the expected response time, before and after
  sending a unit; what its absence costs the incidents of the next 70 minutes; and the
  neighborhood hit hardest (D3, D19).
- **Protocol** (`data/protocol.md`, `protocol.py`): eight rules that say which ambulance types may be
  sent, and for each priority the target time and how much later an alternative may arrive (D9, D24,
  D25). The model picks the call type from a fixed list (D31).
- **Fleet tools and ranking** (`tools.py`, `ranking.py`): the assistant lists the ambulances that may
  go, times them, measures what the city loses, and shows up to three, ranked by our code (D32). It
  leaves out a unit the dispatcher says is out of service.
- **Confirmed dispatch** (`streamlit_app.py`, `agent.py`, `tools.py`): when the dispatcher says to send
  a unit, the assistant stops and a window asks, with Confirm and Cancel. Only Confirm makes the unit
  busy, and only in the simulation (D4, D21).
- **Incidents one after the other** (`prompts.py`, `tools.py`): after a dispatch, the next incident is
  compared without the unit that was sent. Before replacing an incident that no ambulance went to, the
  assistant asks (D33).
- **Map** (`city_map.py`, `streamlit_app.py`): a button beside the message box opens the city. A click
  on a corner writes the place in the message box; a click on a compared ambulance paints where the
  city loses cover if it leaves. Each compared ambulance has a Send button (D34).
- **Tests:** 131, run on every push and pull request. None calls the API or sends a trace.

## Known limitations

- One dispatch at a time: asked for two units, the assistant sends the first and offers the second.
- If one message describes the incident and asks to send, the assistant sometimes goes straight to the
  confirmation and sometimes compares first and asks which unit.
- One open incident at a time. Going back to an earlier one means describing it again, and only the
  model can tell a new incident from a correction (D33).
- The map was tested with a scripted model only. Picking a place replaces what was already typed in the
  message box. Its lines are not routes, and the streets behind it come from an outside service (D34).
- A corner on the border of two neighborhoods is offered twice, so the assistant asks which one it is
  (Ashton Avenue and Holloway Avenue).
- The protocol describes what was sent in 2025, not what is medically right, and its target times
  are almost never missed while many units are free (D24).
- Whether Claude Haiku 5.5 picks the right tools is unmeasured until the evaluation set
  exists (D5).
- Which units are free and where they are is simulated, for one typical afternoon. A sent unit
  stays busy until the conversation ends (D30).
- The simulated first ambulance arrives in 4.5 min on average, against 7.5 in the 2025 data
  (priority 3, afternoon). The cause is not known (`notebooks/03_fleet_exploration.ipynb`).
- The cost of a unit's absence is an upper estimate: it assumes that no other unit is sent or
  becomes free for 70 minutes (D19).
- The ambulance types (`MEDIC`, `BLS`, `PRIVATE`) and the meaning of priorities 2 and 3 are
  unconfirmed (`docs/DATA.md`).
- The arrival time ignores hills, streets and traffic. Its typical error is 1.2 min for
  priority 3 and 3.1 min for priority 2 (D27).
- After a merge that changes `src/`, or a new API key in the Secrets, the deployed app must be
  rebooted. Until then it can run the old modules, and it keeps the old key.

## Next step: `README.md` review and fresh-clone check

Verify `README.md` from a fresh clone, build the 12-case evaluation set if time permits, and prepare the submission.

## Plan to the deadline

| Days | Step |
|---|---|
| 31 Dec | `README.md` review, and the evaluation set if there is time |
| 1–3 Jan | Margin, a fresh-clone check by a member who has not set the project up, submission |

If time runs out, the evaluation set goes first: it is the only item §7.2 of the proposal
allows us to drop, and the submission must say so.

**Later, only if the base is finished:** a "what if" tool that tries a dispatch without
committing it; questions about the fleet and the zones; releasing a unit back to the fleet;
well-known private places in the location search.

## Notebooks

Run once per machine, then choose the kernel **SecondsMatter (uv)**:

```bash
uv sync --group notebooks
uv run python -m ipykernel install --user --name secondsmatter --display-name "SecondsMatter (uv)"
```
