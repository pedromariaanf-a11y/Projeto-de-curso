# SecondsMatter — Technical Proposal

_Working source for `SecondsMatter_TechnicalProposal.pdf`. Sections follow the order of
`docs/reference/Technical_Proposal_Guidelines.pdf`._

---

## 1. Cover and contents

**SecondsMatter — Technical Proposal**

BSc in Data Science, Capstone Project 2026/2027 — NOVA IMS

Date: 6 December 2026

| Member | Student number |
|---|---|
| Lucas Baptista Christol | 20241827 |
| Miguel Gomes | 20241793 |
| Lucas Casimiro (team representative) | 20241796 |
| Pedro Neto Ferreira | 20241735 |

Deployed application: https://secondsmatter.streamlit.app/

**Contents**

1. Cover and contents
2. Summary
3. Since the Week 3 proposal
4. The problem and the solution
5. Architecture
6. Technical choices
7. State and scope
8. Plan to 3 January
9. Team
10. Risks and open decisions

---

## 2. Summary

When several urgent calls compete for a limited ambulance fleet, the nearest unit is not
always the one that should be sent: sending it can leave another part of the city without
a unit close by. The decision belongs to a dispatcher at an emergency communication
centre, who has seconds to make it and no tool that states the trade-off out loud.

SecondsMatter is a decision-support prototype for that moment. A dispatcher types what is
happening in plain language. A conversational agent turns the text into a simulated
incident, calls the team's own functions to compare the ambulances that could be sent, and
answers with two or three ranked options: for each one, the estimated arrival time, the
coverage left behind if that unit leaves, and the protocol rule that makes the unit
eligible. The dispatcher can then ask follow-up questions in free text — *"and if unit 61
has just become unavailable?"* — and the agent recomputes. Nothing changes until a person
confirms an option.

Every number shown is produced by deterministic Python code on a simulated fleet built
from one year of real San Francisco dispatch data. The model interprets the request,
chooses which functions to call, and explains the result; it never computes a time, ranks
a unit, decides eligibility, or dispatches anything. SecondsMatter is an academic
simulation: it issues no real dispatch instructions and assesses no clinical priority, and
it says so in the interface.

**What works today.** The data layer is finished and tested: a reproducible extract of the
DataSF dataset `nuek-vuh3` for 2025 — 369,089 unit responses and 183,325 distinct
incidents — plus a table of the 124 ambulance units with their observed response counts
and durations. The application is deployed and redeploys on every push, and already
carries the AI-interaction and simulation notices. The architecture in section 5 is
designed but not yet built: no model call, no tool and no trace exists today. Section 8 is
the plan that closes that gap by 3 January.

---

## 3. Since the Week 3 proposal

**Feedback.** No written feedback on the Week 3 proposal reached the team, so there are no
feedback points to answer one by one. The two questions we asked in it are answered below
with what we did in the absence of an answer. In the class of 13 November 2026 it was said
that a frontend other than Streamlit and a deployment route other than Streamlit Community
Cloud are valued; section 6.2 explains the choice we made and what it costs us.

**Our first question — will the course cover spatial and map analysis (parishes,
operational zones, geographic grids)?** With no answer in writing and no such material
taught so far, we removed every geographic dependency from the critical path. There is no
map, no geocoding and no routing. A zone is one of the dataset's own area labels, used as
a discrete label and not as geometry; which label we use is settled when the simulator is
built (11–14 December).

**Our second question — must the system stay strictly a recommendation tool, or is some
automated action acceptable?** We took the conservative reading. Exactly one tool changes
state, the interface asks the dispatcher to confirm before it runs, and the model never
assesses clinical priority. This is the property described in section 5.5, and it is not
negotiable in this prototype.

**What we kept.** The problem and the users; the two operational indicators (estimated
response time and coverage rate); the division of labour between our own code and the
model; and the end-to-end interaction of the Week 3 proposal, which is now the
demonstration in section 5.4.

**What we changed, and why.**

