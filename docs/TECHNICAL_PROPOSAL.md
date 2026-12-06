# SecondsMatter: Technical Proposal

_Source for SecondsMatter_TechnicalProposal.pdf. The sections follow the order of the
Technical Proposal Guidelines._

---

## 1. Cover and contents

BSc in Data Science, Capstone Project 2026/2027, NOVA IMS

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
always the one that should be sent. Sending it can leave a neighbouring area with no unit
close by. The decision belongs to a dispatcher at an emergency communication centre, who
has seconds to make it and no tool that states the trade-off out loud.

SecondsMatter is a decision-support prototype for that moment. A dispatcher types what is
happening in plain language. A conversational agent turns the text into an incident, calls
our own functions to compare the ambulances that could be sent, and answers with two or
three ranked options. Each option carries the estimated arrival time, the coverage left
behind if that unit leaves, and the protocol rule that makes the unit eligible. The
dispatcher can then ask follow-up questions in free text, such as what changes if a unit
has just become unavailable, and the agent recomputes. Nothing changes until a person
confirms an option.

Every number on screen is produced by deterministic Python code over a fleet built from
one year of San Francisco dispatch data. The model reads the request, chooses which
function to call, and explains the result. It never computes a time, ranks a unit or
dispatches anything. SecondsMatter is an academic simulation: it issues no real dispatch
instructions, assesses no clinical priority, and says so in the interface.

**What works today.** The data layer is finished and tested: a reproducible extract of the
San Francisco Fire Department calls dataset for 2025, with 369,089 unit responses and
183,325 distinct incidents, plus a table of the 124 ambulance units with their measured
response counts and durations. The application is deployed, redeploys on every push, and
already carries the AI-interaction and simulation notices. The architecture in section 5
is designed and not yet built: there is no model call, no tool and no trace today. Section
8 is the plan that closes that gap by 3 January.

---

## 3. Since the Week 3 proposal

**Feedback.** The feedback on the Week 3 proposal reached us in person at the end of a
class and raised no change to the idea itself. The two questions that proposal ended with
are answered here, and both of them shaped the design.

- **Whether the course would cover spatial and map analysis, over parishes, operational
  zones or grids.** We build no map. The data brings its own area labels and they carry the coverage
  and arrival estimates, for the reason in the table below and in 7.3.
- **Whether a system whose decisions affect lives should stay strictly a recommendation,
  or whether some level of automated action would be acceptable.** It stays strictly a
  recommendation. One tool writes, the agent loop stops before it, and the dispatcher
  confirms. The application assesses no clinical priority and issues no dispatch instruction
  (5.5, 5.9).

Everything else that changed since Week 3 came from our own decisions, and the reasons are
below.

**What we kept.** The problem and the users. The two operational indicators, estimated
response time and coverage rate. The division of labour between our own code and the model.
The end-to-end interaction of the Week 3 proposal, which is now the demonstration in
section 5.4.

**What we changed, and why.**

| | Week 3 proposal | Now | Why |
|---|---|---|---|
| Data source | NYC EMS incident data, plus Portuguese health, municipal and weather data for Lisbon | San Francisco Fire Department calls data, 2025 | Comparing ambulances needs to know which unit was sent and how long it stayed busy. This source has one row per unit sent, with dispatch, on-scene and available timestamps and a unit identifier. Incident-level data cannot give us that, and it is updated daily, so our extracts stay reproducible. Incident-level INEM data is not public, so Lisbon stays as the motivation and as future work. |
| Scope | A planning mode with demand forecasting and relocation, plus a live dispatch mode | Dispatch and coverage only | Forecasting and relocation are each a model with its own error evaluation, and neither of them makes the dispatch recommendation better. They are in the left-out list of section 7.3 with their reasons. |
| Fleet availability | Read from the data | An input we set at the start of a scenario | The source has no rosters, shifts or vehicle positions. |
| Unit positions | A unit implicitly has a base | An input we set at the start of a scenario | We measured it: a unit's most common station area covers only 16% of its responses (median), so no home base can be derived. |
| Spatial analysis and the map | A map in the planning mode | No map, zones as labels | The San Francisco data brings its own area labels, and they are enough for coverage and arrival estimates. A map would add geocoding and routing without changing anything the application decides. |

