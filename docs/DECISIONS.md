# Decisions

Every choice the team has made, why it was made, and **why not the alternatives**. At the
defence any member can be asked why the project is built this way and not another way;
this file is the answer, and the technical proposal is where each one is argued in public.

How to use it. One entry per decision. When a decision changes, edit its entry and say
what changed it — do not delete the old reasoning, because "we tried X and it failed" is a
better answer at the defence than "we chose Y". Decisions that are not yet made are at the
bottom, with their options and their deadline; the day one is made it moves up.

`§` references point to sections of `docs/SecondsMatter_TechnicalProposal.pdf`, the proposal
submitted on 6 December 2026. That PDF is the delivered document and is never edited: the
final submission is compared against its §7 (scope) and §8 (plan).

---

## Problem and scope

### D1 — The city and the dataset: San Francisco, DataSF `nuek-vuh3`

**Decided** before 13 Nov 2026 · working · §3, §6.5

**Why.** A fleet simulation has to know *which* unit was sent and *for how long it was
busy*. `nuek-vuh3` gives one row per unit sent, with dispatch, on-scene and available
timestamps and a unit identifier. It is updated daily and an extract is reproducible from
one command.

**Alternatives, and why not.**
- *NYC EMS incident dispatch data* (named in the Week 3 proposal) — incident-level only, so
  it cannot say how long a unit was occupied. The fleet simulation would have no basis.
- *Lisbon INEM/SNS data* — incident-level records are not public. Everything we could build
  would be assumption-driven, and placing it next to real data invites the wrong
  conclusion. Lisbon remains the motivation and the future work.

**What would change it.** Anonymised incident-level INEM data becoming available. It would
replace part of the simulated layer, not the method.

### D2 — Scope: dispatch and coverage only

**Decided** 4 Dec 2026 · §3, §7.2, §7.3

**Why.** Dispatch plus coverage is enough to exercise all six required components end to
end, and adding more puts them at risk.

**Alternatives, and why not.**
- *Demand forecasting by area and time* (Week 3 proposal) — a model and an error evaluation
  of its own. It does not make the dispatch recommendation better.
- *Relocation optimisation* (Week 3 proposal) — needs forecast demand to be worth anything,
  and an optimisation model on top of it. One step further away than forecasting.

**What would change it.** Nothing before 3 January. Both are named in §7.3 as deliberately
left out, so the final delivery is judged against the narrower promise.

### D3 — Two indicators: coverage rate at a 10-minute threshold, and expected response time

**Decided** 4 Dec 2026, extended 26 Dec · working (`coverage.py`, `coverage_impact`) · §5.5, §7.2

**Why.** The trade-off the project exists to show has two sides: how fast this call is
served, and what the next call loses. One number cannot carry both. Both are computed
before and after sending a unit, so the dispatcher sees the cost of the choice.

**Alternatives, and why not.**
- *Only the expected response time* — hides exactly the cost the project is about.
- *Only the coverage rate* — says nothing about the incident in front of the dispatcher.
- *A 90th-percentile response time* — closer to how real services are measured, but it needs
  a distribution per zone that our simulated fleet does not justify yet.

**Extended 26 Dec 2026, when it was built.**
- *The priority of future incidents is the mix of 2025:* of the 131,568 incidents that received an
  ambulance, 53% were priority 3 and 47% priority 2. The travel time depends on the priority, and
  nobody knows the next one. With only priority 3, coverage starts at 100% and hides the cost; with
  only priority 2 (84%) it is too pessimistic. The choice changes little: in 200 random fleets, the
  best unit for a priority 3 incident is the same in 95% of cases with the mix or with priority 3.
- *The neighborhood hit hardest is shown too*, beyond what the proposal promised, because the city
  average hides a local effect: sending `AM102` adds 0.5 min to the city and 9.5 to Sunset/Parkside.
- *With no unit free*, coverage is 0% and the time is unknown. We do not invent a number.

### D4 — The safety boundary: recommend only, a person confirms

**Decided** 4 Dec 2026 · working since 27 Dec, in tests and with the real model · §3, §4, §5.5

**Why.** The Week 3 proposal asked the instructor whether any automated action was
acceptable and received no written answer. With lives in the scenario, the conservative
reading is the only defensible one: exactly one tool changes state, the interface asks
before it runs, and the model never assesses clinical priority.

**Alternatives, and why not.**
- *Auto-dispatch of the top option in the demonstration* — more impressive for thirty
  seconds, indefensible for the rest of the defence, and outside the project's own safety
  boundary.

**How it is built (27 Dec 2026).** The model can only *ask* for `confirm_dispatch`. The loop stops
there, and the page shows the unit, its minutes and its cost, with Confirm and Cancel. `run_tool()`
refuses the tool without a confirmation too, so the property does not depend on the loop alone. One
confirmation sends one unit, and a dispatch that is not possible is refused without asking anyone.

- *The model asks "are you sure?" in the chat* — the model would then decide what counts as a yes.
- *A "send" button on each option* — a second way to send, with its own checks to defend.

---

## The AI side

### D5 — Provider and model: Anthropic, `claude-haiku-5-5`

**Decided** 4 Dec 2026 · not yet tried · §6.1

**Why.** The provider gives strict tool schemas, so an answer the code acts on is validated
by the provider instead of parsed out of prose. The model inside that provider was chosen
on cost: `claude-haiku-5-5` is the cheapest of the current generation, which keeps a
development cycle of several hundred test conversations at a cost we can absorb without a
budget.

**Alternatives, and why not.**
- *A larger Claude model* — chooses among tools more reliably, and costs many times more
  per token. Reversible in one line (`LLM_MODEL` in `config.py`), so it is the decision we
  can afford to get wrong.
- *A local open-weights model* — no API cost and no key, but tool-calling reliability and
  the hardware we have make it the larger risk, not the smaller one.

**What would change it.** The evaluation set (D15). If the small model picks the wrong tools
in the 12 cases, the model changes — that is what the eval is for. Course-provided API keys
would also remove the cost argument.

### D6 — Structured output: two schemas, `IncidentDraft` and `DispatchRecommendation`

**Decided** 4 Dec 2026, changed 27 Dec · working · §5.3

**Why.** Exactly two answers are consumed by code, so exactly two are schema-bound. The
prose the dispatcher reads stays prose. Strict tool schemas mean a malformed field is the
provider's error, not a parsing bug of ours.

**Alternatives, and why not.**
- *Parsing JSON out of the model's prose* — the failure mode the required component exists to
  rule out.
- *One large schema for the whole answer* — forces the model to fill fields it has no reason
  to produce yet, and makes a partial answer impossible.

**Related.** A validation error is returned to the model as a tool result rather than raised,
so the conversation can correct itself; after one failed correction the agent stops and says
so. See D11.

