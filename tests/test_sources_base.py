from collections.abc import Callable

import httpx
import pytest

from jobfinder.sources.base import USER_AGENT, PoliteClient, html_to_text


class FakeTime:
    """A clock that only moves when the code under test sleeps."""

    def __init__(self) -> None:
        self.now = 0.0
        self.sleeps: list[float] = []

    def clock(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.now += seconds


Handler = Callable[[httpx.Request], httpx.Response]


def make_client(handler: Handler, time: FakeTime, **options: float) -> PoliteClient:
    return PoliteClient(
        transport=httpx.MockTransport(handler), sleep=time.sleep, clock=time.clock, **options
    )


def test_waits_between_requests_and_names_itself() -> None:
    seen: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request.headers["User-Agent"])
        return httpx.Response(200)

    time = FakeTime()
    with make_client(handler, time, min_interval=1.5) as client:
        client.get("https://example.com/a")
        client.get("https://example.com/b")
        time.now += 5
        client.get("https://example.com/c")
    assert time.sleeps == [1.5]
    assert seen == [USER_AGENT] * 3


@pytest.mark.parametrize(("statuses", "final"), [([503, 503, 200], 200), ([429, 500, 502], 502)])
def test_retries_busy_or_failing_server(statuses: list[int], final: int) -> None:
    replies = iter(statuses)
    time = FakeTime()
    with make_client(lambda _: httpx.Response(next(replies)), time) as client:
        assert client.get("https://example.com").status_code == final
    assert time.sleeps == [2.0, 4.0]


def test_does_not_retry_a_normal_error() -> None:
    calls: list[int] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(1)
        return httpx.Response(404)

    with make_client(handler, FakeTime()) as client:
        assert client.get("https://example.com").status_code == 404
    assert len(calls) == 1


def test_network_error_is_raised_after_last_attempt() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("offline", request=request)

    time = FakeTime()
    with make_client(handler, time) as client, pytest.raises(httpx.ConnectError):
        client.get("https://example.com")
    assert time.sleeps == [2.0, 4.0]


def test_html_becomes_plain_text() -> None:
    html = (
        "<p>Hello <b>world</b></p><script>x()</script><style>p{}</style>"
        "<ul><li>A</li><li>B</li></ul>"
    )
    assert html_to_text(html) == "Hello world A B"


def test_long_text_is_cut() -> None:
    assert html_to_text("<p>" + "word " * 1000 + "</p>", limit=12) == "word word wo"
