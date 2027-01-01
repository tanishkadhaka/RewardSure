"""Uploads: once only, all or nothing, and always audited."""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from decimal import Decimal

from sqlalchemy import text

from app.ingestion.importer import import_statement
from data.layouts import layout_a, layout_b
from tests.helpers import count, line, results, statements


def audit(engine):
    with engine.connect() as conn:
        return conn.execute(text("SELECT * FROM audit_log ORDER BY id")).all()


def test_same_file_twice_changes_nothing_but_is_audited(engine):
    [statement] = statements([line("Travel", "2000.00")])
    pdf = layout_a(statement)
    assert import_statement(engine, pdf, "one.pdf").status == "imported"
    before = results(engine)
    assert import_statement(engine, pdf, "renamed.pdf").status == "duplicate"
    assert results(engine) == before
    assert (count(engine, "statements"), count(engine, "statement_lines")) == (1, 1)
    records = audit(engine)
    assert [record.action for record in records] == ["statement_imported", "statement_duplicate"]
    assert all(record.reviewer == "system" and record.at for record in records)


def test_same_file_uploaded_at_the_same_moment_is_stored_once(engine):
    [statement] = statements([line("Travel", "2000.00")])
    pdf = layout_a(statement)
    with ThreadPoolExecutor(4) as pool:
        outcomes = list(pool.map(lambda _: import_statement(engine, pdf, "one.pdf").status, range(4)))
    assert sorted(outcomes) == ["duplicate", "duplicate", "duplicate", "imported"]


def test_rejected_statement_stores_nothing_and_says_why(engine):
    [statement] = statements([line("Travel", "2000.00")])
    wrong = replace(statement.totals, closing_balance=Decimal("1.00"))
    outcome = import_statement(engine, layout_a(replace(statement, totals=wrong)), "bad.pdf")
    assert outcome.status == "rejected"
    assert "closing balance: statement says 1.00, lines give 7000.00" in outcome.detail
    assert count(engine, "statements") == 0
    [record] = audit(engine)
    assert record.action == "statement_rejected" and outcome.detail in record.detail


def test_second_statement_for_the_same_card_and_period_is_rejected(engine):
    [statement] = statements([line("Travel", "2000.00")])
    import_statement(engine, layout_a(statement), "a.pdf")
    outcome = import_statement(engine, layout_b(statement), "b.pdf")
    assert outcome.status == "rejected" and "already has a statement" in outcome.detail


def test_purchase_reference_reused_in_a_later_statement_is_rejected(engine):
    january, february = statements([line("Travel", "2000.00")], [line("Dining", "10.00")])
    import_statement(engine, layout_a(january), "jan.pdf")
    outcome = import_statement(engine, layout_a(february), "feb.pdf")
    assert outcome.status == "rejected" and "TX1" in outcome.detail


def test_statements_can_arrive_in_any_order(engine):
    january, february = statements([line("Travel", "2000.00")], [line("Refund", "2000.00", "TX2", "TX1")])
    import_statement(engine, layout_a(february), "feb.pdf")
    import_statement(engine, layout_a(january), "jan.pdf")
    assert [row.expected for row in results(engine)] == [Decimal("100.00"), Decimal("-100.00")]