**Changed 27 Dec 2026: our code fills `DispatchRecommendation`, not the model** (D32). The proposal
(§5.3) had the model send it back, which means copying five numbers it had just received. A schema
guarantees the shape of a number, not that it is the right one. The fields are the ones promised,
and what the model sends (`unit_ids`) is still schema-bound.

### D7 — The agent is never forced: `tool_choice` stays on `auto`

**Decided** 4 Dec 2026 · not yet tried · §5.3, §10.1

**Why.** The required component asks for an agent that *chooses* its tools. Forcing the first
call would weaken exactly that, and several current Claude models reject a forced
`tool_choice` outright, so a design that depended on one would not survive a change of model.
The system prompt and the tool descriptions do the steering instead.

**Alternatives, and why not.**
- *Forcing the first tool call* — above.
- *A fixed code-driven workflow* — explicitly does not count as a conversational agent.

### D8 — Five granular tools; only `confirm_dispatch` changes the simulated fleet, and it asks first

**Decided** 4 Dec 2026 · working since 27 Dec · §5.5

**Why.** Granular tools are what make a chained request visible: one dispatcher message
produces five tool calls in one trace. One writing tool is the whole safety property in a
single place, easy to audit and easy to defend.

**Alternatives, and why not.**
- *One large `recommend_units` tool* — the model would call it once and the agent requirement
  would be met on paper only; nothing to chain, nothing to see in the trace.
- *Several tools that write* — every one of them would need its own confirmation, and the
  safety property would be spread across the codebase instead of living in one function.

**Changed 18 Dec 2026: "writes" now says what it meant.** The entry said only
`confirm_dispatch` *writes*, and D20 then made `extract_incident` write the incident draft
into the conversation state. Both are true, so the wording had to change, not the design.
The safety property was always about acting on the simulated world: committing a unit is
the one effect that stands for a real dispatch, and it is the only one that asks a person
first. Recording what the dispatcher said acts on nothing, and asking a person to confirm
every address noted down would add a click per call and protect nothing.

**Changed 24 Dec 2026: six tools, not five.** `find_location` was added (D29). It reads the
list of places and remembers what it offered, and acts on nothing.

**27 Dec 2026: a unit out of service is a note, not a change of the fleet.** When the dispatcher says
"M515 is not available", `list_available_units` writes it in the conversation, and the calculations
leave that unit out. It is something the dispatcher said, like the incident, and sends nothing.

- *Making `extract_incident` return the draft and letting `agent.py` store it* — D8 would
  hold to the letter, and the tool would change no state at all, which is the argument D20
  rests on.
- *Having `extract_incident` ask for confirmation too* — the letter of the old rule, at the
  cost of a confirmation before any recommendation exists.

### D9 — The protocol document decides eligibility, on the main path

**Decided** 4 Dec 2026, extended 27 Dec · working (`protocol.py`, `list_available_units`) · §5.6

**Why.** The required component rejects "an upload control that does nothing". Here
`list_available_units` asks `protocol.py` which unit types serve this call type, so without
the document there is no eligibility at all, and every candidate carries the rule that
justifies it. The rule is quoted in the recommendation.

**Alternatives, and why not.**
- *Eligibility hard-coded in Python, the document only cited in answers* — simpler, and the
  document stops being load-bearing: remove it and the application still works, which is the
  definition of the feature not counting.
- *A separate `lookup_protocol_rule` tool* — a sixth tool the model might not call, which
  would make the citation optional. Folding it into `list_available_units` makes it certain.

**Extended 27 Dec 2026, when it was built.**
- *A rule depends on the call type and the priority.* 94% of the incidents that received an
  ambulance are `Medical Incident`, so the call type alone would hardly tell two of them apart. The
  priority is still stated by the dispatcher, never inferred (D18).
- *Our code reads the rules, not the model:* a rule must be the same every time. A sentence the code
  does not recognise, a missing rule, or two rules for one case stops it with an error. Skipping
  the rule in silence would apply another one in its place.

### D10 — Tracing: Langfuse Cloud EU, content off in production, deleted after the defence

**Decided** 4 Dec 2026 · working, locally and on the deployed app, since 24 Dec · §5.8, §6.4

**Why.** Hosted, so the deployed application can send traces with no collector to run; an EU
region, for a project written under GDPR; a free tier that fits a student project.

Two settings decide what a trace holds. `LANGFUSE_TRACING_ENVIRONMENT` is `production` on
the deployed application and `development` on our machines, so a demonstration is never read
together with a debugging session. `TRACE_CONTENT` is `false` in production and `true`
locally: the deployed application records the steps, the tool calls, the tokens, the timings
and the outcome, but not the words, while locally the prompt and the answer can be read,
which is the only way to fix a wrong answer. Debugging therefore happens where the content
is ours, and nothing is lost, because a failure seen in the deployment is reproduced locally.

**Alternatives, and why not.**
- *A local OpenTelemetry collector with Arize Phoenix* — free and private, but not reachable
  from the deployed application, and the requirement says *including in the deployed app*.
  Kept as the fallback if Langfuse is not working by 14 Dec.
- *Not recording prompts* — would satisfy the letter of the requirement and remove the ability
  to debug, which is the point of it. It is the right default for an application carrying real
  people's messages, which is why the condition above is written down rather than assumed.

**Changed 24 Dec 2026: "kept 30 days" was wrong.** This entry and §5.8 of the proposal said
traces are kept for 30 days. On Langfuse's free plan, 30 days is how far back we can *see*;
older traces are hidden, not deleted, and automatic deletion is a paid feature. So we delete
the Langfuse project by hand after the defence. The 30-day window still covers it only if the
defence is within 30 days of the traces we want to show; otherwise we record them again.

**How it is built (24 Dec 2026).** `tracing.py` is the only module that imports `langfuse`.
The turn is opened in `agent.py`, each model request in `llm.py`. Three points to defend:

- *Off without keys, and no words without an explicit `true`.* A forgotten setting on the
  deployed app records less, never more.
- *An error is recorded by its type, never its message.* Left alone, the SDK records the
  message, which can quote what the dispatcher wrote even with content off.
- *The `anthropic` SDK's own tracing is switched off*, or each request is counted twice.

The version is 5.1.0, the one the handbook pins, not the newest.

### D11 — Failures: transient ones retried twice, everything else returned to the agent

**Decided** 4 Dec 2026 · working, in tests, since 1 Jan · §5.5

**Why.** The required component says a tool failure must come back as a result the agent can
act on. A rate limit or a 5xx is worth retrying; a unit that does not exist is not — it is
information the agent should use to answer differently.

**1 Jan 2027: faults of our own.** A tool that breaks also returns an error, and what it had
changed is taken back, so a dispatch that fails never leaves a unit busy. A fault anywhere
else undoes the turn (D21). Both go to the app's log with their text, because a handled fault is
easy to miss; only people with write access to the repository can open it. A 429 can mean two
things, and the page says which: too many requests, so wait a minute, or the spending limit,
which no wait fixes.