**What is new since Week 3.** The architecture of section 5: the layers, the five tools,
the two structured-output schemas, the tracing provider, and the working data layer
described in section 7.1.

---

## 4. The problem and the solution

**The problem.** Emergency resources are limited and calls arrive in bursts. Sending the
nearest available ambulance is the obvious choice, and it has a cost nobody sees at the
time: the unit that leaves was also the closest one to a neighbouring area, and the next
call there will wait longer. The dispatcher cannot see that cost, has no time to work it
out, and afterwards cannot show why one unit was chosen over another.

**Who has it.** Dispatchers and coordination teams in emergency medical communication
centres. In this project they are represented by a single operator role.

**What exists today.** Computer-aided dispatch systems recommend by proximity, using
vehicle location where it exists. The research literature covers ambulance location and
relocation models and demand forecasting, and cities publish analytics dashboards, Lisbon
through projects such as LxAnalyticsHub. These either optimise offline, on a planning
horizon, or rank by distance online. The trade-off between speed now and coverage
afterwards is rarely put in front of the person deciding, in words, at the moment of the
decision.

**What ours does differently.** SecondsMatter states that trade-off for the incident at
hand. Each option carries the estimated arrival time, the coverage that remains if that
unit leaves, and the protocol rule that makes the unit eligible. It then takes questions in
free text and recomputes, keeping the context of the conversation. It recommends, and a
person decides.

**What a user can do.** Describe an incident in plain language. Receive two or three ranked
options with those three figures. Ask what changes if a unit becomes unavailable, if a
different unit type is sent, or if the incident is in another zone. Confirm one option and
see the fleet and the coverage figures update.

**What the AI does that ordinary code could not.** Three things. It turns free text into a
structured incident without putting the dispatcher through a form, and asks for what is
missing instead of guessing. It decides which computations a question needs, including a
question we did not anticipate, and chains several of them in one turn, which a fixed
workflow cannot do. And it explains the comparison in the dispatcher's own terms, quoting
the rule that justifies it. Every number the application states comes from our code.

---

## 5. Architecture

SecondsMatter is a single Python application. The sections below cover the layers, the path
of one request, the model calls and their structured output, the agent, the tools, the
document the application reads, where configuration and prompts live, and tracing.

### 5.1 The layers

| Layer | Module | Responsibility |
|---|---|---|
| Interface | streamlit_app.py | Renders the page, collects the message, shows the confirmation dialog. Builds no prompts and makes no decisions. |
| Conversation logic | agent.py | Owns the agent loop: sends the conversation to the model, runs the tools the model asks for, appends the results, repeats until the model answers. |
| Model access | llm.py | The only module that imports the anthropic SDK. Everything else talks to the model through it. |
| Tools | tools.py | The five functions the agent may call, with their schemas. |
| Domain | simulation.py, eta.py, coverage.py, protocol.py, data.py | Fleet state, travel-time estimate, coverage metrics, protocol lookup, and the data layer. Plain Python, no model and no interface, so it can be tested on its own. |
| Configuration, prompts, schemas | config.py, prompts.py, schemas.py | The model id, the system prompt, and the output schemas, each in its own module. |
| Observability | tracing.py | Starts one trace per user request and a span per model call and tool call. |

Of these, streamlit_app.py, config.py and data.py exist today. The rest is the work planned
in section 8.

One rule keeps the layers apart: a layer calls only the layer below it. The interface calls
the conversation logic, the conversation logic calls the tools, and the tools call the
domain, never the other way round and never skipping a layer. Two consequences matter.
Only llm.py talks to the model, so changing the model, or the provider, is a change in one
place. And the domain modules do not import the interface, so the arrival-time and coverage
calculations run in the tests without Streamlit and without an API key.

### 5.2 The path of one request

![Layers and the path of one request](images/architecture.svg)

**Figure 1. The layers of SecondsMatter and the path of one request. The numbers are the
steps listed below. Dashed borders mark the parts that serve every layer, grey boxes are
the services and files outside the application, and the dotted line is where the trace is
opened.**

1. The dispatcher writes what is happening, in plain language: "fall with loss of
   consciousness in Mission, now".
