# Development Status

_Last updated: 2026-12-24. Update this file whenever a step is finished._

This file records what is done, what is open and what comes next — the moving state only.
The fixed rules live elsewhere and are not repeated here: course requirements and deadlines
in `docs/COURSE.md`, data notes in `docs/DATA.md`, and **every choice the team has made,
with the alternatives it beat, in `docs/DECISIONS.md`** — that is the file to read before
the defence.

**One deadline is left: the final submission, 3 Jan 2027, 23:59.** The technical proposal
was delivered on 6 Dec 2026. Its terms, and the penalties for being late, are in
`docs/COURSE.md`.

## Done

- **Packaging:** `uv` + Python 3.12, exact pins, `uv.lock` committed.
- **Config** (`src/secondsmatter/config.py`): the model ID is one line; the API key is checked for presence but never stored.
- **Interface** (`streamlit_app.py`): AI-interaction disclosure (EU AI Act Art. 50) and the "academic simulation only" warning. The chat runs `run_turn()`; the conversation lives in `st.session_state`, with a separate list of what the screen shows; a panel beside it shows the current incident draft, with a missing priority highlighted; a failed turn is reported and can be sent again; "New conversation" starts over. The chat opens only with the password, and stays closed when the key or the password is not set (D26).
- **Deployed:** https://secondsmatter.streamlit.app/ — every push to `main` redeploys. The chat answers there behind the password (D26).
- **Data** (`src/secondsmatter/data.py`, `uv run python -m secondsmatter.data 2025`): downloads one year from DataSF `nuek-vuh3` and builds two local Parquet tables in `data/` (not in Git). 2025 snapshot: **369,089 responses** (one row per unit sent) and **183,325 incidents** (one row per emergency), matching the API's own counts. Of the responses, 124 distinct ambulance units; median 8.2 min dispatch-to-on-scene and 70.2 min busy. Provenance and quality go to `data/sf_ems_2025_info.json`.
- **Notebooks:** `ipykernel==7.4.0` in its own `notebooks` group, not in `dev`, so a plain `uv sync` (what the deployment runs) leaves the 22-package Jupyter stack out. `notebooks/01_explore_sf_ems_api.ipynb` asks for the kernel **SecondsMatter (uv)**, which points at `.venv`, so notebooks use the project's own package versions. The kernel is registered per machine, so each member runs these two commands once:
  ```
  uv sync --group notebooks
  uv run python -m ipykernel install --user --name secondsmatter --display-name "SecondsMatter (uv)"
  ```
- **Fleet table** (`make_fleet` in `data.py`, saved as `data/fleet_2025.parquet`): one row per ambulance unit with its type, responses, `als_share`, first/last seen and median durations, all measured from 2025. Nothing simulated yet; findings in `docs/DATA.md`.
- **Model access** (`src/secondsmatter/llm.py`, `src/secondsmatter/prompts.py`): the only module that imports `anthropic` (`anthropic==2.22.0`). `send(messages, tools)` returns the raw reply so callers check `stop_reason`, and turns SDK failures into `ModelError` (D21). Effort `low`; the system prompt carries the rules of D4, D18 and D22. Verified against the real API with `uv run python -m secondsmatter.llm`.
- **First tool** (`src/secondsmatter/schemas.py`, `src/secondsmatter/tools.py`, `docs/TOOLS.md`): `extract_incident`, a strict tool that records the `IncidentDraft` in the conversation state and flags a missing priority (D20). `TOOLS` and `run_tool()` offer and run the tools by name. Accepted by the real API on 18 Dec (strict schema included).
- **Agent loop** (`src/secondsmatter/agent.py`): `run_turn()` runs the tool calls until the model answers; the conversation only grows, a failed turn is undone together with its state, at most eight rounds (D21). Tested with a scripted fake model, and run end to end with the real model in the interface on 18 Dec.
- **Tracing** (`src/secondsmatter/tracing.py`, `langfuse==5.1.0`): one trace per message, with a step for each model request and tool call (D10). Checked 24 Dec with the real model and the real page, traces kept in memory: two model calls and one tool call under one root, each counted once. The first trace reached Langfuse the same day, from a local run, and then from the deployed app: labelled `production`, with the steps, tokens and outcome and none of the words (trace `25636eb8…`).
- **Location search** (`src/secondsmatter/places.py`, `find_location` in `tools.py`, `data/sf_places.csv`): the assistant searches the city's list of 17,674 places from what the caller said, records the match with its neighborhood, or asks (D28, D29). Measured 24 Dec with the real model on 90 messy descriptions: 87 right, 2 asked, 1 wrong; about 4 seconds per message. Those sentences were written by a model: the team should write its own (5 each) before the evaluation set. Checked on the deployed app on 24 Dec, after a failure there was found and fixed (D13): "24th, número 1300" made it ask street or avenue, and the answer was recorded with its neighborhood.
- **Arrival time** (`src/secondsmatter/eta.py`): `arrival_minutes(ambulance, place, priority)`, a fixed part plus minutes per km, measured for each priority by `data.py`. Typical error on months it never saw: 1.2 min for priority 3, 3.1 for priority 2 (D27). The assumption behind it is tested in `notebooks/02_travel_time_checks.ipynb`. The assistant does not use it yet.
- **Zone table** (`make_zones` in `data.py`, `data/sf_zones.csv`, in Git): 41 neighborhoods with their centre, 131,556 incidents with an ambulance, and the median minutes to the scene (D23).
- **Tests:** 41, passing with `uv run pytest`. None calls the API or sends a trace (`tests/conftest.py`). The four for tracing guard component 6 and the privacy setting of D10. Trimmed from 28 to 22 on 18 Dec: a test stays only if it guards core logic or a claim we defend (data tables, D18, D20, D21, D12); the password gate (D26) added one.
- **Technical proposal: delivered 6 Dec 2026.** `docs/SecondsMatter_TechnicalProposal.pdf` (15 pages) is the submitted document and is never edited. Its Markdown source and the `.docx` build script were deleted on 7 Dec, once delivery made them dead weight, so the PDF is the only copy; `docs/images/architecture.svg` is the only copy of the layer-and-request diagram and will be embedded straight into `docs/ARCHITECTURE.md`, so there is no rendered PNG left to fall out of step with it. The architecture of §5 is designed, not built. **§7 (scope) and §8 (plan) are compared against the final delivery**, so they are a commitment: read them before changing scope.

