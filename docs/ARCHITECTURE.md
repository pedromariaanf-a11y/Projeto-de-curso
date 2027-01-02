# Architecture

SecondsMatter is a single-process Python application structured in seven layers. Its
architecture enforces two boundaries: **the model never computes operational numbers or
changes fleet state on its own**, and **layers only call downward**, keeping the model
provider, the user interface, and the dispatch logic separable and testable without an
API key.

For the reasoning and rejected alternatives behind each design choice, see
[`docs/DECISIONS.md`](DECISIONS.md) (referenced as `D1`–`D34` below). For tool schemas and
failure contracts, see [`docs/TOOLS.md`](TOOLS.md). For dataset provenance and caveats, see
[`docs/DATA.md`](DATA.md).

---

## 1. Safety Boundary

SecondsMatter is an academic simulation prototype, never a real dispatch system:

- **AI disclosure (EU AI Act Art. 50) & simulation notices:** [`streamlit_app.py`](../streamlit_app.py)
  displays one persistent notice above the workspace stating that users are interacting with
  an AI system and that fleet availability and dispatches are simulated.
- **Public access gate (`D26`):** The chat only renders when both `ANTHROPIC_API_KEY` and
  `APP_PASSWORD` are set and the user enters the matching password (checked with
  `hmac.compare_digest` in `config.py`). Otherwise `st.stop()` halts rendering before any
  chat widget is drawn.
- **No clinical priority inference (`D18`):** `priority` (`2` or `3`) is treated as an
  opaque label supplied by the dispatcher. `extract_incident` leaves it `None` when
  unstated, and downstream fleet tools refuse to run until it is provided.
- **Human-in-the-loop dispatch (`D4`, `D8`):** Only `confirm_dispatch` mutates the
  simulated fleet, and the agent loop pauses before executing it so a human confirms or
  cancels in the UI.
- **No personal data (`D10`):** Prompts instruct the model to omit names/personal details,
  and production tracing sets `TRACE_CONTENT=false` so user text and model replies are not
  stored.

---

## 2. Layered Architecture

A layer may only call the layer below it (`D12`). No domain module imports `streamlit`,
`anthropic`, or `langfuse`, and `streamlit_app.py` contains no prompt text, schemas, or
dispatch logic.

```mermaid
flowchart TD
    User["Dispatcher (browser)"] --> UI["Interface: streamlit_app.py, city_map.py"]
    User -.-> Carto["CARTO: streets behind the map"]
    UI --> Agent["Conversation logic: agent.py"]
    Agent --> LLM["Model access: llm.py"]
    Agent --> Tools["Tools: tools.py"]
    LLM --> Anthropic["Anthropic API (claude-haiku-5-5)"]
    UI --> Domain
    Tools --> Domain["Domain: places.py, protocol.py, eta.py, simulation.py, coverage.py, ranking.py, data.py"]
    Domain --> Data["Committed runtime data: sf_fleet.csv, sf_zones.csv, sf_places.csv, protocol.md"]
    Agent -.-> Trace["Observability: tracing.py"]
    LLM -.-> Trace
    Trace -.-> Langfuse["Langfuse Cloud EU"]
    Cfg["Cross-cutting: config.py, prompts.py, schemas.py"] -.-> UI
    Cfg -.-> Agent
    Cfg -.-> LLM
    Cfg -.-> Tools
```

