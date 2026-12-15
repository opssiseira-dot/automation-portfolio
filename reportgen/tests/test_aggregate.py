"""Tests for aggregation: numbers must be right and ordering stable."""

from __future__ import annotations

from datetime import date

from reportgen.aggregate import summarize
from reportgen.load import Row


def rows():
    return [
        Row(date(2026, 1, 5), "a", 10.0),
        Row(date(2026, 1, 9), "b", 5.0),
        Row(date(2026, 2, 1), "a", 7.0),
        Row(date(2026, 2, 3), "c", 3.0),
    ]


def test_totals_and_means():
    s = summarize(rows())
    assert s.total == 25.0
    assert s.count == 4
    assert s.mean == 6.25
    assert s.maximum == 10.0 and s.minimum == 3.0


def test_categories_sorted_by_total_then_name():
    s = summarize(rows())
    assert list(s.by_category) == ["a", "b", "c"]
    assert s.top_category == "a"


def test_months_sorted_chronologically():
    s = summarize(rows())
    assert list(s.by_month) == ["2026-01", "2026-02"]
    assert s.by_month["2026-01"] == 15.0
    assert s.by_month["2026-02"] == 10.0


def test_as_dict_is_rounded_and_stable():
    payload = summarize(rows()).as_dict()
    assert payload["mean"] == 6.25
    assert payload["by_category"] == {"a": 17.0, "b": 5.0, "c": 3.0}
