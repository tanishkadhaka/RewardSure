"""Read a statement PDF. Columns are found by their headings, not their position.

Tuned on layout A only. Anything unrecognised rejects the statement; the parser
never skips a row or guesses a value. Text from the PDF is only ever data.
"""

import io
import re
from datetime import date, datetime
from decimal import Decimal

import pdfplumber

from app.ingestion.statement import CREDIT_KINDS, Line, Statement, StatementRejected, Totals, kind_of

COLUMNS = {
    "date": {"date", "transaction date", "posted on"},
    "reference": {"reference", "ref", "ref no"},
    "original_reference": {"original ref", "original reference", "against ref"},
    "description": {"description", "details", "particulars"},
    "category": {"category", "type"},
    "amount": {"amount", "amount (inr)"},
}
SUMMARY = {
    "opening_balance": {"opening balance", "previous balance"},
    "travel_purchases": {"travel purchases"},
    "other_purchases": {"other purchases"},
    "refunds": {"refunds"},
    "fees": {"fees"},
    "interest": {"interest"},
    "payments": {"payments", "payments received"},
    "cashback": {"cashback", "cashback credited"},
    "cashback_reversals": {"cashback reversals", "cashback reversed"},
    "closing_balance": {"closing balance", "new balance"},
}
DATE = r"\d{2}[/ ](?:\d{2}|[A-Z][a-z]{2})[/ ]\d{4}"
PERIOD = re.compile(rf"period\s*:?\s*({DATE})\s*(?:to|-|–)\s*({DATE})", re.IGNORECASE)
AMOUNT = re.compile(r"(-?)((?:\d{1,3}(?:,\d{2,3})*|\d+)\.\d{2})(?: (Dr|Cr))?")


def parse_date(text: str) -> date:
    for pattern in ("%d/%m/%Y", "%d %b %Y"):
        try:
            return datetime.strptime(text, pattern).date()
        except ValueError:
            pass
    raise StatementRejected(f"Cannot read the date {text!r}")


def parse_amount(text: str) -> Decimal:
    """Credits come back negative, whether printed with a minus or with Cr."""
    match = AMOUNT.fullmatch(text)
    if not match or (match[1] and match[3]):
        raise StatementRejected(f"Cannot read the amount {text!r}")
    value = Decimal(match[2].replace(",", ""))
    return -value if match[1] or match[3] == "Cr" else value


def _clean(cell: str | None) -> str:
    return " ".join((cell or "").split())


def _name(heading: str, names: dict[str, set[str]]) -> str | None:
    wanted = heading.lower().rstrip(".:")
    return next((name for name, aliases in names.items() if wanted in aliases), None)


def _read_line(row: dict[str, str]) -> Line:
    kind = kind_of(row["category"])
    amount = parse_amount(row["amount"])
    if amount == 0 or (amount < 0) != (kind in CREDIT_KINDS):
        raise StatementRejected(f"{row['reference']}: {row['amount']} is the wrong sign for a {kind}")
    if not row["reference"]:
        raise StatementRejected(f"A {kind} on {row['date']} has no reference")
    original = row["original_reference"]
    return Line(
        posted_on=parse_date(row["date"]),
        reference=row["reference"],
        original_reference=None if original in ("", "-") else original,
        description=row["description"],
        category=row["category"],
        kind=kind,
        amount=abs(amount),
    )


def parse(pdf: bytes) -> Statement:
    try:
        with pdfplumber.open(io.BytesIO(pdf)) as document:
            text = "\n".join(page.extract_text() or "" for page in document.pages)
            tables = [
                [[_clean(cell) for cell in row] for row in table]
                for page in document.pages
                for table in page.extract_tables()
            ]
    except Exception as error:  # pdfplumber raises many types on damaged files
        raise StatementRejected(f"Cannot open the file as a PDF ({type(error).__name__})") from error

    cards = set(re.findall(r"\bCARD-\d{4}\b", text))
    if len(cards) != 1:
        raise StatementRejected(f"Expected one card reference, found {len(cards)}")
    period = PERIOD.search(text)
    if not period:
        raise StatementRejected("Cannot find the statement period")

    lines: list[Line] = []
    summary: dict[str, Decimal] = {}
    for table in tables:
        columns = [_name(heading, COLUMNS) for heading in table[0]]
        if set(columns) == set(COLUMNS) and len(columns) == len(COLUMNS):
            lines += [_read_line(dict(zip(columns, row, strict=True))) for row in table[1:]]
            continue
        for row in table:
            name = _name(row[0], SUMMARY) if len(row) == 2 else None
            if name is None or name in summary:
                raise StatementRejected(f"Unrecognised or repeated row: {' | '.join(row)}")
            summary[name] = parse_amount(row[1])

    missing = [name.replace("_", " ") for name in SUMMARY if name not in summary]
    if missing:
        raise StatementRejected(f"Missing from the summary: {', '.join(missing)}")
    return Statement(
        card_ref=cards.pop(),
        period_start=parse_date(period[1]),
        period_end=parse_date(period[2]),
        lines=tuple(lines),
        totals=Totals(**summary),
    )
