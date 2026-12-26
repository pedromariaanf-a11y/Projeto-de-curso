# Development Status

_Last updated: 2026-12-26. Final submission: 3 Jan 2027, 23:59._

What works, what is missing and what comes next. Course requirements are in
`docs/COURSE.md`, data notes in `docs/DATA.md`, and every choice with the alternatives it
beat in `docs/DECISIONS.md` (the D numbers below).

## Required components

| Component | Status |
|---|---|
| 1. AI integration | **Working.** The model fills a validated `IncidentDraft` (D20) |
| 2. Conversational agent | **Partly.** The multi-turn chat works, also on the deployed app; there are no fleet tools to chain yet |
| 3. Tools | **2 of 6.** `find_location` and `extract_incident` work; the four fleet tools are missing |
| 4. Documents | **Not started.** The team writes the protocol (D24) |
| 5. Layered architecture | **Mostly built.** `protocol.py` is missing |
| 6. Tracing | **Working**, also on the deployed app. The traces of a failure we found and of its fix are in D29 |

Also missing: `docs/ARCHITECTURE.md`, and the evaluation set (recommended, not required).

## Done

- **Deployed app:** https://secondsmatter.streamlit.app/, behind a password (D26).
- **Chat** (`streamlit_app.py`, `agent.py`, `llm.py`, `prompts.py`): a conversation with the
  real model, with the incident draft beside it. A failed turn is undone and can be sent
  again (D21).
- **Location search** (`places.py`): finds the real place and its neighborhood from what the
  caller said, or asks (D29).
- **Arrival time** (`eta.py`): a formula measured from the 2025 data (D27). The assistant
  does not use it yet.
- **Data** (`data.py`): the 2025 incident and response tables, built locally, and the fleet and
  zone tables, which are in Git (D23).
- **Simulated fleet** (`simulation.py`): 39 units on duty, 13 of them free, the same in
  every conversation; sending one makes it busy (D30). No tool uses it yet, so it is not on screen.
- **Coverage** (`coverage.py`): the coverage rate and the expected response time, before and after
  sending a unit; what its absence costs the incidents of the next 70 minutes; and the
  neighborhood hit hardest (D3, D19). No tool uses it yet, so it is not on screen.
- **Tests:** 50, run on every push and pull request. None calls the API or sends a trace.

## Known limitations

- After recording an incident, the assistant offers to propose units, which no tool can do yet.
- The draft keeps the dispatcher's own words for the call type, so they do not match the 30
  call types in the data (O5 in `docs/DECISIONS.md`).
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
- After changing the API key in the Secrets, the deployed app must be rebooted.

## Next step: the protocol

The document the team writes, in numbered rules, and `protocol.py`, which reads it: which unit
types each call type may receive, the target time of each priority and the 2-minute ceiling
(D9, D24, D25). It also settles how the dispatcher's words match a call type (O5).

## Plan to the deadline

The fleet tools and the protocol were planned for 21–24 Dec and have not started.

| Days | Step |
|---|---|
| 27–28 Dec | Protocol document and `protocol.py`, with the call types (D9, D24, O5) |
| 29–30 Dec | The four fleet tools, the ranked options and the confirmation in the interface (D8, D19) |
| 31 Dec | `docs/ARCHITECTURE.md`, README, and the evaluation set if there is time |
| 1–3 Jan | Margin, a fresh-clone check by a member who has not set the project up, submission |

If time runs out, the evaluation set goes first: it is the only item §7.2 of the proposal
allows us to drop, and the submission must say so.

**Later, only if the base is finished:** a "what if" tool that tries a dispatch without
committing it; questions about the fleet and the zones; several incidents in one
conversation; releasing a unit back to the fleet; well-known private places in the location
search.

## Notebooks

Run once per machine, then choose the kernel **SecondsMatter (uv)**:

```bash
uv sync --group notebooks
uv run python -m ipykernel install --user --name secondsmatter --display-name "SecondsMatter (uv)"
```
