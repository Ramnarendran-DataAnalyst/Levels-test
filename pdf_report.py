"""Build a printable PDF report from the settlement-level app results."""

from __future__ import annotations

from io import BytesIO
from html import escape
from typing import Any

import pandas as pd
from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (
    HRFlowable,
    Paragraph,
    Flowable,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)


NAVY = colors.HexColor("#17324D")
BLUE = colors.HexColor("#2A6F97")
PALE_BLUE = colors.HexColor("#EAF2F8")
GRID = colors.HexColor("#D6DEE5")
TEXT = colors.HexColor("#25313B")
MUTED = colors.HexColor("#61717F")


def _display(value: Any) -> str:
    if value is None:
        return ""
    try:
        if pd.isna(value):
            return ""
    except (TypeError, ValueError):
        pass
    if isinstance(value, (int, float)):
        return f"{value:,.2f}".rstrip("0").rstrip(".")
    return str(value)


def _make_table(
    data: list[list[Any]],
    widths: list[float],
    header: bool = True,
    font_size: int = 8,
) -> Table:
    styles = getSampleStyleSheet()
    cell_style = ParagraphStyle(
        "ReportCell", parent=styles["BodyText"], fontName="Helvetica", fontSize=font_size,
        leading=font_size + 2, textColor=TEXT, alignment=TA_LEFT, spaceAfter=0,
    )
    header_style = ParagraphStyle(
        "ReportHeader", parent=cell_style, fontName="Helvetica-Bold", textColor=colors.white,
    )
    rows = []
    for index, row in enumerate(data):
        style = header_style if header and index == 0 else cell_style
        rows.append([
            value if isinstance(value, Flowable) else Paragraph(escape(_display(value)), style)
            for value in row
        ])
    table = Table(rows, colWidths=widths, repeatRows=1 if header else 0, hAlign="LEFT")
    commands = [
        ("GRID", (0, 0), (-1, -1), 0.35, GRID),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
        ("RIGHTPADDING", (0, 0), (-1, -1), 6),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]
    if header:
        commands.extend([
            ("BACKGROUND", (0, 0), (-1, 0), NAVY),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, PALE_BLUE]),
        ])
    else:
        commands.append(("ROWBACKGROUNDS", (0, 0), (-1, -1), [colors.white, PALE_BLUE]))
    table.setStyle(TableStyle(commands))
    return table


def _frame(canvas, doc) -> None:
    canvas.saveState()
    width, _ = landscape(A4)
    canvas.setStrokeColor(GRID)
    canvas.setLineWidth(0.5)
    canvas.line(doc.leftMargin, 13 * mm, width - doc.rightMargin, 13 * mm)
    canvas.setFont("Helvetica", 8)
    canvas.drawRightString(width - doc.rightMargin, 10 * mm, f"Page {doc.page}")
    canvas.restoreState()


class ReportTemplate(SimpleDocTemplate):
    def afterPage(self) -> None:
        # Draw after page content so table backgrounds cannot cover the header/footer.
        _frame(self.canv, self)


