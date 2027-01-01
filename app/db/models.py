"""Database tables. Every amount is NUMERIC, never a float."""

from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Numeric,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

Money = Numeric(14, 2)


class Base(DeclarativeBase):
    pass


class OfferTerms(Base):
    """The offer in force. The SQL rules read their numbers from here."""

    __tablename__ = "offer_terms"

    version: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)
    travel_rate: Mapped[Decimal] = mapped_column(Numeric(6, 4))
    other_rate: Mapped[Decimal] = mapped_column(Numeric(6, 4))
    period_cap: Mapped[Decimal] = mapped_column(Money)
    tolerance: Mapped[Decimal] = mapped_column(Money)


class Statement(Base):
    __tablename__ = "statements"
    __table_args__ = (
        UniqueConstraint("card_ref", "period_start"),
        UniqueConstraint("id", "card_ref"),
        CheckConstraint("period_start <= period_end", name="period_in_order"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    file_hash: Mapped[str] = mapped_column(unique=True)
    file_name: Mapped[str]
    card_ref: Mapped[str]
    period_start: Mapped[date]
    period_end: Mapped[date]
    opening_balance: Mapped[Decimal] = mapped_column(Money)
    closing_balance: Mapped[Decimal] = mapped_column(Money)


class StatementLine(Base):
    """One printed line. `amount` is always positive; `kind` gives the direction."""

    __tablename__ = "statement_lines"
    __table_args__ = (
        UniqueConstraint("statement_id", "line_no"),
        # card_ref is repeated here so a purchase reference can be unique per card;
        # this key stops it drifting from the statement's own card.
        ForeignKeyConstraint(["statement_id", "card_ref"], ["statements.id", "statements.card_ref"]),
        Index(
            "one_purchase_per_reference",
            "card_ref",
            "reference",
            unique=True,
            postgresql_where=text("kind = 'purchase'"),
        ),
        CheckConstraint("amount > 0", name="amount_positive"),
        CheckConstraint(
            "kind IN ('purchase', 'refund', 'fee', 'interest', 'payment', 'cashback', 'cashback_reversal')",
            name="kind_known",
        ),
        CheckConstraint(
            "(kind = 'refund') = (original_reference IS NOT NULL)",
            name="refund_has_original",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    statement_id: Mapped[int]
    card_ref: Mapped[str]
    line_no: Mapped[int]
    posted_on: Mapped[date]
    reference: Mapped[str]
    original_reference: Mapped[str | None]
    description: Mapped[str]
    category: Mapped[str]
    kind: Mapped[str]
    amount: Mapped[Decimal] = mapped_column(Money)


class AuditRecord(Base):
    __tablename__ = "audit_log"

    id: Mapped[int] = mapped_column(primary_key=True)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.clock_timestamp())
    reviewer: Mapped[str]
    action: Mapped[str]
    file_hash: Mapped[str]
    statement_id: Mapped[int | None] = mapped_column(ForeignKey("statements.id"))
    detail: Mapped[str]


class PortalCheck(Base):
    """What the rewards portal showed for a statement, and the verdict at that moment."""

    __tablename__ = "portal_checks"
    __table_args__ = (
        CheckConstraint("outcome IN ('match', 'mismatch', 'not_shown', 'unreadable')", name="outcome_known"),
        CheckConstraint("(outcome = 'match') = (screenshot IS NULL)", name="failure_has_screenshot"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    statement_id: Mapped[int] = mapped_column(ForeignKey("statements.id"))
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    portal_url: Mapped[str]
    shown_text: Mapped[str | None]
    shown: Mapped[Decimal | None] = mapped_column(Money)
    expected: Mapped[Decimal] = mapped_column(Money)
    difference: Mapped[Decimal | None] = mapped_column(Money)
    outcome: Mapped[str]
    screenshot: Mapped[str | None]  # file name inside the evidence folder
