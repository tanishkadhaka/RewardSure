"""Connect to PostgreSQL and create the tables, offer terms and SQL rules."""

import os
from decimal import Decimal
from pathlib import Path

from sqlalchemy import Engine, create_engine
from sqlalchemy.dialects.postgresql import insert

from app.db.models import Base, OfferTerms

RULES_SQL = Path(__file__).parent.parent / "rules" / "cashback.sql"

OFFER_V1 = {
    "version": 1,
    "travel_rate": Decimal("0.05"),
    "other_rate": Decimal("0.01"),
    "period_cap": Decimal("1000.00"),
    "tolerance": Decimal("1.00"),
}


def connect() -> Engine:
    url = os.environ.get("DATABASE_URL")
    if not url:
        raise SystemExit("DATABASE_URL is not set. See .env.example.")
    return create_engine(url)


def init_db(engine: Engine) -> None:
    """Safe to run again: existing data is kept and the views are rebuilt."""
    with engine.begin() as conn:
        Base.metadata.create_all(conn)
        conn.execute(insert(OfferTerms).values(OFFER_V1).on_conflict_do_nothing())
        conn.exec_driver_sql(RULES_SQL.read_text())
