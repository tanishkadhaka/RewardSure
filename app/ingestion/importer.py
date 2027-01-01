"""Load one statement PDF into the database, once, with an audit record."""

import hashlib
from dataclasses import asdict, dataclass

from sqlalchemy import Connection, Engine, func, insert, select

from app.db.models import AuditRecord, StatementLine
from app.db.models import Statement as StatementRow
from app.ingestion.parser import parse
from app.ingestion.statement import Statement, StatementRejected, check


@dataclass(frozen=True)
class Outcome:
    status: str  # "imported", "duplicate" or "rejected"
    detail: str


def import_statement(engine: Engine, pdf: bytes, file_name: str, reviewer: str = "system") -> Outcome:
    """Every attempt is audited. Only a new, fully reconciled statement is stored."""
    file_hash = hashlib.sha256(pdf).hexdigest()
    try:
        statement = parse(pdf)
        check(statement)
        with engine.begin() as conn:
            outcome, statement_id = _store(conn, statement, file_hash, file_name)
            _audit(conn, reviewer, outcome, file_hash, file_name, statement_id)
    except StatementRejected as error:
        outcome = Outcome("rejected", str(error))
        with engine.begin() as conn:
            _audit(conn, reviewer, outcome, file_hash, file_name, None)
    return outcome


def _store(conn: Connection, statement: Statement, file_hash: str, file_name: str) -> tuple[Outcome, int]:
    # One import per card at a time, so the checks below cannot race each other.
    conn.execute(select(func.pg_advisory_xact_lock(func.hashtext(statement.card_ref))))

    existing = conn.scalar(select(StatementRow.id).where(StatementRow.file_hash == file_hash))
    if existing:
        return Outcome("duplicate", "This file was already imported"), existing

    overlapping = conn.scalar(
        select(StatementRow.file_name).where(
            StatementRow.card_ref == statement.card_ref,
            StatementRow.period_start <= statement.period_end,
            StatementRow.period_end >= statement.period_start,
        )
    )
    if overlapping:
        raise StatementRejected(
            f"{statement.card_ref} already has a statement for this period: {overlapping}"
        )

    references = [line.reference for line in statement.lines if line.kind == "purchase"]
    reused = conn.scalars(
        select(StatementLine.reference).where(
            StatementLine.card_ref == statement.card_ref,
            StatementLine.kind == "purchase",
            StatementLine.reference.in_(references),
        )
    ).all()
    if reused:
        raise StatementRejected(f"Purchase references already used on this card: {', '.join(reused)}")

    statement_id = conn.scalar(
        insert(StatementRow)
        .values(
            file_hash=file_hash,
            file_name=file_name,
            card_ref=statement.card_ref,
            period_start=statement.period_start,
            period_end=statement.period_end,
            opening_balance=statement.totals.opening_balance,
            closing_balance=statement.totals.closing_balance,
        )
        .returning(StatementRow.id)
    )
    rows = [
        {"statement_id": statement_id, "card_ref": statement.card_ref, "line_no": number, **asdict(line)}
        for number, line in enumerate(statement.lines, start=1)
    ]
    if rows:
        conn.execute(insert(StatementLine), rows)
    return Outcome("imported", f"{len(rows)} lines"), statement_id


def _audit(
    conn: Connection,
    reviewer: str,
    outcome: Outcome,
    file_hash: str,
    file_name: str,
    statement_id: int | None,
) -> None:
    conn.execute(
        insert(AuditRecord).values(
            reviewer=reviewer,
            action=f"statement_{outcome.status}",
            file_hash=file_hash,
            statement_id=statement_id,
            detail=f"{file_name}: {outcome.detail}",
        )
    )