| | Week 3 proposal | Now | Why |
|---|---|---|---|
| Data source | NYC EMS incident data, plus INEM/SNS, municipal and IPMA data for Lisbon | San Francisco, DataSF `nuek-vuh3`, 2025 | A fleet simulation needs to know which unit was sent and for how long it was busy. `nuek-vuh3` gives one row per unit sent, with dispatch, on-scene and available timestamps and a unit identifier; incident-level data cannot provide that. It is also updated daily and extracts are reproducible. Incident-level INEM data is not public, so Lisbon stays as motivation and future work. |
| Scope | A planning mode (demand forecasting and relocation) and a live dispatch mode | Dispatch and coverage only | One month, four students, and none of the AI side built yet. Forecasting and relocation each need their own model and their own evaluation; attempting them would put the six required components at risk. Both are in the "left out" list of section 7.3, with the reason. |
| Fleet availability | Taken from the data | Simulated | The source has no rosters, shifts or vehicle GPS. |
| Unit positions | A unit implicitly has a base | Simulated start positions | Measured: a unit's most common station area covers only 16% of its responses (median), so no home base can be derived. |
| Interface | A map in planning mode | No map | See the first question above. |

**What is new since Week 3.** The architecture of section 5: the layers, the five tools,
the two structured-output schemas, the choice of tracing provider, and the working data
layer described in section 7.1.

---

## 4. The problem and the solution

**The problem.** Emergency resources are limited and demand arrives in bursts. Sending the
nearest available ambulance is a locally optimal rule with a cost that is invisible at the
moment of the decision: the unit that leaves was also the closest one to a neighbouring
area, and the next call there now waits longer. The dispatcher cannot see that cost, has
no time to compute it, and afterwards cannot show why one unit was chosen over another.

**Who has it.** Dispatchers and coordination teams in emergency medical communication
centres. In this project they are represented by a single operator role.

**What exists today.** Computer-aided dispatch systems recommend by proximity, using
vehicle location where it exists. The research literature covers ambulance location and
relocation models and demand forecasting, and cities publish analytics dashboards — Lisbon
through projects such as LxAnalyticsHub. These either optimise offline, on a planning
horizon, or rank by distance online. The trade-off between speed now and coverage
afterwards is rarely put in front of the person deciding, in words, at the second they
decide.

**What ours does differently.** SecondsMatter states the trade-off explicitly and in
language, for the incident at hand: each option carries the estimated arrival time, the
coverage that remains if that unit leaves, and the protocol rule that makes it eligible.
It then accepts counterfactual questions in free text and recomputes, keeping the context
of the conversation. It recommends; a person decides.

**What a user can do.** Describe an incident in plain language; receive two or three ranked
options with the three figures above; ask what changes if a unit becomes unavailable, if a
different unit type is sent, or if the incident is in another zone; confirm one option and
see the simulated fleet and coverage update. The whole session is a simulation and is
labelled as one.

**What the AI does that ordinary code could not.** Three things. It turns free text into a
structured incident without forcing the dispatcher through a form, and asks for what is
missing instead of guessing. It decides which computations the question needs — including
a question the team did not anticipate — and chains several of them in one turn, which a
fixed workflow cannot do. And it explains the comparison in the dispatcher's own terms,
quoting the rule that justifies it. Everything the application asserts as a number —
arrival times, coverage, eligibility, rankings — comes from deterministic code, and the
model is never asked to produce one.

---

## 5. Architecture

SecondsMatter is a single Python application. A dispatcher types what is happening in
plain language; a conversational agent turns that into a simulated incident, calls the
team's own functions to compare the ambulances that could be sent, and explains the
trade-off between arrival time and the coverage left behind. Every number the operator
sees is produced by deterministic code. The model interprets, chooses which function to
call, and explains — it never computes a time, ranks a unit, or dispatches anything.

### 5.1 The layers

| Layer | Module | Responsibility |
|---|---|---|
| Interface | `streamlit_app.py` | Renders the page, collects the message, shows the confirmation dialog. Builds no prompts and makes no decisions. |
| Conversation logic | `agent.py` | Owns the agent loop: sends the conversation to the model, runs the tools the model asks for, appends the results, repeats until the model answers. |
| Model access | `llm.py` | The only module that imports the `anthropic` SDK. Everything else talks to the model through it. |
| Tools | `tools.py` | The five functions the agent may call, with their JSON schemas. |
| Domain | `simulation.py`, `eta.py`, `coverage.py`, `protocol.py`, `data.py` | Fleet state, travel-time estimate, coverage metrics, protocol lookup, and the existing data layer. Pure Python, no model, no Streamlit — testable on its own. |
| Configuration, prompts, schemas | `config.py`, `prompts.py`, `schemas.py` | The model id, the system prompt, and the output schemas, each in its own module. |
| Observability | `tracing.py` | Starts one trace per user request and a span per model and tool call. |

