"""Greenhouse public job boards.

Method: Greenhouse's official Job Board API (boards-api.greenhouse.io), which is public and
needs no key. Its robots.txt (checked 2026-12-21) only disallows /embed/. One request per
company board, e.g. https://boards-api.greenhouse.io/v1/boards/<name>/jobs?content=true
"""

import html
import logging
import re
from typing import Any

import httpx
from pydantic import ValidationError

from jobfinder.db.models import RawJob
from jobfinder.sources.base import BaseSource, PoliteClient, SearchQuery, html_to_text

BOARD_URL = "https://boards-api.greenhouse.io/v1/boards/{board}/jobs"
BOARD_NAME = re.compile(r"^[A-Za-z0-9_-]+$")

log = logging.getLogger(__name__)


class GreenhouseSource(BaseSource):
    """Every open job on the Greenhouse boards listed in config.yaml."""

    name = "greenhouse"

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
            log.warning(
                "Skipping Greenhouse board %r: names use only letters, digits, - and _", board
            )
            return []
        try:
            response = self._client.get(BOARD_URL.format(board=board), params={"content": "true"})
            if response.status_code == 404:
                log.warning("Greenhouse board %r not found. Check the name in config.yaml.", board)
                return []
            response.raise_for_status()
            listings = response.json()["jobs"]
        except (httpx.HTTPError, ValueError, KeyError, TypeError) as error:
            log.warning("Skipping Greenhouse board %r: %s", board, error)
            return []
        if not isinstance(listings, list):
            log.warning("Skipping Greenhouse board %r: unexpected response", board)
            return []
        return [job for listing in listings if (job := _to_raw_job(listing, board))]


def _to_raw_job(listing: Any, board: str) -> RawJob | None:
    """Convert one listing, or log and return None if it is missing something we need."""
    try:
        return RawJob(
            source="greenhouse",
            url=listing["absolute_url"],
            title=listing["title"],
            company=listing.get("company_name") or board,
            location=(listing.get("location") or {}).get("name") or "",
            description_snippet=html_to_text(html.unescape(listing.get("content") or "")),
            posted_at=listing.get("first_published") or listing.get("updated_at"),
        )
    except (KeyError, TypeError, AttributeError, ValidationError) as error:
        log.warning("Skipping a job on Greenhouse board %r: %s", board, error)
        return None
