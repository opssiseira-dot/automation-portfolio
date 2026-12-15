"""PDF rendering: one page, summary table + bar chart, byte-identical across runs."""

from __future__ import annotations

from pathlib import Path

from reportlab import rl_config

rl_config.invariant = 1  # fixed creation dates/IDs -> reproducible PDFs

from reportlab.graphics.charts.barcharts import VerticalBarChart  # noqa: E402
from reportlab.graphics.shapes import Drawing  # noqa: E402
from reportlab.lib import colors  # noqa: E402
from reportlab.lib.pagesizes import A4  # noqa: E402
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet  # noqa: E402
from reportlab.lib.units import mm  # noqa: E402
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle  # noqa: E402

from .aggregate import Summary  # noqa: E402

INK = colors.HexColor("#1F2933")
ACCENT = colors.HexColor("#2F6F6A")
MUTED = colors.HexColor("#6B7780")
RULE = colors.HexColor("#C9D2D4")

PAGE_MARGIN = 20 * mm
CHART_WIDTH = 165 * mm
CHART_HEIGHT = 104 * mm


def _nice_ceiling(value: float) -> float:
    """Round the axis top up so the tallest bar never touches the frame."""
    if value <= 0:
        return 1.0
    magnitude = 10 ** (len(str(int(value))) - 1)
    for step in (1, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10):
        candidate = step * magnitude
        if candidate >= value * 1.1:
            return float(candidate)
    return float(10 * magnitude)


def _chart(summary: Summary) -> Drawing:
    drawing = Drawing(CHART_WIDTH, CHART_HEIGHT)
    chart = VerticalBarChart()
    chart.x = 18 * mm
    chart.y = 12 * mm
    chart.height = CHART_HEIGHT - 24 * mm
    chart.width = CHART_WIDTH - 24 * mm
    chart.data = [list(summary.by_month.values())]
    chart.categoryAxis.categoryNames = list(summary.by_month.keys())
    chart.categoryAxis.labels.fontSize = 7
    chart.categoryAxis.labels.fillColor = MUTED
    chart.categoryAxis.strokeColor = RULE
    chart.valueAxis.valueMin = 0
    chart.valueAxis.valueMax = _nice_ceiling(max(summary.by_month.values()))
    chart.valueAxis.labels.fontSize = 7
    chart.valueAxis.labels.fillColor = MUTED
    chart.valueAxis.strokeColor = RULE
    chart.bars[0].fillColor = ACCENT
    chart.bars[0].strokeColor = None
    chart.barWidth = 22
    drawing.add(chart)
    return drawing


def _summary_table(summary: Summary) -> Table:
    styles = getSampleStyleSheet()
    label = ParagraphStyle("label", parent=styles["BodyText"], fontSize=8.5,
                           textColor=MUTED, leading=11)
    body = ParagraphStyle("body", parent=styles["BodyText"], fontSize=9.5,
                          textColor=INK, leading=12)
    rows: list[list] = [["Metric", "Value"]]
    for name, value in (
        ("Total", f"{summary.total:,.2f}"),
        ("Records", f"{summary.count:,}"),
        ("Mean", f"{summary.mean:,.2f}"),
        ("Maximum", f"{summary.maximum:,.2f}"),
        ("Minimum", f"{summary.minimum:,.2f}"),
        ("Top category", summary.top_category),
    ):
        rows.append([Paragraph(name, label), Paragraph(value, body)])
    table = Table(rows, colWidths=[60 * mm, 58 * mm], hAlign="LEFT")
    table.setStyle(
        TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), ACCENT),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, 0), 8.5),
            ("TOPPADDING", (0, 0), (-1, -1), 4),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ("LEFTPADDING", (0, 0), (-1, -1), 8),
            ("LINEBELOW", (0, 1), (-1, -1), 0.25, RULE),
            ("ALIGN", (1, 1), (1, -1), "RIGHT"),
        ])
    )
    return table


def _period(summary: Summary) -> str:
    months = list(summary.by_month)
    if not months:
        return "no period"
    return months[0] if len(months) == 1 else f"{months[0]} to {months[-1]}"


def build_pdf(summary: Summary, out_path: str | Path, title: str = "Activity report",
              source_name: str | None = None) -> Path:
    target = Path(out_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    styles = getSampleStyleSheet()
    heading = ParagraphStyle("heading", parent=styles["Title"], fontSize=17,
                             leading=20, textColor=INK, alignment=0)
    lead = ParagraphStyle("lead", parent=styles["BodyText"], fontSize=9.5,
                          textColor=MUTED, leading=13)
    section = ParagraphStyle("section", parent=lead, fontSize=8.5, textColor=INK)
    source_line = f"Source: {source_name}" if source_name else "Source: supplied data file"
    footer = f"{source_line}   Rows: {summary.count:,}   Period: {_period(summary)}"

    def draw_footer(canvas, doc) -> None:
        canvas.saveState()
        canvas.setStrokeColor(RULE)
        canvas.setLineWidth(0.4)
        canvas.line(PAGE_MARGIN, 16 * mm, A4[0] - PAGE_MARGIN, 16 * mm)
        canvas.setFont("Helvetica", 7.5)
        canvas.setFillColor(MUTED)
        canvas.drawString(PAGE_MARGIN, 12 * mm, footer)
        canvas.drawRightString(A4[0] - PAGE_MARGIN, 12 * mm, "Page 1 of 1")
        canvas.restoreState()

    doc = SimpleDocTemplate(
        str(target), pagesize=A4,
        leftMargin=PAGE_MARGIN, rightMargin=PAGE_MARGIN,
        topMargin=PAGE_MARGIN, bottomMargin=24 * mm,
        title=title, author="reportgen", subject="Generated summary",
    )
    story = [
        Paragraph(title, heading),
        Spacer(1, 4 * mm),
        Paragraph("Aggregated from the source rows. No figure is estimated or filled in.",
                  lead),
        Spacer(1, 8 * mm),
        _summary_table(summary),
        Spacer(1, 8 * mm),
        Paragraph("Total per month", section),
        Spacer(1, 4 * mm),
        _chart(summary),
    ]
    doc.build(story, onFirstPage=draw_footer, onLaterPages=draw_footer)
    return target
