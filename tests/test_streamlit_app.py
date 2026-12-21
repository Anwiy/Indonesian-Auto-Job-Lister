"""Runs the real page with Streamlit's test runner, against a database in a temporary folder."""

from datetime import UTC, datetime
from pathlib import Path

import pytest
from sqlmodel import Session, select
from streamlit.testing.v1 import AppTest

from jobfinder.db.models import Job, JobStatus, ScoreStatus
from jobfinder.db.repo import open_db

APP = Path(__file__).parent.parent / "app" / "streamlit_app.py"
NOW = datetime(2026, 12, 21, 12, 0, tzinfo=UTC)


@pytest.fixture
def project(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.chdir(tmp_path)  # The page reads data/jobs.db and config.yaml from here.
    return tmp_path


def add_jobs(*jobs: Job) -> None:
    engine = open_db(Path("data/jobs.db"))
    with Session(engine) as session:
        session.add_all(jobs)
        session.commit()
    engine.dispose()


def make_job(title: str, score: int | None, **changes: object) -> Job:
    return Job(
        dedup_hash=title,
        source="greenhouse",
        url=f"https://example.com/{title}",
        title=title,
        company="PT Contoh",
        location="Jakarta",
        first_seen=NOW,
        last_seen=NOW,
        score=score,
        score_status=ScoreStatus.PENDING if score is None else ScoreStatus.SCORED,
        **changes,
    )


def run_page() -> AppTest:
    page = AppTest.from_file(str(APP), default_timeout=30)
    page.run()
    assert not page.exception, page.exception
    return page


def page_text(page: AppTest) -> str:
    return "\n".join(block.value for block in [*page.markdown, *page.caption, *page.info])


def status_of(title: str) -> JobStatus:
    engine = open_db(Path("data/jobs.db"))
    with Session(engine) as session:
        status = session.exec(select(Job.status).where(Job.title == title)).one()
    engine.dispose()
    return status


def test_without_a_database_the_page_explains_what_to_run(project: Path) -> None:
    page = run_page()
    assert "uv run jobfinder run" in page.info[0].value
    assert not (project / "data").exists()


def test_jobs_are_listed_best_first_with_reasons(project: Path) -> None:
    add_jobs(
        make_job("Data Analyst", 62, score_reasons=["Knows SQL"]),
        make_job("AI Engineer", 91, red_flags=["Needs 5 years"]),
        make_job("Backend Engineer", None),
    )
    page = run_page()
    titles = [block.value for block in page.markdown if "PT Contoh" in block.value]
    assert len(titles) == 3
    assert "AI Engineer" in titles[0]
    assert "Data Analyst" in titles[1]
    assert "Backend Engineer" in titles[2] and "not scored yet" in titles[2]
    text = page_text(page)
    assert "Knows SQL" in text and "Needs 5 years" in text
    assert "3 jobs, best matches first." in text


def test_hide_button_hides_the_job(project: Path) -> None:
    add_jobs(make_job("Data Analyst", 70), make_job("AI Engineer", 90))
    page = run_page()
    hide = next(button for button in page.button if button.label == "Hide")
    hide.click().run()
    assert status_of("AI Engineer") == JobStatus.HIDDEN
    assert "AI Engineer" not in page_text(page)
    assert "Data Analyst" in page_text(page)


def test_minimum_score_filter(project: Path) -> None:
    add_jobs(make_job("Data Analyst", 40), make_job("AI Engineer", 90))
    page = run_page()
    page.slider[0].set_value(50).run()
    assert "Data Analyst" not in page_text(page)
    assert "AI Engineer" in page_text(page)


def test_text_from_job_sites_cannot_hide_a_link(project: Path) -> None:
    add_jobs(make_job("[Click me](https://evil.example)", 80))
    page = run_page()
    title = next(block.value for block in page.markdown if "Click me" in block.value)
    assert r"\[Click me\]\(https\:" in title


def test_no_matches_message(project: Path) -> None:
    add_jobs(make_job("Data Analyst", 40, status=JobStatus.HIDDEN))
    assert "No jobs match these filters." in page_text(run_page())