Of these, `streamlit_app.py`, `config.py` and `data.py` exist today; the rest are the work
planned in section 8.

The rule that keeps the layers apart: **a layer may only call the layer below it**. The
interface never imports `anthropic`, and the domain modules never import Streamlit. This
is what makes the model replaceable — `config.py` holds the model id on one line — and
what makes the dispatch logic testable without an API key.

### 5.2 The path of one request

![Layers and the path of one request](images/architecture.svg)

**Figure 1 — The layers of SecondsMatter and the path of one request. The numbers are the
steps below. Dashed borders mark the parts that serve every layer; grey boxes are outside
the application.**

1. The dispatcher writes what is happening, in plain language: *"queda com inconsciência
   na zona do Mission, agora"*.
2. The interface passes the message, unchanged, to the conversation logic, which opens one
   trace for this request, tagged with the conversation id.
3. The conversation logic builds the request — the system prompt from `prompts.py`, the
   conversation so far, the tool definitions — and sends it to the model through `llm.py`.
4. The model answers with a tool call: which function it wants, with arguments validated
   against that tool's schema.
5. The conversation logic runs that tool.
6. The tool computes on the simulated fleet state and the local snapshots. Nothing below
   this line calls the model.
7. The result is appended to the conversation and sent back to the model. **Steps 3 to 7
   repeat** — typically `extract_incident` first, then `list_available_units`, then
   `estimate_eta` and `coverage_impact` for each candidate.
8. The model answers with two or three ranked options, each a `DispatchRecommendation`:
   unit, estimated arrival, effect on coverage, and the protocol rule that makes the unit
   eligible.
9. The interface shows the options. Nothing has changed in the simulation yet.
10. The dispatcher picks one and confirms. Only then does `confirm_dispatch` run: the unit
    is marked busy, the coverage figures are recomputed, and the trace is closed with its
    outcome.

Steps 3 to 7 are several model calls inside what the dispatcher experiences as one
answer. That is the chaining the required components ask for, and the trace shows it.

### 5.3 Model calls and structured output

Two answers are consumed by code, and both come back against a schema defined in
`schemas.py`:

- **`IncidentDraft`** — `call_type`, `zone`, `reported_at`, `confidence`. Produced from
  the dispatcher's free text. When `confidence` is low or a field is missing, the agent
  asks the dispatcher instead of guessing.
- **`DispatchRecommendation`** — `unit_id`, `eta_minutes`, `coverage_after`,
  `expected_response_after`, `protocol_rule`. One per option offered.

Both are expressed as strict tool schemas (`strict: true`), so the arguments the model
sends are guaranteed to validate. The prose the dispatcher reads is ordinary text; only
the fields the application acts on are schema-bound.

If validation fails anyway, the error is returned to the model as a tool result rather
than raised, so the conversation continues and the model can correct itself. After one
failed correction the agent stops and tells the dispatcher, which is a visible outcome in
the trace.

The agent is never forced to call a particular tool: `tool_choice` stays on `auto`, and
the choice comes from the system prompt, the tool descriptions and the conversation —
which is what the required component asks of an agent. Several current Claude models
reject a forced `tool_choice` outright, so a design that depended on one would also not
survive a change of model.

### 5.4 The agent

The conversation drives the application. It can: create the simulated incident, change
which ambulances are considered, mark a unit as busy or free again, and recompute
coverage. It also uses what was said earlier — after a recommendation, *"e se a 54 estiver
avariada?"* needs the incident and the candidate list from the previous turns.

A request that chains several calls, used as the demonstration: *"a unidade 61 acabou de
ficar indisponível — ainda recomendas a mesma?"*. The model calls `list_available_units`
again — which re-applies the protocol's eligibility rules to the remaining fleet — and
then `estimate_eta` and `coverage_impact` for each of the two new candidates, before
answering. One user message, five tool calls, one trace.

### 5.5 The tools

