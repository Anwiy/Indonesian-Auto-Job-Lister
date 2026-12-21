from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from sqlmodel import Session

from jobfinder.db.models import Confidence, Job, JobStatus, ScoreStatus
from jobfinder.db.repo import open_db
from jobfinder.job_list import (
    JobFilters,
    escape_markdown,
    list_jobs,
    safe_url,
    salary_text,
    score_badge,
    set_status,
    source_names,
)

NOW = datetime(2026, 12, 21, 12, 0, tzinfo=UTC)


@pytest.fixture
def session(tmp_path: Path) -> Iterator[Session]:
    engine = open_db(tmp_path / "jobs.db")
    with Session(engine) as session:
        yield session
    engine.dispose()


def make_job(title: str, **changes: Any) -> Job:
    fields: dict[str, Any] = {
        "dedup_hash": title,
        "source": "greenhouse",
        "url": f"https://example.com/{title}",
        "title": title,
        "company": "PT Contoh",
        "location": "Jakarta",
        "first_seen": NOW,
        "last_seen": NOW,
    }
    if "score" in changes:
        fields["score_status"] = ScoreStatus.SCORED
    return Job(**(fields | changes))


def add(session: Session, *jobs: Job) -> None:
    session.add_all(jobs)
    session.commit()


def titles(session: Session, **filters: Any) -> list[str]:
    return [job.title for job in list_jobs(session, JobFilters(**filters), NOW)]


def test_best_score_first_and_unscored_last(session: Session) -> None:
    add(
        session,
        make_job("unscored, new", first_seen=NOW),
        make_job("low", score=40),
        make_job("high", score=90),
        make_job("unscored, older", first_seen=NOW - timedelta(days=2)),
        make_job("middle", score=60),
    )
    assert titles(session) == ["high", "middle", "low", "unscored, new", "unscored, older"]


def test_hidden_and_expired_jobs_are_left_out_by_default(session: Session) -> None:
    add(
        session,
        *(make_job(status.value, status=status) for status in JobStatus),
    )
    assert sorted(titles(session)) == ["applied", "new", "saved"]
    assert titles(session, statuses=(JobStatus.HIDDEN,)) == ["hidden"]


def test_minimum_score(session: Session) -> None:
    add(session, make_job("high", score=80), make_job("low", score=30), make_job("unscored"))
    assert titles(session, min_score=50) == ["high", "unscored"]
    assert titles(session, min_score=50, include_unscored=False) == ["high"]


def test_source_filter(session: Session) -> None:
    add(session, make_job("a", source="greenhouse"), make_job("b", source="lever"))
    assert titles(session, sources=("lever",)) == ["b"]
    assert source_names(session) == ["greenhouse", "lever"]


def test_job_type_filter_keeps_unknown_types(session: Session) -> None:
    add(
        session,
        make_job("intern", job_type="intern"),
        make_job("contract", job_type="contract"),
        make_job("unknown"),
    )
    assert sorted(titles(session, job_types=("intern",))) == ["intern", "unknown"]


def test_location_filter_ignores_case_and_wildcards(session: Session) -> None:
    add(
        session,
        make_job("jakarta", location="South Jakarta, Indonesia"),
        make_job("remote", location="Remote, United Kingdom"),
        make_job("percent", location="100% remote"),
    )
    assert titles(session, location=" JAKARTA ") == ["jakarta"]
    assert titles(session, location="%") == ["percent"]


def test_first_seen_filter(session: Session) -> None:
    add(
        session,
        make_job("today", first_seen=NOW),
        make_job("last month", first_seen=NOW - timedelta(days=30)),
    )
    assert titles(session, seen_within_days=7) == ["today"]


