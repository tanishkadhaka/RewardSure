"""Draw a statement as a PDF, in the style of two fictional card issuers."""

import io
from decimal import Decimal

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table

from app.ingestion.statement import CREDIT_KINDS, Statement

STYLES = getSampleStyleSheet()
GRID = [("GRID", (0, 0), (-1, -1), 0.5, colors.grey), ("FONTSIZE", (0, 0), (-1, -1), 8)]


def _pdf(parts: list) -> bytes:
    buffer = io.BytesIO()
    # invariant leaves out the creation time, so the same statement gives the same bytes
    SimpleDocTemplate(buffer, pagesize=A4, invariant=1).build(parts)
    return buffer.getvalue()


def layout_a(statement: Statement) -> bytes:
    """Summary first, dates as 05/01/2026, amounts marked Dr or Cr."""
    totals = statement.totals
    summary = [
        ["Opening balance", totals.opening_balance],
        ["Travel purchases", totals.travel_purchases],
        ["Other purchases", totals.other_purchases],
        ["Refunds", totals.refunds],
        ["Fees", totals.fees],
        ["Interest", totals.interest],
        ["Payments", totals.payments],
        ["Cashback", totals.cashback],
        ["Cashback reversals", totals.cashback_reversals],
        ["Closing balance", totals.closing_balance],
    ]
    rows = [["Date", "Reference", "Description", "Category", "Original ref", "Amount"]]
    for line in statement.lines:
        mark = "Cr" if line.kind in CREDIT_KINDS else "Dr"
        rows.append(
            [
                f"{line.posted_on:%d/%m/%Y}",
                line.reference,
                line.description,
                line.category,
                line.original_reference or "",
                f"{line.amount:,.2f} {mark}",
            ]
        )
    return _pdf(
        [
            Paragraph("Sample Card Statement", STYLES["Title"]),
            Paragraph("Synthetic data. All amounts in INR.", STYLES["Normal"]),
            Paragraph(f"Card reference: {statement.card_ref}", STYLES["Normal"]),
            Paragraph(
                f"Statement period: {statement.period_start:%d/%m/%Y} to {statement.period_end:%d/%m/%Y}",
                STYLES["Normal"],
            ),
            Spacer(1, 12),
            Table([[label, _money(value)] for label, value in summary], style=GRID),
            Spacer(1, 12),
            Table(rows, style=GRID, repeatRows=1),
        ]
    )


def layout_b(statement: Statement) -> bytes:
    """Transactions first in another column order, dates as 05 Jan 2026, credits with a minus."""
    totals = statement.totals
    rows = [["Ref no.", "Posted on", "Type", "Particulars", "Amount (INR)", "Against ref"]]
    for line in statement.lines:
        sign = "-" if line.kind in CREDIT_KINDS else ""
        rows.append(
            [
                line.reference,
                f"{line.posted_on:%d %b %Y}",
                line.category,
                line.description,
                f"{sign}{line.amount:,.2f}",
                line.original_reference or "-",
            ]
        )
    summary = [
        ["Previous balance", totals.opening_balance],
        ["Travel purchases", totals.travel_purchases],
        ["Other purchases", totals.other_purchases],
        ["Fees", totals.fees],
        ["Interest", totals.interest],
        ["Refunds", totals.refunds],
        ["Payments received", totals.payments],
        ["Cashback credited", totals.cashback],
        ["Cashback reversed", totals.cashback_reversals],
        ["New balance", totals.closing_balance],
    ]
    return _pdf(
        [
            Paragraph("Example Rewards Card", STYLES["Heading1"]),
            Paragraph(
                f"{statement.card_ref} | Billing period: "
                f"{statement.period_start:%d %b %Y} - {statement.period_end:%d %b %Y}",
                STYLES["Normal"],
            ),
            Spacer(1, 12),
            Table(rows, style=GRID, repeatRows=1),
            Spacer(1, 18),
            Paragraph("Account summary (synthetic data)", STYLES["Heading3"]),
            Table([[label, _money(value)] for label, value in summary], style=GRID),
        ]
    )


def _money(value: Decimal) -> str:
    return f"{value:,.2f}"


LAYOUTS = {"a": layout_a, "b": layout_b}
