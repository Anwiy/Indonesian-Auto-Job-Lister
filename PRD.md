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

1. As a user, I set my target roles, locations, job types and salary range in the app or in a config file.
2. As a user, I upload my CV once, in the app or by placing it in `profile/`, and the tool uses it to score every job.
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
| F4 | Prefilter | Keyword include/exclude + location + job type filters run **before** any LLM call. Exclude keywords match job titles only; unknown values (no location, job type or salary) never remove a job. |
| F5 | LLM scoring | Each new job scored 0–100 with structured JSON output (see §9). Invalid JSON is retried once, then marked `score_failed` in `score_status`. |
| F6 | CV parsing | Reads PDF / TXT / MD from `profile/`; extracted text cached by file hash. |
| F7 | CLI | `jobfinder init`, `jobfinder run`, `jobfinder ui`, `jobfinder sources list`. |
| F8 | UI | Streamlit page: ranked list, filters, score badge, reasons, salary (posted vs estimated), "Open original" link, status buttons. |
| F9 | Freshness | `new` jobs not seen for N days (default 14) marked `expired` and hidden by default. Saved, applied and hidden jobs keep their status. |
| F14 | Settings page | Streamlit page to edit preferences, sources and LLM model (saved to `config.yaml`), enter the API key (saved to `.env`, never shown again) and upload the CV (saved to `profile/`). Validated with the same rules as F1. First launch opens Settings if no config exists. Hand-editing `config.yaml` still works. |

### v0.2
- F10. Indonesian sources: Glints, Kalibrr, Dealls (then JobStreet ID).
- F11. Telegram alerts for jobs above a score threshold.
- F12. Built-in scheduler (`jobfinder run --every 6h`).
- F13. GitHub Actions workflow template.

### Later
- Docker Compose one-command setup.
- Embedding-based pre-ranking (cheap semantic filter before LLM).
- More sources via community contributions.

### Later: CV suggestions
Separate features, built one at a time after v0.2. All of them only suggest: the app never edits the CV or sends anything, and the LLM must not invent experience, skills or company facts.

| # | Feature | What it does |
|---|---|---|
| F15 | Suggested search settings | Reads the CV and pre-fills job titles, keywords and seniority on the Settings page. The user accepts or edits them before saving. |
| F16 | CV feedback | General feedback on the CV: missing skills, unclear wording, structure. |
| F17 | Skill gaps | Looks across the jobs found and lists skills that keep coming up but aren't in the CV, e.g. "SQL appears in 70% of your matches". |
| F18 | Per-job tailoring | For one job, suggests how to adjust the CV and drafts cover-letter points. Never auto-sends. |

### Later: more sources
Built one at a time after v0.2. Each follows the source rules in §8. Prices and terms below were checked on 2026-12-21; re-check before building.

| # | Source | How it works |
|---|---|---|
| F19 | Ashby | Free official public job-board feed, per company. |
| F20 | SmartRecruiters | Free official public job-board feed, per company. |
| F21 | Careers-page reader | Reads standard JobPosting markup (schema.org, used by Google's job search) from any company careers page that allows it. |
| F22 | Search results | Searches for jobs on sites that can't be fetched directly (e.g. `site:id.indeed.com "Data Analyst" Jakarta`) through an official search API, and saves only the title, link and snippet. Never visits the site itself. One adapter per provider: Gemini (Google Search grounding: 5,000 free searches/month on a paid-tier account, then $14 per 1,000), OpenAI (Responses API web search, $10 per 1,000, site filter), Claude (web search tool, $10 per 1,000, site filter) and Brave Search API (free monthly credits, then $5 per 1,000). Defaults to the user's LLM provider. Links are taken only from the provider's structured search results, never from the LLM's text. Jobs are labeled "limited info", and results may be out of date. |
| F23 | Remote Rocketship (optional) | Official API; needs the user's own paid subscription and API key. |
| F24 | Firecrawl (optional) | Alternative to Playwright for hard-to-read pages on sites that allow automated access. Needs the user's own Firecrawl key. |

### Not supported
- **Scraping Indeed, JobStreet or Bebee directly.** Their `robots.txt` (checked 2026-12-21) blocks scrapers or the pages a source would need, and Indeed and JobStreet also block AI bots. Their terms of service haven't been reviewed. Reach them through search results (F22) instead.
- **Bypassing bot detection** (stealth browsers such as Patchright or SeleniumBase's undetected mode, CAPTCHA solving, proxy rotation). The project never works around a site's protections.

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
| salary_estimate_currency | str? | currency of the LLM estimate, e.g. IDR |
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
- **Compliance:** prefer official APIs and public ATS feeds; respect `robots.txt` and site terms; never bypass bot detection; document each source's method in its file; no auto-apply; store only snippets + links.
- **Portability:** works on Windows, macOS, Linux.

## 13. Milestones (build order)

1. **Scaffold** — pyproject, folders, config loading, `.gitignore`, `PROGRESS.md`.
2. **DB layer** — models, dedup, freshness.
3. **First source** — Greenhouse (+ fixture test).
4. **LLM layer** — LiteLLM client, prompt, JSON validation, retry.
5. **Pipeline + CLI** — `init`, `run`.
6. **Streamlit UI** — list, filters, status actions.
   - **6b. Settings page** — preferences, sources, model, API key, CV upload (F14).
7. **Second source** — Lever. → **Tag v0.1**
8. Indonesian sources, alerts, scheduler, GitHub Actions. → **v0.2**

Each milestone ends with: tests passing, `PROGRESS.md` updated.

## 14. Testing

- Unit tests for prefilter, dedup, config validation, JSON parsing of LLM output.
- Source tests run against saved fixtures (no live network in CI).
- LLM calls mocked in tests.

## 15. Open Questions

- [ ] Final project name
- [x] License: MIT (settled 2026-12-27)
- [ ] Which Indonesian sources have usable public endpoints vs need Playwright
- [ ] Default LLM model recommendation for free-tier users

## 16. Working Agreement (for Claude Code)

- **Before editing or deleting any code, show the change and wait for approval.**
- When proposing a change, state first: **file name, location in the file, and what the change affects**, then the code.
- Work one milestone at a time; update `PROGRESS.md` at the end of each.
- Never commit secrets; never read or print `.env` values.