| Layer | Module(s) | Responsibility | Key isolation rule |
|---|---|---|---|
| **Interface** | `streamlit_app.py`, `city_map.py` | Renders password gate, chat transcript, confirmation window, incident draft, ranked options, simulated fleet status, and the map window (`D34`) | Builds no prompts; makes no dispatch/ranking decisions; `city_map.py` only draws what the domain functions return; the page prepends `src/` to `sys.path` (`D13`) |
| **Conversation logic** | `agent.py` | Runs `run_turn()` and `resolve_pending()`, manages tool-calling loop (`MAX_ROUNDS = 8`), state snapshots, rollback, and dispatch pause | Model-agnostic via injected `send` callable; never imports `anthropic` |
| **Model access** | `llm.py` | Wraps `anthropic.Anthropic(open_telemetry=False)`, passes `SYSTEM`, `TOOLS`, `MAX_TOKENS = 2048`, `EFFORT = "low"`, translates SDK errors to `ModelError` | **Only** module importing `anthropic` (`D12`) |
| **Tools** | `tools.py` | Defines the 6 `strict: true` tool definitions (`TOOLS`), owns `ConversationState`, validates inputs, enforces confirmation guard in `run_tool()` | Returns structured `"error"` dicts; never raises into the conversation (`D11`) |
| **Domain** | `places.py`, `protocol.py`, `eta.py`, `simulation.py`, `coverage.py`, `ranking.py`, `data.py` | Pure Python calculations: location matching, protocol parsing, ETA formula, fleet simulation, 10-min coverage & 70-min impact, deterministic ranking, offline DataSF ETL | No LLM or UI dependencies; unit-tested offline |
| **Config, prompts & schemas** | `config.py`, `prompts.py`, `schemas.py` | Environment settings & password check (`LLM_MODEL` on one line), `SYSTEM` prompt, `CALL_TYPES`, JSON schemas, `IncidentDraft`, `DispatchRecommendation`, `DispatchRequest` | Single source of truth for model ID, prompt text, and structured schemas |
| **Observability** | `tracing.py` | Opens one trace per turn (`agent_turn`) and child spans per model call (`model_call`) and tool call (`tool_call`) in Langfuse Cloud EU | **Only** module importing `langfuse` (`D10`); no-ops cleanly when keys are unset |

> Note: [`docs/images/architecture.svg`](images/architecture.svg) shows the earlier
> 5-tool blueprint from the 6 December Technical Proposal before `places.py` (`find_location`)
> and `ranking.py` were added and summary tables were moved to CSVs (`D23`, `D29`, `D32`).

---

## 3. Request and Dispatch Flows

Every user interaction goes through one of two entry points in `agent.py`: `run_turn()` for
a chat message, or `resolve_pending()` when the dispatcher clicks **Confirm** or **Cancel**
on a pending dispatch.

```mermaid
sequenceDiagram
    actor User as Dispatcher
    participant UI as streamlit_app.py
    participant Agent as agent.py
    participant LLM as llm.py / Claude
    participant Tools as tools.py + Domain
    participant Trace as tracing.py

    User->>UI: Send incident message
    UI->>Agent: run_turn(conversation, user_text)
    Agent->>Trace: Open agent_turn trace (session_id = conversation.id)
    Agent->>Agent: _save() snapshot (messages length, shallow state, pending)

    loop Up to MAX_ROUNDS = 8
        Agent->>LLM: send(messages, TOOLS) with tool_choice=auto
        LLM-->>Agent: reply (stop_reason + content blocks)
        alt stop_reason == "end_turn"
            Agent->>Trace: end_turn("answered", ...)
            Agent-->>UI: TurnResult("answered", text)
        else stop_reason == "tool_use"
            Note over Agent: Sort calls so confirm_dispatch is evaluated last
            alt No valid confirm_dispatch
                Agent->>Tools: run_tool(name, input, state)
                Tools-->>Agent: JSON result (or status="error")
                Agent->>Agent: Append all tool_results in one user message
            else Valid confirm_dispatch
                Agent->>Agent: Store PendingDispatch(call, request, prior answers)
                Agent->>Trace: end_turn("needs_confirmation", ...)
                Agent-->>UI: TurnResult("needs_confirmation", text)
            end
        end
    end

    User->>UI: Click Confirm or Cancel
    UI->>Agent: resolve_pending(conversation, approved)
    Agent->>Trace: Open new agent_turn trace
    alt approved == True
        Agent->>Tools: run_tool("confirm_dispatch", input, state, confirmed=True)
        Tools-->>Agent: status="sent_in_simulation" (fleet updated)
    else approved == False
        Agent-->>Agent: status="declined" (tool not executed)
    end
    Agent->>LLM: Continue _run_loop() so assistant summarizes outcome
    Agent-->>UI: TurnResult("answered", text)
```

The **Map** window and the **Send** buttons add no other way in (`D34`). A click on the map writes the
place in the message box, and Send writes "Send M515." as the dispatcher's message, so both go through
`run_turn()`. Their sentences are in `prompts.py`. While a turn runs, the page is drawn with the message
box, **Map** and **Send** closed.

### Turn invariants (`D21`)

1. **Append-only history:** Model replies are stored verbatim (including thinking blocks),
   and `SYSTEM` and `TOOLS` are sent unchanged on every request so prompt/thinking integrity
   checks in Claude Haiku 5.5 never fail with a `400`.
