"""What a statement contains once it has been read, and the check on its totals."""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

PURCHASE_CATEGORIES = {
    "Travel",
    "Groceries",
    "Dining",
    "Fuel",
    "Shopping",
    "Utilities",
    "Health",
    "Entertainment",
}
# Any other printed category must be one of these, so a new kind of charge is
# rejected for a person to look at instead of quietly earning cashback.
OTHER_KINDS = {
    "Refund": "refund",
    "Fee": "fee",
    "Interest": "interest",
    "Payment": "payment",
    "Cashback": "cashback",
    "Cashback reversal": "cashback_reversal",
}
CREDIT_KINDS = {"refund", "payment", "cashback"}


class StatementRejected(Exception):
    """The statement cannot be trusted. The message says why."""


@dataclass(frozen=True)
class Line:
    posted_on: date
    reference: str
    original_reference: str | None
    description: str
    category: str
    kind: str
    amount: Decimal  # always positive; `kind` gives the direction


@dataclass(frozen=True)
class Totals:
    """The summary box printed on the statement."""

    opening_balance: Decimal
    travel_purchases: Decimal
    other_purchases: Decimal
    refunds: Decimal
    fees: Decimal
    interest: Decimal
    payments: Decimal
    cashback: Decimal
    cashback_reversals: Decimal
    closing_balance: Decimal


@dataclass(frozen=True)
class Statement:
    card_ref: str
    period_start: date
    period_end: date
    lines: tuple[Line, ...]
    totals: Totals


def kind_of(category: str) -> str:
    if category in PURCHASE_CATEGORIES:
        return "purchase"
    if category in OTHER_KINDS:
        return OTHER_KINDS[category]
    raise StatementRejected(f"Unknown category {category!r}")


def check(statement: Statement) -> None:
    """Reject the statement unless its lines add up to its printed totals."""
    problems = []

    def add_up(kind: str, travel: bool | None = None) -> Decimal:
        return sum(
            (
                line.amount
                for line in statement.lines
                if line.kind == kind and travel in (None, line.category == "Travel")
            ),
            Decimal("0.00"),
        )

    printed = statement.totals
    found = {
        "travel_purchases": add_up("purchase", travel=True),
        "other_purchases": add_up("purchase", travel=False),
        "refunds": add_up("refund"),
        "fees": add_up("fee"),
        "interest": add_up("interest"),
        "payments": add_up("payment"),
        "cashback": add_up("cashback"),
        "cashback_reversals": add_up("cashback_reversal"),
    }
    found["closing_balance"] = printed.opening_balance + sum(
        -line.amount if line.kind in CREDIT_KINDS else line.amount for line in statement.lines
    )
    for name, amount in found.items():
        expected = getattr(printed, name)
        if amount != expected:
            label = name.replace("_", " ")
            problems.append(f"{label}: statement says {expected}, lines give {amount}")

    if statement.period_start > statement.period_end:
        problems.append("the period ends before it starts")
    purchases = set()
    for line in statement.lines:
        if not statement.period_start <= line.posted_on <= statement.period_end:
            problems.append(f"{line.reference} is dated {line.posted_on}, outside the period")
        if (line.kind == "refund") != (line.original_reference is not None):
            problems.append(f"{line.reference}: only refunds, and all refunds, need an original reference")
        if line.kind == "purchase":
            if line.reference in purchases:
                problems.append(f"purchase reference {line.reference} appears twice")
            purchases.add(line.reference)

    if problems:
        raise StatementRejected("; ".join(problems))
