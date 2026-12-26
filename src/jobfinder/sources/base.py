"""What every job source shares: the BaseSource interface, a polite HTTP client and text helpers."""

import re
import time
from abc import ABC, abstractmethod
from collections.abc import Callable, Mapping
from importlib.metadata import version
from types import TracebackType
from typing import ClassVar, Self

import httpx
from pydantic import BaseModel, ConfigDict
from selectolax.lexbor import LexborHTMLParser

from jobfinder.db.models import RawJob

USER_AGENT = f"jobfinder/{version('jobfinder')} (open-source job finder)"
SNIPPET_CHARS = 2000
RETRY_STATUSES = frozenset({429, 500, 502, 503, 504})


class SearchQuery(BaseModel):
    """What the user is looking for. Sources that can search use it; feeds of one company don't."""

    model_config = ConfigDict(frozen=True)

    roles: tuple[str, ...] = ()
    locations: tuple[str, ...] = ()


class BaseSource(ABC):
    """One job site. fetch() must fail soft: log a broken page or listing and carry on."""

    name: ClassVar[str]
    requires_browser: ClassVar[bool] = False

    @abstractmethod
    def fetch(self, query: SearchQuery) -> list[RawJob]: ...


class PoliteClient:
    """An HTTP client that names itself, waits between requests and retries brief failures."""

    def __init__(
        self,
        min_interval: float = 1.0,
        attempts: int = 3,
        backoff: float = 2.0,
        transport: httpx.BaseTransport | None = None,
        sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._client = httpx.Client(
            headers={"User-Agent": USER_AGENT},
            timeout=30.0,
            follow_redirects=True,
            transport=transport or _ipv4_transport(),
        )
        self._min_interval = min_interval
        self._attempts = attempts
        self._backoff = backoff
        self._sleep = sleep
        self._clock = clock
        self._last_request: float | None = None

    def get(self, url: str, params: Mapping[str, str] | None = None) -> httpx.Response:
        """GET a URL, retrying network errors and 429/5xx answers with growing pauses."""
        for attempt in range(1, self._attempts + 1):
            try:
                response = self._send(url, params)
            except httpx.TransportError:
                if attempt == self._attempts:
                    raise
            else:
                if response.status_code not in RETRY_STATUSES or attempt == self._attempts:
                    return response
            self._sleep(self._backoff * 2 ** (attempt - 1))
        raise AssertionError("unreachable")

    def close(self) -> None:
        self._client.close()

    def __enter__(self) -> Self:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        self.close()

    def _send(self, url: str, params: Mapping[str, str] | None) -> httpx.Response:
        if self._last_request is not None:
            wait = self._min_interval - (self._clock() - self._last_request)
            if wait > 0:
                self._sleep(wait)
        try:
            return self._client.get(url, params=params)
        finally:
            self._last_request = self._clock()


def _ipv4_transport() -> httpx.HTTPTransport:
    """Connect over IPv4. httpx doesn't fall back from a slow IPv6 route the way browsers do,
    and on some networks that made one download take 86 seconds instead of 1.4."""
    return httpx.HTTPTransport(local_address="0.0.0.0")


def html_to_text(html: str, limit: int = SNIPPET_CHARS) -> str:
    """Turn an HTML job description into plain text, cut to `limit` characters."""
    tree = LexborHTMLParser(html)
    for node in tree.css("script, style"):
        node.decompose()
    text = re.sub(r"\s+", " ", tree.text(separator=" ")).strip()
    return text[:limit].rstrip()