**Alternatives, and why not.**
- *Raising exceptions* — kills the conversation and loses the context the dispatcher built.
- *Retrying everything* — turns a permanent error into a slow permanent error, and hides it
  from the trace.

---

## Architecture and delivery

### D12 — Seven layers in one process, and a layer may only call the layer below it

**Decided** 4 Dec 2026 · partly working · §5.1

**Why.** It is what makes the model replaceable in one line and the dispatch logic testable
without an API key. The interface builds no prompts and makes no decisions, so the logic is
never trapped in the UI.

**Alternatives, and why not.**
- *A FastAPI backend with a thin client* — separates the layers at the process level and is
  the stronger engineering answer; see D13 for why not now. The layer rule is what keeps it
  possible later without a rewrite.
- *Fewer layers* — the course requires interface, logic, provider access, tools, and
  configuration/prompts to be kept apart; collapsing any two of them fails the requirement.

### D13 — Interface and deployment: Streamlit on Streamlit Community Cloud

**Decided** before 13 Nov 2026, re-examined 4 Dec 2026 · working · §6.2

**Why.** A public URL at no cost, redeployed on every push, with a place to hold the API
key, and it is what we already had running. Time spent on plumbing is time not spent on the
six required components.

**Alternatives, and why not.** We re-examined the frontend and kept Streamlit anyway:
- *FastAPI backend + Streamlit as a thin HTTP client* — all Python, lowest risk of the
  alternatives, still a second process and a protocol to design and debug.
- *FastAPI + Dash or NiceGUI* — the same cost plus a framework nobody on the team knows.
- *A hand-written HTML/JS frontend* — the hardest for a Python-only team to defend line by
  line at the defence, which is itself a grading criterion.

**What we lose, and say so.** One process, no HTTP interface for other clients, state that
lives only in the user's session.

**A failure found and fixed (24 Dec 2026).** After the location search was merged, the public
app stopped with an error, although the tests passed and it worked on our machines. The page
was new and the modules of `src/` were old, also after a reboot. Our explanation: the platform
installs our package as a copy and refreshes it only when the dependencies change, which that
merge did not do. We cannot see inside the server, but running the new page against an old
copy gives exactly the same error at the same line. `streamlit_app.py` now puts the
repository's `src/` first, so the page and the modules always come from the same commit. With
that change the public app worked again the same day.
Raising the package version on every merge would also work, until somebody forgets.

**What would change it.** The six components finished early with time to spare. The layer
rule (D12) means the split would not be a rewrite.

### D14 — Storage: Parquet snapshots for history, in-process memory for the simulation

**Decided** 4 Dec 2026 · partly working · §6.3

**Why.** The historical extract is built offline and never fetched at request time, so a
demonstration cannot fail because an external dataset is unreachable. The fleet state
belongs to the conversation and is meant to disappear with it, and nothing in scope needs
to survive a restart.

**Alternatives, and why not.**
- *Calling DataSF at request time* — a live external dependency in the middle of a demo.

**Consequence.** `data/` is not in Git, so the deployed application has nothing to read.
D23 settles it: two small summary tables are committed.

### D15 — An evaluation set of 12 cases, built last

**Decided** 4 Dec 2026 · §7.2, §8

**Why.** The Project Guidelines recommend 10–20 cases rather than requiring them. It is also
the only way to answer "does the small model pick the right tools" with evidence instead of
an opinion (D5), which is why it is built even though it is optional — and why it is the
first thing dropped if the required components are at risk.

**Alternatives, and why not.**
- *No evaluation set* — leaves D5 undefendable.
- *Twenty cases* — more cost and more time for the same argument.

### D16 — Packaging: Python 3.12, `uv`, committed lockfile, notebooks in their own group

**Decided** before 13 Nov 2026 · working · §6.6

**Why.** Four machines and one deployment install exactly the same versions. The Jupyter
stack sits in its own group, so a plain `uv sync` — what the deployment runs — leaves 22
packages out.

**Alternatives, and why not.**
- *pip + `requirements.txt`* — no lockfile by default, so "it works on my machine" becomes a
  December problem.
- *conda* — heavier, and the deployment target expects a pip-style environment.

**Trade-off.** `uv` is newer and less widely known, so the README must give the exact commands
for a fresh clone.

### D17 — Git: one branch per step, merged into `main` through a pull request

**Decided** 6 Dec 2026 · working · §8, §9

**Why.** Only the default branch is graded, and how the team organises its work in the
repository is assessed in its own right. A branch per step keeps `main` runnable and
deployable at every moment, which matters because every push to it redeploys the
application (D13). It also gives the review we already require a place to happen: each
module has one owner, and the second member reads the change on the pull request instead of
after the fact. At the defence anyone can be asked about any line, including AI-written
ones, so the reading is not optional.

The cost is that nothing may be left waiting on a branch at a deadline, since work outside
the default branch is not part of a submission. Merging early and often is part of the
method, not a detail.

**Alternatives, and why not.**
- *Commits straight to `main`* — fewer steps per change, and it works while four people stay
  on four separate modules. It leaves the review informal and puts every unfinished change
  on the branch that is both graded and deployed.
- *A long-lived develop branch merged at the end* — one big merge before a deadline is the
  riskiest moment to have, and the deployed application would stop tracking what is
  finished.

**Changed 18 Dec 2026: review by a second member is no longer required; CI runs the tests.**
In practice one member writes most of the code, so "a second member reads every pull
request" described a review that was not happening. We keep a branch and a pull request per
step — `main` stays deployable and each pull request records what changed and why — and the
author merges. The independent check is now automatic: `.github/workflows/tests.yml` runs
`uv run pytest` on every pull request and every push to `main`, and a red run is not merged.
Teammates are still welcome to read a pull request, and should, because any of them can be
asked about any line at the defence; it is no longer a gate.

- *Keeping the mandatory second reader* — honest only if it happens. A rule written down and
  not followed is a worse answer at the defence than a smaller rule that is.
- *Dropping branches and committing to `main`* — saves little, and puts unfinished work on
  the branch that is graded and deployed.

**Changed 18 Dec 2026, later the same day: small changes go straight to `main`.** A change
that touches only documentation or tests, and no application code (`src/` or
`streamlit_app.py`), is committed to `main` directly once `uv run pytest` passes locally;
CI still runs on the push. A change to the application code keeps its branch and pull
request. A pull request for a reworded decision recorded nothing the commit message did
not, and cost a round trip each time.

- *A pull request for every change* — the rule above; ceremony without a check behind it
  for changes that cannot break the deployed application.
- *Straight to `main` for everything* — the application code is what redeploys and what
  can break the demonstration, so it keeps the branch.

### D18 — Priority is an input; the protocol's target time is a constraint, not a weight

**Decided** 6 Dec 2026 · not yet built · §5.3, §5.5

