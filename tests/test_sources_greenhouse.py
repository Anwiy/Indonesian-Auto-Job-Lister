import json
import logging
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx
import pytest
from sqlmodel import Session

from jobfinder.db.repo import open_db, save_jobs
from jobfinder.sources.base import PoliteClient, SearchQuery
from jobfinder.sources.greenhouse import GreenhouseSource

FIXTURE = Path(__file__).parent / "fixtures" / "greenhouse" / "board.json"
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
        jobs = GreenhouseSource(companies, client).fetch(SearchQuery())
    return jobs, requests


def test_reads_jobs_from_a_board() -> None:
    jobs, requests = fetch(["contoh"], {"contoh": BOARD})
    assert [job.title for job in jobs] == ["Data Analyst", "Machine Learning Engineer (Remote)"]
    first = jobs[0]
    assert first.url == "https://job-boards.greenhouse.io/contoh/jobs/1001"
    assert (first.company, first.location) == ("PT Contoh Teknologi", "Jakarta, Indonesia")
    assert first.posted_at == datetime(2026, 12, 16, 2, 0, tzinfo=UTC)
    assert str(requests[0].url) == (
        "https://boards-api.greenhouse.io/v1/boards/contoh/jobs?content=true"
    )


def test_description_becomes_clean_text() -> None:
    jobs, _ = fetch(["contoh"], {"contoh": BOARD})
    assert jobs[0].description_snippet == (
        "Kami mencari Data Analyst untuk tim kami. Requirements SQL & Python 2+ years"
    )


def test_missing_fields_fall_back_sensibly() -> None:
    jobs, _ = fetch(["contoh"], {"contoh": BOARD})
    second = jobs[1]
    assert second.company == "contoh"
    assert second.posted_at == datetime(2026, 12, 17, 13, 30, tzinfo=UTC)
    assert second.description_snippet == ""


def test_listing_without_title_is_skipped(caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level(logging.WARNING):
        jobs, _ = fetch(["contoh"], {"contoh": BOARD})
    assert len(jobs) == 2
    assert "Skipping a job on Greenhouse board 'contoh'" in caplog.text


@pytest.mark.parametrize(
    ("reply", "message"),
    [
        (404, "not found. Check the name"),
        (500, "500 Internal Server Error"),
        (b"<html>not json</html>", "Skipping Greenhouse board 'broken'"),
        ({"no_jobs_key": []}, "Skipping Greenhouse board 'broken'"),
        ({"jobs": "oops"}, "unexpected response"),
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
        assert GreenhouseSource(["contoh"], client).fetch(SearchQuery()) == []
    assert "offline" in caplog.text


@pytest.mark.parametrize("name", ["../admin", "a b", "x?y=1", ""])
def test_unsafe_board_name_is_never_requested(name: str, caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level(logging.WARNING):
        jobs, requests = fetch([name], {})
    assert (jobs, requests) == ([], [])
    assert "names use only letters" in caplog.text


def test_jobs_save_to_the_database(tmp_path: Path) -> None:
    jobs, _ = fetch(["contoh"], {"contoh": BOARD})
    engine = open_db(tmp_path / "jobs.db")
    with Session(engine) as session:
        assert save_jobs(session, jobs, datetime(2026, 12, 21, tzinfo=UTC)) == 2
    engine.dispose()
