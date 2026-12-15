"""Extraction layer: turn a listing page into records, and find the next page."""

from __future__ import annotations

from typing import Mapping
from urllib.parse import urljoin

from bs4 import BeautifulSoup


def parse_listing(html: str, page_url: str, source: str) -> list[Mapping[str, object]]:
    """Parse one page of quotes.toscrape.com-shaped markup into records.

    The selectors are plain CSS, so swapping them for another site is a
    one-function change rather than a rewrite.
    """
    soup = BeautifulSoup(html, "html.parser")
    records: list[Mapping[str, object]] = []
    for card in soup.select("div.quote"):
        text_el = card.select_one("span.text")
        author_el = card.select_one("small.author")
        if text_el is None or author_el is None:
            continue  # malformed card: skip loudly, never guess a value
        tags = [t.get_text(strip=True) for t in card.select("a.tag")]
        records.append(
            {
                "source": source,
                "text": text_el.get_text(strip=True),
                "author": author_el.get_text(strip=True),
                "tags": tags,
                "url": page_url,
            }
        )
    return records


def next_page(html: str, page_url: str) -> str | None:
    soup = BeautifulSoup(html, "html.parser")
    link = soup.select_one("li.next > a")
    if link is None or not link.get("href"):
        return None
    return urljoin(page_url, link["href"])


def rows_per_page(html: str, page_url: str, source: str) -> tuple[list[Mapping[str, object]], str | None]:
    return parse_listing(html, page_url, source), next_page(html, page_url)