**Why.** Urgency has to reach the decision, or the recommendation is wrong exactly where it
matters most, but assessing it is outside the safety boundary. So it arrives as an input: in
a real centre the call-taker sets the priority with a triage protocol *before* the resource
decision, and our system lives after that point. The protocol document turns the priority
into a target response time; the target is a hard constraint on which units may be offered;
coverage only orders the units that already meet it. The system therefore changes behaviour
with urgency without anyone having assessed urgency.

**Alternatives, and why not.**
- *The model infers severity from the free text* — a clinical judgement, and the one thing
  §5.9 and the project's safety boundary say we do not do. It is also the field with the
  worst consequence if the model is wrong.
- *Ignore priority and order by time and coverage alone* — gives the wrong answer on urgent
  calls, which are the calls the system exists for.
- *A weighted score, for example 0.7 × time + 0.3 × coverage* — the obvious first idea and
  the worst of the three. It trades minutes against coverage continuously, so there is always
  some amount of coverage that outweighs arriving later at a life-threatening call, and
  choosing the weight is a clinical judgement wearing the costume of a parameter. A
  constraint cannot make that trade at all.

**What would change it.** A protocol document with no target times (O2), which would force
the targets to be ours and therefore an assumption to label as one. **That is now the case:**
D24 makes the protocol ours, so its target times are derived from the 2025 data and labelled
as our assumption. The design does not change; the label does.

### D19 — The trade-off is minutes against minutes, with a ceiling urgency sets

**Decided** 6 Dec 2026, changed 26 and 27 Dec · working (`ranking.py`) · §5.5, §10.3

**Why.** Ranking a faster unit against a better-covered one needs the two sides to be
comparable, and *minutes against percentage points* is not comparable: any exchange rate
between them is invented, which is what sank the weighted score in D18. Our second indicator
already removes the problem. The cost of a slower unit is the extra time this incident waits;
the benefit is the change in the **expected response time** for the area, which is also
minutes. So the comparison needs no weighting at all.

What stays uncomfortable is that the two minutes are not the same kind of thing: the cost is
certain and belongs to a patient who exists, the benefit is an expectation spread over calls
that have not happened. That asymmetry is not something arithmetic can fix, and it is exactly
what the ceiling is for. Above the ceiling no expected saving, however large, buys another
minute. Both numbers are shown to the dispatcher, who confirms.

The protocol's target time decides **whether trading is allowed at all**, instead of filtering
the options: when even the fastest eligible unit misses the target for that priority, no
alternative is offered. If the service is already failing this patient, it does not make it
worse for a hypothetical one. This also makes the rule behave correctly across the city: in
2025 the median priority-3 response ranges from 5.0 min in Nob Hill to 9.5 min in Visitacion
Valley, so any single city-wide deadline is either met by everyone or by nobody depending on
where the call is.

**What it adds to the project.**
- It answers a question the design had left unanswered: what orders the two or three options.
  §2 and §4 say the model never ranks units, so the rule had to be ours and written down.
- It gives the protocol document a second real job besides eligibility, which strengthens the
  documents component: the ceiling and the target time are read from it and quoted.
- It makes the recommendation legible. "1.4 minutes later, 2.1 minutes better for the next
  call" is a sentence a dispatcher can act on, and it is the project's whole claim in one line.
- It gives the evaluation set something measurable to report (D25).

**Alternatives, and why not.**
- *An absolute target per priority as a filter* — a city-wide deadline applied to a local
  decision. It excludes everyone in the slow zones and nobody in the fast ones, so it only
  bites in the middle. Published response-time standards are fleet-wide annual goals, not
  per-decision gates, so using one that way changes what the number means.
- *A weighted score* — D18.
- *No rule: offer the fastest units and show coverage as information* — the most conservative
  option and genuinely defensible, and it costs the application the one thing it is for, which
  is proposing the slower unit when the arithmetic supports it.

**Changed 26 Dec 2026: the benefit counts every incident that arrives while the unit is away.** The
proposal (§5.5) counts only the next one. A unit is away for about 70 minutes, and from 15:00
some 23 incidents need an ambulance in that time (`notebooks/03_fleet_exploration.ipynb`). The
benefit is therefore the change in the expected response time, multiplied by 23.5. With 13 units free:

| Incidents counted | A slower unit is better | It gains a minute or more |
|---|---|---|
| 1 (before) | 2.8% of incidents | 0% |
| Half of them | 45% | 9% |
| **All 23.5** | **61%** | **29%** |

- *Why not one:* the application would nearly always say "the closest", with a fleet of any size.
- *Known limit:* it is an upper estimate, because it keeps the other units as they are for 70
  minutes. It is shown to the dispatcher as an estimate.
- *What protects this patient:* the ceiling. However much the others would gain, an
  alternative arrives at most 1 or 2 minutes later, depending on the priority (D25), and a person
  confirms. The table was measured with 2 minutes and without the protocol; D25 has the current
  numbers.

**Changed 27 Dec 2026: the alternative must meet the target too**, not only the fastest unit. The delay
accepted for an incident is therefore the smaller of the ceiling and the time left until the target.
Options that are not worth it are now shown as well, marked as such (D32).

**What would change it.** A published source that does state this trade-off. We have not
found one, and its absence is the gap §4 claims the project fills.


### D20 — `extract_incident` is a strict tool that writes the draft into the conversation

**Decided** 18 Dec 2026 · working, called by the real model in the interface · §5.3, §5.5

**Why.** Two API mechanisms make an answer schema-bound, and D6 named the schemas without
choosing between them: *strict tool use* (`strict: true`: the model's tool **input** is
guaranteed to match the schema) and *JSON outputs* (`output_config.format`: the model's
**reply** is). For the incident draft we chose strict tool use. It keeps one way of calling
the model in `llm.py`, it is the same machinery every later tool uses, so the second tool
is a copy of the first, and with `tool_choice: auto` the agent still chooses (D7).

It is a tool and not structured output in disguise because it changes application state:
it writes the draft into `ConversationState`, which the later tools read. A correction
from the dispatcher calls it again and the new draft replaces the old one.

The draft has four fields; three are required. `priority` is optional and recorded only
when the dispatcher states it. When it is missing, the tool result says so and tells the
model to ask — D18 enforced in code, where a test can check it, and not only in the
prompt, where nothing can. The schema is written by hand, next to an `IncidentDraft`
dataclass with the same fields; a test fails if the two drift, and another checks the
schema against the documented strict-mode rules before the API ever sees it.

**Alternatives, and why not.**
- *JSON outputs for the extraction* — a guaranteed object with no tool at all, but a second
  way of calling the model, a reply that cannot also carry prose for the dispatcher, and
  nothing of the agent loop exercised by the first slice.
- *Split by role: JSON outputs for answers, strict tools for state* — the tidiest on paper,
  and it commits the whole design before one slice works. It stays available for
  `DispatchRecommendation`, the turn's final answer, without a rewrite.