## Required components

What each one has to be is defined in `docs/COURSE.md`; this table is only how far each
one has got.

| Component | Status |
|---|---|
| 1. AI integration (structured output) | Working: the `IncidentDraft` strict tool, tested, and filled by the real model in the interface |
| 2. Conversational agent | Working locally: multi-turn chat with the real model, a correction uses earlier context; the fleet tools it will chain are not built |
| 3. Tools + `docs/TOOLS.md` | Started: `find_location` and `extract_incident`, documented; the four fleet tools are next (D24, D27) |
| 4. Documents | Not started; the protocol's origin is decided (D24, written by the team) |
| 5. Layered architecture | Mostly built: config, prompts, schemas, model access, tools, agent and data are separate modules; only `llm.py` imports `anthropic` |
| 6. Tracing | Working, locally and on the deployed app. Left: the trace of a failure we found, and what we changed because of it |
| Evaluation set (10–20 cases) | Decided: 12 cases, built 23–27 Dec (D15) |
| `docs/ARCHITECTURE.md` | Not started: 28–31 Dec |

## Known limitations

- Ambulance types (`MEDIC`, `BLS`, `PRIVATE`) are an **unverified assumption**; `als_unit` is the observed field.
- 1,326 of 369,089 responses (0.4%) have impossible negative durations, stored as empty. Quality findings are for 2025 only.
- The source has no fleet rosters, shifts or vehicle GPS, so unit availability and start positions are **inputs we set** at the start of a scenario, labelled as such wherever they are shown.
- The password reaches the evaluators with the submission, never through Git (D26). There is no limit on attempts.
- `llm.py` builds the API client once per process, so after changing the key in the Secrets the app must be rebooted (Manage app -> Reboot app), or it keeps the old key.
- `LLM_MODEL` is `claude-haiku-5-5`, chosen on cost (D5). Whether the smallest model of its generation picks the right tools is **unmeasured** until the evaluation set exists; changing it is one line in `config.py`.
- Feedback on the Week 3 proposal was given in person at the end of a class, with nothing specific to change. Section 3 answers the two questions that proposal ended with, which is the form the feedback took.
- **Tracing settings, from the handbook and the Week 10 class:** `LANGFUSE_TRACING_ENVIRONMENT` is `production` on the deployed app and `development` locally; `TRACE_CONTENT` is `false` in production and `true` locally, so deployed traces carry the steps, tokens and outcome but not the words (D10).
- **Git from 6 Dec 2026: one branch per step, merged into `main` through a pull request; CI runs the tests on every one, and the author merges** (D17, changed 18 Dec). A change to docs or tests only goes straight to `main` once the tests pass locally; application code keeps its branch. `main` stays runnable, every push to it redeploys, and nothing is left on a branch at a deadline, because work outside the default branch is not part of a submission.
- `notebooks/01_explore_sf_ems_api.ipynb` is kept only as a record of the first exploration; its logic now lives in `data.py`. Opening it without the two commands above gives a missing-kernel warning.

## Open questions

Writing the technical proposal settled most of what used to be on this list — scope,
indicators, provider and model, tools, documents, tracing, failure handling, storage,
layers, frontend, evaluation set. Each is now an entry in `docs/DECISIONS.md` with the
alternatives it beat, which is also the answer to "why not X?" at the defence. **A
decision there is made, not tried**: it moves to "Done" here once it works in the code.