| Tool | Purpose | Writes | Asks first | On failure |
|---|---|---|---|---|
| `extract_incident` | Turn the dispatcher's text into an `IncidentDraft` | No | — | Returns the missing fields so the agent can ask |
| `list_available_units` | The ambulances that are free **and** eligible for this call type, each with its type, position and the protocol rule that makes it eligible | No | — | Returns an empty list with a reason, never an exception |
| `estimate_eta` | Estimated minutes from a unit to the incident's zone | No | — | Returns an error result naming the unknown zone or unit |
| `coverage_impact` | Coverage rate and expected response time, before and after sending a unit | No | — | Returns an error result; the option is still shown, without the impact |
| `confirm_dispatch` | Marks the unit busy and recomputes coverage | **Yes** | **Yes** | Refuses and explains if the unit is already busy |

`confirm_dispatch` is the only tool that changes state, and the interface asks the
dispatcher to confirm before it runs. This is the application's central safety property:
SecondsMatter recommends, a person decides. Calls that fail for a transient reason are
retried twice; everything else returns a result the agent can act on. Each tool is
documented in `docs/TOOLS.md` with its parameters, return value and failure modes.

### 5.6 The documents the application reads

The application reads an operational protocol: the rules that say which unit type serves
which call type, and the target response time for each priority. `protocol.py` splits the
document into its numbered rules and finds the one that applies to the incident's call
type. `list_available_units` calls it, so eligibility is decided by the document rather
than by code, and every candidate carries the rule behind it; that rule is quoted in the
recommendation, so the dispatcher sees *why* a unit is eligible and not only that it is
the fastest.

This is a core feature rather than an upload that does nothing: without the protocol there
is no eligibility, and the explanations lose their justification.

The origin of the document is an open decision, recorded in section 10.

### 5.7 Configuration, prompts and schemas

`config.py` reads the environment and holds the model id on a single line; it is already
written this way, and it never stores the API key. `prompts.py` holds the system prompt,
including the instruction that the application never dispatches without confirmation and
never assesses clinical priority. `schemas.py` holds the two output schemas. No prompt
text and no model id appears anywhere else in the codebase.

Locally the credentials come from a `.env` file listed by name in `.env.example`; on
Streamlit Community Cloud they come from the app's Secrets. No secret is ever committed.

### 5.8 Tracing

Every user request produces one trace in **Langfuse Cloud EU**, from the deployed
application as well as from a developer's machine, with a span for each model call and
each tool call. Each trace carries the conversation id; each span carries the model, the
latency, the token counts, the outcome, and any error — including the failures the code
handles, such as a schema validation that was returned to the model and corrected.

The team records prompts and responses, because being able to open the trace of a wrong
answer and see what the model was actually asked is what makes a fix possible. No personal
data is processed, so there is nothing sensitive in them. Traces are kept for 30 days,
which covers the project and its defence.

### 5.9 External services, personal data, and the AI disclosure

The application depends on three external services: the **Anthropic API** (the model),
**Langfuse Cloud EU** (traces), and **Streamlit Community Cloud** (the public address). A
fourth, the **DataSF** open-data API, is used only offline to build the local snapshots —
the running application never calls it, so a demonstration cannot fail because an external
dataset is unreachable.

The application processes **no personal data**. The incidents are simulated, the fleet is
simulated, and the dispatcher is asked not to type personal or patient information. The
historical dataset contains no identifiable patient data.

Users are told they are interacting with an AI system in the interface itself, above the
conversation, as Article 50 of the EU AI Act requires, together with a second notice
stating that SecondsMatter is an academic simulation that does not send dispatch
instructions and does not assess clinical priority. Both notices are already in the
deployed application.

---

## 6. Technical choices

### 6.1 Provider and model

**Anthropic, `claude-haiku-5-5`, through the official Python SDK.** The application needs
two things from the provider: answers that code can act on without parsing prose, and
reliable choice among several tools in one turn. Strict tool schemas give the first, so a
malformed field is a provider-side error rather than a bug in our parsing.

The model within that provider was chosen on cost. `claude-haiku-5-5` is the smallest of
the current generation — $0.10 and $0.50 per million input and output tokens at the time
of writing, against $4 and $20 for the largest — which keeps a development cycle of
several hundred test conversations near one euro, an amount four students can absorb
without a budget. The course also offers Anthropic keys; if the team is given them, a
larger model for the demonstration is a one-line change, because the model identifier
lives on one line in `config.py`.