- *A Pydantic model generating the schema* — fewer lines. But `pydantic` arrives today only
  as a dependency of `anthropic` and would have to be declared, the generated schema is out
  of view and needs converting for strict mode, and it is one more library to defend line
  by line. With four fields the saving does not pay for it.
- *A fifth field, `units_requested`* — dropped: no planned tool reads it.

**Changed 24 Dec 2026: a fifth field, `place_id`** (D29), reported as missing in the same way as the
priority. Since 27 Dec the model must always send it, with `null` when no place fits. The draft of §5.3 also promised `reported_at` and
`confidence`. Neither is there: no planned tool reads the time, and a model's own score for
its confidence is not evidence. What replaces it is checkable: an exact or a similar match,
and a list of what is missing.

**What would change it.** The model not calling the tool when it should, in A3 or in the
evaluation set (D15). The first fixes are the tool description and the system prompt;
JSON outputs are the fallback.

### D21 — The agent loop: the conversation only grows, and a turn is all or nothing

**Decided** 18 Dec 2026 · working, in tests and with the real model in the interface ·
§5.3

**Why.** `agent.py` sends the conversation and the tools, runs each tool the model asks
for, appends the results and asks again, until the model answers. Four rules shape it:

- **The conversation only grows.** Each reply is stored exactly as the API returned it,
  thinking blocks included, and `system` and `tools` are sent unchanged on every request.
  Claude Haiku 5.5 records a fingerprint of what each piece of its reasoning rests on and
  may reject a request with a 400 if an earlier message, the system prompt or a tool
  changed ("preserved thinking" in the API documentation).
- **A turn is all or nothing.** A turn that does not end in a normal answer — a refusal, a
  cut-off at `max_tokens`, too many rounds, an API failure, a fault of our own — puts the
  messages *and* the state back as they were before the dispatcher's message. Removing the
  end of the conversation never touches what earlier reasoning rests on, and restoring the
  state too keeps the draft on screen and the model's memory in agreement.
- **At most eight requests per dispatcher message** (five until 24 Dec: a search, a draft
  and three fleet tools, one at a time, already need six). A normal turn takes two to four; the
  limit stops a model that keeps asking for tools from spending the budget.
- **SDK errors stop in `llm.py`.** It raises its own `ModelError`, so `agent.py` never
  imports `anthropic` (D12). The SDK has already retried transient failures twice (D11).

**27 Dec 2026: a turn can also pause.** When a dispatch waits for a person (D4), what was done so far
is kept, and the decision starts a turn of its own. If that turn fails, everything goes back to the
question, the unit included. In the traces a pause is not an error, and the decision has its own trace.

The loop takes the function that talks to the model as an argument, so the tests replace
it with a scripted fake. That is the only way they can run on CI, which has no API key.

**Alternatives, and why not.**
- *Keeping a failed turn* — leaves half an answer in the conversation, or a tool call with
  no result, which the API rejects on the next request.
- *Undoing the messages but not the state* — the first version of this design. A draft
  recorded by a tool call in a failed turn would stay on screen while the model has no
  memory of it.
- *Waiting for the person inside the loop* — Streamlit runs the page again on every click, so the
  loop could not stay open. The question is kept in the conversation instead.
- *No limit on rounds* — one misbehaving turn could spend the month's budget.
- *Testing against the real API* — costs money, answers differently each time, and cannot
  run on CI. Whether the real model chooses well is the evaluation set's question (D15).
- *The SDK's Tool Runner* (`client.beta.messages.tool_runner`), which runs the loop for
  you — a beta helper, and the loop is the conversational-agent component we are asked to
  build and defend line by line. The undo, the round limit and the state need our control.

### D22 — The assistant answers in the dispatcher's language

**Decided** 18 Dec 2026 · working, seen in use in Portuguese on 18 Dec · —

**Why.** The data is from San Francisco and the jury is Portuguese. Answering in the
language the dispatcher writes in serves both: a demonstration in Portuguese reads in
Portuguese, and addresses, call types and unit names stay exactly as the data has them,
untranslated, so they can be matched against it. It is written into the system prompt so
it does not vary from one answer to the next.

**Alternatives, and why not.**
- *Always English* — consistent with the data and the code; a Portuguese jury reads every
  answer in English.
- *Always Portuguese* — consistent with the jury; mixes Portuguese prose with English data
  values, and an English-speaking user gets Portuguese.

### D23 — Two small summary tables are committed to Git

**Decided** 18 Dec 2026 · was O3 · both in Git · §6.3

**Why.** `data/` is not in Git (D14), so the deployed application has no data to read. Two
summaries, built by `data.py` from the 2025 snapshot, are committed as a documented exception
to that rule:

- **the fleet table** — one row per ambulance unit (124 rows), as `make_fleet` builds it;
- **a zone table** — one row per neighborhood (41; station areas until D28): its centre, computed from the
  coordinates of its incidents; its number of incidents, which is the demand that the
  coverage indicator weighs (D3); and the median minutes to the scene of the first ambulance.
  Only incidents that received an ambulance count: 131,556 of the 183,282 with a neighborhood.
  Most others are alarms, answered by fire engines alone, and use no ambulance.

Together they are a few kilobytes, and they are everything the ETA and the two indicators
need. They are written as CSV, so a change to them can be read in a diff. Where in the
repository they live is settled when the code that writes them exists.

**Changed 24 Dec 2026: a third file, and the place for all of them.** `data/sf_places.csv`
(17,674 rows, 1.3 MB) is the list that `find_location` searches (D29). The committed files
stay in `data/` (`sf_zones.csv` and `sf_fleet.csv` are the other two), each one named as an exception in `.gitignore`.

**Alternatives, and why not.**
- *Build the snapshot at first run on the deployed app* — keeps Git clean, and makes the
  demonstration depend on an external request, which D14 rejects.
- *A tiny synthetic fixture only* — the smallest repository, and the deployed demonstration
  would show numbers not derived from real data.
- *Commit the full Parquet tables* — tens of megabytes of response rows the application does
  not read at request time.

### D24 — The protocol document is written by the team, and labelled synthetic

**Decided** 18 Dec 2026 · was O2 · written 27 Dec (`data/protocol.md`) · §5.6

**Why.** The protocol decides which unit types serve each call type (D9), the target time
for each priority (D18) and the ceiling of D19 (D25). We write it ourselves, from the call
types that appear in the 2025 data, and label it a synthetic protocol for an academic
simulation. The document states where each number comes from, and
`notebooks/04_protocol_rules.ipynb` measures them. It is quoted, not paraphrased, wherever the
application uses it.

- *Eligible types:* those that were the first ambulance in at least 5% of the incidents of that kind.
  This describes what was sent in 2025, not what is medically right.