2. The interface passes the message unchanged to the conversation logic, which opens one
   trace for this request, tagged with the conversation id.
3. The conversation logic builds the request, with the system prompt, the conversation so
   far and the tool definitions, and sends it to the model through llm.py.
4. The model answers with a tool call: which function it wants, with arguments validated
   against that tool's schema.
5. The conversation logic runs that tool.
6. The tool computes on the fleet state and the local data. Nothing below this line calls
   the model.
7. The result goes back to the model, and steps 3 to 7 repeat: typically
   extract_incident, then list_available_units, then estimate_eta and coverage_impact for
   each candidate.
8. The conversation logic passes the two or three ranked options to the interface, each
   one a DispatchRecommendation.
9. The interface shows them to the dispatcher. Nothing has changed in the fleet state yet.
10. The dispatcher picks one and confirms. The interface tells the conversation logic, and
    only then does confirm_dispatch run: the unit is marked busy, the coverage figures are
    recomputed, and the trace is closed.

Steps 3 to 7 are several model calls inside what the dispatcher experiences as one answer.
That is the chaining the required components ask for, and the trace shows it.

### 5.3 Model calls and structured output

Two answers are consumed by our code, and both come back against a schema defined in
schemas.py. The first is an incident draft, produced from the dispatcher's free text:

| IncidentDraft | What it holds |
|---|---|
| call_type | The kind of call, named as the protocol names it |
| priority | The priority the call already carries when it reaches the dispatcher |
| zone | The area label where the incident is |
| reported_at | When the call came in |
| confidence | How sure the model is of the fields above |

When confidence is low or a field is missing, the agent asks the dispatcher instead of
guessing. Priority is the one field it may never infer: a priority is a clinical judgement,
made by the call-taker before the resource decision is taken, so the application receives
it and asks for it when it is missing. The second answer is one recommendation per option
offered:

| DispatchRecommendation | What it holds |
|---|---|
| unit_id | The ambulance being offered |
| eta_minutes | Estimated minutes until it arrives |
| coverage_after | The coverage rate if this unit leaves |
| expected_response_after | The expected response time if this unit leaves |
| protocol_rule | The rule that makes this unit eligible |

Both are expressed as strict tool schemas, so the arguments the model sends are guaranteed
to validate. The prose the dispatcher reads is ordinary text. Only the fields the
application acts on are bound to a schema.

If validation fails anyway, the error goes back to the model as a tool result rather than
being raised, so the conversation continues and the model can correct itself. After one
failed correction the agent stops and tells the dispatcher, which is a visible outcome in
the trace.

We do not force the agent to call a particular tool. The choice comes from the system
prompt, the tool descriptions and the conversation, which is what the agent component asks
for.

### 5.4 The agent

The conversation drives the application. It can create the incident, change which
ambulances are considered, mark a unit as busy or free again, and recompute coverage. It
also uses what was said earlier: after a recommendation, "what if unit 54 is out of
service?" needs the incident and the candidate list from the previous turns.

One request that chains several calls, which we will use as the demonstration: "unit 61 has
just become unavailable, do you still recommend the same one?". The model calls
list_available_units again, which re-applies the protocol's eligibility rules to the
remaining fleet, and then estimate_eta and coverage_impact for each of the two new
candidates before it answers. One user message, five tool calls, one trace.

### 5.5 The tools

| Tool | Purpose | Writes | Asks first | On failure |
|---|---|---|---|---|
| extract_incident | Turn the dispatcher's text into an incident draft | No | No | Returns the missing fields so the agent can ask for them |
| list_available_units | The ambulances that are free and eligible for this call type, each with its type, position and the protocol rule that makes it eligible | No | No | Returns an empty list with a reason, never an exception |
| estimate_eta | Estimated minutes from a unit to the incident's zone | No | No | Returns an error result naming the unknown zone or unit |
| coverage_impact | Coverage rate and expected response time, before and after sending a unit | No | No | Returns an error result, and the option is still shown without the impact |
| confirm_dispatch | Marks the unit busy and recomputes coverage | Yes | Yes | Refuses and explains if the unit is already busy |