2. **All-or-nothing rollback:** If any request in `_run_loop` ends in `ModelError`,
   `refusal`, `max_tokens` (`cut_off`), `unexpected_stop`, exceeds `MAX_ROUNDS = 8`
   (`too_many_steps`), or our own code breaks (`internal_error`), `undo()` deletes messages
   appended during that turn and restores `ConversationState` and `pending` to the pre-turn
   snapshot. In `resolve_pending()`, a failure rolls all the way back to the Confirm/Cancel
   prompt without committing the unit.
3. **Defence in depth for `confirm_dispatch` (`D4`):**
   - `agent.py` sorts `tool_use` blocks so `confirm_dispatch` runs last, checks
     `dispatch_problem()` first (returning invalid requests immediately as tool errors
     without prompting), and pauses on at most one valid dispatch per reply.
   - `tools.py` independently enforces `confirmed=True` inside `run_tool()`, refusing to
     execute `confirm_dispatch` from any other caller.

---

## 4. Division of Responsibility: AI vs. Deterministic Code

| Step | Handled by | Module / Mechanism | Why |
|---|---|---|---|
| Parsing caller text & choosing call type | **Model** | `extract_incident` + `INCIDENT_DRAFT_SCHEMA` (`CALL_TYPES` enum of 30 types) | Unstructured text classification (`D31`), validated by strict tool schema |
| Turning location text into search terms & disambiguating | **Model + Code** | Model calls `find_location`; `places.py` queries `sf_places.csv` | Model cannot name neighborhoods reliably (`D29`); `extract_incident` rejects any `place_id` not returned by `find_location` in the conversation |
| Setting priority (`2` or `3`) | **Human dispatcher** | Optional `priority` in `IncidentDraft` | Clinical judgement outside safety boundary (`D18`) |
| Tool selection & chaining | **Model** | `tool_choice: auto` (`D7`) | Required by agent design; system prompt steers without hard-coded workflow |
| Unit eligibility, target time & delay ceiling | **Code** | `protocol.py` parsing `data/protocol.md` | Rules must be deterministic and quoted verbatim (`D9`, `D24`, `D25`) |
| Travel time (ETA) | **Code** | `eta.py` (`arrival_minutes`) | Linear distance formula measured from 2025 trips (`D27`): `2.64 + 1.44 * km` (priority 3) and `5.96 + 2.30 * km` (priority 2) |
| City coverage & future-incident cost | **Code** | `coverage.py` (`measure_coverage`, `coverage_impact`) | 10-min threshold across 41 neighborhoods weighted by 2025 demand and `53%/47%` priority mix; scales expected delay by `23.5` incidents over 70 min (`D3`, `D19`) |
| Ranking up to 3 options | **Code** | `ranking.py` (`rank_options`) | Minimizes `eta_minutes + minutes_lost` over **all** eligible free units (not only those the model queried), subject to `accepted_delay` (`D32`) |
| Explaining results to the dispatcher | **Model** | Final assistant prose | Translates deterministic metrics and quotes `protocol_rule` in the dispatcher's language (`D22`) |
| Dispatch approval | **Human dispatcher** | Streamlit **Confirm / Cancel** buttons | Final safety gate (`D4`) |

---

## 5. State, Data, and Configuration

### Conversation and Fleet State

- `Conversation` (`agent.py`) holds `messages`, `state: ConversationState`, `pending: PendingDispatch | None`, and a random `id = uuid4().hex`. It lives in `st.session_state` for the duration of a browser session and is not persisted (`D14`).
- `ConversationState` (`tools.py`) stores immutable values (`IncidentDraft`, `Place`, `Fleet`, tuples of `unavailable` IDs, `options`, and `sent` dispatches) and replaces fields rather than mutating them in place, allowing `_save()` in `agent.py` to snapshot state with a shallow `dataclasses.replace()`.
- `start_fleet(seed=2025)` (`simulation.py`) initializes a reproducible typical afternoon fleet (`15:00` medians from 2025: 39 on duty — 26 `MEDIC`, 10 `PRIVATE`, 3 `BLS` — with 13 free — 9 `MEDIC`, 3 `PRIVATE`, 1 `BLS` — placed on random street corners weighted by neighborhood incident volume, `D30`).

### Offline ETL vs. Committed Runtime Files

Runtime execution never calls DataSF (`D14`). Heavy 2025 Parquet snapshots (`sf_ems_2025_raw.parquet`, `responses_2025.parquet`, `incidents_2025.parquet`) are built offline via `uv run python -m secondsmatter.data 2025` and kept out of Git. Only four compact files under `data/` are committed (`D23`, `D24`, `D29`):