- *Target times:* the 90th percentile of the response time, 12 minutes for priority 3 and 22 for
  priority 2. With 13 free units almost no incident misses them (0.2% and 0.1%), so they protect
  the patient when the fleet empties: with 3 free units, 5.4% and 2.9%.

Two facts make this the honest choice. What the priority codes `2` and `3` mean is not
confirmed (`docs/DATA.md`), so no published protocol can be mapped onto them without
inventing the mapping. And a simulation that presents a real agency's rules as its own
risks misrepresenting that agency.

**Alternatives, and why not.**
- *Adapted from a published EMS protocol, cited* — more authority behind it, but our data
  cannot be mapped onto its priority levels, and adapting it means changing a real agency's
  rules while still citing them.
- *A public Portuguese triage document* — fits the Lisbon motivation, and not the San
  Francisco data or its call types.

**What would change it.** Confirming what codes `2` and `3` mean in the dataset's own
documentation. The document would then cite that source for the meaning; the rules would
stay ours.

### D25 — The ceiling of D19 depends on the priority: 1 minute, or 2

**Decided** 18 Dec 2026 as 2 minutes; measured on 27 Dec, 1 minute for priority 3 and 2 for priority 2 ·
was O4 · working (Rules 7 and 8 of the protocol) · §5.5, §10.3

**Why.** Too tight and the application always recommends the nearest unit; too loose and the
ceiling stops limiting anything. The rule set on 18 Dec was to measure 1, 2 and 3 minutes and keep
the smallest one that still produces an alternative often enough. Measured on 100 simulated fleets
(`notebooks/04_protocol_rules.ipynb`):

| Ceiling | A better alternative exists (priority 3 / 2) | This patient waits longer, on average |
|---|---|---|
| 1 min | **48%** / 36% | **0.2 min** / 0.2 min |
| 2 min | 62% / **52%** | 0.5 / **0.4** |
| 3 min | 66% / 58% | 0.6 / 0.6 |

- *Priority 3:* one minute, the smallest, already finds one in half of the incidents.
- *Priority 2:* those trips are slower, so the same units are more minutes apart. We keep the same share
  of the target time, one minute in every 12: 22 / 12 = 1.8, so 2 minutes.
- *Not the call type.* With priority 3, 90% of the medical incidents, the traffic collisions and the
  fires in buildings are reached within 12.0, 11.9 and 12.1 minutes. Different limits would be invented.

*Often enough* and *the same share* are our judgement, not a measurement. It rests on how fast those
trips were in 2025, not on what the codes mean. Our code applies the ceiling; the model only
reads the priority the dispatcher stated (D18).

**Alternatives, and why not.**
- *One ceiling for both* (until 27 Dec) — 1 minute is too tight for priority 2, and 2 makes a priority 3
  patient wait twice as long.
- *The model decides how long is acceptable* — a clinical judgement (D4), and it could change each time.
- *Take it from a published standard* — none we know of states this trade-off.
- *Drop the ceiling and offer only the fastest unit* — safe, and the application stops doing
  the one thing the proposal says it is for (D19).

### D26 — The chat opens only with a password, and stays closed without one

**Decided** 18 Dec 2026 · working, live on the deployed app since 18 Dec · —

**Why.** The API key goes into the deployed app's Secrets, and the app's URL is public, so
without a gate anyone who finds it can spend the course budget. The app asks for a password
once per browser session before it draws the chat. Three choices make the gate hold:

- **Closed by default.** The chat opens only when both `ANTHROPIC_API_KEY` and
  `APP_PASSWORD` are set. A deployment that forgot the password stays closed instead of open
  to the public, and an unset password matches nothing.
- **The chat is never drawn.** `st.stop()` ends the script at the gate, so without the
  password the chat does not exist on the page; it is not merely hidden.
- **The check lives in `config.py`, not in the interface** (D12), with
  `hmac.compare_digest`, which takes the same time however close a guess is. Like the key,
  the password is checked for presence and compared, never stored in the settings.

A test checks that the gate is closed without a password and rejects a wrong one. The
password reaches evaluators outside Git, with the submission; it is never in the README or
the repository.

**Alternatives, and why not.**
- *A private app on Streamlit Community Cloud, viewers invited by email* — every evaluator
  needs an account and an invitation, and the URL the README must give stops being public.
- *Signing in with an identity provider (`st.login`)* — an identity provider to configure
  and defend, for one shared secret.
- *No password, a cap on messages per session* — a new browser session resets the cap.

**Known limit.** There is no limit on attempts. With a long random password, guessing it is
not realistic for an academic demonstration; a service with real users would need one.

### D27 — The arrival time is a formula measured from our own data

**Decided** 24 Dec 2026 · was O1 · working (`eta.py`, `estimate_eta`) · §5.5, §10.3

**Why.** Travel minutes = a fixed part + minutes per kilometre in a straight line, like the
price of a taxi. The objection to this option was that nothing in the data supports the speed,
because the data has no vehicle positions. We found trips where the start can be *inferred*:
the ambulance took nobody to hospital, was at the scene for less than 20 minutes, and was sent
again less than 3 minutes after it was free. 2025 has 1,755 of them.

**One formula for each priority.** Trips of priority 2 are much slower. A single formula was
2.7 min too short for them and 0.9 min too long for priority 3. The dispatcher states the
priority (D18); we do not know what the codes mean, only how fast those trips were.

| Priority | Formula | At 2 km | Typical error | Trips measured / tested |
|---|---|---|---|---|
| 3 | 2.64 min + 1.44 per km | 5.5 min | 1.2 min | 741 / 261 |
| 2 | 5.96 min + 2.30 per km | 10.6 min | 3.1 min | 571 / 182 |

Measured on January to September and tested on October to December, which it never saw. Over
all test trips the typical (median) error is 1.8 min, against 2.0 with a single formula and 2.6
for always guessing the usual time of that priority. The line is the one with the smallest
total error, not squared, so a few very slow trips cannot pull it.

**Is the start really the scene?** A fair doubt, raised by the team: a unit may leave before it
reports that it is free. No record proves it either way, so we tested it
(`notebooks/02_travel_time_checks.ipynb`; the comparisons use the whole year):

- *The link between distance and time fades as the unit has been free for longer.* For priority
  3 it is 0.71 under 30 seconds, 0.62 at 1–3 minutes and 0.27 at 10–30 minutes (1 is perfect).
  So units are near the scene at first and then move away: hence the limit of 3 minutes.
- *After 40 minutes at the scene, trips are slower and the link weaker*, which is the delay we
  feared. Hence the limit of 20 minutes, which was added because of this doubt.
- *A stricter rule hardly changes the result*, which matters most:

| Rule | Trips | Priority 3 at 2 km | Priority 2 at 2 km |
|---|---|---|---|
| Free under 3 min | 3,210 | 5.8 min | 10.9 min |
| **Free under 3 min, at the scene under 20** | **1,755** | **5.6 min** | **10.5 min** |
| Free under 1 min, at the scene under 20 | 641 | 5.5 min | 10.3 min |

