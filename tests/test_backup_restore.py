"""Backup + restore drill (ALL-4 acceptance item 4).

Proves the full disaster-recovery loop against a throwaway SQLite database:
backup -> verify snapshot integrity -> simulated data loss -> restore ->
verify recovered data and PRAGMA integrity_check.

The tests never touch data/allo.db: each test points DATABASE_URL at its own
temp database (backup.py reads the env var at call time), mirroring the
conftest.py isolation rule.
"""

import os
import sqlite3
from datetime import datetime, timezone

import pytest

import backup


def _seed_db(db_path: str, marker: str) -> None:
    conn = sqlite3.connect(db_path)
    try:
        conn.execute("CREATE TABLE drill_notes (id INTEGER PRIMARY KEY, note TEXT)")
        conn.execute("INSERT INTO drill_notes (note) VALUES (?)", (marker,))
        conn.commit()
    finally:
        conn.close()


def _read_marker(db_path: str):
    conn = sqlite3.connect(db_path)
    try:
        conn.execute("PRAGMA integrity_check")
        row = conn.execute("SELECT note FROM drill_notes LIMIT 1").fetchone()
        return row[0] if row else None
    finally:
        conn.close()


@pytest.fixture()
def drill_env(tmp_path, monkeypatch):
    """Isolated DATABASE_URL + backup dir; returns (db_path, backups_dir)."""
    db_path = tmp_path / "drill.db"
    backups_dir = tmp_path / "backups"
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{db_path}")
    return str(db_path), str(backups_dir)


def test_backup_creates_verified_snapshot(drill_env):
    db_path, backups_dir = drill_env
    _seed_db(db_path, "drill-marker-v1")

    path = backup.backup_database(backups_dir, keep=5)

    assert os.path.exists(path)
    assert backup._verify_backup(path) is None  # integrity_check == "ok"
    assert _read_marker(path) == "drill-marker-v1"


def test_restore_recovers_data_after_loss(drill_env):
    """The full drill: backup, lose the data, restore, prove the data is back."""
    db_path, backups_dir = drill_env
    _seed_db(db_path, "drill-marker-v1")

    path = backup.backup_database(backups_dir, keep=5)

    # Simulate the disaster: data wiped after the backup.
    conn = sqlite3.connect(db_path)
    try:
        conn.execute("DELETE FROM drill_notes")
        conn.commit()
    finally:
        conn.close()
    assert _read_marker(db_path) is None

    # Restore (same code path as `backup.py --restore`).
    backup.restore_database(path)

    assert _read_marker(db_path) == "drill-marker-v1"
    # Restored file must be a consistent database.
    conn = sqlite3.connect(db_path)
    try:
        assert conn.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    finally:
        conn.close()


def test_restore_removes_stale_wal_files(drill_env):
    db_path, backups_dir = drill_env
    _seed_db(db_path, "drill-marker-v1")

    path = backup.backup_database(backups_dir, keep=5)

    # Stale WAL/SHM files must not survive a restore.
    for suffix in ("-wal", "-shm"):
        with open(db_path + suffix, "w") as f:
            f.write("stale")

    backup.restore_database(path)

    # WAL/SHM files are re-created on every connection once the DB is in WAL
    # mode, so assert immediately after the restore, before opening the DB.
    for suffix in ("-wal", "-shm"):
        assert not os.path.exists(db_path + suffix)
    assert _read_marker(db_path) == "drill-marker-v1"


def test_restore_rejects_missing_backup(drill_env):
    db_path, _ = drill_env
    _seed_db(db_path, "x")
    with pytest.raises(RuntimeError, match="not found"):
        backup.restore_database("/nonexistent/allo_00000000_000000.db")


def test_restore_rejects_corrupt_backup(drill_env, tmp_path):
    db_path, _ = drill_env
    _seed_db(db_path, "x")
    corrupt = tmp_path / "allo_corrupt.db"
    corrupt.write_bytes(b"this is not a sqlite database at all")
    with pytest.raises(RuntimeError, match="integrity|not a database|file is not"):
        backup.restore_database(str(corrupt))
    # The live DB must be untouched after a failed restore.
    assert _read_marker(db_path) == "x"


def test_backup_rotation_keeps_last_n(drill_env, monkeypatch):
    db_path, backups_dir = drill_env
    _seed_db(db_path, "rotation")

    # Deterministic filenames despite same-second runs.
    counter = {"n": 0}

    class FakeDatetime(datetime):
        @classmethod
        def now(cls, tz=None):
            counter["n"] += 1
            return datetime(2026, 1, counter["n"], 0, 0, 0, tzinfo=timezone.utc)

    monkeypatch.setattr(backup, "datetime", FakeDatetime)
    # getctime is not settable on crafted files; order by mtime instead.
    monkeypatch.setattr(backup.os.path, "getctime", os.path.getmtime)

    first = backup.backup_database(backups_dir, keep=2)
    second = backup.backup_database(backups_dir, keep=2)
    third = backup.backup_database(backups_dir, keep=2)

    remaining = sorted(f for f in os.listdir(backups_dir) if f.endswith(".db"))
    assert remaining == sorted([os.path.basename(second), os.path.basename(third)])
    assert os.path.exists(first) is False  # oldest pruned
    assert _read_marker(os.path.join(backups_dir, remaining[0])) == "rotation"


def test_backup_rejects_non_sqlite_url(monkeypatch, tmp_path):
    monkeypatch.setenv("DATABASE_URL", "postgresql://user:pass@localhost/db")
    with pytest.raises(RuntimeError, match="only supports SQLite"):
        backup.backup_database(str(tmp_path / "backups"), keep=2)
