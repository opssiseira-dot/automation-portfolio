"""Tests for input validation: bad data must stop the report, not skew it."""

from __future__ import annotations

import pytest

from reportgen.load import DataError, load_csv

HEADER = "date,category,value\n"


def write(tmp_path, body: str, name: str = "d.csv"):
    path = tmp_path / name
    path.write_text(HEADER + body, encoding="utf-8")
    return path


def test_parses_multiple_date_formats_and_number_conventions(tmp_path):
    path = write(tmp_path, "2026-01-05,a,1\n05/01/2026,b,2\n2026/01/06,c,\"1,250\"\n"
                           "2026-01-07,d,\"1,5\"\n2026-01-08,e,\"1.250,75\"\n"
                           "2026-01-09,f,\"1,234.56\"\n")
    rows = load_csv(path)
    assert [r.value for r in rows] == [1.0, 2.0, 1250.0, 1.5, 1250.75, 1234.56]
    assert rows[0].day.isoformat() == "2026-01-05"
    assert rows[1].day.isoformat() == "2026-01-05"


def test_parse_number_rejects_garbage():
    from reportgen.load import parse_number

    for bad in ("", "abc", "-", "1,2,3"):
        with pytest.raises(DataError):
            parse_number(bad)
    assert parse_number(" 42 ") == 42.0
    assert parse_number("1 250") == 1250.0


def test_missing_column_fails_fast(tmp_path):
    path = tmp_path / "bad.csv"
    path.write_text("date,value\n2026-01-01,5\n", encoding="utf-8")
    with pytest.raises(DataError) as exc:
        load_csv(path)
    assert "missing columns" in str(exc.value)


def test_bad_rows_are_reported_with_line_numbers(tmp_path):
    path = write(tmp_path, "2026-01-05,a,1\nnot-a-date,b,2\n2026-01-07,,3\n2026-01-08,c,-4\n")
    with pytest.raises(DataError) as exc:
        load_csv(path)
    message = str(exc.value)
    assert "line 3" in message and "line 4" in message and "line 5" in message
    assert "unparseable date" in message
    assert "negative value" in message


def test_empty_data_file_is_rejected(tmp_path):
    with pytest.raises(DataError) as exc:
        load_csv(write(tmp_path, ""))
    assert "no data rows" in str(exc.value)


def test_missing_file_is_rejected(tmp_path):
    with pytest.raises(DataError):
        load_csv(tmp_path / "nope.csv")
