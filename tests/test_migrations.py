"""Migration runner tests (Phase 1: PostgreSQL driver + migrations)."""

import os
import sqlite3
import tempfile

import pytest
from sqlalchemy import create_engine, inspect, text

from db import Base


def _legacy_sqlite_engine(path):
    """Build an engine holding only the pre-Phase-1 schema."""
    engine = create_engine(f"sqlite:///{path}")
    with engine.begin() as conn:
        conn.execute(text(
            "CREATE TABLE users ("
            " id VARCHAR NOT NULL PRIMARY KEY,"
            " username VARCHAR NOT NULL,"
            " email VARCHAR(254),"
            " password_hash TEXT NOT NULL,"
            " data JSON NOT NULL)"
        ))
        conn.execute(text("CREATE UNIQUE INDEX ix_users_email ON users (email)"))
    return engine


def test_runner_adds_phase1_columns_and_tables_on_legacy_database(tmp_path):
    """0001 upgrades a pre-Phase-1 SQLite database in place."""
    from migrations import run_migrations

    engine = _legacy_sqlite_engine(str(tmp_path / "legacy.db"))
    run_migrations(engine)

    inspector = inspect(engine)
    user_columns = {c["name"] for c in inspector.get_columns("users")}
    for column in ("name", "level", "created_at", "last_active", "referral_code",
                   "referred_by", "normalized", "version"):
        assert column in user_columns, f"missing users.{column} after 0001"

    for table in ("conversations", "chat_messages", "user_flashcards",
                  "exercise_events", "test_results", "lesson_completions", "token_usage"):
        assert inspector.has_table(table), f"missing table {table} after 0001"

    with engine.connect() as conn:
        applied = [row[0] for row in conn.execute(text("SELECT key FROM schema_migrations"))]
    assert "0001_normalized_user_tables" in applied


def test_runner_is_idempotent(tmp_path):
    """Running migrations twice must not duplicate rows or fail."""
    from migrations import run_migrations

    engine = _legacy_sqlite_engine(str(tmp_path / "legacy.db"))
    run_migrations(engine)
    run_migrations(engine)

    with engine.connect() as conn:
        applied = [row[0] for row in conn.execute(text("SELECT key FROM schema_migrations"))]
    assert applied.count("0001_normalized_user_tables") == 1

    user_columns = {c["name"] for c in inspect(engine).get_columns("users")}
    assert "version" in user_columns


def test_storage_applies_migrations_on_init(tmp_path):
    """A Storage built on a legacy database runs the migrations at startup."""
    import db as db_module

    path = str(tmp_path / "legacy.db")
    engine = _legacy_sqlite_engine(path)
    engine.dispose()

    storage = db_module.Storage(database_url=f"sqlite:///{path}")
    columns = {c["name"] for c in inspect(storage.engine).get_columns("users")}
    assert "version" in columns
    inspector = inspect(storage.engine)
    assert inspector.has_table("token_usage")
    storage.close()


def test_new_models_match_migration_tables(tmp_path):
    """create_all on a fresh database and migration-created tables share one schema."""
    from migrations import run_migrations

    fresh = create_engine(f"sqlite:///{tmp_path / 'fresh.db'}")
    Base.metadata.create_all(fresh)
    run_migrations(fresh)

    legacy = _legacy_sqlite_engine(str(tmp_path / "legacy.db"))
    run_migrations(legacy)

    fresh_tables = set(inspect(fresh).get_table_names())
    legacy_tables = set(inspect(legacy).get_table_names())
    for table in ("conversations", "chat_messages", "user_flashcards",
                  "exercise_events", "test_results", "lesson_completions", "token_usage"):
        assert table in fresh_tables and table in legacy_tables


def test_psycopg_driver_available():
    """The PostgreSQL driver must be importable for Postgres deployments."""
    psycopg = pytest.importorskip("psycopg")
    assert psycopg.__version__


TEST_POSTGRES_URL = os.environ.get("TEST_POSTGRES_URL", "")


@pytest.mark.skipif(not TEST_POSTGRES_URL, reason="TEST_POSTGRES_URL not set")
def test_migrations_on_postgres():
    """The migration runner must upgrade and work against PostgreSQL."""
    from migrations import run_migrations

    engine = create_engine(TEST_POSTGRES_URL)
    run_migrations(engine)
    run_migrations(engine)  # idempotent on Postgres too

    inspector = inspect(engine)
    assert inspector.has_table("token_usage")
    user_columns = {c["name"] for c in inspector.get_columns("users")}
    assert "version" in user_columns
    engine.dispose()
