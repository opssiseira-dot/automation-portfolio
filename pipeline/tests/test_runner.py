"""Tests: a crash must resume, not restart, and alerts must fire once per change."""

from __future__ import annotations

import pytest

from portalscraper.fetch import FetchError
from portalscraper.store import Store

from pipeline.notify import ConsoleNotifier
from pipeline.runner import Runner, Source
from pipeline.state import SourceState


def page_html(page: int, has_next: bool = True) -> str:
    quotes = "".join(
        f'<div class="quote"><span class="text">quote {page}-{i}</span>'
        f'<small class="author">author {page}-{i}</small>'
        f'<a class="tag">tag{i}</a></div>'
        for i in range(3)
    )
    nxt = f'<li class="next"><a href="/page/{page + 1}/">Next</a></li>' if has_next else ""
    return f'<html><body>{quotes}{nxt}</body></html>'


class FakeFetcher:
    def __init__(self, pages: dict[str, str], fail_on: set[str] | None = None) -> None:
        self.pages = pages
        self.fail_on = fail_on or set()
        self.calls: list[str] = []

    def get(self, url: str):
        self.calls.append(url)

        class Response:
            text = self.pages.get(url, "")

        if url in self.fail_on:
            raise FetchError(f"simulated failure for {url}")
        if url not in self.pages:
            raise FetchError(f"no page for {url}")
        return Response()


BASE = "https://example.com/"
PAGES = {
    BASE: page_html(1, has_next=True),
    "https://example.com/page/2/": page_html(2, has_next=True),
    "https://example.com/page/3/": page_html(3, has_next=False),
}


@pytest.fixture()
def rig(tmp_path):
    state = SourceState(tmp_path / "state.db")
    store = Store(tmp_path / "records.db")
    notifier = ConsoleNotifier()
    yield state, store, notifier
    state.close()
    store.close()


def make_runner(state, store, notifier, fetcher, cooldown=6.0):
    return Runner(fetcher, store, state, notifier, cooldown_hours=cooldown)


def test_crash_resumes_from_last_committed_page(rig, tmp_path):
    state, store, notifier = rig
    source = Source(name="demo", start_url=BASE, max_pages=3)

    broken = FakeFetcher(PAGES, fail_on={"https://example.com/page/2/"})
    first = make_runner(state, store, notifier, broken).run_source(source)
    assert first.status == "failed"
    assert first.pages == 1
    assert state.cursor("demo") == "https://example.com/page/2/"
    assert store.count(BASE) == 3

    healthy = FakeFetcher(PAGES)
    second = make_runner(state, store, notifier, healthy).run_source(source)
    assert second.status == "ok"
    assert second.resumed_from == "https://example.com/page/2/"
    assert healthy.calls[0] == "https://example.com/page/2/"  # page 1 was not refetched
    assert store.count(BASE) == 9


def test_rerun_after_success_adds_no_rows(rig):
    state, store, notifier = rig
    source = Source(name="demo", start_url=BASE, max_pages=3)
    make_runner(state, store, notifier, FakeFetcher(PAGES)).run_source(source)
    assert state.cursor("demo") is None  # pagination finished: next run starts over
    again = make_runner(state, store, notifier, FakeFetcher(PAGES)).run_source(source)
    assert again.status == "ok"
    assert again.resumed_from is None
    assert again.new_rows == 0
    assert store.count(BASE) == 9


def test_alert_fires_once_on_transition_and_not_again(rig):
    state, store, notifier = rig
    source = Source(name="demo", start_url=BASE, max_pages=3)
    broken = FakeFetcher(PAGES, fail_on={BASE})

    make_runner(state, store, notifier, broken).run_source(source)
    assert len(notifier.sent) == 1
    assert notifier.sent[0].startswith("FAILED demo")

    make_runner(state, store, notifier, broken).run_source(source)
    assert len(notifier.sent) == 1  # same failure is not news


def test_recovery_alert_after_failed_run(rig):
    state, store, notifier = rig
    source = Source(name="demo", start_url=BASE, max_pages=3)
    make_runner(state, store, notifier, FakeFetcher(PAGES, fail_on={BASE})).run_source(source)
    make_runner(state, store, notifier, FakeFetcher(PAGES)).run_source(source)
    assert notifier.sent[-1].startswith("RECOVERED demo")
    assert state.previous_status("demo") == "ok"


def test_cli_source_parsing_carries_max_pages():
    from pipeline.cli import parse_sources

    sources = parse_sources(["a=https://example.com/x", "b=https://example.com/y"], max_pages=2)
    assert [(s.name, s.max_pages) for s in sources] == [("a", 2), ("b", 2)]
    with pytest.raises(SystemExit):
        parse_sources(["no-equals-sign"])


def test_failure_in_one_source_does_not_stop_the_others(rig):
    state, store, notifier = rig
    other = "https://second.example/"
    pages = dict(PAGES)
    pages[other] = page_html(1, has_next=False)
    fetcher = FakeFetcher(pages, fail_on={BASE})
    report = make_runner(state, store, notifier, fetcher).run([
        Source(name="broken", start_url=BASE, max_pages=3),
        Source(name="healthy", start_url=other, max_pages=1),
    ])
    assert report.failed == ["broken"]
    assert [s.status for s in report.sources] == ["failed", "ok"]
    assert store.count(other) == 3
