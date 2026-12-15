# Farhan Widiatmaja, Python automation

Available for remote contract work. I build the parts of a data workflow that
break quietly: collection, validation, storage and the report someone has to sign.

## What I do

- **Data collection.** Bounded retries, per-host throttling, robots checks,
  idempotent storage keyed by content hash. A rerun never duplicates rows.
- **Reporting.** CSV to a one-page PDF and an XLSX with the same numbers in
  both, byte-identical output on every run so the file can be audited.
- **Scheduled jobs.** Per-source cursors in SQLite, resume after a crash,
  alerts only when a source changes state, non-zero exit when anything failed.

Stack: Python 3.11, requests, SQLite, reportlab, openpyxl, pytest. No n8n and no
Zapier: the job runs from cron, not from a workflow tool that someone has to keep
open.

**Not my scope:** UI, mobile apps, model training. If a job needs those I say so
instead of taking it.

## Work samples

| Repo | What is proven |
|---|---|
| [scraper](https://github.com/opssiseira-dot/automation-portfolio/tree/main/scraper) | 404 stops at once, retry budget capped, `Retry-After` honoured, upsert idempotent. 19 tests, live run on a practice site. |
| [reportgen](https://github.com/opssiseira-dot/automation-portfolio/tree/main/reportgen) | Bad rows rejected with line numbers before anything renders, PDF and XLSX share one summary object, same sha256 across runs. 21 tests. |
| [pipeline](https://github.com/opssiseira-dot/automation-portfolio/tree/main/pipeline) | Crash resumes at the last committed page, one failing source does not stop the others, one alert per state change. 6 tests. |

Every sample is code I wrote, with the test output to back it. Nothing here is a
mockup, and no client data appears in any of them.

## How I work

- Fixed scope, fixed price per deliverable. One report, one job, one price. I
  quote after the scope is written down, not before.
- I send a short screen recording of the finished part before I hand it over.
- Written handover: what the job does, what it does not do, how to run it.
- Timezone: UTC+7, available 21:00 to 00:00 my time, which overlaps US Central.

## Contact

Message @PewPew on Telegram, or open an issue in the portfolio repository. I
answer within one working day.