Trade-offs: it is a paid API, it requires a key, and it is subject to rate limits, so the
application must behave when a call fails (section 5.5) and the demonstration must not
depend on many calls. A smaller model also chooses among tools less reliably than a
larger one; the evaluation set is how we will measure whether the right tools are picked,
and it is the test that decides whether the model has to change. A local open-weights model was considered and left out:
tool-calling reliability and the hardware the team has make it the larger risk, not the
smaller one.

### 6.2 Interface and deployment

**Streamlit, deployed on Streamlit Community Cloud**, redeployed on every push to the
default branch, with the API key held in the platform's Secrets. It gives a public URL at
no cost and no infrastructure to maintain, and the team already has it working.

Trade-offs, stated plainly because the alternative was raised in class on 13 November
2026. A FastAPI backend with a thin Streamlit client, or with Dash or NiceGUI, would
separate the interface from the logic at the process level and would be a stronger
engineering answer. We left it out for this delivery: none of the AI side exists yet, the
team writes Python only, and December spent on plumbing is December not spent on the six
required components. What we lose: one process, no HTTP interface for other clients, and
state that lives only in the user's session. What protects us from that becoming
structural is the layer rule of section 5.1 — the interface builds no prompts and makes no
decisions, so the logic is not trapped in the UI and the backend split remains possible
later.

### 6.3 Storage and state

**Local Parquet snapshots for history; in-process memory for the simulation.** The
historical extract is a file built offline and never read at request time from an external
service. The simulated fleet state lives in the conversation's session and is lost when
the page is reloaded, which is correct for a prototype whose sessions are demonstrations.

SQLite was considered and left out: nothing in the scope needs to survive a restart, and a
schema would be weight without a use. One consequence has to be handled: `data/` is not in
Git, so the deployed application has no numbers to read. A small set of summary tables
must therefore be committed; which ones is open decision 3 in section 10.3.

### 6.4 Tracing

**Langfuse Cloud EU.** Hosted, so the deployed application can send traces without us
running a collector; an EU region, which matters for a project written under GDPR; and a
free tier that fits a four-person student project.

Trade-offs: a third external service and a second set of credentials, and the team has not
yet used it — which is why it is in the first step of the plan and not the last. A local
OpenTelemetry collector with Arize Phoenix was considered: it is free and private, but it
is not reachable from the deployed application, and the requirement is explicitly one
trace per request *including in the deployed app*.

### 6.5 Data source

**DataSF `nuek-vuh3`, extracted offline for 2025.** Reasons in section 3. Trade-offs: San
Francisco patterns do not transfer to Lisbon and we do not claim they do; the rows are unit
responses and not incidents, which is handled by deduplicating at incident level for
demand; and the absence of rosters forces the fleet to be simulated. These are limitations
of the data, recorded in `docs/DATA.md`, not of the method.

### 6.6 Environment and packaging

**Python 3.12 with `uv` and a committed lockfile.** The four machines and the deployment
install exactly the same versions, which removes a class of problem the team cannot afford
to debug in December. The Jupyter stack sits in its own dependency group, so the
deployment does not install 22 packages it never uses. Trade-off: `uv` is newer and less
widely known than `pip`, so the README must give the exact commands for a fresh clone.

---

## 7. State and scope

### 7.1 What works today, with known issues

- **Data layer** (`src/secondsmatter/data.py`): one command builds a reproducible local
  snapshot of `nuek-vuh3` for a given year and writes two Parquet tables — responses and
  deduplicated incidents — plus a provenance file recording the source, the extraction
  date, the filters and the quality checks. For 2025: 369,089 responses and 183,325
  incidents, both matching the API's own counts.
- **Fleet table** (`data/fleet_2025.parquet`): one row per ambulance unit — 124 of them —
  with its candidate type, response count, ALS share, first and last appearance and median
  durations, all measured. Median 8.2 minutes from dispatch to on scene; median 70.2
  minutes busy.
- **Deployed application**: https://secondsmatter.streamlit.app/, redeployed on every push,
  carrying the AI-interaction notice (EU AI Act, Article 50) and the academic-simulation
  warning. The chat input is deliberately disabled until there is an agent behind it.
