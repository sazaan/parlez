# Backup & Restore Runbook (Allo)

Status: **proven**. A backup → restore drill was executed on 2026-12-14 and is
enforced by an automated test (`tests/test_backup_restore.py`, 7 tests).

## What exists

| Piece | Where | Notes |
|---|---|---|
| Nightly backup sidecar | `docker-compose.prod.yml` (`backup` service) | Runs `backup.py` every 24h (`BACKUP_INTERVAL_SECONDS`), writes to the **separate** `backup_data` volume (not `./data`), keeps last 30. |
| Backup tool | `backup.py` | SQLite online backup (safe while the app runs), timestamped `allo_YYYYMMDD_HHMMSS.db`, verifies each snapshot with `PRAGMA integrity_check`, prunes old backups. |
| Restore tool | `backup.py --restore FILE` | Validates the backup **before** touching the live DB, removes stale `-wal`/`-shm` files, replaces the DB file. |
| Automated test | `tests/test_backup_restore.py` | Backup round-trip, disaster + restore, stale-WAL handling, corrupt/missing backup rejection, rotation (`--keep`), non-SQLite URL rejection. |

## Manual backup

```bash
# Inside the app container or on the host (venv):
python3 backup.py --dest /backups --keep 30

# One-off from the prod compose setup (uses the backup_data volume):
docker compose -f docker-compose.prod.yml run --rm backup \
  python backup.py --dest /backups --keep 30
```

Snapshots are consistent even while the app is running (SQLite online backup),
and each one is integrity-checked at creation time — a bad snapshot fails the
backup run instead of being discovered during a disaster.

## Restore procedure

1. **Stop the app** (prevents writes racing the file copy):
   ```bash
   docker compose -f docker-compose.prod.yml stop chatbot
   ```
2. **Restore** (validates the backup first; refuses to touch the DB if the
   backup fails `PRAGMA integrity_check`). For the standard prod layout
   (`./data:/app/data` host bind mount), run the restore **on the host**:
   ```bash
   DATABASE_URL=sqlite:////abs/path/to/data/allo.db python3 backup.py --restore backup_file.db
   # or, reading straight out of the backup_data volume on the host:
   docker run --rm -v parlez_backup_data:/backups:ro -v $PWD/data:/data \
     -e DATABASE_URL=sqlite:////data/allo.db allo-chatbot:local \
     python backup.py --restore /backups/allo_<timestamp>.db
   ```
3. **Start the app**:
   ```bash
   docker compose -f docker-compose.prod.yml start chatbot
   ```
4. **Verify**:
   ```bash
   curl -fsS https://<host>/health   # must return {"status":"healthy",...}
   ```
   and spot-check real data (e.g. an admin login or a known learner record).

Stale `-wal`/`-shm` files are removed automatically during restore so a torn
write-ahead log cannot re-corrupt the restored database.

## Off-site copies

Backups on the same host are not a real backup. Ship the `backup_data` volume
(or `data/backups`) off-site daily and **verify** the copies:

```bash
# Example: encrypted nightly sync to object storage (run after the sidecar's cycle)
rclone copy /var/lib/docker/volumes/parlez_backup_data/_data remote:allo-backups --max-age 26h
# Then download the newest file and run: python3 backup.py --restore /tmp/check.db against a scratch DB
```

Minimum bar: at least one copy on a different machine, retention ≥ 7 days,
and a restore rehearsal after every change to backup tooling.

## Drill evidence (2026-12-14)

Executed against isolated temp databases (never the live `data/allo.db`):

1. `backup.py` created `allo_20261214_160240.db` from a copy of the production
   schema: `PRAGMA integrity_check = ok`, 20 tables, non-zero `users` rows.
2. Full CLI restore drill: seeded `drill-row-42` → backup → `DROP TABLE` →
   `backup.py --restore` → row recovered, `PRAGMA integrity_check = ok`.
3. Automated coverage: `pytest tests/test_backup_restore.py` — 7 passed
   (round-trip, disaster+restore, stale WAL, corrupt/missing rejection,
   rotation, non-SQLite rejection).

Re-run the drill any time with `pytest tests/test_backup_restore.py -q`.
