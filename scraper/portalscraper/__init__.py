"""Resilient, idempotent page scraper."""

from __future__ import annotations

import logging

from .fetch import Fetcher, FetchError, RetryPolicy
from .spider import next_page, parse_listing, rows_per_page
from .store import Store, make_key

__all__ = [
    "Fetcher",
    "FetchError",
    "RetryPolicy",
    "Store",
    "make_key",
    "next_page",
    "parse_listing",
    "rows_per_page",
    "configure_logging",
]

__version__ = "1.0.0"


def configure_logging(level: str = "INFO") -> None:
    logging.basicConfig(
        level=getattr(logging, level.upper(), logging.INFO),
        format="%(asctime)s %(levelname)-7s %(name)s: %(message)s",
    )
