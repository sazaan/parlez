#!/usr/bin/env bash
# Allo backup restore drill (Phase 0 / ALL-13).
# A backup you have not restored from is not a backup.
#
# Verifies, against a real backup directory:
#   1. the newest allo_*.db passes SQLite integrity_check
#   2. it restores into a FRESH empty data dir
#   3. the restored DB opens and its tables are readable
#
# Usage:
#   scripts/backup_restore_drill.sh /path/to/backups
#   # on the server, against the sidecar volume:
#   docker compose -f docker-compose.prod.yml run --rm backup \
#     python /app/scripts/backup_restore_drill.sh /backups
#
# Exits 0 on success, 1 on any failure. Requires python3 (stdlib only).
set -euo pipefail

BACKUP_DIR="${1:?usage: backup_restore_drill.sh /path/to/backups}"

python3 - "$BACKUP_DIR" <<'PY'
import glob, os, shutil, sqlite3, sys, tempfile

backup_dir = sys.argv[1]
backups = sorted(glob.glob(os.path.join(backup_dir, "allo_*.db")))
if not backups:
    print(f"FAIL: no allo_*.db backups found in {backup_dir}", file=sys.stderr)
    sys.exit(1)
backup = backups[-1]
print(f"[drill] newest backup: {os.path.basename(backup)}")

# 1. Integrity check of the backup file itself.
c = sqlite3.connect(backup)
ic = c.execute("PRAGMA integrity_check").fetchone()[0]
c.close()
print(f"[drill] integrity_check(backup): {ic}")
if ic != "ok":
    print("FAIL: backup failed integrity_check", file=sys.stderr)
    sys.exit(1)

# 2. Restore into a fresh, empty data dir (simulates a new host).
with tempfile.TemporaryDirectory() as tmp:
    restored = os.path.join(tmp, "allo.db")
    shutil.copy2(backup, restored)
    for suffix in ("-wal", "-shm"):
        if os.path.exists(backup + suffix):
            shutil.copy2(backup + suffix, restored + suffix)

    # 3. Open as the app would and confirm tables are readable.
    r = sqlite3.connect(restored)
    ic = r.execute("PRAGMA integrity_check").fetchone()[0]
    if ic != "ok":
        print("FAIL: restored DB failed integrity_check", file=sys.stderr)
        sys.exit(1)
    tables = [
        row[0]
        for row in r.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
        )
    ]
    r.close()
    print(f"[drill] integrity_check(restored): {ic}")
    print(f"[drill] restored tables ({len(tables)}): {', '.join(tables[:10])}{' ...' if len(tables) > 10 else ''}")
    if not tables:
        print("FAIL: restored DB has no user tables", file=sys.stderr)
        sys.exit(1)

print("[drill] RESTORE DRILL PASSED")
PY