- *Fire engines give almost the same speed.* An engine has a fixed station, so its start is
  inferred in a different way (free for over an hour). For priority 3, 50,639 trips give 1.60
  min per km, against 1.46 for ambulances. **This does not confirm priority 2**, where engines
  are faster (7.5 min at 2 km against 10.5), nor long distances (95% of their trips are under
  1.6 km).

**What the function receives (24 Dec).** The ambulance and the place of the incident, not two
neighborhoods. A navigation service needs exact positions, so with this signature the formula
can be exchanged for one inside the function, and nothing that calls it changes. It is also
more precise today: the distance runs to the incident and not to the centre of its zone. The
list of places therefore stores coordinates (D29). When only a neighborhood is known, and for
the coverage indicators, which look at whole zones, the place is the centre of the zone.

**Known limits.** It ignores hills, one-way streets and traffic, so it is always shown as an
estimate. The trips it is measured on are not a random sample: they are short gaps after a call
with no transport. The typical error is larger than the ceiling (D25), so a
difference of a minute or two between units is not certain. When two units are
compared for the same incident the fixed part is the same, and only the distance decides.

**Alternatives, and why not.**
- *A routing service, called once and saved* — more realistic roads, still a car and not an
  ambulance, up to a day of work, and §7.3 left routing out. **Left as an upgrade:** every
  arrival time comes from one function, so only that function would change. Changing it means
  measuring the ceiling (D25) and the evaluation set again, so it happens only if the core
  works by 28 Dec, and never after 31 Dec.
- *Fire engines instead of ambulances* — a known station and far more trips, but not
  ambulances, and faster than them for priority 2. Used only to confirm.
- *Historical medians by zone pair* (the preference in §10.3) — needs to know where each
  ambulance started, which the data gives for these few trips only.
- *The observed median inside a zone, plus a distance for units elsewhere* — mixes two kinds
  of minutes, so in a slow zone a unit next door could look faster than one inside it.

### D28 — The zones are the city's 41 analysis neighborhoods

**Decided** 24 Dec 2026 · working in the location search · changes D23 · §5.3

**Why.** Every incident in the data carries both a neighborhood and a fire station area, and
the two are alike in size: half the incidents are within about 0.5 km of the centre of their
zone in both. A neighborhood has a name a person can say and a jury can follow ("Mission",
"Nob Hill"); a station area is a code ("07").

**Alternatives, and why not.**
- *Fire station areas* (what D23 said) — slightly more compact, and every one has more than
  600 incidents in 2025, while three neighborhoods have fewer than 250, so their figures are
  weaker. Not worth a code nobody can read.

### D29 — The assistant finds the place with a search tool; it never names a zone itself

**Decided** 24 Dec 2026 · working with the real model, not yet on the deployed app · changes
D8, D20, D21 · §5.3, §5.5, §7.3

**Why.** A caller says "Market and fifth"; the arrival time needs a neighborhood. The
dispatcher should not have to know 41 of them. The model turns the caller's words into a
search, `find_location` looks in a list of 17,674 places, and the model picks a result or
asks ("24th Street or 24th Avenue?"). The neighborhood is read from the list by our code.
Three things make it safe:

- **The model cannot invent a place.** `extract_incident` accepts only an id that
  `find_location` returned in the same conversation.
- **Doubt is visible.** Each result says whether the name matched exactly or was only
  similar, and several results mean several different places, so somebody has to be asked.
- **The dispatcher sees the match**, place and neighborhood, beside the conversation.

**Measured (24 Dec).** 90 real San Francisco locations (45 corners from 2025 incidents, 25
house numbers, 20 public places), each rewritten by another model as a stressed caller would
say it, with misspellings:

| Method | Right | Asked or unsure | Wrong |
|---|---|---|---|
| Claude Haiku 5.5 names the zone | 50 | 15 | 25 |
| Claude Opus 5.6 names the zone | 85 | 2 | 3 |
| Haiku with `find_location`, first version | 83 | 6 | 1 |
| **Haiku with `find_location`, the shipped code** | **87** | **2** | **1** |

The wrong one is a corner on the border between two zones, and the assistant asked for a
confirmation. The limits of the test: the sentences were written by a model, the 20 public
places and the house numbers come from the same city lists we search, 90 is a small number, and
the last improvement was made after reading the six questions of this same test, so 87 is an
optimistic figure; it also moves by one or two from run to run. Sentences written by the team are still to be tried.

**When it does not ask (24 Dec).** Five of the six questions of the first version could not
change the answer, so two rules removed them:

- *Results in the same neighborhood and within 300 m are one spot.* 300 m is about half a
  minute of driving. The same neighborhood alone is not enough, because the arrival time uses
  the position (D27) and a neighborhood can be kilometres wide.
- *A street that is only misspelled is accepted when one place fits* ("Gough and Suter"), and
  the assistant says which place it used. In 1,493 corners with one letter changed, a single
  result was in the right neighborhood every time (1,181 of 1,181). It does not hold for names
  of places, because "Oracle Park" is spelled like "Allyne Park", nor for numbered streets,
  where 55th is not a mistake for 5th.

**A failure found and fixed (24 Dec).** Told "24th, número 1300", the assistant recorded 24th
*Street* without asking in 2 of 24 ambiguous messages. Its search call showed why: the
model had added "Street" itself, so the search returned one exact result, and the rule above
accepted it. The search now always returns the street with the other ending too, and the model
is told to use one only if the dispatcher wrote the ending.
Afterwards it asked in 48 of 48, five of them with an ending the model had added.

Both sides can be opened in Langfuse, recorded the same evening with the same sentence. In both
the model searched for "24th Street", which nobody had said:

| Trace | Code | What `find_location` returned | What the assistant did |
|---|---|---|---|
| `f272ad6a…`, environment `failure-before` | commit `46c435f` | 24TH ST only | Recorded it without asking |
| `983809fe…`, environment `failure-after` | the fixed code | 24TH ST and 24TH AVE | Asked which one |

The first is a repetition: tracing was off in the test that found the failure, so the old code
was run again until it failed (within 6 tries).

**A second failure found and fixed (27 Dec).** With "Chest pain at Mission Street and 16th Street,
priority 3." the turn failed 8 times in 20. The model asked for the search and recorded the incident in
the same reply, before it knew the `place_id`, and then repeated the call without it until the limit of
requests. `place_id` was optional, so nothing stopped it. It is now required, with `null` when no place
fits: 20 of 20 answered, each in four requests.

- *A clearer note when the place is missing* — measured, no better: the model still repeated the call.
- *Telling it in the description to wait for the search* — 20 of 20 answered, but one of them still
  repeated the call and used all eight requests.