- **Configuration** (`config.py`): the model identifier on one line; the API key is checked
  for presence and never stored.
- **Tests**: four, passing, over the deterministic part of the data layer.

Known issues, all documented in `docs/DATA.md`:

- The ambulance types `MEDIC`, `BLS` and `PRIVATE` are a **candidate** classification; their
  eligibility is unverified. The observed field is `als_unit`, and care level belongs to the
  shift rather than the vehicle — 53 of the 124 units switch between ALS and non-ALS.
- 1,326 of 369,089 responses (0.4%) have impossible negative durations and are stored empty.
  Quality findings are for 2025 only and must be revalidated for any other period.
- The source has no rosters, shifts or vehicle GPS, and no derivable home base, so
  availability and start positions are **simulated**. They are labelled as simulated
  wherever they are shown.
- The deployed application cannot read `data/`, which is not in Git, and has no API key, so
  it currently shows that the key is not set.
- **No AI component exists yet**: no model call, no tool, no document reading and no trace.
  This is the honest state on 6 December, and section 8 is the plan that closes it.

### 7.2 What will be done by 3 January, in priority order

1. **A vertical slice**: one model call through `llm.py`, one real tool, and one trace of
   the whole request visible in Langfuse from the deployed application.
2. **The simulated fleet and the ETA estimate** (`simulation.py`, `eta.py`), built from the
   measured 2025 fleet, with tests.
3. **The coverage indicators** (`coverage.py`): coverage rate at a 10-minute threshold and
   expected response time, before and after sending a unit, with tests.
4. **The five tools** with their strict schemas, the confirmation step on the only tool that
   writes, and `docs/TOOLS.md`.
5. **The protocol document**: split into numbered rules, used to decide eligibility, and
   quoted in every recommendation.
6. **The interface**: the conversation, the ranked options, the confirmation dialog, error
   handling, and labels separating observed, estimated and simulated figures.
7. **The deliverables**: `README.md` usable from a fresh clone, `docs/ARCHITECTURE.md`, the
   lockfile, `.env.example`, and a clean-clone test on a machine that has never run the
   project.
8. **An evaluation set of 12 cases** with expected outputs and a script that scores them.

Items 1 to 7 are the commitment. Item 8 is recommended by the Project Guidelines rather
than required, and it is the only item we would drop if we lose time; if it is dropped, the
reason will be stated in the final submission.

### 7.3 What we considered and left out, with the reason

| Left out | Reason |
|---|---|
| Demand forecasting by area and time | A model and an error evaluation of its own. It does not make the dispatch recommendation better within one month, and it would compete with the six required components for the same days. |
| Relocation optimisation | Needs forecast demand to be worth anything, and an optimisation model on top. Same reason, one step further away. |
| Maps, geocoding and routing | Our question about spatial analysis was not answered; zones as labels are enough for coverage and ETA. A map would be presentation, not capability. |
| A Lisbon dataset | Incident-level INEM data is not public. Any Lisbon figure would be assumption-driven, and presenting it next to real San Francisco data invites the wrong conclusion. Lisbon remains the motivation and the future work. |
| A separate backend (FastAPI) with Dash, NiceGUI or a hand-written frontend | Section 6.2. The engineering is better; the risk in December is worse. The layer rule keeps it possible later. |
| SQLite or any database | Nothing in scope needs to survive a restart. |
| User accounts and multi-user state | A single operator role is enough for the demonstration, and accounts would mean storing personal data we have no reason to hold. |
| A local open-weights model, or fine-tuning | Tool-calling reliability and hardware. Section 6.1. |
| A live data call at request time | A demonstration must not be able to fail because an external dataset is unreachable. Extracts are offline. |
| Clinical priority or triage | Outside the safety boundary of the project by design, not by lack of time. |

---

## 8. Plan to 3 January

Four people, four weeks, exams in January. Everything substantive lands by 31 December;
1–3 January is margin and submission only. Each step leaves the application runnable, and
each one is committed to the default branch as it is finished.

