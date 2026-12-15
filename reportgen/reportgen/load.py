"""CSV loading with explicit validation: bad rows are reported, never silently dropped."""

from __future__ import annotations

import csv
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path

REQUIRED = ("date", "category", "value")
DATE_FORMATS = ("%Y-%m-%d", "%d/%m/%Y", "%Y/%m/%d")


class DataError(ValueError):
    """Raised when the input cannot be trusted enough to report on."""


@dataclass(frozen=True)
class Row:
    day: date
    category: str
    value: float


def parse_date(raw: str) -> date:
    text = (raw or "").strip()
    for fmt in DATE_FORMATS:
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    raise DataError(f"unparseable date: {raw!r}")


def parse_number(raw: str) -> float:
    """Parse a CSV figure that may use either decimal convention.

    Both separators: the last one is the decimal point.
    Comma only: a 3-digit tail is a thousands group ("1,250"), otherwise a
    decimal comma ("1,5"). English exports and Indonesian exports disagree
    here, so the rule is explicit rather than a silent strip.
    """
    text = (raw or "").strip().replace("\u00a0", "").replace(" ", "")
    if not text:
        raise DataError("empty value")
    negative = text.startswith("-")
    if negative:
        text = text[1:]
    if "," in text and "." in text:
        if text.rfind(",") > text.rfind("."):
            text = text.replace(".", "").replace(",", ".")
        else:
            text = text.replace(",", "")
    elif "," in text:
        head, _, tail = text.rpartition(",")
        if len(tail) == 3 and tail.isdigit() and head.replace(".", "").isdigit():
            text = head + tail
        else:
            text = f"{head}.{tail}"
    try:
        value = float(text)
    except ValueError as exc:
        raise DataError(f"not a number: {raw!r}") from exc
    return -value if negative else value


def load_csv(path: str | Path) -> list[Row]:
    """Read the CSV, validate every row, raise DataError listing the bad ones."""
    source = Path(path)
    if not source.exists():
        raise DataError(f"file not found: {source}")
    rows: list[Row] = []
    problems: list[str] = []
    with source.open(newline="", encoding="utf-8-sig") as fh:
        reader = csv.DictReader(fh)
        missing = [c for c in REQUIRED if c not in (reader.fieldnames or [])]
        if missing:
            raise DataError(f"missing columns: {', '.join(missing)}")
        for line_no, raw in enumerate(reader, start=2):
            try:
                day = parse_date(raw["date"])
                category = (raw["category"] or "").strip()
                if not category:
                    raise DataError("empty category")
                value = parse_number(str(raw["value"]))
                if value < 0:
                    raise DataError("negative value")
            except (DataError, ValueError) as exc:
                problems.append(f"line {line_no}: {exc}")
                continue
            rows.append(Row(day=day, category=category, value=value))
    if problems:
        raise DataError("invalid rows:\n" + "\n".join(problems))
    if not rows:
        raise DataError("file has no data rows")
    return rows