confirm_dispatch is the only tool that changes state. The agent loop stops before running
it and the interface asks the dispatcher to confirm, so the confirmation comes back through
the conversation logic and never reaches the tool directly. This is the central safety
property of the application. Calls that fail for a transient reason are retried twice, and
everything else returns a result the agent can act on. Each tool is documented in
docs/TOOLS.md with its parameters, return value and failure modes.

**How the options are ordered.** The fastest eligible unit is always offered. A slower one
is offered only when the minutes it costs this incident are outweighed by the minutes it
saves the next one: the cost is the extra time to arrive and the saving is the change in the
expected response time for the area, so both sides are in minutes and nothing has to be
weighted against anything of a different kind. Urgency then sets a ceiling on that exchange,
taken from the protocol: an alternative may arrive only so much later, and when even the
fastest unit misses the protocol's target time for that priority, no alternative is offered
at all, because the trade only makes sense while the service is still inside its own target.
The ordering is computed by our code and never by the model, and the answer shows both
numbers, so the dispatcher sees what a recommendation costs and what it buys. How large the
ceiling is, is open decision 4 in section 10.3: it is measured, not chosen by hand.

### 5.6 The document the application reads

The application reads an operational protocol: the rules that say which unit type serves
which call type, and the target response time for each priority, which is what the
ordering in 5.5 uses. protocol.py splits the
document into its numbered rules and finds the one that applies to the incident's call
type. It is read once into those rules and checked before the agent sees them, never sent
into the conversation, so it costs nothing per message. list_available_units calls it, so eligibility is decided by the document rather than
by our code, and every candidate carries the rule behind it. That rule is quoted in the
recommendation, so the dispatcher sees why a unit is eligible and not only that it is the
fastest.

Reading the document is a working part of the application, not an upload that sits unused:
without the protocol there is no eligibility. Which document we use is still open, and is
recorded in section 10.3.

### 5.7 Configuration, prompts and schemas

config.py reads the environment and holds the model id on a single line. It is already
written this way and it never stores the API key. prompts.py holds the system prompt,
including the instruction that the application never dispatches without confirmation and
never assesses clinical priority. schemas.py holds the two output schemas. No prompt text
and no model id appears anywhere else in the code.

Locally the credentials come from a .env file whose names are listed in .env.example. On
Streamlit Community Cloud they come from the app's Secrets. No secret is ever committed.

### 5.8 Tracing

Every user request produces one trace in Langfuse Cloud EU, from the deployed application
as well as from our own machines, with a span for each model call and each tool call. Each
trace carries the conversation id and an environment, production for the deployed
application and development for our own machines, so a demonstration is never read
together with a debugging session. Each span carries the model, the latency, the token
counts, the outcome and any error, including the failures the code handles, such as a
schema validation that was returned to the model and corrected.

Whether a trace carries the text of a message is a setting, TRACE_CONTENT, off in
production and on in development. The deployed application records everything above except
the words; on our own machines the prompt and the answer can be read, which is what makes a
wrong answer fixable. Traces are kept for 30 days, which covers the project and
its defence. When a failure makes us change a prompt, a schema or a tool
description, the trace id and the change are recorded together in
docs/DEVELOPMENT_STATUS.md, so the failure and what it caused can be shown side by side.

### 5.9 External services, personal data, and the AI disclosure

The application depends on three external services: the Anthropic API for the model,
Langfuse Cloud EU for traces, and Streamlit Community Cloud for the public address. A
fourth, the DataSF open-data API, is used only offline to build the local data files. The
running application never calls it, so a demonstration cannot fail because an external
dataset is unreachable.

The application processes no personal data. The incidents and the fleet state are inputs we
set, the interface asks the dispatcher not to type personal or patient information, and the
historical dataset contains no identifiable patient data. Because the address is public, that request is not on its own a
guarantee, which is the second reason the deployed application records no message text
(5.8): nothing written into it is kept once the session ends.

Users are told they are interacting with an AI system in the interface itself, above the
conversation, as Article 50 of the EU AI Act requires. A second notice states that
SecondsMatter is an academic simulation that does not send dispatch instructions and does
not assess clinical priority. Both notices are already in the deployed application.

---

## 6. Technical choices

Every choice below is inside the set the course teaches, so none of them needed prior
agreement.

### 6.1 Provider and model

