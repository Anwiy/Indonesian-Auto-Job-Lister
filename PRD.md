# PRD — Personalized Job Finder (working name: `jobfinder`)

> Status: Draft v0.1 · Owner: (you) · Last updated: 2026-12-19
> Purpose of this file: single source of truth for building the project with Claude Code.

---

## 1. Overview

An **open-source, local-first job finder**. Each user runs it on their own machine with **their own LLM API key**. It pulls job listings from many job sites, filters them against the user's preferences, uses an LLM to score how well each job fits the user's CV, and shows the ranked results in a simple web UI with links to the original postings.

**Differentiator:** first-class support for **Indonesia / Southeast Asia** job sources (Glints, Kalibrr, Dealls, JobStreet ID, etc.), IDR salaries and Bahasa Indonesia job descriptions — most existing open-source tools focus on US/remote/India boards.

## 2. Problem

- Job listings are scattered across many sites and apps; checking each one daily is slow.
- Most listings are irrelevant; keyword search on each site is noisy.
- Salary is often missing, making it hard to prioritize.

## 3. Goals & Non-goals

### Goals
- G1. Aggregate listings from multiple sources into one local database.
- G2. Personalize: rank jobs by fit to the user's CV and preferences.
- G3. Model-agnostic: work with any LLM provider (Claude, OpenAI, Gemini, Ollama/local).
- G4. Cheap to run: minimize LLM calls (prefilter first, score only new jobs, cache).
- G5. Easy setup: one command to install and run.
- G6. Easy to extend: adding a new job source = adding one file.

### Non-goals (v1)
- ❌ Auto-applying to jobs (account-ban and ToS risk).
- ❌ Hosted/multi-user SaaS version.
- ❌ Republishing full job descriptions publicly.
- ❌ Inventing company ratings — the LLM must not fabricate facts about companies.

## 4. Target Users

- Students and fresh grads looking for internships/junior roles (primary).
- Developers who want a self-hosted job feed.
- Open-source contributors who want to add sources for their own country.

## 5. User Stories

1. As a user, I set my target roles, locations, job types and salary range in a config file.
2. As a user, I add my CV once and the tool uses it to score every job.
3. As a user, I run one command and new jobs are fetched, scored and saved.
4. As a user, I open a local web page and see jobs sorted by fit score, with reasons.
5. As a user, I filter by score, source, location, job type, salary and date.
6. As a user, I click through to the original posting to apply.
7. As a user, I mark jobs as saved / applied / hidden.
8. As a user, I get an optional Telegram/email alert for high-fit new jobs.
9. As a user, I schedule it to run automatically (local scheduler or GitHub Actions).
10. As a contributor, I add a new source by implementing one interface.

## 6. Features & Acceptance Criteria

### v0.1 — MVP (first release)
| # | Feature | Acceptance criteria |
|---|---|---|
| F1 | Config | `config.yaml` (preferences, sources) + `.env` (API keys). Validated on startup with clear errors. |
| F2 | Source plugins | `BaseSource` interface; at least **Greenhouse** and **Lever** public boards working. |
| F3 | Storage | SQLite DB; jobs deduplicated by hash of normalized (company, title, location). |
| F4 | Prefilter | Keyword include/exclude + location + job type filters run **before** any LLM call. |
| F5 | LLM scoring | Each new job scored 0–100 with structured JSON output (see §9). Invalid JSON is retried once, then marked `score_failed` in `score_status`. |
| F6 | CV parsing | Reads PDF / TXT / MD from `profile/`; extracted text cached by file hash. |
| F7 | CLI | `jobfinder init`, `jobfinder run`, `jobfinder ui`, `jobfinder sources list`. |
| F8 | UI | Streamlit page: ranked list, filters, score badge, reasons, salary (posted vs estimated), "Open original" link, status buttons. |
| F9 | Freshness | `new` jobs not seen for N days (default 14) marked `expired` and hidden by default. Saved, applied and hidden jobs keep their status. |

### v0.2
- F10. Indonesian sources: Glints, Kalibrr, Dealls (then JobStreet ID).
- F11. Telegram alerts for jobs above a score threshold.
- F12. Built-in scheduler (`jobfinder run --every 6h`).
- F13. GitHub Actions workflow template.

### Later
- Docker Compose one-command setup.
- Embedding-based pre-ranking (cheap semantic filter before LLM).
- Tailored CV / cover-letter suggestions per job (suggest only, never auto-send).
- More sources via community contributions.

## 7. Tech Stack

| Part | Choice |
|---|---|
| Language | Python 3.12 |
| Package/env manager | `uv` |
| LLM | LiteLLM (provider-agnostic) |
| DB / ORM | SQLite + SQLModel |
| HTTP / parsing | httpx, selectolax (BeautifulSoup as fallback) |
| Headless browser | Playwright — only for sources that require it |
| PDF parsing | pypdf |
| Config | pydantic-settings + YAML |
| CLI | Typer |
| Scheduling | APScheduler |
| UI | Streamlit (v1) |
| Tests | pytest, with saved HTML/JSON fixtures per source |
| Lint/format | ruff |

## 8. Architecture

```
            ┌────────────┐
config.yaml │  Sources   │  greenhouse.py, lever.py, glints.py ...
   + .env → │ (plugins)  │──► RawJob[]
            └────────────┘
                   │ normalize + dedup
                   ▼
            ┌────────────┐
            │  SQLite DB │◄──────────────┐
            └────────────┘               │
                   │ new jobs only       │
                   ▼                     │
            ┌────────────┐   ┌────────┐  │
            │ Prefilter  │──►│  LLM   │──┘ save score + reasons
            │ (keywords) │   │scoring │
            └────────────┘   └────────┘
                   │
                   ▼
        Streamlit UI  ·  Alerts (Telegram)
```

