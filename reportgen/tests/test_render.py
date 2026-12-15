"""Tests for rendering: files exist, contain what matters, and are reproducible."""

from __future__ import annotations

import hashlib
from datetime import date
from pathlib import Path

from openpyxl import load_workbook

from reportgen.aggregate import summarize
from reportgen.cli import main, sha256_of
from reportgen.load import Row, load_csv
from reportgen.render_pdf import build_pdf
from reportgen.render_xlsx import build_xlsx

SAMPLE = "data/sample_visits.csv"


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_pdf_embeds_source_line(tmp_path):
    rows = load_csv(SAMPLE)
    summary = summarize(rows)
    with_source = build_pdf(summary, tmp_path / "a.pdf", "Test", source_name="client_export.csv")
    without = build_pdf(summary, tmp_path / "b.pdf", "Test")
    assert digest(with_source) != digest(without)
    assert with_source.stat().st_size > 2500


def test_long_category_name_does_not_overflow(tmp_path):
    rows = [Row(date(2026, 1, 5), "environmental_health_inspection_of_food_processing_sites", 12.0)]
    path = build_pdf(summarize(rows), tmp_path / "long.pdf", "Test")
    assert path.stat().st_size > 2500


def test_xlsx_dates_are_real_dates(tmp_path):
    rows = load_csv(SAMPLE)
    path = build_xlsx(rows, summarize(rows), tmp_path / "r.xlsx", "Test")
    wb = load_workbook(path)
    cell = wb["Data"]["A2"]
    assert cell.number_format == "yyyy-mm-dd"
    assert cell.value is not None and hasattr(cell.value, "year")


def test_pdf_is_non_trivial_and_starts_with_pdf_header(tmp_path):
    rows = load_csv(SAMPLE)
    path = build_pdf(summarize(rows), tmp_path / "r.pdf", "Test")
    assert path.read_bytes()[:5] == b"%PDF-"
    assert path.stat().st_size > 2500


def test_pdf_is_byte_identical_across_runs(tmp_path):
    rows = load_csv(SAMPLE)
    summary = summarize(rows)
    first = build_pdf(summary, tmp_path / "a.pdf", "Test")
    second = build_pdf(summary, tmp_path / "b.pdf", "Test")
    assert digest(first) == digest(second)


def test_xlsx_has_data_summary_and_chart(tmp_path):
    rows = load_csv(SAMPLE)
    path = build_xlsx(rows, summarize(rows), tmp_path / "r.xlsx", "Test")
    wb = load_workbook(path)
    assert wb.sheetnames == ["Data", "Summary"]
    data = wb["Data"]
    assert data.max_row == len(rows) + 1
    assert [c.value for c in data[1]] == ["date", "category", "value"]
    summary_ws = wb["Summary"]
    assert summary_ws["A1"].value == "Test"
    assert len(summary_ws._charts) == 1


def test_xlsx_is_byte_identical_across_runs(tmp_path):
    rows = load_csv(SAMPLE)
    summary = summarize(rows)
    first = build_xlsx(rows, summary, tmp_path / "a.xlsx", "Test")
    second = build_xlsx(rows, summary, tmp_path / "b.xlsx", "Test")
    assert digest(first) == digest(second)


def test_outputs_are_identical_across_separate_processes(tmp_path):
    """The real test: two separate `python -m reportgen` runs, compared by hash."""
    import subprocess
    import sys

    def run(prefix: Path) -> None:
        subprocess.run(
            [sys.executable, "-m", "reportgen", "--csv", SAMPLE,
             "--out", str(prefix), "--title", "Test"],
            check=True, capture_output=True,
        )

    run(tmp_path / "one")
    run(tmp_path / "two")
    assert digest(tmp_path / "one.pdf") == digest(tmp_path / "two.pdf")
    assert digest(tmp_path / "one.xlsx") == digest(tmp_path / "two.xlsx")


def test_cli_writes_both_and_returns_zero(tmp_path, capsys):
    out = tmp_path / "report"
    code = main(["--csv", SAMPLE, "--out", str(out), "--title", "CLI test"])
    assert code == 0
    assert (tmp_path / "report.pdf").exists() and (tmp_path / "report.xlsx").exists()
    printed = capsys.readouterr().out
    assert '"sha256"' in printed and '"total"' in printed


def test_cli_rejects_bad_csv_with_exit_code_two(tmp_path):
    bad = tmp_path / "bad.csv"
    bad.write_text("date,category,value\n2026-13-45,a,1\n", encoding="utf-8")
    assert main(["--csv", str(bad), "--out", str(tmp_path / "x")]) == 2


def test_sha256_helper_matches_hashlib(tmp_path):
    sample = tmp_path / "s.txt"
    sample.write_text("abc", encoding="utf-8")
    assert sha256_of(sample) == hashlib.sha256(b"abc").hexdigest()