We use Anthropic's claude-haiku-5-5 through the official Python SDK. We need two things
from the provider: answers our code can act on without parsing prose, and reliable choice
among several tools in one turn. Strict tool schemas give us the first, so a malformed
field is an error on the provider's side rather than a bug in our parsing.

Within that provider we chose the model on cost. claude-haiku-5-5 is the cheapest of the
current generation, which keeps a development cycle of several hundred test conversations
at a cost we can absorb without a budget. The course also offers Anthropic keys. If we are
given them, moving to a larger model for the demonstration is a one-line change, because
the model id lives on one line in config.py.

Trade-offs. It is a paid API, it needs a key, and it is subject to rate limits, so the
application has to behave when a call fails (section 5.5). A smaller model also chooses
among tools less reliably than a larger one, and the evaluation set is how we measure that
and what decides whether the model has to change. We considered a local open-weights model
and left it out: tool-calling reliability and the hardware we have make it the larger
risk.

### 6.2 Interface and deployment

We use Streamlit, deployed on Streamlit Community Cloud, redeployed on every push to the
default branch, with the API key held in the platform's Secrets. It gives a public URL at
no cost and no infrastructure to maintain, and it is what we already had working.

We did consider separating the interface from the logic into a backend of its own, with a
thin client on top. It is the stronger engineering answer, and we chose to keep what was
already built and working. What we lose is one process, no HTTP interface for other
clients, and state that lives only in the user's session. The layer rule of section 5.1
keeps that from becoming structural, so the split remains possible later.

### 6.3 Storage and state

We keep the history in local Parquet files and the scenario in memory. The historical
extract is built offline and is never read at request time from an external service. The
fleet state lives in the conversation's session and is lost when the page is reloaded,
which is correct for a prototype whose sessions are demonstrations: nothing in our scope
needs to survive a restart. The application writes no records of its own, so there is nothing a
restart could lose and no hosted database to run.

One consequence has to be handled. The data folder is not in Git, so the deployed
application has no numbers to read. A small set of summary tables has to be committed, and
which ones is open decision 3 in section 10.3.

### 6.4 Tracing

We use Langfuse Cloud EU. It is hosted, so the deployed application can send traces without
us running a collector. It has an EU region, which matters for a project written under
GDPR, and a free tier that fits a student project.

Trade-offs. It is a third external service and a second set of credentials, and we have not
used it before, which is why it is in the first step of the plan and not the last. We
considered a local OpenTelemetry collector with Arize Phoenix: it is free and private, but
it is not reachable from the deployed application, and the requirement is one trace per
request including in the deployed app.

### 6.5 Data source

We use the San Francisco Fire Department calls dataset, published by DataSF as nuek-vuh3,
extracted offline for 2025. The reasons are in section 3.

Trade-offs. San Francisco patterns do not transfer to Lisbon and we do not claim they do.
The rows are unit responses and not incidents, which we handle by deduplicating at incident
level when we measure demand. And the absence of rosters means the fleet state at the start
of a scenario is an input rather than a measurement. These are limits of the data, recorded
in docs/DATA.md, not of the method.

### 6.6 Environment and packaging

We use Python 3.12 with uv and a committed lockfile, which pins every dependency to an
exact version, so our four machines and the deployment install exactly the same ones. The Jupyter stack sits in its own dependency
group, so the deployment does not install packages it never uses. Trade-off: uv is newer
and less widely known than pip, so the README has to give the exact commands for a fresh
clone.

---

## 7. State and scope

### 7.1 What works today, with known issues

- Data layer (data.py): one command builds a reproducible local extract for a given year
  and writes two Parquet tables, responses and deduplicated incidents, plus a provenance
  file recording the source, the extraction date, the filters and the quality checks. For
  2025: 369,089 responses and 183,325 incidents, both matching the API's own counts.
- Fleet table (fleet_2025.parquet): one row per ambulance unit, 124 of them, with its
  candidate type, response count, ALS share, first and last appearance and median
  durations, all measured. Median 8.2 minutes from dispatch to on scene, and median 70.2
  minutes busy.
- Deployed application: https://secondsmatter.streamlit.app/, redeployed on every push,
  carrying the AI-interaction notice and the academic-simulation warning. The chat input is
  deliberately disabled until there is an agent behind it.
