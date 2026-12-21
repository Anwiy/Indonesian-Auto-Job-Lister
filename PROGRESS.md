# Progress

> Read at the start of every session; update at the end of each session or milestone.
> Milestones come from `PRD.md` §13. Last updated: 2026-12-19

## Current status
Milestone 4 (LLM layer) is done: the CV is read and jobs can be scored, tested with fake LLM replies. Next up: **Milestone 5 (Pipeline + CLI)**.

## Done
- 2026-12-19: PRD and `CLAUDE.md` written
- 2026-12-19: Git repo initialized and linked to GitHub (`Anwiy/Indonesian-Auto-Job-Lister`)
- 2026-12-19: `.gitignore` added (covers `.env`, `profile/`, `data/`)
- 2026-12-19: Agent skills configured (`docs/agents/`, GitHub triage labels)
- 2026-12-19: First commit pushed
- 2026-12-19: **Milestone 1 (Scaffold)**: `pyproject.toml`, folders, config + secrets loading (F1), example files, 15 tests
- 2026-12-19: Example model changed to `gemini/gemini-3.5-flash-lite` (Google shut down `gemini-2.0-flash`)
- 2026-12-19: **Milestone 2 (DB layer)**: `Job` table, `RawJob` format, dedup (F3), freshness (F9), 22 tests
- 2026-12-21: **Milestone 4 (LLM layer)**: CV loading with cache (F6), LiteLLM client with three error kinds, scoring prompt that treats job text as data, JSON validation with one retry (F5), `salary_estimate_currency` column, 49 tests
- 2026-12-21: **Milestone 3 (First source: Greenhouse)**: `BaseSource`, `SearchQuery`, polite HTTP client (1s between requests, retries), HTML-to-text, Greenhouse source (F2), 22 tests. Live check: 228 jobs in 2.6s
- 2026-12-21: Researched job sources: planned six more (F19–F24); scraping Indeed, JobStreet and Bebee directly and bypassing bot detection marked not supported
- 2026-12-21: Planned four CV-suggestion features (F15–F18) for after v0.2
- 2026-12-21: Planned a Settings page (F14, Milestone 6b) so users can set everything without editing files
- 2026-12-19: Settled: dedup ignores the URL; failed scores go in `score_status`; `seniority_match` is stored; only `new` jobs expire

## In progress
- Nothing yet

## Next: Milestone 5 (Pipeline + CLI)
- [ ] Prefilter: include/exclude keywords, locations, job types, before any LLM call (F4)
- [ ] Pipeline: fetch → save → expire → prefilter → score pending jobs (up to `max_jobs_per_run`)
- [ ] Stop on LLM setup errors; leave jobs pending on temporary errors
- [ ] Typer CLI: `jobfinder init`, `jobfinder run`, `jobfinder sources list` (F7)
- [ ] Logging setup, so source and LLM warnings are shown
- [ ] First real run with the user's key and CV

## Milestones
- [x] 1. Scaffold
- [x] 2. DB layer: models, dedup, freshness (F3, F9)
- [x] 3. First source: Greenhouse + fixture test (F2)
- [x] 4. LLM layer: client, prompt, JSON validation, retry (F5), CV parsing (F6)
- [ ] 5. Pipeline + CLI: prefilter (F4), `init`, `run`, `sources list` (F7)
- [ ] 6. Streamlit UI: list, filters, status actions (F8), `ui` command (F7)
- [ ] 6b. Settings page: preferences, sources, model, API key, CV upload (F14)
- [ ] 7. Second source: Lever (F2) → tag **v0.1**
- [ ] 8. Indonesian sources, alerts, scheduler, GitHub Actions (F10–F13) → **v0.2**

## Future (after v0.2, one at a time)
- [ ] F15. Suggested search settings from the CV
- [ ] F16. CV feedback
- [ ] F17. Skill gaps across the jobs found
- [ ] F18. Per-job CV and cover-letter tailoring
- [ ] F19. Ashby source
- [ ] F20. SmartRecruiters source
- [ ] F21. Careers-page reader (JobPosting markup)
- [ ] F22. Search-results source (Gemini, OpenAI, Claude or Brave)
- [ ] F23. Remote Rocketship source (optional, paid)
- [ ] F24. Firecrawl fetcher (optional)

## Known issues
- PRD §13 doesn't assign CV parsing (F6) or the prefilter (F4) to a milestone. Placed in 4 and 5 above.
- Dedup is approximate: "Jakarta" and "Jakarta, Indonesia" count as different jobs, and two separate openings with the same company, title and location count as one.
- When a job appears on a second site, the first copy's link and details are kept.
- `open_db` creates missing tables but doesn't update existing ones. Changing the `Job` table later needs a migration or a fresh database.
- Scoring hasn't run against a real LLM yet (tests use fake replies). First real run in Milestone 5.
- The test suite takes about 20s, because one test file loads LiteLLM (about 12s).
- Salary estimates assume monthly pay. `min_salary` in the config should say it is monthly too.
- The HTTP client connects over IPv4 only, because a slow IPv6 route made downloads take 86s instead of 1.4s. IPv6-only networks can't fetch jobs (a warning is logged).
- `robots.txt` is checked by hand for each source and recorded in its file; there's no automatic check yet.
- Greenhouse provides no job type or salary, so those stay empty for its jobs.
- Greenhouse returns every job on a board; filtering by the user's roles comes in Milestone 5.

## Open questions (PRD §15)
- [ ] Final project name
- [ ] License: MIT or AGPL-3.0
- [ ] Which Indonesian sources have usable public endpoints, and which need Playwright
- [ ] Default LLM model for free-tier users