| Dates | What it delivers |
|---|---|
| **7–10 Dec** | The vertical slice. `llm.py` with one model call; `prompts.py` and `schemas.py` with the system prompt and `IncidentDraft`; one tool (`list_available_units`) over a stub fleet; `tracing.py`; the API key in Streamlit Secrets; one complete trace of one request visible in Langfuse **from the deployed application**. Also due on 10 Dec: the ETA decision (10.3). |
| **11–14 Dec** | `simulation.py` and `eta.py` with tests: the fleet built from `fleet_2025.parquet`, simulated availability and start positions, zone labels, the ETA estimate, and the state transitions a dispatch causes. Also due on 14 Dec: which summary tables are committed (10.3). |
| **15–18 Dec** | `coverage.py` with tests: coverage rate at a 10-minute threshold and expected response time, before and after. The five tools complete, with strict schemas and documented failure behaviour, and `docs/TOOLS.md`. |
| **19–22 Dec** | `protocol.py`: the protocol document split into numbered rules, eligibility decided by the document inside `list_available_units`, and the rule quoted in each recommendation. Due on 19 Dec: the origin of the document (10.3). |
| **23–27 Dec** | The interface: the conversation, the ranked options, the confirmation dialog, error handling, and the observed / estimated / simulated labels. The 12-case evaluation set and its scoring script. |
| **28–31 Dec** | `README.md` written from a fresh clone and verified by a member who has not set the project up before; `docs/ARCHITECTURE.md`; the clean-clone test; a full rehearsal of the pitch and the live demo. |
| **1–3 Jan** | Margin for what slipped, the Moodle zip, and the submission. No new features. |

**How we plan.** One small step at a time, reviewed before the next one starts.
`docs/DEVELOPMENT_STATUS.md` is the shared log: what is done, what is open, what is next,
updated at the end of every step. If a step overruns, the following step absorbs it and the
evaluation set (7.2, item 8) is the first thing to go — not the documentation and not the
tests.

---

## 9. Team

Roles follow the Week 3 proposal, adjusted to the narrowed scope: forecasting and
relocation are no longer in it, and the simulation and coverage work took their place.

| Member | Owns | Also |
|---|---|---|
| Lucas Baptista Christol | The data layer and the simulated fleet: `data.py`, `simulation.py`, the snapshots and their provenance, `docs/DATA.md` | The quality checks and the tests on the simulation |
| Miguel Gomes | The operational calculations: `eta.py`, `coverage.py`, the two indicators and their tests | The 12-case evaluation set and its script |
| Lucas Casimiro | Integration and coordination: `agent.py`, `llm.py`, `tools.py`, `tracing.py`, deployment and secrets | Team representative: submits on Moodle, keeps `docs/DEVELOPMENT_STATUS.md` current |
| Pedro Neto Ferreira | The interface and the conversation's behaviour: `streamlit_app.py`, `prompts.py`, `protocol.py` and the document reading | `README.md`, `docs/ARCHITECTURE.md`, `docs/TOOLS.md` |

**How we organise the work.** Small commits straight to the default branch — the team is
four people working on different modules, and long-lived branches would cost more than they
protect. Each module has one owner, and no step is considered finished until a second member
has read it: at the defence any member can be asked about any part of the code, including
the parts written with AI assistance, so reading another's module is part of the work and not
a courtesy. `docs/DEVELOPMENT_STATUS.md` carries the state of play between sessions, so
nobody has to reconstruct it from the commit history.

---

## 10. Risks and open decisions

### 10.1 What has gone wrong so far, and what we did

- **We counted rows as demand.** The dataset's rows are unit responses, not incidents:
  369,089 against 183,325 for 2025. Measuring demand from rows overcounts it by a factor of
  two. We now deduplicate at incident level for demand and keep the response table
  separately for resource analysis, and the trap is written at the top of `docs/DATA.md`.
- **We assumed units have home bases.** They do not, measurably: a unit's most common
  station area covers only 16% of its responses (median). Start positions became an explicit
  simulated input instead of a derived fact.
- **We assumed the vehicle carries the care level.** It does not — 53 of the 124 units switch
  between ALS and non-ALS, because the care level belongs to the shift. The fleet table stores
  an observed `als_share` instead of a fixed capability, and the ambulance types remain a
  labelled assumption.
- **Dirty durations.** 0.4% of responses have impossible negative durations. They are stored
  empty rather than silently kept, and the quality findings are scoped to the period they were
  measured in.