- Configuration (config.py): the model id on one line, and the API key checked for presence
  and never stored.
- Tests: four, passing, over the deterministic part of the data layer.

Known issues, all documented in docs/DATA.md:

- The ambulance types MEDIC, BLS and PRIVATE are a candidate classification and their
  eligibility is unverified. The field we observe is als_unit, and the care level belongs to
  the shift rather than to the vehicle: 53 of the 124 units switch between ALS and non-ALS.
- 1,326 of 369,089 responses (0.4%) have impossible negative durations and are stored
  empty. The quality findings are for 2025 only and have to be revalidated for any other
  period.
- The source has no rosters, shifts or vehicle positions, and no derivable home base, so
  availability and start positions are inputs we set. They are labelled as such wherever
  they are shown.
- The deployed application cannot read the data folder, which is not in Git, and has no API
  key, so it currently reports that the key is not set.
- No AI component exists yet: no model call, no tool, no document reading and no trace. This
  is the honest state on 6 December, and section 8 is the plan that closes it.

### 7.2 What will be done by 3 January, in priority order

1. A vertical slice: one model call through llm.py, one real tool, and one trace of the
   whole request visible in Langfuse from the deployed application, with the agent loop
   also tested against a scripted model so the whole suite keeps running with no key.
2. The fleet and the arrival estimate (simulation.py, eta.py), built from the measured 2025
   fleet, with tests.
3. The coverage indicators (coverage.py): coverage rate at a 10-minute threshold and
   expected response time, before and after sending a unit, with tests.
4. The five tools with their strict schemas, the confirmation step on the only tool that
   writes, and docs/TOOLS.md.
5. The protocol document: split into numbered rules, used to decide eligibility, and quoted
   in every recommendation.
6. The interface: the conversation, the ranked options, the confirmation dialog, error
   handling, and labels separating measured, estimated and assumed figures.
7. The deliverables: a README usable from a fresh clone, docs/ARCHITECTURE.md, the lockfile,
   .env.example, and a clean-clone test on a machine that has never run the project.
8. An evaluation set of 12 cases with expected outputs and a script that scores them.

Items 1 to 7 are our commitment. Item 8 is recommended by the Project Guidelines rather
than required, and it is the only item we would drop if we lose time. If we drop it, we
will say so in the final submission.

### 7.3 What we considered and left out, with the reason

| Left out | Reason |
|---|---|
| Demand forecasting by area and time | A model and an error evaluation of its own, and it does not make the dispatch recommendation better. |
| Relocation optimisation | It needs forecast demand to be worth anything, and an optimisation model on top of it. The same reason, one step further away. |
| Maps, geocoding and routing | Zones as labels are enough for coverage and arrival estimates. A map would be presentation, not capability. |
| A Lisbon dataset | Incident-level INEM data is not public. Any Lisbon figure would be assumption-driven, and showing it next to real San Francisco data invites the wrong conclusion. Lisbon stays as the motivation and the future work. |
| A separate backend with its own frontend | Section 6.2. The engineering is better, and we chose to keep what was already working. The layer rule keeps the split possible later. |
| User accounts and multi-user state | A single operator role is enough for the demonstration, and accounts would mean storing personal data we have no reason to hold. |
| A local open-weights model, or fine-tuning | Tool-calling reliability and hardware. Section 6.1. |
| A live data call at request time | A demonstration must not be able to fail because an external dataset is unreachable, so extracts are offline. |
| Clinical priority or triage | Outside the safety boundary of the project by design, not for lack of time. |

---

## 8. Plan to 3 January

Everything substantive lands by 31 December, and 1 to 3 January is margin and submission
only. Each step is built on a branch of its own and merged into the default branch once it
works and a second member has read it, so the default branch is runnable at every point in
this plan.

