"""Fetching layer: bounded retries with jitter, per-host rate limit, robots check."""

from __future__ import annotations

import logging
import random
import time
import urllib.robotparser
from dataclasses import dataclass
from typing import Any, Protocol
from urllib.parse import urlparse

import requests

log = logging.getLogger(__name__)


class SessionLike(Protocol):
    """Minimal session surface, so tests can inject a fake without subclassing."""

    headers: dict[str, str]

    def get(self, url: str, **kwargs: Any) -> Any: ...


RETRYABLE_STATUS = frozenset({408, 425, 429, 500, 502, 503, 504})


class FetchError(RuntimeError):
    """Raised when every retry attempt failed, or when a status is not retryable."""


@dataclass
class RetryPolicy:
    attempts: int = 4
    base_delay: float = 0.5
    max_delay: float = 8.0
    jitter: float = 0.25

    def delay_for(self, attempt: int) -> float:
        """Exponential backoff capped at max_delay, with +/- jitter."""
        raw = min(self.base_delay * (2**attempt), self.max_delay)
        return max(0.0, raw + random.uniform(-self.jitter, self.jitter))


class Fetcher:
    """HTTP client that respects robots.txt, throttles per host, and retries."""

    def __init__(
        self,
        session: SessionLike | None = None,
        policy: RetryPolicy | None = None,
        min_interval: float = 1.0,
        user_agent: str = "PortfolioBot/1.0 (+contact: example@example.com)",
        respect_robots: bool = True,
        sleep=time.sleep,
    ) -> None:
        self.session = session or requests.Session()
        self.session.headers["User-Agent"] = user_agent
        self.policy = policy or RetryPolicy()
        self.min_interval = min_interval
        self.respect_robots = respect_robots
        self._sleep = sleep
        self._last_hit: dict[str, float] = {}
        self._robots: dict[str, urllib.robotparser.RobotFileParser] = {}

    def _throttle(self, host: str) -> None:
        last = self._last_hit.get(host)
        if last is None:
            return
        wait = self.min_interval - (time.monotonic() - last)
        if wait > 0:
            self._sleep(wait)

    def _allowed(self, url: str) -> bool:
        if not self.respect_robots:
            return True
        parsed = urlparse(url)
        root = f"{parsed.scheme}://{parsed.netloc}"
        parser = self._robots.get(root)
        if parser is None:
            parser = urllib.robotparser.RobotFileParser()
            parser.set_url(f"{root}/robots.txt")
            try:
                parser.read()
            except Exception as exc:  # unreachable robots.txt is not a hard stop
                log.warning("robots.txt unreadable for %s: %s", root, exc)
                parser = None
            self._robots[root] = parser
        if parser is None:
            return True
        return parser.can_fetch(self.session.headers["User-Agent"], url)

    def get(self, url: str, **kwargs) -> requests.Response:
        if not self._allowed(url):
            raise FetchError(f"blocked by robots.txt: {url}")
        host = urlparse(url).netloc
        last_error: Exception | None = None
        for attempt in range(self.policy.attempts):
            self._throttle(host)
            requested_at = time.monotonic()
            wait_hint: float | None = None
            try:
                response = self.session.get(url, timeout=15, **kwargs)
            except requests.RequestException as exc:
                last_error = exc
            else:
                status = response.status_code
                if status < 400:
                    self._last_hit[host] = requested_at
                    return response
                last_error = requests.HTTPError(f"status {status}", response=response)
                if status not in RETRYABLE_STATUS:
                    # 404/403 will not fix themselves; retrying only wastes the budget.
                    raise FetchError(f"HTTP {status} for {url}") from None
                wait_hint = self._retry_after(response)
            self._last_hit[host] = requested_at
            if attempt == self.policy.attempts - 1:
                break
            delay = wait_hint if wait_hint is not None else self.policy.delay_for(attempt)
            log.warning("fetch failed (%s), retry %d/%d in %.2fs", last_error, attempt + 1,
                        self.policy.attempts - 1, delay)
            self._sleep(delay)
        raise FetchError(f"all {self.policy.attempts} attempts failed for {url}: {last_error}")

    @staticmethod
    def _retry_after(response: requests.Response) -> float | None:
        """Honour a server Retry-After header, capped so one bad host cannot stall a job."""
        raw = response.headers.get("Retry-After") if hasattr(response, "headers") else None
        if not raw:
            return None
        try:
            return min(float(raw), 30.0)
        except (TypeError, ValueError):
            return None
