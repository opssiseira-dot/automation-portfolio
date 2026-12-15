# pipeline

Multi-source job that survives being killed. Each source has its own cursor in
SQLite, so a crash resumes at the last committed page instead of starting over,
and one broken source does not stop the others.

## What it does that a cron script does not

- **Cursor per source, committed per page.** Crash after page 7 and the next run
  begins at page 8. The unit of loss is one page, not one run.
- **Failure isolation.** A 404 on source B is recorded, alerted, and the job moves
  on to source C. The process exits `2` at the end so the scheduler sees it.
- **Alerts on change only.** A failing source does not re-alert every hour: a
  cooldown suppresses repeats, and recovery always sends one message.
- **Scheduled runs start clean.** Once pagination finishes, the cursor clears, so
  the next daily run re-reads from page 1 and catches edits, not only new pages.

## Run

```bash
pip install -e ./pipeline
python -m pipeline --source demo=https://example.com/list --max-pages 5
python -m pipeline --source demo=https://example.com/list --webhook "$PIPELINE_WEBHOOK"
python -m pytest tests -q
```

Exit code `0` when every source succeeded, `2` when any failed. Output is JSON per
source: status, pages, new rows, error, and where it resumed from.

## State

`data/pipeline.db` holds one row per source: `cursor`, `last_status`, `last_ok_at`,
`failures`, `alerted_at`. Read it directly when debugging:

```sql
SELECT source, cursor, last_status, failures, alerted_at FROM source_state;
```

## Verified

- 6 tests: resume from last committed page, idempotent rerun, single alert per
  transition, recovery alert, failure isolation, CLI source parsing
- Live run on `quotes.toscrape.com`: 10 pages, 100 rows, exit `0`; immediate
  rerun reported `new_rows: 0`; a deliberately broken source returned
  `status: failed`, sent one alert, and the healthy source still finished
  (`exit 2`)

## Swapping in your own source

`Runner(parse=...)` takes the parser, `Source(name, start_url, max_pages)` takes
the target, and `Fetcher(session=...)` takes the session (cookies for a portal
you are authorised to read). Nothing else is site-specific.