| Dates | What it delivers |
|---|---|
| 7-10 Dec | The vertical slice. llm.py with one model call; prompts.py and schemas.py with the system prompt and the incident draft; one tool (list_available_units) over a stub fleet; tracing.py; the API key in Streamlit Secrets; one complete trace of one request visible in Langfuse from the deployed application. Also due on 10 Dec: the arrival-estimate decision (10.3). |
| 11-14 Dec | simulation.py and eta.py with tests: the fleet built from fleet_2025.parquet, availability and start positions, zone labels, the arrival estimate, and the state changes a dispatch causes. Also due on 14 Dec: which summary tables we commit (10.3). |
| 15-18 Dec | coverage.py with tests: coverage rate at a 10-minute threshold and expected response time, before and after. The five tools complete, with strict schemas and documented failure behaviour, and docs/TOOLS.md. |
| 19-22 Dec | protocol.py: the document split into numbered rules, eligibility decided by the document inside list_available_units, and the rule quoted in each recommendation. Due on 19 Dec: which document we use, and the ceiling of 5.5 (10.3). |
| 23-27 Dec | The interface: the conversation, the ranked options, the confirmation dialog, error handling, and the measured, estimated and assumed labels. The 12-case evaluation set and its scoring script. |
| 28-31 Dec | The README written from a fresh clone and verified by a member who has not set the project up before; docs/ARCHITECTURE.md; the clean-clone test; a full rehearsal of the pitch and the live demo. |
| 1-3 Jan | Margin for what slipped, then the submission: every branch merged into the default branch, mb-cardoso confirmed as a collaborator, and the same code on Moodle as SecondsMatter_FinalProject.zip. No new features. |

How we plan: one small step at a time, reviewed before the next one starts.
docs/DEVELOPMENT_STATUS.md is our shared log of what is done, what is open and what is
next, updated at the end of every step. If a step overruns, the next one absorbs it, and
the evaluation set is the first thing to go, not the documentation and not the tests.

---

## 9. Team

The roles follow the Week 3 proposal, adjusted to the narrower scope: forecasting and
relocation are no longer in it, and the fleet and coverage work took their place.

| Member | Owns | Also |
|---|---|---|
| Lucas Baptista Christol | The data layer and the fleet: data.py, simulation.py, the extracts and their provenance, docs/DATA.md | The quality checks and the tests on the fleet |
| Miguel Gomes | The operational calculations: eta.py, coverage.py, the two indicators and their tests | The 12-case evaluation set and its script |
| Lucas Casimiro | Integration and coordination: agent.py, llm.py, tools.py, tracing.py, deployment and secrets | Team representative: submits on Moodle, keeps docs/DEVELOPMENT_STATUS.md current |
| Pedro Neto Ferreira | The interface and the behaviour of the conversation: streamlit_app.py, prompts.py, protocol.py and the document reading | The README, docs/ARCHITECTURE.md, docs/TOOLS.md |

How we organise the work: one task, one issue, one branch, one pull request. Each step is
written down as an issue, built on a branch opened from the default branch, and merged back
through a pull request that closes it. Each module has one owner, and
the pull request is where a second member reads the change before it goes in, because at
the defence any of us can be asked about any part of the code, including the parts written
with AI assistance. The default branch therefore stays runnable and deployable, and it is
also what counts for a deadline: nothing is left waiting on a branch of its own.
docs/DEVELOPMENT_STATUS.md carries the state of play between sessions.

---

## 10. Risks and open decisions

### 10.1 What has gone wrong so far, and what we did

- We counted rows as demand. The rows are unit responses and not incidents, so demand
  measured from rows is overcounted by a factor of two. We now deduplicate at incident
  level for demand and keep the response table for resource analysis, and the trap is
  written at the top of docs/DATA.md.
- We assumed units have home bases. We measured that they do not, so start positions became
  an explicit input instead of a derived fact.
- We assumed the vehicle carries the care level. It belongs to the shift, so the fleet table
  stores an observed ALS share instead of a fixed capability, and the ambulance types remain
  a labelled assumption.
- We kept dirty durations. Impossible negative durations are now stored empty rather than
  silently kept, and the quality findings are scoped to the period we measured.
- We wrote future decisions down as if they were settled. Choices we had never tried were
  sitting in the project's instruction file. They moved to docs/DECISIONS.md as open
  questions, and we record a decision as made only once it works.
- We designed around forcing the model's first tool call. Several current models reject a
  forced tool choice, and forcing it would weaken the agent requirement anyway. The system
  prompt and the tool descriptions do that work instead.

### 10.2 What could go wrong before 3 January

