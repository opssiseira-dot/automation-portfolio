"""CSV to PDF + XLSX summary: validation first, reproducible output."""

from __future__ import annotations

from .aggregate import Summary, summarize
from .load import DataError, Row, load_csv
from .render_pdf import build_pdf
from .render_xlsx import build_xlsx

__all__ = ["DataError", "Row", "Summary", "build_pdf", "build_xlsx", "load_csv", "summarize"]
__version__ = "1.0.0"
