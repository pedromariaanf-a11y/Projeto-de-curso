# SecondsMatter

NOVA IMS BSc Data Science capstone (2026/2027, team of four): an AI decision-support
prototype for simulated ambulance dispatch, deployed on Streamlit. Final submission:
3 Jan 2027, 23:59. Every member must be able to defend every line, AI-written code included.

**Start here:** read `docs/DEVELOPMENT_STATUS.md` for the current state and next step.
Course requirements are in `docs/COURSE.md`, and the PDFs in `docs/reference/` override it.

## Safety boundary

This is an academic simulation. It never sends real dispatch instructions, judges clinical
priority, or presents simulated results as real performance. Simulated values are labelled,
a person confirms every simulated dispatch, users are told they are talking to an AI, and
no identifiable patient data is processed.

## Working with Pedro

- **One agreement per feature.** Before starting, explain the plan: what it does, which
  files change, how it will be tested. After a yes, build the whole feature with its tests,
  then stop. Recommend the next feature, but do not start it.
- **Decide and justify.** Make the design choices yourself and tell Pedro which ones and
  why. Ask first only if a choice changes the safety boundary, the scope promised in §7 of
  the proposal, or a decision already in `docs/DECISIONS.md`.
- **Challenge.** If Pedro's idea has a better alternative or a flaw, say so with the reason
  before building it.
- **Teach what is new.** Explain each concept from zero the first time it appears, in plain
  language. Do not repeat what was already explained.
- **Close each feature** with what changed, how to run and test it, the known limitations,
  and a walk through the main functions in the order they run, with links to the lines.
- **Stay in scope.** Report problems found elsewhere at the end; do not fix them unasked.
- Reply in Portuguese when Pedro writes in Portuguese. Code, docs and commits are in English.

## Code rules

- Prefer the simplest version that works, in the fewest files. Announce every new file, and
  add a dependency only when a feature uses it.
- Only `llm.py` imports `anthropic` and only `tracing.py` imports `langfuse`. Prompt text
  lives in `prompts.py`, the model ID in `config.py`. `streamlit_app.py` only renders.
- A tool returns an error result and never raises. Document it in `docs/TOOLS.md` in the
  same change.
- Units are ranked by our code, never by the model.
- Test the core logic only. Tests never call the API or send a trace.
- Read `docs/DATA.md` before touching data code: a response row is a unit sent, not an incident.
- Never commit secrets. Ask before paid resources, large downloads or destructive commands.

```bash
uv sync                                  # install the locked environment
uv run streamlit run streamlit_app.py    # run the app
uv run pytest                            # run the tests
```

## Git

- Ask before every commit, push, pull request and merge.
- Application code (`src/`, `streamlit_app.py`): one branch per feature, merged by pull
  request once CI passes. Changes to docs or tests only go straight to `main` once the
  tests pass locally.
- Every push to `main` redeploys the public app. After merging code, check it there with
  one message.
- Short commit messages and pull request descriptions, with no AI co-author trailer.

## Documentation

Keep it short: replace outdated text instead of adding to it.

- `docs/DEVELOPMENT_STATUS.md`: done, limitations and next step only, no history. Update it
  after each feature.
- `docs/DECISIONS.md`: technical choices an examiner could question. About 15 lines each:
  the choice, why, and why not the alternatives.
- `docs/SecondsMatter_TechnicalProposal.pdf` is never edited. The delivery is compared
  against its §7 and §8.