O1, the arrival time, was decided on 24 Dec: a formula measured from our own data (D27). O2, O3 and O4 were decided on 18 Dec and are now D23 (two summary
tables in Git), D24 (a protocol written by the team, labelled synthetic) and D25 (the
ceiling of D19 is 2 minutes, provisional until measured). None of them is built yet.

| Open | Due | Blocks |
|---|---|---|
| O5 How free words match the 30 call types | With the protocol | Eligibility (D9) |

## Next step

**The vertical slice, split into four steps (decided 18 Dec).** The original plan for
7–10 Dec did not start; the course API key arrived on 18 Dec.

- **A0 — done.** The key in a local `.env`, ignored by Git.
- **A1 — done.** One model call through `llm.py`, with `prompts.py`.
- **A2 — done.** `schemas.py` and `tools.py`: the `IncidentDraft` schema and the
  `extract_incident` strict tool (D20), with tests.
- **A3a — done.** `agent.py`: the loop, tested with a fake model (D21). D8 reworded,
  D22 (answer in the dispatcher's language) added to the prompt.
- **A3b — done (18 Dec).** The chat and the draft panel in `streamlit_app.py`. Checked by
  hand with the real model, all four as expected: an incident with a priority (tool called,
  draft shown); a correction in the same conversation (draft replaced, so the second turn
  with earlier thinking is accepted, D21); an incident in Portuguese without a priority
  (the assistant asks for it and answers in Portuguese, D18 and D22); the answer "Prioridade
  3" (draft completed). Found: the draft keeps the dispatcher's words, so a Portuguese
  call type ("Acidente de viação") does not match the dataset's 30 call types
  ("Traffic Collision"). The protocol's eligibility rules (D9, D24) read the call type, so
  that mapping is needed when the fleet tools are built.

- **Publication (D26) — built 18 Dec.** The password gate, checked locally: without
  `APP_PASSWORD` the chat is closed; a wrong password is rejected; the right one opens the
  chat; reloading the page asks again. **Live since 18 Dec:** the key and the password are
  in the deployed app's Secrets, and the public app answers behind the password.

- **Tracing (D10) — done 24 Dec**, four days behind the plan below.
  Found while checking it, locally and on the deployed app: after recording an incident the
  assistant offers to propose units, which no tool can do yet. Look again once the fleet tools exist.

- **Location search (D28, D29) — built 24 Dec.** An incident now has a neighborhood, which
  the arrival time needs. Every place has coordinates, so that the arrival time can use
  the exact position.

- **Arrival time and zone table (D27, D23) — built 24 Dec.** The function receives the ambulance
  and the place of the incident, so that a navigation service can replace the formula later.

**Next — the simulated fleet.** Which ambulances exist, where they start and which are free, and
the two coverage indicators (D3) computed from them. The fleet table still has to be put in Git
(D23).

**The plan to the deadline (agreed 18 Dec).** The slice proved that the pieces connect, the
risk §10.2 of the proposal put first; what is left is ordered so that each step has what it
reads.

| Days | Step | Why here |
|---|---|---|
| 18 Dec | Publication (D26): the key behind a password — **done** | The public demo works |
| 19–20 Dec | Tracing (`tracing.py`, Langfuse) | On before the fleet tools, so the failures found while building them are traced (component 6) |
| 20 Dec | Decide O1 (**done 24 Dec**, D27); the D23 tables | Everything the simulation reads |
| 21–24 Dec | Simulated fleet, fleet tools, protocol document (D24) and `protocol.py`, `DispatchRecommendation` | The core of the project, about four days |
| 25–27 Dec | Evaluation set, 12 cases (D15), and the measured ceiling (D25) | Needs the recommendations working |
| 28–31 Dec | `docs/ARCHITECTURE.md`, README, finishing | |
| 1–3 Jan | Buffer, fresh-clone check, zip, submission | Late days cost 2, 5 and 9 points |

Christmas falls inside the fleet block. If 24–25 Dec are not worked, the fleet moves to
21–26 Dec and the evaluation set shrinks first, as D15 already allows.

## Later, if time allows

Agreed 18 Dec: a defensible base first, and only then, if there is time, features that make
the agent richer. In this order:

1. A "what if" tool: applies a dispatch to a copy of the fleet and returns the coverage,
   without committing anything.
2. Read tools for questions about the fleet and the zones ("how many units are free in the
   south?").
3. Several incidents in one conversation, instead of one draft.
4. Releasing a unit back to the fleet, so coverage can recover during a demo.
5. A short list of well-known private places (a stadium, a hotel) for the location search.

Each new tool updates D8 and `docs/TOOLS.md`. Out of scope whatever the time: demand
forecasting and relocation (§7.3 of the proposal), and anything where the model ranks units
or judges severity (D4, D18).
