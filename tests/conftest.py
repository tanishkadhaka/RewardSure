"""A clean test database for each test that asks for one.

It uses the server in DATABASE_URL but its own database, named with a `_test`
suffix, so the tests can never touch imported statements.
"""

import os

import pytest
from sqlalchemy import create_engine, make_url, text

from app.db.models import Base
from app.db.setup import init_db


@pytest.fixture(scope="session")
def test_engine():
    if "DATABASE_URL" not in os.environ:
        pytest.fail("DATABASE_URL is not set. Start PostgreSQL and see .env.example.")
    url = make_url(os.environ["DATABASE_URL"])
    name = f"{url.database}_test"
    admin = create_engine(url, isolation_level="AUTOCOMMIT")
    with admin.connect() as conn:
        if not conn.scalar(text("SELECT 1 FROM pg_database WHERE datname = :name"), {"name": name}):
            conn.exec_driver_sql(f'CREATE DATABASE "{name}"')
    admin.dispose()
    engine = create_engine(url.set(database=name))
    init_db(engine)
    yield engine
    engine.dispose()


@pytest.fixture
def engine(test_engine):
    with test_engine.begin() as conn:
        tables = ", ".join(t.name for t in Base.metadata.sorted_tables if t.name != "offer_terms")
        conn.exec_driver_sql(f"TRUNCATE {tables} RESTART IDENTITY")
    return test_engine
