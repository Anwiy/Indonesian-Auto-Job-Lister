import json
import logging
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from sqlmodel import Session, select

from jobfinder.config import load_config
from jobfinder.db.models import Job, JobStatus, RawJob, ScoreStatus
from jobfinder.db.repo import open_db
from jobfinder.llm.client import LLMSetupError, LLMTemporaryError
from jobfinder.pipeline import run_pipeline
from jobfinder.sources.base import BaseSource, SearchQuery

NOW = datetime(2026, 12, 21, 8, 0, tzinfo=UTC)
CONFIG = load_config(Path(__file__).parent.parent / "config.example.yaml")
ANSWER = json.dumps(
    {"score": 75, "reasons": ["Python matches"], "red_flags": [], "seniority_match": "match"}
)


class FakeSource(BaseSource):
    name = "fake"

    def __init__(self, jobs: list[RawJob] | Exception) -> None:
        self.jobs = jobs
        self.queries: list[SearchQuery] = []

    def fetch(self, query: SearchQuery) -> list[RawJob]:
        self.queries.append(query)
        if isinstance(self.jobs, Exception):
            raise self.jobs
        return self.jobs


class FakeLLM:
    model = "fake/model"

    def __init__(self, reply: str | Exception = ANSWER, fail_after: int | None = None) -> None:
        self.reply = reply
        self.fail_after = fail_after
        self.calls = 0

    def complete(self, system: str, user: str) -> str:
        self.calls += 1
        if self.fail_after is not None and self.calls > self.fail_after:
            raise LLMTemporaryError("RateLimitError")
        if isinstance(self.reply, Exception):
            raise self.reply
        return self.reply


def raw(title: str, **changes: Any) -> RawJob:
    fields = {"source": "fake", "url": f"https://example.com/{title}", "company": "PT Contoh"}
    return RawJob(**(fields | {"title": title, "location": "Jakarta"} | changes))


@pytest.fixture
def session(tmp_path: Path) -> Iterator[Session]:
    engine = open_db(tmp_path / "jobs.db")
    with Session(engine) as session:
        yield session
    engine.dispose()


def jobs_in(session: Session) -> dict[str, Job]:
    return {job.title: job for job in session.exec(select(Job)).all()}


def config_with(max_jobs: int = 100) -> Any:
    return CONFIG.model_copy(
        update={"llm": CONFIG.llm.model_copy(update={"max_jobs_per_run": max_jobs})}
    )


def test_full_run_filters_saves_and_scores(session: Session) -> None:
    source = FakeSource([raw("Data Analyst"), raw("Senior Data Analyst"), raw("Accountant")])
    report = run_pipeline(session, config_with(), [source], FakeLLM(), "cv", NOW)
    assert (report.fetched, report.kept, report.new, report.scored) == (3, 1, 1, 1)
    assert source.queries[0].roles == tuple(CONFIG.preferences.roles)
    job = jobs_in(session)["Data Analyst"]
    assert (job.score_status, job.score, job.llm_model) == (ScoreStatus.SCORED, 75, "fake/model")


def test_second_run_does_not_rescore(session: Session) -> None:
    source = FakeSource([raw("Data Analyst")])
    run_pipeline(session, config_with(), [source], FakeLLM(), "cv", NOW)
    llm = FakeLLM()
    report = run_pipeline(session, config_with(), [source], llm, "cv", NOW + timedelta(hours=6))
    assert (report.new, report.scored, llm.calls) == (0, 0, 0)


def test_broken_source_does_not_stop_the_others(
    session: Session, caplog: pytest.LogCaptureFixture
) -> None:
    sources = [FakeSource(RuntimeError("bug")), FakeSource([raw("Data Analyst")])]
    with caplog.at_level(logging.ERROR):
        report = run_pipeline(session, config_with(), sources, FakeLLM(), "cv", NOW)
    assert report.new == 1
    assert "Source 'fake' failed" in caplog.text


def test_scoring_is_capped_newest_first(session: Session) -> None:
    first = FakeSource([raw("Data Analyst Old")])
    run_pipeline(session, config_with(1), [first], FakeLLM(fail_after=0), "cv", NOW)
    newer = FakeSource([raw("Data Analyst New"), raw("Data Analyst Newer")])
    later = NOW + timedelta(hours=1)
    report = run_pipeline(session, config_with(2), [newer], FakeLLM(), "cv", later)
    assert (report.scored, report.waiting) == (2, 1)
    assert jobs_in(session)["Data Analyst Old"].score_status == ScoreStatus.PENDING


def test_llm_outage_stops_scoring_and_keeps_progress(session: Session) -> None:
    source = FakeSource([raw("Data Analyst A"), raw("Data Analyst B"), raw("Data Analyst C")])
    llm = FakeLLM(fail_after=1)
    report = run_pipeline(session, config_with(), [source], llm, "cv", NOW)
    assert (report.scored, report.waiting, llm.calls) == (1, 2, 2)
    assert report.stopped is not None and "RateLimitError" in report.stopped


def test_setup_error_reaches_the_caller_after_saving(session: Session) -> None:
    source = FakeSource([raw("Data Analyst")])
    with pytest.raises(LLMSetupError):
        run_pipeline(session, config_with(), [source], FakeLLM(LLMSetupError("bad key")), "cv", NOW)
    assert jobs_in(session)["Data Analyst"].score_status == ScoreStatus.PENDING


def test_invalid_answers_mark_the_job_failed(session: Session) -> None:
    source = FakeSource([raw("Data Analyst")])
    report = run_pipeline(session, config_with(), [source], FakeLLM("nope"), "cv", NOW)
    assert (report.scored, report.failed, report.waiting) == (0, 1, 0)


def test_hidden_jobs_are_not_scored(session: Session) -> None:
    source = FakeSource([raw("Data Analyst")])
    run_pipeline(session, config_with(), [source], FakeLLM(fail_after=0), "cv", NOW)
    job = jobs_in(session)["Data Analyst"]
    job.status = JobStatus.HIDDEN
    session.commit()
    llm = FakeLLM()
    report = run_pipeline(session, config_with(), [source], llm, "cv", NOW)
    assert (llm.calls, report.waiting) == (0, 0)


def test_old_jobs_expire(session: Session) -> None:
    run_pipeline(session, config_with(), [FakeSource([raw("Data Analyst")])], FakeLLM(), "cv", NOW)
    later = NOW + timedelta(days=CONFIG.freshness_days + 1)
    report = run_pipeline(session, config_with(), [], FakeLLM(), "cv", later)
    assert report.expired == 1
