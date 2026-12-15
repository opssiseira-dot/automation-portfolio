"""CLI: run the pipeline once, print a report, exit 2 if any source failed."""

from __future__ import annotations

import argparse
import json
import os
import sys

from portalscraper import configure_logging
from portalscraper.fetch import Fetcher, RetryPolicy
from portalscraper.store import Store

from .notify import ConsoleNotifier, WebhookNotifier
from .runner import Runner, Source
from .state import SourceState


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="pipeline", description=__doc__)
    parser.add_argument("--source", action="append", required=True,
                        metavar="NAME=URL", help="repeatable; name and start URL")
    parser.add_argument("--db", default="data/pipeline.db")
    parser.add_argument("--records-db", default="data/records.db")
    parser.add_argument("--max-pages", type=int, default=3)
    parser.add_argument("--cooldown-hours", type=float, default=6.0)
    parser.add_argument("--webhook", default=os.environ.get("PIPELINE_WEBHOOK"),
                        help="alert endpoint; omitted prints alerts to the log")
    return parser


def parse_sources(values: list[str], max_pages: int = 3) -> list[Source]:
    sources = []
    for value in values:
        if "=" not in value:
            raise SystemExit(f"--source must be NAME=URL, got {value!r}")
        name, url = value.split("=", 1)
        sources.append(Source(name=name.strip(), start_url=url.strip(), max_pages=max_pages))
    return sources


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    configure_logging("INFO")
    sources = parse_sources(args.source, args.max_pages)
    state = SourceState(args.db)
    store = Store(args.records_db)
    notifier = WebhookNotifier(args.webhook) if args.webhook else ConsoleNotifier()
    try:
        runner = Runner(Fetcher(policy=RetryPolicy(), min_interval=1.0), store, state, notifier,
                        cooldown_hours=args.cooldown_hours)
        report = runner.run(sources)
        print(json.dumps(report.as_dict(), indent=2))
        return 2 if report.failed else 0
    finally:
        state.close()
        store.close()


if __name__ == "__main__":
    sys.exit(main())