| Risk | What we will do |
|---|---|
| No AI component exists yet | The first step is a vertical slice: one model call, one tool and one trace working end to end from the deployed application before any feature is widened. If that slice is not working by 10 December, we cut the scope of sections 7.2 and 8, not the quality. |
| We have never used tracing, and it is a required component | It is in the first step rather than the last. If we cannot produce a trace from the deployed application by 14 December, we switch to an OpenTelemetry exporter to a hosted Phoenix instance, keeping the same span structure. |
| The agent does not call the tools we expect, or loops | A hard cap on model calls per request, visible in the trace, and the evaluation set as the measurement. The tool descriptions are part of the design, not an afterthought. |
| API cost and rate limits | A demonstration is a handful of requests, and the evaluation set runs on demand, never in a pipeline. Transient failures are retried twice and then surfaced. |
| January exams | Everything substantive lands by 31 December, and 1 to 3 January is margin. |
| A member becomes unavailable | One owner per module, but docs/TOOLS.md, docs/ARCHITECTURE.md and docs/DEVELOPMENT_STATUS.md are kept current so another member can pick a module up, and every module is read by a second person. |
| The deployment behaves differently from a laptop | The key lives only in Streamlit Secrets, the lockfile makes the installed versions identical, and the clean-clone test on 28-31 December is run by someone who has never set the project up. An application with no traffic sleeps, so it is woken before the defence starts, not during it. |
| The prototype is mistaken for a real system | The notices are already in the interface, every figure is labelled measured, estimated or assumed, and nothing is dispatched without a human confirmation. |

### 10.3 Decisions still open, with their options

**1. How the arrival time is estimated, due 10 December.** It does not change any tool's
interface, which is why section 5 does not depend on it, but we cannot build the fleet
without it.

- Historical medians by zone pair, from the 2025 responses, with a city-wide fallback where
  a pair is unseen: defensible straight from the data, but silent on traffic and time of day.
- Straight-line distance at an assumed average speed: simple, but an assumption the data
  does not support, and San Francisco's geography punishes it.
- A routing service: realistic, and an external dependency at request time, which section
  6.5 argues against.

We prefer the first, with the fallback made visible in the result. It is a preference and
not yet a tested decision.

**2. Which operational protocol document we use, due 19 December.** The application reads
one, and the choice changes how we may describe the output. Whichever we choose has to give
both of the things the application needs from it: which unit type serves which call type,
and a target response time per priority.

- Written by us from the dataset's own call types and labelled as a protocol for an
  academic simulation: fully in our control, with no external authority behind it.
- Adapted from a published EMS protocol, cited: more credible, with the risk of
  misrepresenting a real agency's rules, which a simulation must not do.
- A public Portuguese document, which fits the Lisbon motivation but not the San Francisco
  data.

Whichever we choose, the document is labelled as used for an academic simulation, and the
application quotes it rather than paraphrasing it.

**3. Which summary tables we commit to Git, due 14 December.** The data folder is excluded
from Git, so the deployed application currently has nothing to read.

- Commit a small set of aggregates, the fleet table and a zone-level demand summary, as a
  documented exception to the no-data-in-Git rule: the deployed app then behaves like one
  of our machines.
- Build the extract at first run on the deployed app: it keeps Git clean and makes the
  demonstration depend on an external request, which sections 6.5 and 7.3 rule out.
- Commit a tiny synthetic fixture only: the smallest repository, but the demonstration
  then shows numbers that are not derived from real data.

We prefer the first, which is the remedy for this exact trap: a file the application only
reads is committed, outside the data folder, with the exception written down where the rule
is.

**4. How much later an alternative may arrive, due 19 December.** The ceiling of 5.5, and
the one number in the application that no published source gives us.

- Measure it: run the 2025 incidents at one, two and three minutes and keep the smallest
  ceiling that still produces an alternative often enough for the feature to exist. It needs
  the arrival estimate and the coverage figures, so it cannot be measured before them.
- Take it from a published standard. None that we know of states this trade-off, which is
  the gap section 4 says the project fills.
- Drop it and offer only the fastest unit. Safe, and the application stops doing the one
  thing it is for.

We prefer the first, because it is a measurement rather than a preference.