### Source plugin interface
```python
class BaseSource(ABC):
    name: str                      # e.g. "greenhouse"
    requires_browser: bool = False

    @abstractmethod
    def fetch(self, query: SearchQuery) -> list[RawJob]: ...
```
Rules for every source:
- Polite: rate limit (default ≥1s between requests), real User-Agent, respect robots.txt.
- Fail soft: one broken source must never stop the whole run; log and continue.
- Each source has a fixture-based test.

## 9. Data Model & LLM Output

### `Job` table
| Field | Type | Notes |
|---|---|---|
| id | int PK | |
| dedup_hash | str, unique | normalized company+title+location |
| source | str | |
| url | str | link to original |
| title, company, location | str | |
| job_type | str? | full-time / intern / contract / remote |
| description_snippet | str | truncated text used for scoring |
| salary_min, salary_max | int? | posted salary only |
| salary_currency | str? | e.g. IDR |
| posted_at, first_seen, last_seen | datetime | |
| status | enum | new / saved / applied / hidden / expired |
| score_status | enum | pending / scored / score_failed |
| score | int? | 0–100 |
| score_reasons | JSON | list of strings |
| red_flags | JSON | list of strings |
| seniority_match | enum? | under / match / over |
| salary_estimate_min / max | int? | LLM estimate — always labeled "estimate" |
| salary_estimate_confidence | enum? | low / medium / high |
| llm_model | str? | which model scored it |

### LLM scoring output (strict JSON)
```json
{
  "score": 0,
  "reasons": ["..."],
  "red_flags": ["..."],
  "seniority_match": "under | match | over",
  "salary_estimate": {"min": 0, "max": 0, "currency": "IDR", "confidence": "low"}
}
```
Prompt rules: judge only from the CV + job text; never invent company facts; if salary cannot be estimated, return nulls with `confidence: "low"`.

## 10. Configuration

`config.example.yaml`
```yaml
profile:
  cv_path: profile/cv.pdf
preferences:
  roles: ["AI Engineer", "Machine Learning Engineer", "Data Analyst"]
  include_keywords: ["python", "llm"]
  exclude_keywords: ["senior", "10+ years"]
  locations: ["Jakarta", "Remote"]
  job_types: ["intern", "full-time"]
  min_salary: null
  currency: IDR
llm:
  model: gemini/gemini-3.5-flash-lite   # any LiteLLM model string
  max_jobs_per_run: 100
sources:
  greenhouse: { enabled: true, companies: ["example-co"] }
  lever:      { enabled: true, companies: ["example-co"] }
freshness_days: 14
alerts:
  telegram: { enabled: false, min_score: 80 }
```
`.env.example` — `LLM_API_KEY=`, `TELEGRAM_BOT_TOKEN=`, `TELEGRAM_CHAT_ID=`

## 11. Repository Structure

```
.
├── src/jobfinder/
│   ├── sources/ (base.py, greenhouse.py, lever.py, ...)
│   ├── llm/ (client.py, prompts.py, scoring.py)
│   ├── db/ (models.py, repo.py)
│   ├── profile.py      # CV loading
│   ├── prefilter.py
│   ├── pipeline.py
│   ├── config.py
│   └── cli.py
├── app/streamlit_app.py
├── tests/ (fixtures/, test_sources_*.py, test_pipeline.py)
├── profile/            # gitignored
├── data/               # SQLite DB, gitignored
├── config.example.yaml
├── .env.example
├── PRD.md · PROGRESS.md · CLAUDE.md
├── README.md · LICENSE · pyproject.toml · .gitignore
```

## 12. Non-functional Requirements

- **Privacy:** CV, API keys and DB never leave the user's machine except LLM calls to the user's chosen provider. `profile/`, `data/`, `.env` are gitignored.
- **Cost:** prefilter before LLM; score only new jobs; cap jobs per run; cache by job hash + model.
- **Reliability:** per-source error isolation; retries with backoff on network errors.
- **Compliance:** prefer official APIs and public ATS feeds; document each source's method in its file; no auto-apply; store only snippets + links.
- **Portability:** works on Windows, macOS, Linux.

## 13. Milestones (build order)

1. **Scaffold** — pyproject, folders, config loading, `.gitignore`, `PROGRESS.md`.
2. **DB layer** — models, dedup, freshness.
3. **First source** — Greenhouse (+ fixture test).
4. **LLM layer** — LiteLLM client, prompt, JSON validation, retry.
5. **Pipeline + CLI** — `init`, `run`.
6. **Streamlit UI** — list, filters, status actions.
7. **Second source** — Lever. → **Tag v0.1**
8. Indonesian sources, alerts, scheduler, GitHub Actions. → **v0.2**

Each milestone ends with: tests passing, `PROGRESS.md` updated.

## 14. Testing

- Unit tests for prefilter, dedup, config validation, JSON parsing of LLM output.
- Source tests run against saved fixtures (no live network in CI).
- LLM calls mocked in tests.

## 15. Open Questions

- [ ] Final project name
- [ ] License (MIT vs AGPL-3.0)
- [ ] Which Indonesian sources have usable public endpoints vs need Playwright
- [ ] Default LLM model recommendation for free-tier users

## 16. Working Agreement (for Claude Code)

- **Before editing or deleting any code, show the change and wait for approval.**
- When proposing a change, state first: **file name, location in the file, and what the change affects**, then the code.
- Work one milestone at a time; update `PROGRESS.md` at the end of each.
- Never commit secrets; never read or print `.env` values.
