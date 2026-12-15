# Allo Operations Runbook

Status: living document · owner: Sajjan (operator) · coordination: Vee (Paperclip).
Target deployment: single self-hosted server, `parlez.vyorix.qzz.io`, Docker Compose + Caddy.
Scope: deploy/rollback, health checks, monitoring and alert response, backups and
restore drills, admin recovery, log policy, incident escalation, launch checklist.

This runbook describes the real stack. There is no Vercel/Supabase/Redis deployment;
the earlier hosted guide was removed because it no longer matched reality.

---

## 1. System overview

| Component | Implementation | Notes |
| --- | --- | --- |
| App | `allo-chatbot:local` (FastAPI, uvicorn) | No public port in production; runs as non-root `appuser` |
| Proxy | Caddy 2 (`caddy:2-alpine`) | 80/443, automatic TLS for `$ALLO_HOST`; static IP `172.28.0.10` on the pinned `allo` network (172.28.0.0/16) |
| Database | SQLite at `/app/data/allo.db` (bind mount `./data`) | Single app process by design; see §10 before changing this |
| Backups | `backup` sidecar service | Nightly online backup via `backup.py`, 30 retained, separate `backup_data` volume |
| Admin console | `/allo-admin` (override with `ADMIN_PATH`) | Admin API protected by dedicated credentials, CSRF, optional TOTP MFA |
| Metrics | `GET /metrics` (Prometheus) | Off by default; requires `METRICS_ENABLED=true` + Bearer `METRICS_TOKEN` (≥32 chars) |
| Alert rules | `monitoring/prometheus-alerts.yml` | 7 alerts across availability/latency, AI provider, database, auth |

Key env vars (`docker-compose.prod.yml` + `.env`):

- `ALLO_HOST` — public domain, must be `parlez.vyorix.qzz.io` in production (Caddy TLS).
- `FORWARDED_ALLOW_IPS` — defaults to `172.28.0.10`; do not change unless the
  network layout changes, or every user shares one rate-limit bucket.
- `METRICS_ENABLED`, `METRICS_TOKEN` — metrics endpoint switch and scraper token.
- `BACKUP_INTERVAL_SECONDS` — backup cadence (default 86400 = 24h).
- `COOKIE_SECURE=true` in production.

## 2. Deploy / redeploy

```bash
# on the server, in the repo checkout
git pull                                  # deploy from the branch you intend to run
docker compose -f docker-compose.prod.yml build --no-cache
docker compose -f docker-compose.prod.yml up -d
docker compose -f docker-compose.prod.yml ps            # all services Up
curl -fsS https://parlez.vyorix.qzz.io/health && echo   # expect 200 OK
docker compose -f docker-compose.prod.yml logs --tail=50 chatbot
```

Notes:

- `data-init` runs once (root) to fix `./data` ownership for `appuser`, then
  exits 0. That is expected; do not "fix" it.
- The app is not port-published in prod; traffic only enters through Caddy.
  For local testing, use `docker-compose.yml` (which keeps 8000 mapped).
- `.env` on the server is owner-only permissions (600) and is never rewritten
  by the app; provider/model selection lives in the database.

**Rollback:** `git checkout <previous-tag-or-sha>` and repeat the build/up.
SQLite data survives rebuilds (`./data` bind mount; `docker compose down -v`
removes named volumes but **keeps** `./data/allo.db`).

## 3. Health checks and smoke tests

After every deploy:

1. `curl -fsS https://parlez.vyorix.qzz.io/health` → 200.
2. Load the landing page and one course page in a browser (or `curl -s … | head`).
3. Sign in as a test learner and send one chat message (exercises the AI
   provider path end to end).
4. `docker compose -f docker-compose.prod.yml logs --tail=100 chatbot` — no
   tracebacks, no `metrics.misconfigured` errors.

## 4. Monitoring: wiring alerts up

One-time (on the server):

1. In `.env`: `METRICS_ENABLED=true`, `METRICS_TOKEN=<openssl rand -base64 36>`
   (same value is shared with Prometheus via the overlay).
2. Edit `monitoring/alertmanager.yml`: replace `WEBHOOK-URL-PLACEHOLDER` with
   the notification endpoint (Alertmanager does not expand env vars).
