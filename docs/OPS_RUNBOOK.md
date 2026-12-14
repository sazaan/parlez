# Allo Production Ops Runbook

Day-to-day operational guidance for a deployed Allo instance
(`docker-compose.prod.yml` + Caddy). See `docs/BACKUP_RESTORE.md` for the
backup/restore runbook.

## Ingress & exposure

- The **only** host ingress is Caddy on 80/443. The chatbot container has no
  host port mapping (`expose` only) — do not add `ports: "8000:8000"` in
  production. Direct local debugging uses `docker-compose.yml` (dev), which
  maps 8000.
- The app honors `X-Forwarded-For` from Caddy (`proxy_headers=True`,
  `forwarded_allow_ips="*"` in `main.py`) for rate limiting; Caddy is the only
  container with access to the app port.
- Cookies: production must run with `COOKIE_SECURE=true` (the app default).
  Only a local HTTP dev environment should set `COOKIE_SECURE=false` in `.env`.
  Confirm before go-live:
  ```bash
  grep -E '^COOKIE_SECURE=' .env    # expect COOKIE_SECURE=true
  ```
  A deployed login cookie with `Secure=false` over HTTPS fails browser
  `__Secure-` expectations and weakens session hygiene.

## Health checks

| Check | Endpoint | Meaning |
|---|---|---|
| Liveness/readiness | `GET /health` | Public; returns `healthy`/`unhealthy` including DB connectivity. Use for load balancers and the compose healthcheck (Dockerfile `HEALTHCHECK` already probes it every 30s). |
| Admin health | `GET /api/admin/health` | Admin-only detail (requires admin session cookie). |
| Metrics | `GET /metrics` | Prometheus format. **Disabled by default.** Enable with `METRICS_ENABLED=true` + a strong random `METRICS_TOKEN` (≥ 32 chars); scrape with `Authorization: Bearer <METRICS_TOKEN>`. Never expose `/metrics` publicly — Caddy should not route it to the internet (rate-limit or block it in the Caddyfile if the domain is shared). |

Prometheus scrape snippet:

```yaml
scrape_configs:
  - job_name: allo
    metrics_path: /metrics
    scheme: https
    authorization:
      credentials: <METRICS_TOKEN>
    static_configs:
      - targets: ["allo.example.com"]
```

## Alert rules & response

Rules live in [`monitoring/prometheus-alerts.yml`](../monitoring/prometheus-alerts.yml).
Load them into Prometheus (`rule_files`) and route severities to your
notification channel (Alertmanager/email/Slack).

| Alert | Severity | First response |
|---|---|---|
| `AlloCoreApiHigh5xxRate` (>1% 5xx for 5m) | critical | Check container logs (`docker compose logs chatbot --since 15m`), recent deploys, DB health. Roll back the last deploy if errors started with it. |
| `AlloCoreApiLatencySloBreach` (p95 > 2s for 10m) | warning | Look for slow AI-provider calls or DB growth; check host resources (`docker stats`). |
| `AlloCoreApiErrorBudgetBurn` | critical | Treat as an incident: same triage as 5xx rate, faster. |
| `AlloAiProviderFailureRateHigh` (>10% failures) | critical | Check NVIDIA/provider status, API key validity, network egress from the host. The app logs sanitized provider errors. |
| `AlloAiProviderLatencySloBreach` (p95 > 30s) | warning | Provider-side slowness; verify retries are bounding user impact. |
| `AlloDatabaseHealthCheckFailed` | critical | SQLite DB probe failing. Check disk space and the `data/` bind mount **before** touching the DB; if a restore is needed follow `docs/BACKUP_RESTORE.md`. |
| `AlloAuthenticationFailureBurst` (≥10 failures / 5m) | warning | Possible credential stuffing. Review sanitized security logs and rate-limit status; consider tightening limits temporarily. |

## Routine checks

- **Daily (automated):** backup sidecar writes to `backup_data`; confirm the
  newest `allo_*.db` is fresh and off-site sync ran (see backup runbook).
- **Weekly:** run `docker compose -f docker-compose.prod.yml pull` to check for
  base-image updates; review CI's dependency-audit job results.
- **After any restore or DB surgery:** follow the drill in
  `docs/BACKUP_RESTORE.md` and verify `/health` plus real data.
