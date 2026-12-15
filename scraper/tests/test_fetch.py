"""Tests for the fetch layer: retry budget, backoff, robots, throttle."""

from __future__ import annotations

import pytest
import requests

from portalscraper.fetch import Fetcher, FetchError, RetryPolicy


class FakeResponse:
    def __init__(self, status_code: int = 200, text: str = "ok") -> None:
        self.status_code = status_code
        self.text = text
        self.headers: dict[str, str] = {}

    def raise_for_status(self) -> None:
        if self.status_code >= 400:
            raise requests.HTTPError(f"status {self.status_code}", response=self)


class FakeSession:
    """Records calls and returns a scripted sequence of results/exceptions."""

    def __init__(self, script: list) -> None:
        self.script = list(script)
        self.calls: list[str] = []
        self.headers: dict[str, str] = {}

    def get(self, url: str, **kwargs):
        self.calls.append(url)
        item = self.script.pop(0) if self.script else FakeResponse(200)
        if isinstance(item, Exception):
            raise item
        return item


def test_retries_then_succeeds():
    session = FakeSession([requests.ConnectionError("boom"), requests.ConnectionError("boom"),
                           FakeResponse(200, "page")])
    sleeps: list[float] = []
    fetcher = Fetcher(session=session, policy=RetryPolicy(attempts=4), sleep=sleeps.append,
                      min_interval=0.0, respect_robots=False)
    response = fetcher.get("https://example.com/a")
    assert response.text == "page"
    assert len(session.calls) == 3
    assert len(sleeps) == 2


def test_gives_up_after_attempts_and_names_last_error():
    session = FakeSession([requests.ConnectionError("net down")] * 3)
    fetcher = Fetcher(session=session, policy=RetryPolicy(attempts=3), sleep=lambda _: None,
                      respect_robots=False)
    with pytest.raises(FetchError) as exc:
        fetcher.get("https://example.com/a")
    assert "net down" in str(exc.value)
    assert len(session.calls) == 3


def test_server_error_status_is_retried():
    session = FakeSession([FakeResponse(503), FakeResponse(200)])
    fetcher = Fetcher(session=session, policy=RetryPolicy(attempts=2), sleep=lambda _: None,
                      respect_robots=False)
    assert fetcher.get("https://example.com/a").status_code == 200


def test_backoff_is_bounded_and_jittered():
    policy = RetryPolicy(attempts=5, base_delay=0.5, max_delay=2.0, jitter=0.1)
    delays = [policy.delay_for(i) for i in range(8)]
    assert delays[0] < delays[1] < delays[2]
    assert all(d <= 2.1 for d in delays)
    assert len(set(delays)) > 1  # jitter keeps retries from synchronizing


def test_robots_disallow_blocks_before_any_request():
    session = FakeSession([FakeResponse(200)])

    class Parser:
        def can_fetch(self, ua, url):
            return False

        def read(self):
            return None

        def set_url(self, url):
            return None

    fetcher = Fetcher(session=session, sleep=lambda _: None)
    fetcher._robots["https://example.com"] = Parser()
    with pytest.raises(FetchError) as exc:
        fetcher.get("https://example.com/secret")
    assert "robots" in str(exc.value)
    assert session.calls == []


def test_throttle_waits_between_hits_to_same_host():
    session = FakeSession([FakeResponse(), FakeResponse()])
    sleeps: list[float] = []
    fetcher = Fetcher(session=session, min_interval=5.0, sleep=sleeps.append,
                      respect_robots=False)
    fetcher.get("https://example.com/1")
    fetcher.get("https://example.com/2")
    assert sleeps and sleeps[0] > 0


def test_client_error_is_not_retried():
    session = FakeSession([FakeResponse(404), FakeResponse(200)])
    sleeps: list[float] = []
    fetcher = Fetcher(session=session, policy=RetryPolicy(attempts=4), sleep=sleeps.append,
                      min_interval=0.0, respect_robots=False)
    with pytest.raises(FetchError) as exc:
        fetcher.get("https://example.com/missing")
    assert "HTTP 404" in str(exc.value)
    assert len(session.calls) == 1  # a 404 will not heal itself
    assert sleeps == []


def test_retry_after_header_is_honoured_and_capped():
    class Headers(dict):
        pass

    response = FakeResponse(429)
    response.headers = Headers({"Retry-After": "7"})
    session = FakeSession([response, FakeResponse(200)])
    sleeps: list[float] = []
    fetcher = Fetcher(session=session, policy=RetryPolicy(attempts=2), sleep=sleeps.append,
                      min_interval=0.0, respect_robots=False)
    fetcher.get("https://example.com/a")
    assert sleeps == [7.0]

    stalled = FakeResponse(429)
    stalled.headers = Headers({"Retry-After": "9999"})
    fetcher = Fetcher(session=FakeSession([stalled, FakeResponse(200)]),
                      policy=RetryPolicy(attempts=2), sleep=sleeps.append,
                      min_interval=0.0, respect_robots=False)
    fetcher.get("https://example.com/a")
    assert sleeps[-1] == 30.0  # capped so one host cannot stall the job
