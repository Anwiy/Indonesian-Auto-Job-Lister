from collections.abc import Iterator
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError
from sqlalchemy.exc import IntegrityError, StatementError
from sqlmodel import Session, select

from jobfinder.db.models import Job, JobStatus, RawJob, ScoreStatus
from jobfinder.db.repo import dedup_hash, expire_jobs, open_db, save_jobs

NOW = datetime(2026, 12, 19, 12, 0, tzinfo=UTC)
WIB = timezone(timedelta(hours=7))


@pytest.fixture
def session(tmp_path: Path) -> Iterator[Session]:
    engine = open_db(tmp_path / "data" / "jobs.db")
    with Session(engine) as session:
        yield session
    engine.dispose()


def raw_job(**changes: Any) -> RawJob:
    fields = {
        "source": "greenhouse",
        "url": "https://example.com/1",
        "title": "Data Analyst",
        "company": "PT Contoh",
        "location": "Jakarta",
    }
    return RawJob(**(fields | changes))


def only_job(session: Session) -> Job:
    return session.exec(select(Job)).one()


def test_new_job_is_saved_with_defaults(session: Session) -> None:
    assert save_jobs(session, [raw_job(salary_min=8_000_000)], NOW) == 1
    session.expire_all()
    job = only_job(session)
    assert (job.title, job.salary_min) == ("Data Analyst", 8_000_000)
    assert (job.status, job.score_status) == (JobStatus.NEW, ScoreStatus.PENDING)
    assert (job.score, job.score_reasons) == (None, [])
    assert job.first_seen == job.last_seen == NOW


def test_data_survives_reopening_the_file(tmp_path: Path) -> None:
    path = tmp_path / "jobs.db"
    for expected_new in (1, 0):
        engine = open_db(path)
        with Session(engine) as session:
            assert save_jobs(session, [raw_job()], NOW) == expected_new
        engine.dispose()


def test_same_job_on_two_sites_is_saved_once(session: Session) -> None:
    other = raw_job(source="lever", url="https://other.com/9", company="PT. CONTOH ")
    assert save_jobs(session, [raw_job(), other], NOW) == 1
    assert only_job(session).source == "greenhouse"


def test_seeing_a_job_again_only_moves_last_seen(session: Session) -> None:
    save_jobs(session, [raw_job()], NOW)
    later = NOW + timedelta(days=3)
    assert save_jobs(session, [raw_job()], later) == 0
    job = only_job(session)
    assert (job.first_seen, job.last_seen) == (NOW, later)


@pytest.mark.parametrize(
    ("first", "second", "same"),
    [
        ("Data Analyst", "data   analyst", True),
        ("Data Analyst (Intern)", "Data Analyst - Intern", True),
        ("C++ Developer", "C# Developer", False),
        ("Data Analyst", "Data Analyst II", False),
    ],
)
def test_title_matching(first: str, second: str, same: bool) -> None:
    hashes = {dedup_hash("PT Contoh", title, "Jakarta") for title in (first, second)}
    assert (len(hashes) == 1) is same


def test_hash_does_not_mix_up_fields() -> None:
    assert dedup_hash("Data", "Analyst", "") != dedup_hash("", "Data", "Analyst")


def test_database_itself_rejects_duplicates(session: Session) -> None:
    for _ in range(2):
        fields = raw_job().model_dump()
        session.add(Job(**fields, dedup_hash="same", first_seen=NOW, last_seen=NOW))
    with pytest.raises(IntegrityError):
        session.commit()


@pytest.mark.parametrize(("days", "expired"), [(13, 0), (14, 0), (15, 1)])
def test_job_expires_after_freshness_days(session: Session, days: int, expired: int) -> None:
    save_jobs(session, [raw_job()], NOW)
    assert expire_jobs(session, 14, NOW + timedelta(days=days)) == expired
    assert (only_job(session).status == JobStatus.EXPIRED) is bool(expired)


@pytest.mark.parametrize("status", [JobStatus.SAVED, JobStatus.APPLIED, JobStatus.HIDDEN])
def test_user_marks_are_never_overwritten(session: Session, status: JobStatus) -> None:
    save_jobs(session, [raw_job()], NOW)
    only_job(session).status = status
    session.commit()
    assert expire_jobs(session, 14, NOW + timedelta(days=99)) == 0
    save_jobs(session, [raw_job()], NOW + timedelta(days=100))
    assert only_job(session).status == status


def test_expired_job_returns_when_listed_again(session: Session) -> None:
    save_jobs(session, [raw_job()], NOW)
    expire_jobs(session, 14, NOW + timedelta(days=20))
    assert save_jobs(session, [raw_job()], NOW + timedelta(days=21)) == 0
    assert only_job(session).status == JobStatus.NEW


def test_local_times_are_stored_as_utc(session: Session) -> None:
    save_jobs(session, [raw_job(posted_at=datetime(2026, 12, 19, 8, 0, tzinfo=WIB))], NOW)
    session.expire_all()
    posted_at = only_job(session).posted_at
    assert posted_at == datetime(2026, 12, 19, 1, 0, tzinfo=UTC)


def test_times_without_a_zone_are_rejected(session: Session) -> None:
    naive = datetime(2026, 12, 19)
    with pytest.raises(ValidationError):
        raw_job(posted_at=naive)
    with pytest.raises(StatementError, match="needs a time zone"):
        save_jobs(session, [raw_job()], naive)


@pytest.mark.parametrize("changes", [{"title": "  "}, {"company": ""}, {"job_type": "gig"}])
def test_bad_listing_is_rejected(changes: dict[str, str]) -> None:
    with pytest.raises(ValidationError):
        raw_job(**changes)
