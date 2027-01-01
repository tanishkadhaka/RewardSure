"""Build small statements for tests: one tuple per line, one list per month."""

from calendar import monthrange
from datetime import date
from decimal import Decimal

from sqlalchemy import Engine, text

from app.ingestion.importer import import_statement
from app.ingestion.statement import Line, Statement, kind_of
from data.generate import make_statement
from data.layouts import LAYOUTS


def line(
    category: str, amount: str, reference: str = "TX1", original: str | None = None, day: int = 10
) -> Line:
    """Dated in January 2026; `statements` moves it to the right month."""
    return Line(
        date(2026, 1, day), reference, original, "Test line", category, kind_of(category), Decimal(amount)
    )


def statements(*months: list[Line], card_ref: str = "CARD-0001") -> list[Statement]:
    result = []
    for month, lines in enumerate(months, start=1):
        start = date(2026, month, 1)
        end = date(2026, month, monthrange(2026, month)[1])
        moved = [Line(**{**vars(item), "posted_on": item.posted_on.replace(month=month)}) for item in lines]
        result.append(make_statement(card_ref, start, end, moved, Decimal("5000.00")))
    return result


def load(engine: Engine, *months: list[Line], layout: str = "a") -> None:
    for statement in statements(*months):
        outcome = import_statement(engine, LAYOUTS[layout](statement), "test.pdf")
        assert outcome.status == "imported", outcome.detail


def results(engine: Engine) -> list:
    with engine.connect() as conn:
        return conn.execute(text("SELECT * FROM statement_results ORDER BY card_ref, period_start")).all()


def exceptions(engine: Engine) -> list:
    with engine.connect() as conn:
        return conn.execute(text("SELECT * FROM exceptions ORDER BY card_ref, period_start, type")).all()


def count(engine: Engine, table: str) -> int:
    with engine.connect() as conn:
        return conn.scalar(text(f"SELECT COUNT(*) FROM {table}"))
