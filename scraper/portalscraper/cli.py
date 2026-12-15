"""CLI: crawl N pages, store records idempotently, exit non-zero when anything fails."""

from __future__ import annotations

import argparse
import json
import logging
import sys
from pathlib import Path

from . import configure_logging
from .fetch import FetchError, Fetcher, RetryPolicy
from .spider import rows_per_page
from .store import Store

log = logging.getLogger("portalscraper")


def crawl(url: str, max_pages: int, store: Store, fetcher: Fetcher) -> dict:
    """Walk pagination until max_pages or the last page. Returns a run summary."""
    source = url
    page_url: str | None = url
    pages = 0
    new_rows = 0
    seen_rows = 0
    while page_url and pages < max_pages:
        try:
            response = fetcher.get(page_url)
        except FetchError as exc:
            # Stop here rather than inventing data; caller decides what to do.
            raise FetchError(f"page {pages + 1} failed: {exc}") from exc
        rows, page_url = rows_per_page(response.text, page_url, source)
        if not rows:
            log.warning("no records parsed on page %d (%s)", pages + 1, page_url)
        for row in rows:
            if store.upsert(source, row):
                new_rows += 1
            else:
                seen_rows += 1
        pages += 1
        log.info("page %d: %d records (%d new so far)", pages, len(rows), new_rows)
    return {"pages": pages, "new_rows": new_rows, "updated_rows": seen_rows}


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="portalscraper", description=__doc__)
    p.add_argument("--url", required=True, help="first page to crawl")
    p.add_argument("--max-pages", type=int, default=3)
    p.add_argument("--db", default="data/scrape.db")
    p.add_argument("--json-out", default=None, help="write collected records here")
    p.add_argument("--min-interval", type=float, default=1.0, help="seconds between hits per host")
    p.add_argument("--retries", type=int, default=4)
    p.add_argument("--log-level", default="INFO")
    p.add_argument("--ignore-robots", action="store_true",
                   help="only for sites you own or have written permission for")
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    configure_logging(args.log_level)
    store = Store(args.db)
    run_id = store.start_run(notes=f"url={args.url} max_pages={args.max_pages}")
    fetcher = Fetcher(
        policy=RetryPolicy(attempts=args.retries),
        min_interval=args.min_interval,
        respect_robots=not args.ignore_robots,
    )
    try:
        summary = crawl(args.url, args.max_pages, store, fetcher)
    except FetchError as exc:
        store.finish_run(run_id, "failed", notes=str(exc))
        log.error("run failed: %s", exc)
        store.close()
        return 2
    except Exception as exc:  # unexpected: still record it, still exit non-zero
        store.finish_run(run_id, "crashed", notes=repr(exc))
        log.exception("run crashed")
        store.close()
        return 3
    store.finish_run(run_id, "ok", new_rows=summary["new_rows"],
                     updated_rows=summary["updated_rows"])
    if args.json_out:
        out = Path(args.json_out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(store.rows(args.url), ensure_ascii=False, indent=2),
                       encoding="utf-8")
    log.info("done: %s", summary)
    store.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
