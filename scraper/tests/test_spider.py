"""Tests for parsing and pagination, plus an end-to-end crawl against a fake site."""

from __future__ import annotations

from portalscraper.spider import next_page, parse_listing, rows_per_page
from portalscraper.store import Store
from portalscraper.cli import crawl
from portalscraper.fetch import Fetcher, RetryPolicy

PAGE = """
<html><body>
<div class="quote">
  <span class="text">“Simplicity is prerequisite for reliability.”</span>
  <small class="author">Edsger W. Dijkstra</small>
  <a class="tag">simplicity</a><a class="tag">engineering</a>
</div>
<div class="quote">
  <span class="text">“Make it work, make it right, make it fast.”</span>
  <small class="author">Kent Beck</small>
</div>
<div class="quote"><span class="text">broken card without author</span></div>
<ul class="pager"><li class="next"><a href="/page/2/">Next</a></li></ul>
</body></html>
"""

LAST = """
<html><body><div class="quote">
  <span class="text">“Done is better than perfect.”</span>
  <small class="author">Sheryl Sandberg</small>
</div></body></html>
"""


def test_parse_skips_malformed_cards():
    rows = parse_listing(PAGE, "https://example.com/page/1/", "https://example.com")
    assert len(rows) == 2
    assert rows[0]["author"] == "Edsger W. Dijkstra"
    assert rows[0]["tags"] == ["simplicity", "engineering"]
    assert rows[1]["tags"] == []
    assert all(r["url"] == "https://example.com/page/1/" for r in rows)


def test_next_page_relative_to_current():
    assert next_page(PAGE, "https://example.com/page/1/") == "https://example.com/page/2/"
    assert next_page(LAST, "https://example.com/page/9/") is None


def test_rows_per_page_returns_next():
    rows, nxt = rows_per_page(PAGE, "https://example.com/page/1/", "src")
    assert len(rows) == 2
    assert nxt is not None and nxt.endswith("/page/2/")


class FakeResponse:
    def __init__(self, text: str) -> None:
        self.text = text
        self.status_code = 200

    def raise_for_status(self) -> None:
        return None


class FakeSession:
    def __init__(self, pages: dict[str, str]) -> None:
        self.pages = pages
        self.headers: dict[str, str] = {}

    def get(self, url: str, **kwargs):
        if url not in self.pages:
            raise AssertionError(f"unexpected url {url}")
        return FakeResponse(self.pages[url])


def test_crawl_is_idempotent_across_reruns(tmp_path):
    site = {"https://example.com/page/1/": PAGE, "https://example.com/page/2/": LAST}
    store = Store(tmp_path / "t.db")
    fetcher = Fetcher(session=FakeSession(site), policy=RetryPolicy(attempts=1),
                      sleep=lambda _: None, respect_robots=False)
    first = crawl("https://example.com/page/1/", 5, store, fetcher)
    assert first["pages"] == 2 and first["new_rows"] == 3
    second = crawl("https://example.com/page/1/", 5, store, fetcher)
    assert second["new_rows"] == 0 and second["updated_rows"] == 3
    assert store.count("https://example.com/page/1/") == 3
    store.close()


def test_crawl_stops_at_max_pages(tmp_path):
    site = {"https://example.com/page/1/": PAGE, "https://example.com/page/2/": LAST}
    store = Store(tmp_path / "t.db")
    fetcher = Fetcher(session=FakeSession(site), policy=RetryPolicy(attempts=1),
                      sleep=lambda _: None, respect_robots=False)
    summary = crawl("https://example.com/page/1/", 1, store, fetcher)
    assert summary["pages"] == 1 and summary["new_rows"] == 2
    store.close()