- [`data/sf_fleet.csv`](../data/sf_fleet.csv) — 124 ambulance units with unit types and observed metrics.
- [`data/sf_zones.csv`](../data/sf_zones.csv) — 41 San Francisco analysis neighborhoods (`D28`) with coordinates, ambulance-incident counts, and median response times.
- [`data/sf_places.csv`](../data/sf_places.csv) — 17,674 corners, street address stretches, landmarks/parks, and neighborhoods rebuilt via `uv run python -m secondsmatter.places`.
- [`data/protocol.md`](../data/protocol.md) — 8 synthetic rules (`Rule 1`–`Rule 8`) validated strictly at load time by `protocol.py`.

### Configuration and Deployment

- `config.py` loads `.env` via `load_dotenv()` (without overriding platform environment variables / Streamlit Secrets), pins `LLM_MODEL = "claude-haiku-5-5"` on a single line (`D5`), and exposes boolean credential flags without storing secret values.
- `streamlit_app.py` inserts `src/` at index `0` of `sys.path` to prevent Streamlit Community Cloud from running an updated UI against a stale cached wheel of `secondsmatter` (`D13`).

---

## 6. Observability and Error Handling

### Tracing (`tracing.py`, `D10`)

- Enabled only when both `LANGFUSE_PUBLIC_KEY` and `LANGFUSE_SECRET_KEY` are set; otherwise instantiates `Langfuse(..., tracing_enabled=False)`.
- `anthropic.Anthropic(open_telemetry=False)` disables the SDK's built-in spans so each request is not double-counted.
- Each `run_turn()` and `resolve_pending()` opens one root `agent` trace tagged with `session_id=conversation.id`. Inside it, each `llm.send()` is a `generation` span (recording model, input/output tokens, `stop_reason`) and each `_answer()` is a `tool` span (`call_id`, `tool_error` / `declined` status, or the exception type if the tool broke).
- `TRACE_CONTENT` defaults to `false` (used in production) so prompts, tool inputs/outputs, and replies are omitted; exceptions record `type(error).__name__` rather than error messages that might echo user text.

### Error Handling (`D11`)

- **Tool failures:** Returned as `{"status": "error", "error": ...}` (and `is_error: true` in the `tool_result` block) so the model can recover or ask the dispatcher.
- **Transient API errors:** Handled by the Anthropic SDK's built-in 2 retries; persistent `AuthenticationError`, `APIConnectionError`, or `APIStatusError` are wrapped into `ModelError` in `llm.py` and trigger turn rollback in `agent.py`.
- **Loop guard:** `MAX_ROUNDS = 8` caps API spend per turn.

---

## 7. Key Architectural Trade-offs

| Choice | Alternative not taken | Reason & reversibility |
|---|---|---|
| Single Streamlit process (`D12`, `D13`) | Separate FastAPI backend + thin frontend | Faster delivery and zero extra hosting/protocol complexity; strict layer isolation keeps a backend split straightforward later |
| In-memory session state (`D14`) | Persistent database (SQLite / Postgres) | Prototype scenarios are self-contained demonstrations and hold no personal data; nothing needs to survive a browser refresh |
| `claude-haiku-5-5` with `EFFORT = "low"` (`D5`) | Larger frontier model or local open-weights model | Keeps development/test runs affordable while retaining strict tool schemas; swappable in one line (`LLM_MODEL` in `config.py`) |
| `tool_choice: auto` (`D7`) | Forced first tool call or hard-coded state machine | Meets the conversational-agent requirement and remains compatible with models that disallow forced tool calls with thinking |
| Deterministic Python ranking (`D32`) | Letting the model rank or select units | Prevents arithmetic/copy errors and ensures all eligible units—not just those the model inspected—are fairly compared |
| Linear straight-line ETA (`D27`) | External routing/maps API | Avoids live runtime external dependencies (`D14`) and fits inside a single `arrival_minutes()` function for easy replacement |
| Local `sf_places.csv` lookup (`D29`) | Live geocoder or model memory | Avoids external API rate limits and prevents hallucinated neighborhoods |
| Map opened by a button (`D34`) | Map always on the page, or a form with buttons | Keeps the conversation as the way in; only the streets behind the map come from an outside service, and the map works without them |
| Synthetic `data/protocol.md` (`D24`) | External EMS protocol | Priority codes `2` and `3` in DataSF are unconfirmed; writing and labelling synthetic rules avoids misrepresenting a real agency |
