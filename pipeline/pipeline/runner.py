"""Runner: per-source cursor resume, failure isolation, transition alerts."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field

from portalscraper.fetch import FetchError, Fetcher
from portalscraper.spider import rows_per_page
from portalscraper.store import Store

from .notify import alert_text, should_alert
from .state import SourceState

log = logging.getLogger("pipeline.runner")


@dataclass(frozen=True)
class Source:
    name: str
    start_url: str
    max_pages: int = 3


@dataclass
class SourceResult:
    name: str
    status: str
    pages: int = 0
    new_rows: int = 0
    error: str | None = None
    resumed_from: str | None = None


@dataclass
class RunReport:
    sources: list[SourceResult] = field(default_factory=list)

    @property
    def failed(self) -> list[str]:
        return [s.name for s in self.sources if s.status == "failed"]

    def as_dict(self) -> dict:
        return {
            "sources": [
                {"name": s.name, "status": s.status, "pages": s.pages,
                 "new_rows": s.new_rows, "error": s.error, "resumed_from": s.resumed_from}
                for s in self.sources
            ],
            "failed": self.failed,
        }


class Runner:
    def __init__(self, fetcher: Fetcher, store: Store, state: SourceState, notifier,
                 parse=rows_per_page, cooldown_hours: float = 6.0) -> None:
        self.fetcher = fetcher
        self.store = store
        self.state = state
        self.notifier = notifier
        self.parse = parse
        self.cooldown_hours = cooldown_hours

    def run(self, sources: list[Source]) -> RunReport:
        report = RunReport()
        for source in sources:
            report.sources.append(self.run_source(source))
        return report

    def run_source(self, source: Source) -> SourceResult:
        previous = self.state.previous_status(source.name)
        cursor = self.state.cursor(source.name)
        page_url = cursor or source.start_url
        result = SourceResult(name=source.name, status="ok",
                              resumed_from=cursor if cursor else None)
        if cursor:
            log.info("%s: resuming from %s", source.name, cursor)
        while page_url and result.pages < source.max_pages:
            try:
                response = self.fetcher.get(page_url)
                rows, next_url = self.parse(response.text, page_url, source.start_url)
            except (FetchError, ValueError) as exc:
                return self._fail(source, result, str(exc))
            for row in rows:
                if self.store.upsert(source.start_url, row):
                    result.new_rows += 1
            result.pages += 1
            # Cursor is committed per page: a crash loses at most one page of work.
            # At the end of pagination it clears, so the next scheduled run starts
            # over from the first page and picks up edits, not just new pages.
            self.state.set_cursor(source.name, next_url)
            page_url = next_url
        prior_failures = self.state.failure_count(source.name)
        self.state.record_ok(source.name)
        if previous == "failed":
            # Recovery is always worth hearing about; the cooldown only mutes repeats.
            self.notifier.send(alert_text(source.name, "ok", "", prior_failures))
            self.state.mark_alerted(source.name)
        return result

    def _fail(self, source: Source, result: SourceResult, error: str) -> SourceResult:
        result.status = "failed"
        result.error = error
        previous = self.state.previous_status(source.name)
        self.state.record_failure(source.name)
        failures = self.state.failure_count(source.name)
        log.error("%s: %s", source.name, error)
        if should_alert(previous, "failed") and self.state.may_alert(
                source.name, self.cooldown_hours):
            self.notifier.send(alert_text(source.name, "failed", error, failures))
            self.state.mark_alerted(source.name)
        return result
