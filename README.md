# SecondsMatter

AI-powered decision-support prototype for emergency resource planning and dispatch.
NOVA IMS BSc Data Science Capstone Project, 2026/2027.

> **Academic simulation only.** SecondsMatter is a research prototype, not a real
> emergency dispatch system. It does not send dispatch instructions or assess clinical
> priority, and its fleet availability is simulated. Users interact with an AI system.

**Status:** early development. The data layer, the model access, the incident and location tools, the agent loop, tracing and the chat work with the real model; the chat opens only with a password, and the assistant compares and ranks the ambulances of a simulated fleet. A person confirms every simulated dispatch on the page.

**Public URL:** https://secondsmatter.streamlit.app/

## Setup from a fresh clone

Requirements: [uv](https://docs.astral.sh/uv/). It installs Python 3.12 automatically if it is missing.

```bash
git clone https://github.com/pedromariaanf-a11y/Projeto-de-curso.git
cd Projeto-de-curso
uv sync
cp .env.example .env   # then fill in ANTHROPIC_API_KEY and APP_PASSWORD (any password you choose)
```

**About the environment.** `uv sync` creates `.venv/`, a private Python 3.12 with the exact
library versions from `uv.lock`, separate from any other Python on your computer. Run it again
after every `git pull`. `uv run <command>` runs a command inside `.venv`, so there is no need to
activate it; calling `python` or `pip` directly may use a different Python.

## Run

```bash
uv run streamlit run streamlit_app.py
```

## Test

```bash
uv run pytest
```

## Project layout

| Path | Purpose |
|---|---|
| `streamlit_app.py` | Interface only: renders the page and calls `src/secondsmatter/` |
| `.streamlit/config.toml` | The colours of the page |
| `src/secondsmatter/city_map.py` | Draws the map: places to click, ambulances, and where the city loses cover |
| `src/secondsmatter/config.py` | Settings from environment variables, including the model ID |
| `src/secondsmatter/prompts.py` | The system prompt and the sentences the page writes for the dispatcher: the only place prompt text lives |
| `src/secondsmatter/llm.py` | Model access: the only module that imports `anthropic` |
| `src/secondsmatter/schemas.py` | The schemas the model's tool inputs must match, the list of call types, and what the dispatcher is shown: the recommendations and the dispatch to confirm |
| `src/secondsmatter/tools.py` | The tools the model can ask for (see `docs/TOOLS.md`) |
| `src/secondsmatter/places.py` | Finds a real place and its neighborhood from what was said; also builds the list |
| `src/secondsmatter/eta.py` | How long an ambulance takes to reach a place: the only source of arrival times |
| `src/secondsmatter/simulation.py` | The simulated fleet: which ambulances are free, where they are, and sending one |
| `src/secondsmatter/coverage.py` | How well the free ambulances cover the city, before and after sending one |
| `src/secondsmatter/protocol.py` | Reads the rules in `data/protocol.md`: eligible ambulances, target times and the limits for an alternative |
| `src/secondsmatter/ranking.py` | Which ambulances to propose for an incident, and in which order |
| `src/secondsmatter/agent.py` | The agent loop: runs tool calls until the model answers, and stops for a person to confirm a dispatch |
| `src/secondsmatter/tracing.py` | Tracing: the only module that imports `langfuse` |
| `src/secondsmatter/data.py` | Downloads DataSF records and builds the incident, response, fleet and zone tables; measures the travel time |
| `tests/` | Automated tests, no API calls (run on CI for every push and pull request) |
| `docs/DEVELOPMENT_STATUS.md` | What is done, what is missing, next step |
| `docs/DECISIONS.md` | Every choice made, and why not the alternatives |
| `docs/DATA.md`, `docs/TOOLS.md`, `docs/COURSE.md` | Data notes, tool reference, course requirements |
| `docs/SecondsMatter_TechnicalProposal.pdf` | The proposal delivered on 6 Dec 2026; never edited |
| `notebooks/` | Exploratory analysis (reusable code moves to `src/`) |
| `docs/reference/` | The course guidelines and handbook |
| `pyproject.toml`, `uv.lock` | Dependencies pinned with uv (must stay at the root) |
| `.env.example` | Names of required environment variables, no values |
| `data/`, `.venv/` | Local only, never committed: datasets and the Python environment |

## Data

San Francisco Fire Department and EMS Dispatched Calls for Service
([DataSF `nuek-vuh3`](https://data.sf.gov/resource/nuek-vuh3.json)). Data files are kept
out of Git in `data/`, except `sf_places.csv`, the list of places the application searches,
and `sf_zones.csv`, one row per neighborhood (both described in `docs/DATA.md`).

Build the local data for one year (downloads once, a few minutes, then reuses the file):

```bash
uv run python -m secondsmatter.data 2025
```

This filters on `received_dttm` within the calendar year, requests a fixed list of 24 columns
(no street address), and writes to `data/`:

| File | Contents |
|---|---|
| `sf_ems_2025_raw.parquet` | The rows exactly as the API returned them (text) |
| `sf_ems_2025_info.json` | Source, filter, columns, extraction time, latest `data_as_of`, quality checks |
| `responses_2025.parquet` | One row per **unit sent**: times, unit type, durations in minutes |
| `incidents_2025.parquet` | One row per **incident** (demand): call type, location, units and ambulances sent |
| `sf_fleet.csv` | One row per **ambulance unit**: type, responses, share with advanced care, median durations (in Git) |
| `sf_zones.csv` | One row per **neighborhood**: centre, incidents with an ambulance, median minutes to the scene (in Git) |

Source rows are unit responses, so demand is counted in `incidents`, never in `responses`.
Times are local San Francisco time without a time zone. `is_ambulance` (unit types `MEDIC`,
`BLS`, `PRIVATE`) is a project assumption; `als_unit` is observed in the source. The dataset
is updated daily, so delete the raw file and rerun to get fresher data.

## Deployment

Deployed on Streamlit Community Cloud from the `main` branch, with `streamlit_app.py` as
the entrypoint and Python 3.12 (set under Advanced settings). Dependencies are installed
from `uv.lock`. Every push to `main` updates the page at once, but the modules in `src/` can stay
as they were until the app is rebooted (seen on 1 Jan 2027). After a merge that changes them, reboot it (Manage app ->
Reboot app), then open the public app and send one message: the tests cannot see a problem that
exists only on the server (D13). Secrets are set in the app's Secrets settings, using the names
in `.env.example`.

The chat asks for a password (`APP_PASSWORD`) before it opens, so the public URL cannot
spend the API budget; without the password set, the chat stays closed. The password is
given to evaluators with the submission, never in this repository. Locally, put the same
name in `.env`.

Secrets go at the top level, in quotes, with no `[section]` above them: only top-level
secrets reach the app as environment variables. After changing the API key, reboot the app
(Manage app -> Reboot app): the API client is built once per process and keeps the key it
started with.

## Tracing

Each message to the assistant is one trace in [Langfuse](https://langfuse.com) Cloud EU, with
a step for every model request and tool call: the model, the time, the tokens, any failure,
how the turn ended and a random conversation id. Tracing is on when `LANGFUSE_PUBLIC_KEY` and
`LANGFUSE_SECRET_KEY` are both set, and off otherwise; the application works either way.

What people write and what the model answers are recorded only with `TRACE_CONTENT=true`,
which we use on our own machines with made-up incidents. On the deployed app it is `false`
and `LANGFUSE_TRACING_ENVIRONMENT` is `production`. Langfuse's free plan shows the last 30
days of traces but does not delete older ones, so we delete the Langfuse project by hand
after the defence.

## Credits

`src/secondsmatter/tracing.py` and `tests/conftest.py` follow the pattern of the course's
[expense-agent](https://github.com/mb-cardoso/expense-agent) example (MIT).

The streets behind the map are © [OpenStreetMap](https://www.openstreetmap.org/copyright) contributors,
© [CARTO](https://carto.com/attributions).