**Alternatives, and why not.**
- *The dispatcher states the zone* — the simplest and the most reliable, and it asks a person
  to do what the software can.
- *The model proposes a zone and the dispatcher confirms* — with Haiku, one in four would be
  wrong, and noticing that means knowing the zones.
- *A larger model names the zone* — nearly as good, dearer on every message (D5), and it
  cannot show where its answer came from.
- *A live map service* — knows more places, and puts an external service in the middle of
  the demonstration (D14). The free OpenStreetMap one allows about one request per second.
- *A classifier trained on past addresses* — not tried. It would always answer, also when it
  should ask.
- *Only a click on a map* — clear, but the conversation does nothing. A map that helps the
  conversation was added later (D34).

**Against the proposal.** §5.5 promised five tools and this is a sixth. §7.3 left out
geocoding, and this is a simple form of it: a search in a fixed list, with no
outside service. We added it because the tests showed the model could not fill the `zone` field that
§5.3 promised.

**Related work.** SentinelAI, a research system for 911 data (arXiv 2603.24856), looks for a
place in the same order: first a curated list of local places, then map services.

### D30 — The fleet is one typical afternoon: 39 units on duty, 13 free

**Decided** 26 Dec 2026 · working (`simulation.py`) · §5.5

**Why.** The source has no shifts, availability or positions, so we set them, as close to the data
as it allows (`notebooks/03_fleet_exploration.ipynb`).
- *How many:* the medians at 15:00, by type. This is an estimate; days vary from 7 to 20 free.
- *Which:* the most used units of each type, and a random draw of which ones are free.
- *Where:* a neighborhood drawn by its incidents, then a street corner in it. The order from fast
  to slow neighborhoods is closer to reality than with equal chances (0.68 against 0.59).
- *Always the same:* the draw has a fixed seed, so a demo and a test can be repeated.

**Alternatives, and why not.**
- *66 units, those of a typical day* — they work in shifts and are never all there at once.
- *The number of the current hour* — the same demo would change with the time of day.
- *A fleet arranged so that the closest unit is a bad choice* — it would prove nothing. The effect
  appears in ordinary draws, and we report how often.
- *Start at the centre of the neighborhood* — in 98% of draws two units share one point.

### D31 — The model chooses the call type from the 30 in the data

**Decided** 27 Dec 2026 · was O5 · working with the real model · changes D20 · §5.3

**Why.** The protocol's rules use the dataset's names ("Traffic Collision"), and a dispatcher writes
in their own words ("Acidente de viação"). The 30 names are a fixed list in the tool's schema, so the
answer is always one of them. This is classification of text, which a model does well, and not a
judgement of urgency: the priority stays an input (D18). The dispatcher sees the type and can
correct it, and the summary keeps what was described.

**Alternatives, and why not.**
- *Keep the dispatcher's words and match them in code* — a list of synonyms per language, never
  complete.
- *Only the types the protocol names* — shorter, but the draft would lose what kind of incident it is.

**Known limit.** A call that fits two types (a person who feels faint in a stuck lift) is recorded as
one of them. How often the choice is right is unmeasured until the evaluation set exists (D15).

### D32 — Our code ranks the ambulances, and always shows what the best one is compared with

**Decided** 27 Dec 2026 · working with the real model · changes D6, D19 · §5.3, §5.5

**Why.** The order follows one sum, in minutes: how long this patient waits, plus what the other
incidents lose while the unit is away (D19). `ranking.py` computes it over every allowed unit, whatever
the model asked about, so the model can neither change the order nor forget the fastest. The
dispatcher sees up to three units, always with the fastest among them, each with a role:

| Role | When |
|---|---|
| Recommended | The lowest sum among the fastest and the units within the accepted delay |
| Alternative | Also worth it: a lower sum than the fastest. Or the fastest itself, if not recommended |
| Only to compare | Fills the three places with the next fastest, and says why it is not worth it |

The third role goes beyond §5.5, which offers a slower unit only when it is worth it. In about half of
the incidents none is, and the screen would show a single ambulance: an order, not a comparison.

**Alternatives, and why not.**
- *The model ranks the options* — it can copy a number wrong, and the order could change each time.
- *Only the options that are worth it* — the dispatcher cannot see what was rejected, or why.
- *Always three proposals* — would recommend units that make things worse.
- *One tool that does it all* — D8: nothing to chain. The dispatcher also asks about single units.

### D33 — One conversation holds several incidents, one after the other

**Decided** 1 Jan 2027 · working with the real model, also on the deployed app

**Why.** A dispatch costs the next incidents something, and a second incident needed a new conversation,
with the whole fleet back. Now the unit that was sent stays busy. Over all pairs of the 41 neighborhoods
(priority 3, weighted by incidents), the first dispatch changes the unit recommended for the second in
22%. §8 of the proposal planned no new features this late: this lifts a limit of ours, with no new tool.

**What protects the open incident.** The model asks before replacing an incident that no ambulance went
to. If it does not, the result of `extract_incident` makes it tell the dispatcher. Only the model can
tell a new incident from a correction, so the code does not block; what can be lost is a draft.

**Measured.** 20 conversations with the real model, in English and Portuguese, all as expected: a small
test, with our own sentences. The page then showed a failure the test did not look for: the model listed
the unit it had sent as out of service, "as you said". A busy unit is now left out of that list.

**Alternatives, and why not.**
- *Several open incidents at once* — every tool, the state and the page would change.
- *Blocking the replacement in code* — one more required field, filled by the model that misunderstood.
- *Units that come back after 70 minutes* — the simulation has no clock (D30).

### D34 — A map that opens from the conversation

**Decided** 2 Jan 2027 · working with a scripted model, not yet with the real one (`city_map.py`)

**Why.** A dispatcher who does not know the city cannot name a corner or judge a distance. The
conversation stays the main part of the page. A button opens the map, and a click only writes the place
in the message box. The Send button beside each ambulance only writes "Send M515.". The model still
interprets the call, uses the tools and asks for the confirmation (D4).

**Measured.** The sentence of a click leads back to the same corner in 8,040 of 8,042; the other two are
motorway ramps whose names repeat. For 967 addresses, the nearest corner is 44 m away (median) and gives
the same recommended ambulance in 97.8%. An exact address is still typed.

**Against the proposal.** §7.3 left maps out as "presentation, not capability", and §8 planned no new
features this late. The map is optional: everything works without it. We added it because it shows where
the city loses cover, which one number cannot.

**Outside service.** Only the streets in the background come from one (CARTO, with OpenStreetMap data).
No message goes there. Without it, the ambulances, the painted areas and the clicks still work.

**Alternatives, and why not.**
- *A map always on the page* — tried: it took the space of the conversation.
- *A form with buttons for the call type and the priority* — fewer words, but it replaces the
  conversation, which the course requires.
- *An online address search* — an outside service in the middle of a call (D14).

---

## Still open

Nothing at the moment.