- **We wrote future decisions down as if they were settled.** Choices that had never been
  tried were sitting in the project's instruction file. They were moved to
  `docs/DEVELOPMENT_STATUS.md` as open questions, and a decision is only recorded as made once
  it works. The open ones are in 10.3.
- **We designed around forcing the model's first tool call.** Several current Claude
  models reject a forced `tool_choice`, so a design that relied on one would break the
  moment the model changed — and forcing the call would weaken the agent requirement in
  any case. The system prompt and the tool descriptions do that work instead, and the
  evaluation set is how we measure whether the right tools are actually chosen.

### 10.2 What could go wrong before 3 January

| Risk | What we will do |
|---|---|
| None of the AI side exists on 6 December, with four weeks left | The first step is a vertical slice (7–10 Dec): one model call, one tool and one trace working end to end from the deployed application before any feature is widened. If that slice is not working by 10 December, the scope of sections 7.2 and 8 is cut, not the quality. |
| Tracing has never been tried, and it is a required component | It is in the first step rather than the last. If a trace cannot be produced from the deployed application by 14 December, we switch to an OpenTelemetry exporter to a hosted Phoenix instance, keeping the same span structure. |
| The agent does not call the tools we expect, or loops | A hard cap on model calls per request, visible in the trace, and the 12-case evaluation set as the measurement. Tool descriptions are part of the design, not an afterthought. |
| API cost and rate limits | A demonstration is a handful of requests; the evaluation set is 12 cases run on demand, never in a pipeline. Transient failures (429, 5xx) are retried twice and then surfaced. |
| January exams | Everything substantive lands by 31 December; 1–3 January is margin. |
| A member becomes unavailable | One owner per module, but `docs/TOOLS.md`, `docs/ARCHITECTURE.md` and `docs/DEVELOPMENT_STATUS.md` are kept current precisely so another member can pick a module up, and every module is read by a second person. |
| The deployment behaves differently from a laptop | The key lives only in Streamlit Secrets, the lockfile makes the installed versions identical, and the clean-clone test on 28–31 December is run by someone who has never set the project up. |
| The simulation is mistaken for a real system | The AI-interaction and academic-simulation notices are already in the interface, every figure is labelled observed, estimated or simulated, and nothing is dispatched without a human confirmation. |

### 10.3 Decisions still open, with their options

**1. How the ETA is estimated — due 10 December.** It does not change any tool's interface,
which is why section 5 does not depend on it, but the simulation cannot be built without it.

- *Historical medians by zone pair*, taken from the 2025 responses, with a city-wide
  fallback where a pair is unseen. Defensible straight from the data and needs no external
  service; silent on traffic and time of day, and sparse for rare pairs.
- *Straight-line distance at an assumed average speed.* Simple and complete, but an
  assumption the data does not support, and San Francisco's geography punishes it.
- *A routing service.* Realistic and external — a dependency, a key and a rate limit at
  request time, which 6.5 argues against.

Our current preference is the first, with the fallback made visible in the result; it is a
preference and not yet a tested decision.

**2. The origin of the operational protocol document — due 19 December.** The application
reads one, and which one changes how the output may be described.

- *Written by the team* from the dataset's own call types, labelled as a synthetic protocol
  for a simulation. Fully in our control; no external authority behind it.
- *Adapted from a published EMS protocol*, cited. More credible; the risk of
  misrepresenting a real agency's rules, which a simulation must not do.
- *A public Portuguese triage or resource document*, which fits the Lisbon motivation but
  not the San Francisco data.

Whichever is chosen, the document is labelled as used for an academic simulation, and the
application quotes it rather than paraphrasing it.

**3. Which summary tables are committed to Git — due 14 December.** `data/` is excluded from
Git, so the deployed application currently has nothing to read.

- *Commit a small set of aggregates* (the fleet table and a zone-level demand summary, a few
  hundred kilobytes), as a documented exception to the no-data-in-Git rule. Simple, and the
  deployed app behaves like a developer's machine.
- *Build the snapshot at first run* on the deployed app. Keeps Git clean; makes the
  demonstration depend on an external request, which 6.5 and 7.3 rule out.
- *Commit a tiny synthetic fixture only.* Smallest repository; the deployed demonstration
  then shows numbers that are not derived from real data, which weakens the point of the
  project.

Our current preference is the first, with the exception written down where the rule is.