3. Start the overlay:

```bash
METRICS_ENABLED=true METRICS_TOKEN=<token> \
  docker compose -f docker-compose.prod.yml -f monitoring/docker-compose.monitoring.yml up -d prometheus alertmanager
```

4. Verify scraping (Prometheus joins the internal `allo` network; its UI is not
   exposed to the internet):

```bash
docker compose -f docker-compose.prod.yml exec prometheus \
  wget -qO- 'http://localhost:9090/api/v1/targets' | grep -o '"health":"[a-z]*"' | head
# expect "health":"up"
```

The overlay is deployment work: run it only as part of a coordinated change
(see §9), and re-check §3 afterwards.

## 5. Alert playbook

Alerts are defined in [`monitoring/prometheus-alerts.yml`](../monitoring/prometheus-alerts.yml).
For every alert: acknowledge, run the first checks, apply the response, and
record the incident (time, alert, cause, action). Severity `critical` pages
immediately (30-min repeat); `warning` groups on a 4-hour repeat.

| Alert | Severity | Meaning | First checks | Response |
| --- | --- | --- | --- | --- |
| `AlloCoreApiHigh5xxRate` | critical | >1% of core API responses are 5xx for 5 min | App logs for tracebacks; `/health`; disk full? (`df -h`); last deploy diff | Roll back the last deploy if it correlates; restart the app; if a provider outage causes 5xx, see the AI-provider row |
| `AlloCoreApiLatencySloBreach` | warning | Core API p95 > 2s for 10 min | Is it sustained or a spike? Provider latency (next row)? CPU/IO on the host | If provider-caused, address via provider row; if app-caused, capture slow endpoints from logs and investigate |
| `AlloCoreApiErrorBudgetBurn` | critical | 99.5% availability budget burning at >14.4x | Same as 5xx-rate row; this is the escalation of a sustained 5xx problem | Treat as an active outage: diagnose or roll back immediately |
| `AlloAiProviderFailureRateHigh` | critical | >10% of AI provider calls fail for 5 min | Which provider/model is active (admin console)? Provider status page; API key/quota errors in logs | Switch provider/model in the admin console (panel keeps last 10 configs); check quota; disable a broken provider key |
| `AlloAiProviderLatencySloBreach` | warning | AI p95 > 30s for 10 min | Provider status; model switch history | Switch to a faster/fallback model in the admin console; inform learners if degraded |
| `AlloDatabaseHealthCheckFailed` | critical | The most recent DB probe failed | `docker compose logs --tail=100 chatbot`; `docker compose ps data-init chatbot`; disk space; `./data` permissions/ownership | Do **not** delete `./data`. Restart the stack (`up -d` re-runs `data-init`); if disk-full, free space; if corruption is suspected, stop writes and follow §6 restore |
| `AlloAuthenticationFailureBurst` | warning | ≥10 auth failures in 5 min | Sanitized security events (admin Observability tab); rate-limit status; source IPs if logged | If targeted brute force: verify rate limits are active, rotate admin password if the admin account is targeted, consider fail2ban/host firewall; if learner-side: no action beyond observation |

Escalation: owner (Sajjan) for anything that requires server access or a
launch-blocking decision; Vee (Paperclip) coordinates and tracks.

## 6. Backups and restore

- Nightly sidecar runs `backup.py --dest /backups --keep 30` against the DB
  (online backup; safe while the app runs). Backups live on a **separate**
  volume so a corrupted `./data` cannot destroy them.
- Failure is logged (`[backup] FAILED`) and retried next cycle — check the
  backup logs weekly: `docker compose -f docker-compose.prod.yml logs --tail=100 backup`.
- A host-cron alternative is documented in `docker-compose.prod.yml`.

**Restore drill (run at least monthly):**

```bash
docker compose -f docker-compose.prod.yml run --rm backup \
  python /app/scripts/backup_restore_drill.sh /backups
```

It verifies integrity_check on the newest `allo_*.db`, restores it into a
fresh directory, and reads its tables. Exit 0 = pass. A drill failure is a
launch blocker until understood.

