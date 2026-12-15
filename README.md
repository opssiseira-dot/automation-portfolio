# Portfolio: automation and data engineering

Three production-shaped artifacts. Not mockups: each runs, has tests, and logs
what it did.

- `PROFILE.md`: the one-page pitch to send with an application.
- `CHANNEL-PLAN.md`: where to apply, in what order, with the message template.

| Artifact | What it shows | Run |
|---|---|---|
| `scraper/` | Retry with backoff, idempotent storage, robots check, 404 stops at once, pagination | `python -m portalscraper --url ... --max-pages 3` |
| `reportgen/` | CSV to PDF + XLSX with validation, one page layout, byte-identical output | `python -m reportgen --csv data.csv --out report` |
| `pipeline/` | Multi-source job with SQLite cursor, resume after crash, transition alerts, exit code 2 | `python -m pipeline --source name=URL --max-pages 3` |

Verification: 21 tests in `reportgen`, 19 in `scraper`, 6 in `pipeline`. Every
artifact ran live against `quotes.toscrape.com` or its own sample CSV, and the
PDF was checked as an image, not assumed correct.

## Design rules used everywhere

1. **Idempotency over cleverness.** Every write is an upsert keyed by a hash of
   the record. Re-running a job never duplicates a row.
2. **Fail loud, fail safe.** Retries are bounded; when they run out the job exits
   non-zero with the reason, instead of writing partial data silently.
3. **State is data.** SQLite, not in-memory flags, so a restart resumes instead
   of restarting from zero.
4. **No secrets in code.** Config from env, documented in `.env.example`.
5. **Tests cover the parts that break in production**: retry, upsert, resume.
6. **Numbers have one source.** The PDF table, the PDF chart and the XLSX chart
   all read the same `Summary` object, so they cannot disagree.

Requires Python 3.11+. Install the two packages once, then each artifact runs:

```bash
pip install -e ./scraper -e ./pipeline
pip install -r scraper/requirements.txt -r reportgen/requirements.txt
```