def make_pdf_report(
    *,
    report_date: str,
    source_name: str,
    open_value: float,
    strike_window: tuple[float, float],
    settlement_range: tuple[float, float],
    call_itm_strike: float,
    put_itm_strike: float,
    result: pd.DataFrame,
    strike_quotes: pd.DataFrame,
    average_by_strike: pd.DataFrame,
    call_pairs: list[tuple[float, int]],
    put_pairs: list[tuple[float, int]],
    selected_strike: float,
    selected_ce: Any,
    selected_pe: Any,
    key_summary: dict[str, Any] | None,
) -> bytes:
    """Return a complete multi-page PDF of the app's displayed analysis."""
    buffer = BytesIO()
    doc = ReportTemplate(
        buffer,
        pagesize=landscape(A4),
        leftMargin=15 * mm,
        rightMargin=15 * mm,
        topMargin=30 * mm,
        bottomMargin=17 * mm,
        title=f"NIFTY Settlement Levels - {report_date}",
        author="NIFTY Settlement Levels app",
    )
    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle(
        "ReportTitle", parent=styles["Title"], fontName="Helvetica-Bold", fontSize=20,
        leading=24, textColor=NAVY, alignment=TA_LEFT, spaceAfter=4,
    ))
    styles.add(ParagraphStyle(
        "ReportSubtitle", parent=styles["BodyText"], fontSize=9, leading=13,
        textColor=MUTED, spaceAfter=8,
    ))
    styles.add(ParagraphStyle(
        "ReportSection", parent=styles["Heading2"], fontName="Helvetica-Bold", fontSize=12,
        leading=15, textColor=BLUE, spaceBefore=12, spaceAfter=6, keepWithNext=True,
    ))
    styles.add(ParagraphStyle(
        "ReportCopy", parent=styles["Code"], fontName="Courier", fontSize=8,
        leading=12, textColor=TEXT, wordWrap="CJK",
    ))

    story: list[Any] = [
        Paragraph("NIFTY Settlement Levels", styles["ReportTitle"]),
        Paragraph(f"Latest data date: {escape(_display(report_date))} | Source CSV: {escape(_display(source_name))}", styles["ReportSubtitle"]),
        HRFlowable(width="100%", thickness=1.2, color=BLUE, spaceAfter=10),
        Paragraph("Inputs and opening levels", styles["ReportSection"]),
    ]
    meta = [
        ["Opening value", _display(open_value), "Strike window", f"{_display(strike_window[0])} to {_display(strike_window[1])}"],
        ["Settlement filter", f"{_display(settlement_range[0])} to {_display(settlement_range[1])}", "One-step ITM call strike", _display(call_itm_strike)],
        ["One-step ITM put strike", _display(put_itm_strike), "Rows in levels table", str(len(result))],
    ]
    story.append(_make_table(meta, [39 * mm, 52 * mm, 48 * mm, 95 * mm], header=False, font_size=8))

    if key_summary is not None:
        story.extend([
            Paragraph("Key strike by combined open interest", styles["ReportSection"]),
            Paragraph("Highest combined CE + PE open interest inside the strike window.", styles["ReportSubtitle"]),
            _make_table([
                ["Key strike", "CE settlement", "PE settlement", "Combined open interest"],
                [key_summary.get("strike"), key_summary.get("ce"), key_summary.get("pe"), key_summary.get("combined_oi")],
            ], [55 * mm, 55 * mm, 55 * mm, 69 * mm]),
        ])

    story.extend([
        Paragraph("Selected strike", styles["ReportSection"]),
        _make_table([
            ["Strike", "CE settlement", "PE settlement"],
            [selected_strike, selected_ce, selected_pe],
        ], [79 * mm, 79 * mm, 76 * mm]),
        Paragraph("Call and put settlement by strike", styles["ReportSection"]),
    ])
    strike_data = [list(strike_quotes.columns)]
    strike_data.extend(strike_quotes.itertuples(index=False, name=None))
    story.append(_make_table(strike_data, [78 * mm, 78 * mm, 78 * mm]))

    story.extend([
        Paragraph("Settlement-derived levels", styles["ReportSection"]),
    ])
    levels_data = [list(result.columns)]
    levels_data.extend(result.itertuples(index=False, name=None))
    story.append(_make_table(levels_data, [58 * mm, 58 * mm, 58 * mm, 58 * mm]))

    story.extend([
        Paragraph("Average level by strike", styles["ReportSection"]),
        Paragraph("Average Level is the mean of the available Call Level and Put Level. Average + 25% is the average multiplied by 1.25.", styles["ReportSubtitle"]),
    ])
    avg_data = [list(average_by_strike.columns)]
    avg_data.extend(average_by_strike.itertuples(index=False, name=None))
    story.append(_make_table(avg_data, [48 * mm] * 5))

    call_values = ", ".join(str(level) for _, level in call_pairs) or "None"
    put_values = ", ".join(str(level) for _, level in put_pairs) or "None"
    adjusted_values = []
    for value in average_by_strike["Average Level"].tolist():
        if value is None or pd.isna(value):
            continue
        adjusted_values.append(_display(float(value) * 1.25))
    copy_data = [
        ["CALL levels", "PUT levels", "Average + 25% values"],
        [Paragraph(call_values, styles["ReportCopy"]), Paragraph(put_values, styles["ReportCopy"]), Paragraph(", ".join(adjusted_values) or "None", styles["ReportCopy"])],
    ]
    story.extend([
        Paragraph("Levels to copy", styles["ReportSection"]),
        _make_table(copy_data, [78 * mm, 78 * mm, 78 * mm]),
        Spacer(1, 8),
        Paragraph("Generated from the uploaded CSV. Settlement-derived levels are informational and are not an execution record.", styles["ReportSubtitle"]),
    ])

    doc.build(story)
    return buffer.getvalue()