**Actual restore procedure** (data-loss event): stop the app
(`docker compose -f docker-compose.prod.yml stop chatbot`), copy the chosen
backup into `./data/allo.db` (and remove stale `-wal`/`-shm` files only if
instructed by the drill output), fix ownership to the container UID, then
`up -d` and re-run §3 checks. `.bak` files in the repo history are known
corrupt — never restore from them.

Off-host copies: the sidecar volume is not an off-site backup. Copy the
`backup_data` volume content off the server periodically (e.g.
`docker compose run --rm backup tar czf - /backups > allo-backups.tgz`
pulled to a separate machine). Encrypted if it leaves your control.

## 7. Admin access and recovery

- Credentials: created by `scripts/generate_admin_credentials.py` on first
  `run.sh`; stored as a bcrypt hash + session-signing key in `.env`, MFA state
  in the database.
- Lost password: `python scripts/reset_user_password.py` (local helper) — for
  the *admin* account, regenerate credentials and update `.env`.
- MFA lockout (admin console fails closed 503 after `ADMIN_SESSION_SECRET`
  rotation): `python scripts/admin_recovery.py --status`, then
  `--confirm RESET-MFA` inside the container to clear MFA state; sign in with
  password only, then re-enrol MFA immediately.
- Emergency DB access: use `backup.py`/restore paths above; never hand-edit
  the live SQLite file while the app is running.

## 8. Logs, privacy, retention

- Container logs: JSON, size-rotated (10 MB × 5) on both `chatbot` and `caddy`.
  Retention policy is documented in `docs/PRIVACY.md` §2/§8 and mirrored at
  `/legal`.
- Logs are sanitized: no request bodies, prompts, passwords, tokens, or email
  addresses. Structured events carry request/trace IDs for correlation.
- Admin console **Observability** tab: recent events, SLO status, alert
  transitions. Panel data is process-local and resets on restart — it is a
  troubleshooting surface, not a monitoring backend.

## 9. Change and deployment coordination

- Paperclip (Vee) coordinates ops changes; the owner (Sajjan) applies server
  changes. No production deploy without a recorded check-in.
- Every deploy: create a record (comment or change note) with commit, date,
  reason, and smoke-test result.
- The monitoring overlay and any Caddy change get a §3 smoke test plus a
  Prometheus targets check (§4).

## 10. Known scale limits (pilot)

- SQLite + single app process: fine for pilot traffic; concurrent writes are
  serialized by the WAL/busy handling in `db.py`. Do not add a second app
  replica without the PostgreSQL migration (`docs/PROJECT_OVERVIEW.md` §Paid
  growth).
- Port 8000 is intentionally not published in prod. If you ever see it mapped,
  fix it before go-live.
- Pilot-scale load baseline (`scripts/load_test.py`, 50 virtual users, 300s,
  read-heavy mix, no AI calls, single-process local SQLite instance):
  8,162 requests, 27.2 RPS, 5xx rate 0.00%, p50 5.7 ms, p95 14.6 ms, p99 21.2 ms
  — SLOs (p95 ≤ 2s, 5xx < 1%) hold with >100x headroom on p95. Auth rate
  limiting correctly throttled burst signups (45 × 429). Repeat the test on
  the pilot server after wiring monitoring (§4) and record the numbers here.

## 11. Launch checklist (paid v1 on parlez.vyorix.qzz.io)

- [ ] Phase 1 remainder and AI-provider decision land (Sajjan, OpenCode); `landing-redesign` merged into `main`.
- [ ] eSewa/Khalti billing verified end to end (sandbox → real credentials) and NPR pricing live.
- [ ] §2 deploy from `main`; §3 smoke tests pass.
- [ ] §4 monitoring wired: Prometheus targets `up`, alertmanager endpoint replaced and tested (fire a test alert).
- [ ] §6 restore drill passes; off-host copy taken.
- [ ] Load test at pilot scale executed (test instance) and results recorded — see `scripts/load_test.py`.
- [ ] Reviewer attestation for A2–B2 recorded by a human educator (or the `practice` status is still clearly displayed everywhere — `docs/CLAIMS_REGISTER.md`).
- [ ] Legal pages live: `/legal` terms, privacy, educational disclaimers.
- [ ] Secrets review: `.env` permissions 600, no keys in logs, METRICS_TOKEN strong and shared only with Prometheus.
- [ ] Post-launch: first weekly check of backup logs, alert history, and error budget.
