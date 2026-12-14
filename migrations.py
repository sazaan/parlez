"""Startup schema migrations for Allo.

Phase 1 of the production-readiness plan replaces ad-hoc column patches with a
deterministic, ordered migration runner. Each migration is applied at most once
per database and recorded in `schema_migrations`. Migrations must be idempotent
enough to survive `create_all`-built fresh databases as well as legacy databases
that predate the normalized tables.

Supported dialects: sqlite and postgresql (DATABASE_URL selects the backend).
Run migrations with a single app instance during deployment, matching the
existing guidance for `_migrate_user_email`.
"""

import logging
import time

from sqlalchemy import inspect, text

logger = logging.getLogger(__name__)

SCHEMA_MIGRATIONS_DDL = (
    "CREATE TABLE IF NOT EXISTS schema_migrations ("
    " key VARCHAR(80) PRIMARY KEY,"
    " applied_at DOUBLE PRECISION NOT NULL)"
)

# users profile columns added in Phase 1 (name -> DDL, portable across dialects).
USER_COLUMNS_0001 = [
    ("name", "VARCHAR(120)"),
    ("level", "VARCHAR(8)"),
    ("created_at", "DOUBLE PRECISION"),
    ("last_active", "VARCHAR(16)"),
    ("referral_code", "VARCHAR(32)"),
    ("referred_by", "VARCHAR(32)"),
    ("normalized", "INTEGER NOT NULL DEFAULT 0"),
    ("version", "INTEGER NOT NULL DEFAULT 1"),
]


def _migration_0001(conn):
    """Normalized user tables + users profile columns + token_usage."""
    from db import (
        Base, User, Conversation, ChatMessage, UserFlashcard,
        ExerciseEvent, UserTestResult, LessonCompletion, TokenUsage,
    )

    inspector = inspect(conn)
    existing = {c["name"] for c in inspector.get_columns("users")}
    for name, ddl in USER_COLUMNS_0001:
        if name not in existing:
            conn.execute(text(f"ALTER TABLE users ADD COLUMN {name} {ddl}"))

    Base.metadata.create_all(
        conn,
        tables=[
            User.__table__, Conversation.__table__, ChatMessage.__table__,
            UserFlashcard.__table__, ExerciseEvent.__table__,
            UserTestResult.__table__, LessonCompletion.__table__,
            TokenUsage.__table__,
        ],
        checkfirst=True,
    )


MIGRATIONS = [
    ("0001_normalized_user_tables", _migration_0001),
]


def run_migrations(engine):
    """Apply every not-yet-recorded migration, in order, exactly once."""
    with engine.begin() as conn:
        conn.execute(text(SCHEMA_MIGRATIONS_DDL))
        applied = {
            row[0] for row in conn.execute(text("SELECT key FROM schema_migrations"))
        }

    for key, migrate in MIGRATIONS:
        if key in applied:
            continue
        started = time.time()
        with engine.begin() as conn:
            migrate(conn)
            conn.execute(
                text("INSERT INTO schema_migrations (key, applied_at) VALUES (:key, :at)"),
                {"key": key, "at": time.time()},
            )
        logger.info("database.migration.applied", extra={
            "event": "database.migration.applied",
            "migration": key,
            "duration_ms": round((time.time() - started) * 1000, 2),
        })
