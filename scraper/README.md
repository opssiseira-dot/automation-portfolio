# portalscraper

Production-shaped scraper: bounded retries with jitter, robots.txt check,
per-host throttle, SQLite upsert keyed by a content hash, a run ledger that
records every execution, and a CLI that exits non-zero when the run fails.

## Why it is built this way

The failure that gets people fired is not "the page layout changed". It is
**silent duplication**: the job ran twice and wrote the same 400 rows again,
or the job died halfway and nobody knew. So:

- every write is an upsert on `sha256(source + canonical payload)`;
- consecutive pages are throttled per host, so the site does not start
  returning 429 halfway through;
- 4xx other than 408/425/429 fails at once: a 404 will not heal itself, and
  retrying it only burns the budget;
- a `Retry-After` header is honoured (capped at 30 s) instead of guessed;
- exhaust the retry budget and the process exits `2` with the last error in the
  `runs` table, instead of finishing "successfully" with partial data;
- `runs` records started_at, ended_at, status, new_rows, updated_rows.

## Run

```bash
pip install -r requirements.txt
python -m portalscraper --url https://quotes.toscrape.com/ --max-pages 3 \
    --db data/quotes.db --json-out data/quotes.json --min-interval 0.5
python -m pytest tests -q
```

Second run against the same DB reports `new_rows: 0, updated_rows: 30`, proof
of idempotency, not a claim.

## Verified

19 tests covering retry budget, throttle, robots refusal, 404 stop, Retry-After
cap, upsert idempotency, pagination stop and CLI exit codes. Live run against
`quotes.toscrape.com`: 30 records over 3 pages, 1.2 s/page; rerun reports 0 new
rows; a 404 URL fails in 2.5 s with exit code 2 and one attempt.

## What you can swap for your own site

| Function | File |
|---|---|
| CSS selectors per record | `portalscraper/spider.py :: parse_listing` |
| Pagination rule | `portalscraper/spider.py :: next_page` |
| Headers / session / proxy | `portalscraper/fetch.py :: Fetcher` |
| Record identity | `portalscraper/store.py :: make_key` |

## Real-world notes

- Defaults are deliberately polite (1 request/second/host, robots respected).
  For a site you own or have written permission for, raise the rate.
- Login-protected portals: put the session cookie in `Fetcher.session`, keep
  credentials in env, never in the repo.
- The demo target is `quotes.toscrape.com`, a site built for scraping practice.
