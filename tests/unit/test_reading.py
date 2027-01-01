"""Reading values, and rejecting statements that do not add up. No database."""

from dataclasses import replace
from decimal import Decimal

import pytest

from app.ingestion.parser import parse, parse_amount
from app.ingestion.statement import StatementRejected, check
from data.layouts import LAYOUTS
from tests.helpers import line, statements


@pytest.mark.parametrize(
    ("printed", "value"),
    [
        ("1,234.50 Dr", "1234.50"),
        ("1,234.50 Cr", "-1234.50"),
        ("-99.00", "-99.00"),
        ("1,00,000.00", "100000.00"),
        ("1500.00", "1500.00"),
    ],
)
def test_amounts(printed, value):
    assert parse_amount(printed) == Decimal(value)


@pytest.mark.parametrize("printed", ["", "12", "1.5", "1,2.00", "-5.00 Cr", "abc", "1.005"])
def test_unreadable_amounts_are_rejected(printed):
    with pytest.raises(StatementRejected):
        parse_amount(printed)


@pytest.mark.parametrize("layout", LAYOUTS)
def test_every_field_survives_the_pdf(layout):
    [statement] = statements(
        [
            line("Travel", "1234.56"),
            line("Refund", "100.00", "TX2", "TX1"),
            line("Fee", "10.00", "TX3"),
            line("Interest", "5.00", "TX4"),
            line("Payment", "9000.00", "TX5"),
            line("Cashback", "56.73", "TX6"),
            line("Cashback reversal", "2.00", "TX7"),
        ]
    )
    assert statement.totals.closing_balance < 0
    assert parse(LAYOUTS[layout](statement)) == statement


@pytest.mark.parametrize("layout", LAYOUTS)
def test_statements_over_several_pages(layout):
    [statement] = statements([line("Dining", "10.00", f"TX{n}") for n in range(120)])
    assert parse(LAYOUTS[layout](statement)) == statement


def test_statement_with_no_lines():
    [statement] = statements([])
    check(parse(LAYOUTS["a"](statement)))


@pytest.mark.parametrize("field", ["travel_purchases", "fees", "cashback", "closing_balance"])
def test_wrong_printed_total_is_rejected_and_named(field):
    [statement] = statements([line("Travel", "100.00")])
    wrong = replace(statement.totals, **{field: getattr(statement.totals, field) + Decimal("0.01")})
    with pytest.raises(StatementRejected, match=field.replace("_", " ")):
        check(replace(statement, totals=wrong))


def test_line_outside_the_period_is_rejected():
    [january, february] = statements([line("Travel", "100.00")], [])
    with pytest.raises(StatementRejected, match="outside the period"):
        check(replace(february, lines=january.lines, totals=january.totals))


def test_repeated_purchase_reference_is_rejected():
    [statement] = statements([line("Travel", "100.00"), line("Dining", "50.00")])
    with pytest.raises(StatementRejected, match="appears twice"):
        check(statement)


def test_unknown_category_is_rejected():
    [statement] = statements([line("Travel", "100.00")])
    odd = replace(statement, lines=(replace(statement.lines[0], category="Handling charge"),))
    with pytest.raises(StatementRejected, match="Handling charge"):
        parse(LAYOUTS["a"](odd))


def test_a_file_that_is_not_a_pdf_is_rejected():
    with pytest.raises(StatementRejected, match="Cannot open"):
        parse(b"not a pdf")
