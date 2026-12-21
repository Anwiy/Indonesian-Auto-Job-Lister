"""The `jobfinder` command: init, run, ui and sources list."""

import logging
import shutil
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import NoReturn

import typer
from sqlmodel import Session

from jobfinder.config import ConfigError, load_config, load_secrets
from jobfinder.db.repo import open_db
from jobfinder.llm.client import LiteLLMClient, LLMSetupError
from jobfinder.pipeline import RunReport, run_pipeline
from jobfinder.profile import CVError, load_cv
from jobfinder.sources import AVAILABLE, build_sources
from jobfinder.sources.base import PoliteClient

DB_PATH = Path("data/jobs.db")
CACHE_DIR = Path("data/cache")
APP_PATH = Path(__file__).resolve().parents[2] / "app" / "streamlit_app.py"
CONFIG_OPTION = typer.Option(Path("config.yaml"), "--config", help="Path to your config file.")

app = typer.Typer(help="Find jobs that fit your CV.", no_args_is_help=True)
sources_app = typer.Typer(help="Job sources.", no_args_is_help=True)
app.add_typer(sources_app, name="sources")


@app.callback()
def main(verbose: bool = typer.Option(False, "--verbose", "-v", help="Show more detail.")) -> None:
    logging.basicConfig(
        level=logging.DEBUG if verbose else logging.INFO, format="%(levelname)s: %(message)s"
    )
    for noisy in ("httpx", "httpcore", "LiteLLM", "LiteLLM Router", "LiteLLM Proxy"):
        logging.getLogger(noisy).setLevel(logging.WARNING)


@app.command()
def init() -> None:
    """Create config.yaml, .env, the profile/ and data/ folders, and the database."""
    for example, target in (("config.example.yaml", "config.yaml"), (".env.example", ".env")):
        if Path(target).exists():
            typer.echo(f"{target} already exists; left unchanged.")
        elif Path(example).exists():
            shutil.copyfile(example, target)
            typer.echo(f"Created {target} from {example}.")
        else:
            _fail(f"{example} is missing. Run this from the jobfinder project folder.")
    Path("profile").mkdir(exist_ok=True)
    open_db(DB_PATH).dispose()
    typer.echo(f"Database ready at {DB_PATH}.")
    typer.echo(
        "\nNext:\n"
        "  1. Put your CV (PDF, TXT or MD) in profile/ and set profile.cv_path in config.yaml.\n"
        "  2. Add your LLM API key to .env.\n"
        "  3. Edit your preferences and sources in config.yaml.\n"
        "  4. Run: uv run jobfinder run"
    )


@app.command()
def run(config_path: Path = CONFIG_OPTION) -> None:
    """Fetch new jobs, filter them, and score them against your CV."""
    try:
        config = load_config(config_path)
        cv_text = load_cv(config.profile.cv_path, CACHE_DIR)
    except (ConfigError, CVError) as error:
        _fail(str(error))
    llm = LiteLLMClient(config.llm.model, load_secrets().llm_api_key)
    engine = open_db(DB_PATH)
    try:
        with PoliteClient() as client, Session(engine) as session:
            sources = build_sources(config.sources, client)
            if not sources:
                typer.echo("No sources are enabled in config.yaml, so nothing was fetched.")
            report = run_pipeline(session, config, sources, llm, cv_text, datetime.now(UTC))
    except LLMSetupError as error:
        _fail(str(error))
    finally:
        engine.dispose()
    _print_report(report, len(sources))


@app.command()
def ui(port: int = typer.Option(8501, "--port", help="Port for the local web page.")) -> None:
    """Open the job list in your browser."""
    if not APP_PATH.exists():
        _fail(f"{APP_PATH} is missing. Run this from the jobfinder project folder.")
    typer.echo("Starting the job list. Press Ctrl+C here to stop it.")
    command = [
        sys.executable,
        "-m",
        "streamlit",
        "run",
        str(APP_PATH),
        "--server.address=localhost",  # Only this computer can open the page.
        f"--server.port={port}",
        "--browser.gatherUsageStats=false",  # Don't send usage statistics to Streamlit.
        "--server.showEmailPrompt=false",  # Skip Streamlit's first-run "Email:" question.
        "--client.toolbarMode=minimal",  # Hide "Deploy": this page stays on your computer.
        "--server.maxUploadSize=10",  # MB; matches the CV size limit in settings.py.
    ]
    try:
        code = subprocess.call(command)
    except KeyboardInterrupt:
        code = 0
    raise typer.Exit(code)


@sources_app.command("list")
def list_sources(config_path: Path = CONFIG_OPTION) -> None:
    """Show available sources and whether config.yaml enables them."""
    try:
        configs = load_config(config_path).sources
    except ConfigError:
        configs = {}
        typer.echo(f"(No usable {config_path}, so only available sources are shown.)\n")
    for name in AVAILABLE:
        config = configs.get(name)
        if config is None:
            status = "not in config"
        elif not config.enabled:
            status = "disabled"
        else:
            status = f"enabled, {len(config.companies)} companies"
        typer.echo(f"{name:<12} {status}")
    for name in configs.keys() - AVAILABLE.keys():
        typer.echo(f"{name:<12} in config, but not available yet")


def _print_report(report: RunReport, source_count: int) -> None:
    typer.echo(
        f"\nFetched {report.fetched} jobs from {source_count} source(s); "
        f"{report.kept} matched your preferences ({report.new} new)."
    )
    if report.expired:
        typer.echo(f"Marked {report.expired} old jobs as expired.")
    typer.echo(f"Scored {report.scored} jobs ({report.failed} could not be scored).")
    if report.stopped:
        typer.echo(f"Scoring stopped early: {report.stopped}")
    if report.waiting:
        reason = "" if report.stopped else " (llm.max_jobs_per_run limits each run)"
        typer.echo(f"{report.waiting} jobs are still waiting for a score{reason}.")


def _fail(message: str) -> NoReturn:
    typer.echo(f"Error: {message}", err=True)
    raise typer.Exit(code=1)
