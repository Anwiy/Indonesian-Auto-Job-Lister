import json
import logging
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx
import pytest
from sqlmodel import Session

from jobfinder.config import SourceConfig
from jobfinder.db.repo import open_db, save_jobs
from jobfinder.sources import build_sources
from jobfinder.sources.base import SNIPPET_CHARS, PoliteClient, SearchQuery
from jobfinder.sources.lever import LeverSource

FIXTURE = Path(__file__).parent / "fixtures" / "lever" / "board.json"
BOARD = json.loads(FIXTURE.read_text(encoding="utf-8"))


def fetch(companies: list[str], routes: dict[str, Any]) -> tuple[list, list[httpx.Request]]:
    """Run the source against fake boards: route values are JSON, a status code, or bytes."""
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        reply = routes[request.url.path.split("/")[3]]
        if isinstance(reply, int):
            return httpx.Response(reply)
        if isinstance(reply, bytes):
            return httpx.Response(200, content=reply)
        return httpx.Response(200, json=reply)

    client = PoliteClient(transport=httpx.MockTransport(handler), sleep=lambda _: None)
    with client:
        jobs = LeverSource(companies, client).fetch(SearchQuery())
    return jobs, requests


def fetch_one(**changes: Any) -> Any:
    """The first fixture job, with some of its fields replaced."""
    jobs, _ = fetch(["contoh"], {"contoh": [BOARD[0] | changes]})
    return jobs[0]


def test_reads_jobs_from_a_board() -> None:
    jobs, requests = fetch(["contoh"], {"contoh": BOARD})
    assert [job.title for job in jobs] == ["Data Analyst", "Machine Learning Intern"]
    first = jobs[0]
    assert first.url == "https://jobs.lever.co/contoh/a1"
    assert (first.source, first.company) == ("lever", "contoh")
    assert first.posted_at == datetime(2026, 12, 16, 3, 0, tzinfo=UTC)
    assert str(requests[0].url) == "https://api.lever.co/v0/postings/contoh?mode=json"


def test_description_puts_requirements_first_and_skips_the_company_intro() -> None:
    assert fetch_one().description_snippet == (
        "What you will do Build dashboards What you will need SQL & Python 2+ years "
        "Kami mencari Data Analyst ."
    )


def test_long_body_does_not_push_out_requirements() -> None:
    snippet = fetch_one(descriptionBody="<p>" + "x" * 5000 + "</p>").description_snippet
    assert "SQL & Python" in snippet
    assert len(snippet) <= SNIPPET_CHARS


def test_missing_fields_fall_back_sensibly() -> None:
    jobs, _ = fetch(["contoh"], {"contoh": BOARD})
    second = jobs[1]
    assert second.description_snippet == "Learn with us."
    assert second.posted_at is None


@pytest.mark.parametrize(
    ("categories", "workplace", "expected"),
    [
        ({"location": "Jakarta", "allLocations": ["Jakarta", "Bali"]}, "onsite", "Jakarta; Bali"),
        ({"location": "Jakarta"}, "hybrid", "Jakarta"),
        ({"location": "Jakarta"}, "remote", "Jakarta (Remote)"),
        ({"location": "Remote - Asia"}, "remote", "Remote - Asia"),
        ({}, "remote", "Remote"),
        (None, "unspecified", ""),
    ],
)
def test_location(categories: Any, workplace: str, expected: str) -> None:
    assert fetch_one(categories=categories, workplaceType=workplace).location == expected


@pytest.mark.parametrize(
    ("commitment", "expected"),
    [
        ("Full-time", "full-time"),
        ("Regular Full Time (Salary)", "full-time"),
        ("Permanent", "full-time"),
        ("Internship", "intern"),
        ("Intern", "intern"),
        ("Freelancer", "contract"),
        ("Fixed-Term", "contract"),
        ("Temporary, Part-time", "contract"),
        ("Full Time or Contract", None),
        ("Permanent, Part-time", None),
        ("International", None),
        ("Mid Level", None),
        (None, None),
    ],
)
def test_job_type(commitment: str | None, expected: str | None) -> None:
    assert fetch_one(categories={"commitment": commitment}).job_type == expected


def test_only_monthly_salary_is_kept() -> None:
    jobs, _ = fetch(["contoh"], {"contoh": BOARD})
    salaries = [(job.salary_min, job.salary_max, job.salary_currency) for job in jobs]
    assert salaries == [(8_000_000, 12_000_000, "IDR"), (None, None, None)]


def test_listing_without_title_is_skipped(caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level(logging.WARNING):
        jobs, _ = fetch(["contoh"], {"contoh": [*BOARD, "not a job"]})
    assert len(jobs) == 2
    assert caplog.text.count("Skipping a job on Lever board 'contoh'") == 2


@pytest.mark.parametrize(
    ("reply", "message"),
    [
        (404, "including capitals"),
        (500, "500 Internal Server Error"),
        (b"<html>not json</html>", "Skipping Lever board 'broken'"),
        ({"ok": False}, "unexpected response"),
    ],
)
def test_broken_board_is_skipped_and_others_still_load(
    reply: Any, message: str, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level(logging.WARNING):
        jobs, _ = fetch(["broken", "contoh"], {"broken": reply, "contoh": BOARD})
    assert len(jobs) == 2
    assert message in caplog.text


def test_network_failure_is_skipped(caplog: pytest.LogCaptureFixture) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("offline", request=request)

    client = PoliteClient(transport=httpx.MockTransport(handler), sleep=lambda _: None)
    with client, caplog.at_level(logging.WARNING):
        assert LeverSource(["contoh"], client).fetch(SearchQuery()) == []
    assert "offline" in caplog.text


@pytest.mark.parametrize("name", ["../admin", "a b", "x?y=1", ""])
def test_unsafe_board_name_is_never_requested(name: str, caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level(logging.WARNING):
        jobs, requests = fetch([name], {})
    assert (jobs, requests) == ([], [])
    assert "names use only letters" in caplog.text


def test_enabled_in_config_builds_the_source() -> None:
    with PoliteClient() as client:
        sources = build_sources({"lever": SourceConfig(companies=["contoh"])}, client)
    assert [type(source) for source in sources] == [LeverSource]


def test_jobs_save_to_the_database(tmp_path: Path) -> None:
    jobs, _ = fetch(["contoh"], {"contoh": BOARD})
    engine = open_db(tmp_path / "jobs.db")
    with Session(engine) as session:
        assert save_jobs(session, jobs, datetime(2026, 12, 27, tzinfo=UTC)) == 2
    engine.dispose()
