# Development Status

_Last updated: 2026-12-06. Update this file whenever a step is finished._

This file records what is done, what is open and what comes next. Course requirements are
in `docs/COURSE.md`; data notes are in `docs/DATA.md`; **every choice the team has made,
with the alternatives it beat, is in `docs/DECISIONS.md`** — that is the file to read
before the defence.

## Deadlines

| Milestone | Date | Status |
|---|---|---|
| Technical proposal (`SecondsMatter_TechnicalProposal.pdf`) | 6 Dec 2026, 23:59 | Revised 6 Dec: 15 pages, checked against the guidelines. Waiting on a read-through and the submission |
| Final submission (repo + Moodle zip) | 3 Jan 2027, 23:59 | In progress |

## Done

- **Packaging:** `uv` + Python 3.12, exact pins, `uv.lock` committed.
- **Config** (`src/secondsmatter/config.py`): the model ID is one line; the API key is checked for presence but never stored.
- **Interface** (`streamlit_app.py`): AI-interaction disclosure (EU AI Act Art. 50) and the "academic simulation only" warning. Chat input still disabled.
- **Deployed:** https://secondsmatter.streamlit.app/ — every push to `main` redeploys.
- **Data** (`src/secondsmatter/data.py`, `uv run python -m secondsmatter.data 2025`): downloads one year from DataSF `nuek-vuh3` and builds two local Parquet tables in `data/` (not in Git). 2025 snapshot: **369,089 responses** (one row per unit sent) and **183,325 incidents** (one row per emergency), matching the API's own counts. Of the responses, 124 distinct ambulance units; median 8.2 min dispatch-to-on-scene and 70.2 min busy. Provenance and quality go to `data/sf_ems_2025_info.json`.
- **Notebooks:** `ipykernel==7.4.0` in its own `notebooks` group, not in `dev`, so a plain `uv sync` (what the deployment runs) leaves the 22-package Jupyter stack out. `notebooks/01_explore_sf_ems_api.ipynb` asks for the kernel **SecondsMatter (uv)**, which points at `.venv`, so notebooks use the project's own package versions. The kernel is registered per machine, so each member runs these two commands once:
  ```
  uv sync --group notebooks
  uv run python -m ipykernel install --user --name secondsmatter --display-name "SecondsMatter (uv)"
  ```
- **Fleet table** (`make_fleet` in `data.py`, saved as `data/fleet_2025.parquet`): one row per ambulance unit with its type, responses, `als_share`, first/last seen and median durations, all measured from 2025. Nothing simulated yet; findings in `docs/DATA.md`.
- **Tests:** 4, passing with `uv run pytest`.
- **Technical proposal** (revised 6 Dec 2026): `docs/TECHNICAL_PROPOSAL.md` is the source, `docs/images/architecture.svg` the layer-and-request diagram, and `docs/SecondsMatter_TechnicalProposal.pdf` the file to submit (15 pages). The `.docx` is generated from the Markdown and Word exports the PDF, so the source is the only file to edit. The architecture of section 5 is designed, not built. Sections 7 and 8 are compared against the final delivery, so they are a commitment: read them before changing scope.

## Required components

| Component | Status |
|---|---|
| 1. AI integration (structured output) | Not started: no model SDK in the dependencies |
| 2. Conversational agent | Not started: chat input disabled |
| 3. Tools + `docs/TOOLS.md` | Not started |
| 4. Documents | Not started |
| 5. Layered architecture | Designed (proposal §5.1); config, data and interface are separate today |
| 6. Tracing | Not started: Langfuse account not created |
| Evaluation set (10–20 cases) | Decided: 12 cases, built 23–27 Dec (D15) |
| `docs/ARCHITECTURE.md` | Not started: 28–31 Dec |

## Known limitations

- Ambulance types (`MEDIC`, `BLS`, `PRIVATE`) are an **unverified assumption**; `als_unit` is the observed field.
- 1,326 of 369,089 responses (0.4%) have impossible negative durations, stored as empty. Quality findings are for 2025 only.
- The source has no fleet rosters, shifts or vehicle GPS, so unit availability and start positions are **inputs we set** at the start of a scenario, labelled as such wherever they are shown.
- No API key on the deployed app, so the sidebar says the key is not set. Expected until the agent exists.
- `LLM_MODEL` is `claude-haiku-5-5`, chosen on cost (D5). Whether the smallest model of its generation picks the right tools is **unmeasured** until the evaluation set exists; changing it is one line in `config.py`.
- Feedback on the Week 3 proposal was given in person at the end of a class, with nothing specific to change. Section 3 answers the two questions that proposal ended with, which is the form the feedback took.
- **Tracing settings, from the handbook and Week 10:** `LANGFUSE_TRACING_ENVIRONMENT` is `production` on the deployed app and `development` locally; `TRACE_CONTENT` is `false` in production and `true` locally, so deployed traces carry the steps, tokens and outcome but not the words (D10). The names go into `.env.example` when `tracing.py` is written.
- **Git from 6 Dec 2026: one branch per step, merged into `main` through a pull request a second member reads** (D17). `main` stays runnable, every push to it redeploys, and nothing is left on a branch at a deadline, because work outside the default branch is not part of a submission.
- `notebooks/01_explore_sf_ems_api.ipynb` is kept only as a record of the first exploration; its logic now lives in `data.py`. Opening it without the two commands above gives a missing-kernel warning.

## Open questions

Writing the technical proposal settled most of what used to be on this list — scope,
indicators, provider and model, tools, documents, tracing, failure handling, storage,
layers, frontend, evaluation set. Each is now an entry in `docs/DECISIONS.md` with the
alternatives it beat, which is also the answer to "why not X?" at the defence. **A
decision there is made, not tried**: it moves to "Done" here once it works in the code.

Four are genuinely still open. They have deadlines because an open decision stops being
harmless on the day the work needs it. Options and trade-offs are in `docs/DECISIONS.md`
(O1–O3) and in section 10.3 of the proposal.

| Open | Due | Blocks |
|---|---|---|
| O1 How the ETA is estimated | 10 Dec 2026 | The fleet simulation (11–14 Dec) |
| O3 Which summary tables are committed to Git | 14 Dec 2026 | Numbers on the deployed app |
| O2 Where the operational protocol document comes from | 19 Dec 2026 | The documents component (19–22 Dec) |
| O4 How much later an alternative may arrive (the ceiling of D19) | 19 Dec 2026 | What the protocol document has to say |

## Next step

**The vertical slice (7–10 Dec), before any feature is widened.** One model call through a
new `llm.py`, the system prompt and the first schema in `prompts.py` and `schemas.py`, one
real tool (`list_available_units`) over a stub fleet, `tracing.py`, the API key in
Streamlit Secrets, and **one complete trace of one request visible in Langfuse from the
deployed application**.

The order is deliberate and is argued in section 10.2 of the proposal: nothing of the AI
side exists yet, so the risk worth killing first is "the pieces do not connect", not "a
calculation is imprecise". The simulation, the real ETA and the coverage metrics come next
(11–18 Dec) and need O1 answered by 10 Dec.
