# Progress

> Read at the start of every session; update at the end of each session or milestone.
> Milestones come from `PRD.md` §13. Last updated: 2026-12-19

## Current status
Milestone 2 (DB layer) is done: jobs are saved without duplicates, and old ones expire. Next up: **Milestone 3 (First source: Greenhouse)**.

## Done
- 2026-12-19: PRD and `CLAUDE.md` written
- 2026-12-19: Git repo initialized and linked to GitHub (`Anwiy/Indonesian-Auto-Job-Lister`)
- 2026-12-19: `.gitignore` added (covers `.env`, `profile/`, `data/`)
- 2026-12-19: Agent skills configured (`docs/agents/`, GitHub triage labels)
- 2026-12-19: First commit pushed
- 2026-12-19: **Milestone 1 (Scaffold)**: `pyproject.toml`, folders, config + secrets loading (F1), example files, 15 tests
- 2026-12-19: Example model changed to `gemini/gemini-3.5-flash-lite` (Google shut down `gemini-2.0-flash`)
- 2026-12-19: **Milestone 2 (DB layer)**: `Job` table, `RawJob` format, dedup (F3), freshness (F9), 22 tests
- 2026-12-21: Researched job sources: planned six more (F19–F24); scraping Indeed, JobStreet and Bebee directly and bypassing bot detection marked not supported
- 2026-12-21: Planned four CV-suggestion features (F15–F18) for after v0.2
- 2026-12-21: Planned a Settings page (F14, Milestone 6b) so users can set everything without editing files
- 2026-12-19: Settled: dedup ignores the URL; failed scores go in `score_status`; `seniority_match` is stored; only `new` jobs expire

## In progress
- Nothing yet

## Next: Milestone 3 (First source: Greenhouse)
- [ ] `BaseSource` and `SearchQuery` from PRD §8 (`src/jobfinder/sources/base.py`), with rate limiting
- [ ] Greenhouse public job board source, returning `RawJob` items (F2)
- [ ] Fail soft: a broken source or listing is logged and skipped
- [ ] Fixture-based test, with no live network calls

## Milestones
- [x] 1. Scaffold
- [x] 2. DB layer: models, dedup, freshness (F3, F9)
- [ ] 3. First source: Greenhouse + fixture test (F2)
- [ ] 4. LLM layer: client, prompt, JSON validation, retry (F5), CV parsing (F6)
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
- `gemini/gemini-3.5-flash-lite` hasn't been tested through LiteLLM. Check in Milestone 4.

## Open questions (PRD §15)
- [ ] Final project name
- [ ] License: MIT or AGPL-3.0
- [ ] Which Indonesian sources have usable public endpoints, and which need Playwright
- [ ] Default LLM model for free-tier users
