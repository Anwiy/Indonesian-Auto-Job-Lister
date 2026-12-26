# Progress

> Read at the start of every session; update at the end of each session or milestone.
> Milestones come from `PRD.md` §13. Last updated: 2026-12-27

## Current status
Milestones 1–7 are done: `jobfinder run` finds and scores jobs from Greenhouse and Lever; `jobfinder ui` shows them and has a Settings page. Next up: **prepare and tag v0.1**, then Milestone 8.

## Done
- 2026-12-27: **v0.1 preparation**: `README.md`, MIT `LICENSE`, version `0.1.0` (the HTTP client now reads it from the installed package)
- 2026-12-27: **Milestone 7 (Lever source, F2)**: official Postings API, requirements placed first in the description, job type read from free text, all cities plus "(Remote)" in the location, monthly salaries kept. Checked against 840 real jobs from 11 boards; `GoToGroup` has 18 Indonesian jobs
- 2026-12-21: **Milestone 6b (Settings page, F14)**: edit preferences, sources and model (saved to `config.yaml` with comments kept, checked by `load_config` first), save the API key to `.env` (never shown), upload the CV to `profile/` (checked before replacing); opens first when there's no `config.yaml`; 35 tests. Checked in a real browser
- 2026-12-21: **Milestone 6 (Streamlit UI)**: job list page (F8) with filters, score badge, reasons, red flags, posted vs estimated salary, "Open original", status buttons; `jobfinder ui` (F7), local-only with usage statistics off; 43 tests. Checked in a real browser
- 2026-12-21: **First real run** (Gemini free tier, 10 Greenhouse boards): 2,474 jobs fetched, 98 matched preferences (90 new), 10 scored, 0 failed
- 2026-12-19: PRD and `CLAUDE.md` written
- 2026-12-19: Git repo initialized and linked to GitHub (`Anwiy/Indonesian-Auto-Job-Lister`)
- 2026-12-19: `.gitignore` added (covers `.env`, `profile/`, `data/`)
- 2026-12-19: Agent skills configured (`docs/agents/`, GitHub triage labels)
- 2026-12-19: First commit pushed
- 2026-12-19: **Milestone 1 (Scaffold)**: `pyproject.toml`, folders, config + secrets loading (F1), example files, 15 tests
- 2026-12-19: Example model changed to `gemini/gemini-3.5-flash-lite` (Google shut down `gemini-2.0-flash`)
- 2026-12-19: **Milestone 2 (DB layer)**: `Job` table, `RawJob` format, dedup (F3), freshness (F9), 22 tests
- 2026-12-21: **Milestone 5 (Pipeline + CLI)**: prefilter (F4), pipeline, source registry, `jobfinder init` / `run` / `sources list` (F7), 42 tests. Real runs with GitLab's board: wrong key gives a clear error; an unreachable LLM stops scoring cleanly; duplicates are detected
- 2026-12-21: Fixed the LLM client: LiteLLM's `num_retries` needs a missing package and crashed on a wrong key; retries are now our own and skip permanent errors
- 2026-12-21: **Milestone 4 (LLM layer)**: CV loading with cache (F6), LiteLLM client with three error kinds, scoring prompt that treats job text as data, JSON validation with one retry (F5), `salary_estimate_currency` column, 49 tests
- 2026-12-21: **Milestone 3 (First source: Greenhouse)**: `BaseSource`, `SearchQuery`, polite HTTP client (1s between requests, retries), HTML-to-text, Greenhouse source (F2), 22 tests. Live check: 228 jobs in 2.6s
- 2026-12-21: Researched job sources: planned six more (F19–F24); scraping Indeed, JobStreet and Bebee directly and bypassing bot detection marked not supported
- 2026-12-21: Planned four CV-suggestion features (F15–F18) for after v0.2
- 2026-12-21: Planned a Settings page (F14, Milestone 6b) so users can set everything without editing files
- 2026-12-19: Settled: dedup ignores the URL; failed scores go in `score_status`; `seniority_match` is stored; only `new` jobs expire

## In progress
- Nothing

## Next
- [ ] Look over the first scores, then tag **v0.1**
- [ ] Milestone 8 (Indonesian sources, alerts, scheduler, GitHub Actions)

## Milestones
- [x] 1. Scaffold
- [x] 2. DB layer: models, dedup, freshness (F3, F9)
- [x] 3. First source: Greenhouse + fixture test (F2)
- [x] 4. LLM layer: client, prompt, JSON validation, retry (F5), CV parsing (F6)
- [x] 5. Pipeline + CLI: prefilter (F4), `init`, `run`, `sources list` (F7)
- [x] 6. Streamlit UI: list, filters, status actions (F8), `ui` command (F7)
- [x] 6b. Settings page: preferences, sources, model, API key, CV upload (F14)
- [x] 7. Second source: Lever (F2) → tag **v0.1** (not tagged yet)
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
- Score quality hasn't been reviewed yet: the first 10 scores need a human look.
- Gemini's free tier lets Google use what is sent (including CV text) to improve its products; the paid tier doesn't.
- Greenhouse and Lever boards must be named one by one; most Indonesian companies checked have neither (see Milestone 8 for Indonesian sources).
- "Remote" in `locations` matches remote jobs in any country (e.g. "Remote, United Kingdom"). Use e.g. "Remote, Indonesia" to narrow it.
- `jobfinder init` and `jobfinder ui` must run from the project folder (they use the example files, `data/jobs.db` and `config.yaml` there).
- Streamlit makes web addresses written in job text or LLM reasons clickable (escaping can't stop it). Hidden links, images and `javascript:` links are blocked, so a link always shows where it goes.
- Saving through the Settings page can shift a comment's position on its line in `config.yaml` (the comment text is kept).
- Changing preferences doesn't re-check jobs already in the database; new preferences apply from the next `jobfinder run`.
- Company board names aren't checked on the Settings page; a wrong name shows a warning during `jobfinder run`.
- Streamlit shows an "install skills" popup when it detects an AI agent running the app (e.g. during Claude Code testing); normal use doesn't show it.
- Jobs removed by the prefilter aren't saved, so there's no record of what was filtered out.
- The test suite takes about 20s, because one test file loads LiteLLM (about 12s).
- Salary estimates assume monthly pay (`min_salary` is documented as monthly too).
- The HTTP client connects over IPv4 only, because a slow IPv6 route made downloads take 86s instead of 1.4s. IPv6-only networks can't fetch jobs (a warning is logged).
- `robots.txt` is checked by hand for each source and recorded in its file; there's no automatic check yet.
- Lever: the company shows as its board name (e.g. `shopback-2`), because the API has no display name. Board names are case-sensitive.
- Lever: yearly and hourly salaries are left out, because salaries are treated as monthly. Very long requirement lists can still be cut at 2,000 characters.
- Lever: many Indonesian jobs say only the city ("Jakarta"), so "Indonesia" in `locations` misses them; list the cities.
- Lever: job types a company doesn't state clearly stay empty. A full-time remote job counts as "full-time", so choosing only "remote" in `job_types` drops it.
- Greenhouse provides no job type or salary, so those stay empty for its jobs.
- Greenhouse returns every job on a board; filtering by the user's roles comes in Milestone 5.

## Open questions (PRD §15)
- [ ] Final project name
- [ ] Which Indonesian sources have usable public endpoints, and which need Playwright
- [ ] Default LLM model for free-tier users
