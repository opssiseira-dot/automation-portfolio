"""XLSX rendering: data sheet, summary sheet, native Excel chart, fixed metadata."""

from __future__ import annotations

import re
from datetime import datetime
from pathlib import Path

from openpyxl import Workbook
from openpyxl.chart import BarChart, Reference
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from .aggregate import Summary
from .load import Row

FIXED_TIME = datetime(2026, 1, 1, 0, 0, 0)  # keeps output reproducible
HEADER_FILL = PatternFill("solid", fgColor="2F6F6A")


def _style_header(ws, ncols: int, row: int = 1) -> None:
    for col in range(1, ncols + 1):
        cell = ws.cell(row=row, column=col)
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = HEADER_FILL
        cell.alignment = Alignment(horizontal="center")
    if row == 1:
        ws.freeze_panes = "A2"


def _normalize_zip(path: Path) -> None:
    """Rewrite the xlsx zip with fixed timestamps, so two runs hash the same."""
    import shutil
    import zipfile

    tmp = path.with_suffix(".tmp")
    fixed_modified = b"<dcterms:modified xmlns:dcterms=\"http://purl.org/dc/terms/\" " \
                     b"xmlns:xsi=\"http://www.w3.org/2001/XMLSchema-instance\" " \
                     b"xsi:type=\"dcterms:W3CDTF\">2026-01-01T00:00:00Z</dcterms:modified>"
    with zipfile.ZipFile(path, "r") as src, zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as dst:
        for item in src.infolist():
            info = zipfile.ZipInfo(item.filename, date_time=(1980, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = item.external_attr
            data = src.read(item.filename)
            if item.filename == "docProps/core.xml":
                # openpyxl stamps the current time here regardless of wb.properties;
                # rewrite it so two runs produce identical bytes.
                data = re.sub(
                    rb"<dcterms:modified[^>]*>[^<]*</dcterms:modified>",
                    fixed_modified,
                    data,
                )
            dst.writestr(info, data)
    shutil.move(str(tmp), str(path))


def build_xlsx(rows: list[Row], summary: Summary, out_path: str | Path,
               title: str = "Activity report") -> Path:
    target = Path(out_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    wb = Workbook()
    data_ws = wb.active
    data_ws.title = "Data"
    data_ws.append(["date", "category", "value"])
    for row in rows:
        data_ws.append([row.day, row.category, row.value])
    _style_header(data_ws, 3)
    for cell in data_ws["A"][1:]:
        cell.number_format = "yyyy-mm-dd"
    for cell in data_ws["C"][1:]:
        cell.number_format = "#,##0.00"
    data_ws.column_dimensions["A"].width = 12
    data_ws.column_dimensions["B"].width = 26
    data_ws.column_dimensions["C"].width = 12
    data_ws.auto_filter.ref = f"A1:C{data_ws.max_row}"

    sum_ws = wb.create_sheet("Summary")
    sum_ws["A1"] = title
    sum_ws["A1"].font = Font(bold=True, size=13)
    sum_ws.append(["Metric", "Value"])
    for label, value in [
        ("Total", round(summary.total, 2)),
        ("Records", summary.count),
        ("Mean", round(summary.mean, 2)),
        ("Maximum", round(summary.maximum, 2)),
        ("Minimum", round(summary.minimum, 2)),
        ("Top category", summary.top_category),
    ]:
        sum_ws.append([label, value])
    _style_header(sum_ws, 2, row=2)  # styles the header row of the metric table
    for metric_row in (3, 5, 6, 7):
        sum_ws.cell(row=metric_row, column=2).number_format = "#,##0.00"
    sum_ws.column_dimensions["A"].width = 22
    sum_ws.column_dimensions["B"].width = 20

    month_start = sum_ws.max_row + 2
    sum_ws.cell(row=month_start, column=1, value="Month")
    sum_ws.cell(row=month_start, column=2, value="Total")
    for offset, (month, total) in enumerate(summary.by_month.items(), start=1):
        sum_ws.cell(row=month_start + offset, column=1, value=month)
        sum_ws.cell(row=month_start + offset, column=2, value=round(total, 2))
    chart = BarChart()
    chart.title = "Total per month"
    chart.y_axis.title = "Total"
    chart.x_axis.title = "Month"
    data_ref = Reference(sum_ws, min_col=2, min_row=month_start,
                         max_row=month_start + len(summary.by_month))
    cats_ref = Reference(sum_ws, min_col=1, min_row=month_start + 1,
                         max_row=month_start + len(summary.by_month))
    chart.add_data(data_ref, titles_from_data=True)
    chart.set_categories(cats_ref)
    chart.height = 8
    chart.width = 16
    sum_ws.add_chart(chart, f"D{month_start}")

    wb.properties.creator = "reportgen"
    wb.properties.created = FIXED_TIME
    wb.properties.modified = FIXED_TIME
    wb.properties.lastModifiedBy = "reportgen"
    wb.save(target)
    _normalize_zip(target)
    return target
