# jobfinder

A job finder that runs on your own computer. It collects openings from company job boards, drops the ones that don't match your preferences, and has an LLM score the rest from 0 to 100 against your CV. You browse the results on a local web page and apply on the original site.

It is built with Indonesia and Southeast Asia in mind. It currently reads company boards on Greenhouse and Lever; Indonesian job sites are planned next.

## What you need

- [uv](https://docs.astral.sh/uv/getting-started/installation/), which also installs Python 3.12 if you don't have it
- An API key from an LLM provider. Any [LiteLLM model](https://docs.litellm.ai/docs/providers) can be set; so far it has been tested with Gemini.
- Your CV as a PDF, TXT or MD file. Scanned PDFs don't work.

## Set up

```bash
git clone https://github.com/Anwiy/Indonesian-Auto-Job-Lister.git
cd Indonesian-Auto-Job-Lister
uv sync
uv run jobfinder init
uv run jobfinder ui
```

The last command opens the app in your browser. On the **Settings** page:

1. Save your LLM API key.
2. Upload your CV.
3. Enter the roles, keywords and locations you want.
4. Add company boards (see below) and save.

Then fetch and score jobs from a terminal in the same folder:

```bash
uv run jobfinder run
```

Refresh the page to see the results. Run it again whenever you want new jobs; only new ones are scored.

You can also edit `config.yaml` and `.env` by hand instead of using the Settings page.

## Choosing company boards

You list the companies to follow. The board name is the part after the domain in the address of a company's jobs page:

| Source | Address | Example |
|---|---|---|
| Greenhouse | `job-boards.greenhouse.io/<name>` or `boards.greenhouse.io/<name>` | `gitlab` |
| Lever | `jobs.lever.co/<name>` | `GoToGroup` |

Capitals matter in Lever names. Many listings give only a city, so add cities such as `Jakarta` to your locations as well as `Indonesia`.

## Commands

| Command | What it does |
|---|---|
| `uv run jobfinder init` | Creates `config.yaml`, `.env` and the database. Never overwrites your files. |
| `uv run jobfinder run` | Fetches, filters and scores jobs |
| `uv run jobfinder ui` | Opens the job list and Settings |
| `uv run jobfinder sources list` | Shows the available sources and which are enabled |

## Cost and privacy

- Jobs are filtered before any LLM call, and each run scores at most 100 jobs by default. Change this with "Jobs to score per run" in Settings.
- Your CV, API key, settings and job database stay in the project folder and are ignored by git.
- To score a job, your CV text and the listing are sent to the LLM provider you chose. Check its data policy: Google, for example, may use what you send on Gemini's free tier to improve its products.

## Limits

- Scores and salary estimates are LLM guesses. Read the original posting before you decide.
- It never applies to jobs for you.

## Development

```bash
uv run pytest
uv run ruff check .
uv run ruff format .
```

To add a job source, subclass `BaseSource` in its own file in `src/jobfinder/sources/`, register it in `AVAILABLE` in `src/jobfinder/sources/__init__.py`, and add a test that uses saved responses instead of the network. `lever.py` is a good example to copy. Use official APIs or public feeds where they exist.

The full plan is in [PRD.md](PRD.md) and the current status is in [PROGRESS.md](PROGRESS.md).

## License

[MIT](LICENSE)
