# CLAUDE.md

Open-source, local-first personalized job finder (working name: `jobfinder`).
Users bring their own LLM API key; jobs are fetched from many sites, prefiltered, scored against the user's CV by an LLM, and shown in a Streamlit UI with links to the original postings.

## Read first
- `PRD.md` — full spec: goals, features, data model, architecture, milestones. Source of truth.
- `PROGRESS.md` — what's done and what's next. Read it at the start of every session.

## Working rules (important)
1. **Never edit or delete code without approval.** Show the proposed change first and wait for a clear yes.
2. When proposing a change, state **first**: the file name, the location in the file (function/section/line), and what the change affects. Then show the code.
3. Work on **one milestone at a time** (see PRD §13). Don't start the next one unless asked.
4. At the end of each milestone or session, update `PROGRESS.md` (done / in progress / next / known issues).
5. Never read, print, or commit `.env`, files in `profile/`, or files in `data/`.
6. Keep explanations short and practical; I'm learning, so briefly explain *why* for non-obvious choices.

## Stack
Python 3.12 · uv · LiteLLM · SQLite + SQLModel · httpx + selectolax · Playwright (only when needed) · pypdf · pydantic-settings · ruamel.yaml · Typer · APScheduler · Streamlit · pytest · ruff

## Commands
```bash
uv sync                      # install dependencies
uv run jobfinder init        # create config + DB
uv run jobfinder run         # fetch → prefilter → score → save
uv run jobfinder sources list  # show available and enabled sources
uv run jobfinder ui          # launch Streamlit UI
uv run pytest                # tests
uv run ruff check . && uv run ruff format .
```
(Update this list if commands change.)

## Code conventions
- Source code in `src/jobfinder/`; UI in `app/`; tests in `tests/`.
- Type hints everywhere; small functions; no global state.
- Every job source subclasses `BaseSource` in `src/jobfinder/sources/base.py`, lives in its own file, rate-limits requests, fails soft (log + continue), and has a fixture-based test.
- No live network calls or real LLM calls in tests — use fixtures and mocks.
- LLM output must be validated against the schema in PRD §9; never let the LLM invent company facts.
- Prefer official APIs / public ATS feeds over scraping. No auto-apply features.

## Environment
- Developed on Windows; keep paths cross-platform (`pathlib`).
- Git: I run git commands myself unless I ask otherwise.

## Agent skills

### Issue tracker

Issues and specs live in GitHub Issues on `Anwiy/Indonesian-Auto-Job-Lister`, managed with the `gh` CLI. See `docs/agents/issue-tracker.md`.

### Triage labels

The five default labels: `needs-triage`, `needs-info`, `ready-for-agent`, `ready-for-human`, `wontfix`. See `docs/agents/triage-labels.md`.

### Domain docs

Single-context: one `GLOSSARY.md` and `docs/adr/` at the repo root. See `docs/agents/domain.md`.
