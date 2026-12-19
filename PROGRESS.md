# Progress

> Read at the start of every session; update at the end of each session or milestone.
> Milestones come from `PRD.md` §13. Last updated: 2026-12-19

## Current status
Setup is done and no app code exists yet. Next up: **Milestone 1 (Scaffold)**.

## Done
- 2026-12-19: PRD and `CLAUDE.md` written
- 2026-12-19: Git repo initialized and linked to GitHub (`Anwiy/Indonesian-Auto-Job-Lister`)
- 2026-12-19: `.gitignore` added (covers `.env`, `profile/`, `data/`)
- 2026-12-19: Agent skills configured (`docs/agents/`, GitHub triage labels)

## In progress
- Nothing yet

## Next: Milestone 1 (Scaffold)
- [ ] First commit and push
- [ ] `pyproject.toml` with Python 3.12, pytest and ruff
- [ ] Folder structure from PRD §11
- [ ] Config loading: `config.yaml` + `.env`, with clear validation errors (F1)
- [ ] `config.example.yaml` and `.env.example`
- [ ] Config validation tests passing

## Milestones
- [ ] 1. Scaffold
- [ ] 2. DB layer: models, dedup, freshness (F3, F9)
- [ ] 3. First source: Greenhouse + fixture test (F2)
- [ ] 4. LLM layer: client, prompt, JSON validation, retry (F5), CV parsing (F6)
- [ ] 5. Pipeline + CLI: prefilter (F4), `init`, `run`, `sources list` (F7)
- [ ] 6. Streamlit UI: list, filters, status actions (F8), `ui` command (F7)
- [ ] 7. Second source: Lever (F2) → tag **v0.1**
- [ ] 8. Indonesian sources, alerts, scheduler, GitHub Actions (F10–F13) → **v0.2**

## Known issues
- PRD §13 doesn't assign CV parsing (F6) or the prefilter (F4) to a milestone. Placed in 4 and 5 above.
- `score_failed` (F5) is missing from the `status` values in PRD §9. Decide before Milestone 2.
- `seniority_match` is in the LLM output but has no `Job` column (PRD §9). Decide before Milestone 2.
- Dedup is described two ways: F3 includes the URL, §9 doesn't. Decide before Milestone 2.

## Open questions (PRD §15)
- [ ] Final project name
- [ ] License: MIT or AGPL-3.0
- [ ] Which Indonesian sources have usable public endpoints, and which need Playwright
- [ ] Default LLM model for free-tier users
