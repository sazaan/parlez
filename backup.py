#!/usr/bin/env python3
"""
Automated SQLite backup for Allo.

Creates a timestamped backup of data/allo.db using SQLite's online backup,
which is safe to run while the application is running.

Usage:
    python3 backup.py                    # keep last 7 backups
    python3 backup.py --keep 30          # keep last 30 backups
    python3 backup.py --dest /backups    # backup destination directory
    python3 backup.py --restore /backups/allo_20260101_030000.db
                                         # restore from a backup (stop the app first!)

Restore procedure (see docs/BACKUP_RESTORE.md for the full runbook):
    1. Stop the app:      docker compose -f docker-compose.prod.yml stop chatbot
    2. Run the restore:   python3 backup.py --restore /backups/allo_<timestamp>.db
    3. Start the app:     docker compose -f docker-compose.prod.yml start chatbot
    4. Verify:            curl -fsS https://<host>/health
"""

import os
import sys
import shutil
import sqlite3
import argparse
from datetime import datetime, timezone

import db


def _sqlite_path(storage: db.Storage) -> str:
    """Return the filesystem path for a SQLite database URL."""
    url = storage.database_url
    if not url.startswith("sqlite:///"):
        raise RuntimeError(f"Backup only supports SQLite databases, got: {url}")
    return url[len("sqlite:///"):]


def _require_sqlite_url() -> str:
    """Validate the configured URL BEFORE constructing a SQLAlchemy engine.

    Storage() builds the dialect eagerly; a postgres URL would fail with an
    unrelated driver ImportError instead of a clear backup-specific error.
    """
    url = db.get_database_url()
    if not url.startswith("sqlite:///"):
        raise RuntimeError(f"Backup only supports SQLite databases, got: {url}")
    return url


def _verify_backup(backup_path: str) -> None:
    """Raise if the backup file is not a readable, consistent SQLite database."""
    check = sqlite3.connect(backup_path)
    try:
        try:
            result = check.execute("PRAGMA integrity_check").fetchone()[0]
        except sqlite3.DatabaseError as exc:
            raise RuntimeError(f"Backup is not a readable SQLite database: {exc}") from exc
        if result != "ok":
            raise RuntimeError(f"Backup failed integrity check: {result}")
    finally:
        check.close()


def restore_database(backup_path: str) -> str:
    """Restore the configured database from a backup file.

    Caller must stop the application first (documented in docs/BACKUP_RESTORE.md).
    Replaces the live DB file with the backup and removes stale WAL/SHM files
    so a torn write-ahead log cannot re-corrupt the restored database.
    """
    backup_path = os.path.abspath(backup_path)
    if not os.path.exists(backup_path):
        raise RuntimeError(f"Backup file not found: {backup_path}")

    # Fail fast on a bad backup BEFORE touching the live database.
    _verify_backup(backup_path)

    _require_sqlite_url()
    db_path = _sqlite_path(db.Storage())

    for suffix in ("-wal", "-shm"):
        stale = db_path + suffix
        if os.path.exists(stale):
            os.remove(stale)

    shutil.copy2(backup_path, db_path)
    print(f"Restored {backup_path} -> {db_path}")
    return db_path


def backup_database(dest_dir: str, keep: int):
    os.makedirs(dest_dir, exist_ok=True)

    _require_sqlite_url()
    storage = db.Storage()
    db_path = _sqlite_path(storage)

    timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    backup_name = f"allo_{timestamp}.db"
    backup_path = os.path.join(dest_dir, backup_name)

    # Use SQLite's online backup for a consistent snapshot.
    source = sqlite3.connect(db_path)
    try:
        dest = sqlite3.connect(backup_path)
        try:
            with dest:
                source.backup(dest)
        finally:
            dest.close()
    finally:
        source.close()

    # Copy WAL files if they exist (WAL mode is enabled).
    for suffix in ("-wal", "-shm"):
        src = db_path + suffix
        if os.path.exists(src):
            shutil.copy2(src, backup_path + suffix)

    # Prove the snapshot is usable NOW, not during a disaster.
    _verify_backup(backup_path)

    # Remove old backups.
    backups = sorted(
        [f for f in os.listdir(dest_dir) if f.startswith("allo_") and f.endswith(".db")],
        key=lambda f: os.path.getctime(os.path.join(dest_dir, f)),
    )
    for old in backups[:-keep]:
        old_path = os.path.join(dest_dir, old)
        os.remove(old_path)
        for suffix in ("-wal", "-shm"):
            wal_path = old_path + suffix
            if os.path.exists(wal_path):
                os.remove(wal_path)
        print(f"Removed old backup: {old}")

    print(f"Backup created: {backup_path}")
    storage.close()
    return backup_path


def main():
    parser = argparse.ArgumentParser(description="Backup Allo SQLite database")
    parser.add_argument("--dest", default="data/backups", help="Backup destination directory")
    parser.add_argument("--keep", type=int, default=7, help="Number of backups to keep")
    parser.add_argument(
        "--restore",
        metavar="BACKUP_FILE",
        help="Restore the database from the given backup file (stop the app first!)",
    )
    args = parser.parse_args()

    if args.restore:
        restore_database(args.restore)
        return

    _require_sqlite_url()
    storage = db.Storage()
    db_path = _sqlite_path(storage)
    storage.close()

    if not os.path.exists(db_path):
        print(f"Database not found: {db_path}", file=sys.stderr)
        sys.exit(1)

    backup_database(args.dest, args.keep)


if __name__ == "__main__":
    main()
