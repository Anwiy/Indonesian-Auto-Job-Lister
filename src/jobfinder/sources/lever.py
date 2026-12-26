"""Lever public job boards.

Method: Lever's official Postings API (api.lever.co), which is public and needs no key. Its
robots.txt (checked 2026-12-27) allows everything and asks for 1 second between requests, which
PoliteClient already waits. One request per company board, e.g.
https://api.lever.co/v0/postings/<name>?mode=json
"""

import logging
import re
from typing import Any

import httpx
from pydantic import ValidationError

from jobfinder.config import JobType
from jobfinder.db.models import RawJob
from jobfinder.sources.base import BaseSource, PoliteClient, SearchQuery, html_to_text

BOARD_URL = "https://api.lever.co/v0/postings/{board}"
BOARD_NAME = re.compile(r"^[A-Za-z0-9_-]+$")

# Companies write the commitment freely: "Permanent", "Full Time", "Fixed term", "Freelancer"...
CONTRACT = re.compile(r"\b(contract|contractor|freelancer?|fixed[- ]term|temporary)\b", re.I)
FULL_TIME = re.compile(r"\b(full[- ]time|permanent)\b", re.I)
INTERN = re.compile(r"\bintern(ship)?\b", re.I)
PART_TIME = re.compile(r"\bpart[- ]time\b", re.I)

log = logging.getLogger(__name__)


class LeverSource(BaseSource):
    """Every open job on the Lever boards listed in config.yaml."""

    name = "lever"

    def __init__(self, companies: list[str], client: PoliteClient) -> None:
        self._companies = companies
        self._client = client

    def fetch(self, query: SearchQuery) -> list[RawJob]:
        """Return all jobs from each board. Filtering by the query happens later, in prefilter."""
        jobs: list[RawJob] = []
        for board in self._companies:
            jobs.extend(self._fetch_board(board))
        return jobs

    def _fetch_board(self, board: str) -> list[RawJob]:
        if not BOARD_NAME.match(board):
            log.warning("Skipping Lever board %r: names use only letters, digits, - and _", board)
            return []
        try:
            response = self._client.get(BOARD_URL.format(board=board), params={"mode": "json"})
            if response.status_code == 404:
                log.warning(
                    "Lever board %r not found. Check the name in config.yaml, including capitals.",
                    board,
                )
                return []
            response.raise_for_status()
            listings = response.json()
        except (httpx.HTTPError, ValueError) as error:
            log.warning("Skipping Lever board %r: %s", board, error)
            return []
        if not isinstance(listings, list):
            log.warning("Skipping Lever board %r: unexpected response", board)
            return []
        return [job for listing in listings if (job := _to_raw_job(listing, board))]


def _to_raw_job(listing: Any, board: str) -> RawJob | None:
    """Convert one listing, or log and return None if it is missing something we need."""
    try:
        categories = listing.get("categories") or {}
        return RawJob(
            source="lever",
            url=listing["hostedUrl"],
            title=listing["text"],
            company=board,  # Lever doesn't give the company's display name
            location=_location(categories, listing.get("workplaceType")),
            job_type=_job_type(categories.get("commitment") or ""),
            description_snippet=html_to_text(_description(listing)),
            posted_at=listing.get("createdAt"),  # milliseconds since 1970; pydantic converts it
            **_monthly_salary(listing.get("salaryRange") or {}),
        )
    except (KeyError, TypeError, AttributeError, ValidationError) as error:
        log.warning("Skipping a job on Lever board %r: %s", board, error)
        return None


def _location(categories: dict[str, Any], workplace: str | None) -> str:
    """All the job's places, plus "Remote", so either can match the user's locations."""
    places = categories.get("allLocations") or [categories.get("location")]
    text = "; ".join(place for place in places if place)
    if workplace == "remote" and "remote" not in text.lower():
        return f"{text} (Remote)" if text else "Remote"
    return text


def _job_type(commitment: str) -> JobType | None:
    """None when unclear ("Full Time or Contract"), because unknown types are never filtered out."""
    if INTERN.search(commitment):
        return "intern"
    contract, full_time = CONTRACT.search(commitment), FULL_TIME.search(commitment)
    if contract and not full_time:
        return "contract"
    if full_time and not contract and not PART_TIME.search(commitment):
        return "full-time"
    return None


def _description(listing: dict[str, Any]) -> str:
    """Duties and requirements first, because long text is cut and they matter most for scoring."""
    sections = [f"{part['text']} {part['content']}" for part in listing.get("lists") or []]
    body = listing.get("descriptionBody") or listing.get("description") or ""
    return " ".join([*sections, body])


def _monthly_salary(salary: dict[str, Any]) -> dict[str, Any]:
    """The posted range if it is monthly, like min_salary. Yearly and hourly pay are left out."""
    if salary.get("interval") != "per-month-salary":
        return {}
    low, high = salary.get("min"), salary.get("max")
    return {
        "salary_min": round(low) if low else None,
        "salary_max": round(high) if high else None,
        "salary_currency": salary.get("currency"),
    }
