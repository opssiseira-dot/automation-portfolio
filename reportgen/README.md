# reportgen

CSV in → one-page PDF + XLSX workbook out. Validates every row before it renders,
styles a summary, and produces **byte-identical output on every run**, which is
what makes a generated report auditable.

## Why it is built this way

Monthly reports fail in three ways: a bad row silently becomes a wrong number, two
runs produce two different files so nobody can prove which one was sent, and the
chart in Excel disagrees with the table.

- **Validation first.** Missing columns, unparseable dates, empty categories and
  negative values raise `DataError` listing the offending line numbers. The CLI
  exits `2` and writes nothing.
- **Reproducible.** `rl_config.invariant = 1` for the PDF; for XLSX the zip entry
  timestamps and `docProps/core.xml` are rewritten to a fixed value. Two separate
  `python -m reportgen` runs hash the same.
- **Chart from the same numbers as the table.** Both read one `Summary` object,
  so the PDF bar chart, the XLSX chart and the summary table cannot drift apart.

## Run

```bash
pip install -r requirements.txt
python -m reportgen --csv data/sample_visits.csv --out out/report --title "Monthly activity"
python -m pytest tests -q
```

Output: `out/report.pdf` (one page: summary table + bar chart per month) and
`out/report.xlsx` (`Data` sheet with autofilter, `Summary` sheet with a native
Excel chart), plus JSON with byte sizes and sha256 for both.

## Verified behaviour

- 21 tests: validation, number conventions, aggregation ordering, rendering,
  determinism across separate processes, CLI exit codes
- PDF rendered and visually checked: 3 bars (91/104/135) summing to the table's
  Total 330, axis tops at 150, no overlap, footer carries source name, row count
  and period
- Same sha256 across two separate CLI runs for both files
- A long category name wraps inside the table instead of running off the edge

## Adapting to a real dataset

`load.py` expects `date,category,value`. Change `REQUIRED`, the date formats and
the `category` column to match the client's export. Validation, aggregation and
rendering stay untouched.

Number parsing is explicit because exports disagree: `1.250,75` and `1,234.56`
are both accepted, and a comma with a 3-digit tail (`1,250`) reads as a
thousands group while `1,5` reads as a decimal comma.