def test_salary_filter_uses_posted_then_estimate_and_keeps_unknown(session: Session) -> None:
    add(
        session,
        make_job("posted high", salary_max=15_000_000, salary_currency="IDR"),
        make_job("posted low", salary_min=4_000_000, salary_currency="IDR"),
        make_job("estimate high", salary_estimate_max=12_000_000, salary_estimate_currency="IDR"),
        make_job("estimate low", salary_estimate_max=5_000_000, salary_estimate_currency="IDR"),
        make_job("other currency", salary_max=1_000, salary_currency="USD"),
        make_job("unknown"),
    )
    kept = titles(session, min_salary=10_000_000, currency="IDR")
    assert sorted(kept) == ["estimate high", "other currency", "posted high", "unknown"]


def test_set_status(session: Session) -> None:
    job = make_job("a")
    add(session, job)
    assert set_status(session, job.id, JobStatus.SAVED)
    session.refresh(job)
    assert job.status == JobStatus.SAVED
    assert not set_status(session, 9999, JobStatus.SAVED)


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        ("https://boards.greenhouse.io/x/jobs/1", "https://boards.greenhouse.io/x/jobs/1"),
        (" http://example.com/job ", "http://example.com/job"),
        ("javascript:alert(1)", None),
        ("javascript://evil.example/%0Aalert(1)", None),
        ("ftp://example.com/job", None),
        ("JavaScript:alert(1)", None),
        ("file:///C:/Windows", None),
        ("data:text/html,hi", None),
        ("https://", None),
        ("", None),
    ],
)
def test_only_web_links_become_buttons(url: str, expected: str | None) -> None:
    assert safe_url(url) == expected


@pytest.mark.parametrize(
    "text",
    [
        "[Apply here](https://evil.example)",
        "![img](https://evil.example/x.png)",
        "**bold** _it_ `code` <b>html</b> :red[colour] $x^2$",
        "# heading\n- list",
    ],
)
def test_escaped_text_has_no_formatting_left(text: str) -> None:
    escaped = escape_markdown(text)
    assert "\n" not in escaped
    for char in "[]()!*_`<>:$#-":
        assert escaped.count(char) == escaped.count("\\" + char), (char, escaped)


def test_escaping_keeps_the_words() -> None:
    assert escape_markdown("C++ & C# dev") == r"C\+\+ \& C\# dev"


@pytest.mark.parametrize(
    ("changes", "badge"),
    [
        ({"score": 85}, ":green-background[**85**]"),
        ({"score": 80}, ":green-background[**80**]"),
        ({"score": 79}, ":orange-background[**79**]"),
        ({"score": 50}, ":orange-background[**50**]"),
        ({"score": 49}, ":red-background[**49**]"),
        ({}, ":gray-background[not scored yet]"),
        ({"score_status": ScoreStatus.FAILED}, ":gray-background[could not be scored]"),
    ],
)
def test_score_badge(changes: dict[str, Any], badge: str) -> None:
    assert score_badge(make_job("a", **changes)) == badge


@pytest.mark.parametrize(
    ("changes", "text"),
    [
        (
            {"salary_min": 8_000_000, "salary_max": 12_000_000, "salary_currency": "IDR"},
            "Posted salary: IDR 8,000,000 – 12,000,000",
        ),
        ({"salary_max": 5_000, "salary_currency": "USD"}, "Posted salary: USD 5,000"),
        (
            {
                "salary_min": 9_000_000,
                "salary_max": 9_000_000,
                "salary_currency": "IDR",
                "salary_estimate_min": 1,
                "salary_estimate_currency": "IDR",
            },
            "Posted salary: IDR 9,000,000",
        ),
        (
            {
                "salary_estimate_min": 10_000_000,
                "salary_estimate_max": 14_000_000,
                "salary_estimate_currency": "IDR",
                "salary_estimate_confidence": Confidence.LOW,
            },
            "Estimated salary (LLM guess, low confidence): IDR 10,000,000 – 14,000,000 a month",
        ),
        ({}, "No salary information"),
    ],
)
def test_salary_text_labels_estimates(changes: dict[str, Any], text: str) -> None:
    assert salary_text(make_job("a", **changes)) == text
