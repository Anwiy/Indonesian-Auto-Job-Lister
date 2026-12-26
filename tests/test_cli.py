import shutil
from pathlib import Path

import pytest
from typer.testing import CliRunner

from jobfinder import cli
from jobfinder.llm.client import LLMSetupError
from jobfinder.pipeline import RunReport

ROOT = Path(__file__).parent.parent
runner = CliRunner()


@pytest.fixture
def project(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """An empty project folder with only the example files, used as the current directory."""
    for name in ("config.example.yaml", ".env.example"):
        shutil.copyfile(ROOT / name, tmp_path / name)
    monkeypatch.chdir(tmp_path)
    for name in ("LLM_API_KEY", "TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID"):
        monkeypatch.delenv(name, raising=False)
    return tmp_path


def test_init_creates_everything(project: Path) -> None:
    result = runner.invoke(cli.app, ["init"])
    assert result.exit_code == 0, result.output
    for path in ("config.yaml", ".env", "profile", "data/jobs.db"):
        assert (project / path).exists()
    assert "Next:" in result.output


def test_init_never_overwrites(project: Path) -> None:
    (project / ".env").write_text("LLM_API_KEY=keep-me\n", encoding="utf-8")
    (project / "config.yaml").write_text("mine: true\n", encoding="utf-8")
    result = runner.invoke(cli.app, ["init"])
    assert result.exit_code == 0
    assert (project / ".env").read_text(encoding="utf-8") == "LLM_API_KEY=keep-me\n"
    assert (project / "config.yaml").read_text(encoding="utf-8") == "mine: true\n"
    assert "already exists" in result.output


def test_run_without_config_explains(project: Path) -> None:
    result = runner.invoke(cli.app, ["run"])
    assert result.exit_code == 1
    assert "config.yaml not found" in result.output


def test_run_without_cv_explains(project: Path) -> None:
    runner.invoke(cli.app, ["init"])
    result = runner.invoke(cli.app, ["run"])
    assert result.exit_code == 1
    assert "CV not found" in result.output


def ready_to_run(project: Path) -> None:
    runner.invoke(cli.app, ["init"])
    (project / "profile" / "cv.txt").write_text("Budi - Python", encoding="utf-8")
    config = project / "config.yaml"
    text = config.read_text(encoding="utf-8").replace("profile/cv.pdf", "profile/cv.txt")
    config.write_text(text, encoding="utf-8")


def test_run_prints_a_summary(project: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    ready_to_run(project)
    report = RunReport(fetched=10, kept=4, new=3, scored=3, waiting=1)
    monkeypatch.setattr(cli, "run_pipeline", lambda *args: report)
    result = runner.invoke(cli.app, ["run"])
    assert result.exit_code == 0, result.output
    assert "Fetched 10 jobs from 1 source(s); 4 matched your preferences (3 new)." in result.output
    assert "Scored 3 jobs" in result.output
    assert "1 jobs are still waiting" in result.output


def test_run_stops_on_llm_setup_error(project: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    ready_to_run(project)

    def fail(*args: object) -> RunReport:
        raise LLMSetupError("Check LLM_API_KEY in .env")

    monkeypatch.setattr(cli, "run_pipeline", fail)
    result = runner.invoke(cli.app, ["run"])
    assert result.exit_code == 1
    assert "Check LLM_API_KEY" in result.output


def test_sources_list(project: Path) -> None:
    runner.invoke(cli.app, ["init"])
    config = project / "config.yaml"
    text = config.read_text(encoding="utf-8")
    config.write_text(
        text.replace("sources:\n", "sources:\n  glints: { enabled: true }\n"), encoding="utf-8"
    )
    result = runner.invoke(cli.app, ["sources", "list"])
    assert result.exit_code == 0
    assert "greenhouse   enabled, 1 companies" in result.output
    assert "lever        disabled" in result.output
    assert "glints       in config, but not available yet" in result.output


def test_sources_list_without_config(project: Path) -> None:
    result = runner.invoke(cli.app, ["sources", "list"])
    assert result.exit_code == 0
    assert "greenhouse" in result.output


def test_outage_summary_does_not_blame_the_limit(
    project: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    ready_to_run(project)
    report = RunReport(waiting=5, stopped="the LLM is unavailable (APIConnectionError).")
    monkeypatch.setattr(cli, "run_pipeline", lambda *args: report)
    result = runner.invoke(cli.app, ["run"])
    assert "Scoring stopped early: the LLM is unavailable" in result.output
    assert "5 jobs are still waiting for a score." in result.output
    assert "max_jobs_per_run" not in result.output


def test_ui_starts_streamlit_on_this_computer_only(
    project: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[list[str]] = []
    monkeypatch.setattr(cli.subprocess, "call", lambda command: calls.append(command) or 0)
    result = runner.invoke(cli.app, ["ui", "--port", "8600"])
    assert result.exit_code == 0, result.output
    [command] = calls
    assert command[1:4] == ["-m", "streamlit", "run"]
    assert Path(command[4]) == ROOT / "app" / "streamlit_app.py"
    for option in (
        "--server.address=localhost",
        "--server.port=8600",
        "--browser.gatherUsageStats=false",
        "--server.showEmailPrompt=false",
        "--client.toolbarMode=minimal",
        "--server.maxUploadSize=10",
    ):
        assert option in command
