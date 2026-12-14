# Allo billing & entitlements (v1 — eSewa + Khalti, NPR)

## Ground rules

- **Nothing in the grant path trusts the client.** A browser "payment successful"
  response is a hint only. Every grant goes through `payments.verify()` /
  `payments.check_attempt()`, which checks the gateway's own API (Khalti lookup,
  eSewa transaction status) before anything is granted.
- **Grants are idempotent.** Every settlement claims an event in the
  `payment_events` inbox (`claim_payment_event`). Duplicate callbacks, retries and
  reconciliation re-runs cannot double-grant (`grant_from_attempt` returns
  `settled: False` for repeats).
- **Amounts are resolved server-side** from `payments.PLANS`. The browser never
  supplies a price.
- **Plan limits are enforced in the API, not the UI** (`require_paid_feature`
  dependency; plan-aware daily AI cap in `check_daily_llm_budget`). The UI may
  hide or show upsells, but hiding is never the enforcement.

## Plans and pricing (signed off by Sajjan, 2026-12-14)

| Plan | Price | Duration | Notes |
|------|-------|----------|-------|
| Free trial | NPR 0 | — | Core lessons, AI tutor, flashcards, exam-style practice. **Capped at `FREE_DAILY_AI_TURNS` (default 15) AI tutor turns per user per UTC day.** |
| Allo Plus (monthly) | NPR 499 | 30 days | Higher AI allowance (`DAILY_LLM_BUDGET`, default 100/day), extended speaking practice. |
| Allo Plus (3 months) | NPR 1,299 | 90 days | Same as monthly; ≈ NPR 433/mo, ~13% off. No annual plan. |

Prices are NPR, matching how eSewa and Khalti settle. Monthly subscription only —
no auto-renewal; subscriptions run to expiry with renewal prompts. Change history
lives on the Paperclip task; `payments.py` is the single source of truth for
prices in code.

## Payment flows

### eSewa (ePay v2, form POST)
1. `POST /api/payments/checkout {plan_id, provider:"esewa"}` — server creates a
   `payment_attempt` and returns signed form fields
   (HMAC-SHA256 over `total_amount, transaction_uuid, product_code`).
2. User pays on eSewa's hosted page. eSewa redirects back to
   `POST /api/payments/return/esewa`.
3. The callback's decoded payload is checked (product code, transaction UUID,
   status, amount), its HMAC signature is verified when the callback carries
   one, **and then independently confirmed against eSewa's
   transaction status API** (`ESEWA_STATUS_URL`). The status API is the grant
   authority: only a COMPLETE, field-matching status response settles the
   payment.
4. Settlement claims the idempotency event, transitions the attempt to `paid`,
   and upserts the entitlement.

### Khalti (E-Payment API)
1. `POST /api/payments/checkout {plan_id, provider:"khalti"}` — server initiates
   and receives a `pidx` (stored as the attempt's `provider_ref`).
2. User authorizes on Khalti's page and returns to
   `POST /api/payments/return/khalti`.
3. Server verifies via `epayment/lookup/` — status must be `Completed` and the
   amount must match to the paisa — then settles as above.

### Reconciliation (status recheck for missed callbacks)
`payments.reconcile_pending_attempts()` re-checks stale `pending` attempts
against the gateways; expose it with:

```
POST /api/admin/payments/reconcile     (admin session + CSRF)
→ {"checked": n, "settled": n, "failed": n}
```

- Khalti: lookup by `pidx`. `Completed` → settle; `Expired`/`Error` → mark
  failed; anything else stays pending.
- eSewa: transaction status API. Only COMPLETE with matching fields settles;
  definitive negatives mark the attempt failed.
- Transient failures (5xx, network, malformed) are skipped and retried next
  pass — an attempt is never failed on an inconclusive check.
- Run it manually or from a cron/monitor; it is safe to run repeatedly.

## Subscription lifecycle (expiry-based)

eSewa and Khalti have no Stripe-style subscription webhooks, so Allo tracks
**expiry dates** instead of auto-billing:

- A verified payment extends the user's entitlement `valid_until` by the plan's
  duration. `/api/me/entitlements` returns `days_remaining` so the app can show
  renewal prompts (UI shows a renewal nudge in the final week — the API does the
  enforcing).
- Renewal = a new checkout + payment; the entitlement row is extended on the
  next verified settlement.
- An expired entitlement falls back to free-tier limits automatically
  (`has_entitlement` checks `valid_until`).

## Manual cancel & refund runbook (admin)

1. Sign in at `/allo-admin`.
2. **Cancel** (user asked to stop, service ends now):
   `POST /api/admin/entitlements/{user_id}/cancel` → status `cancelled`.
   The user immediately falls back to free limits. Idempotent.
3. **Refund** (money returned to the user):
   `POST /api/admin/entitlements/{user_id}/refund` → status `refunded`.
   The actual money movement is done in the gateway's dashboard
   (eSewa merchant panel / Khalti merchant dashboard) — this endpoint only
   records and enforces the entitlement side. Idempotent.
4. Both require an admin session + CSRF header and are audited via
   `log_event` (`payment.entitlement.cancelled` / `.refunded`).

## Sandbox setup

- **eSewa sandbox** is public: product code `EPAYTEST`, secret
  `8gBm/:&EnhH.1/q`, endpoints under `rc-epay.esewa.com.np`. Already wired as
  defaults; no key entry needed.
- **Khalti sandbox** needs a test secret key from
  <https://test-admin.khalti.com> → set `KHALTI_SECRET_KEY`. Test wallet IDs
  9800000000–9800000005, MPIN 1111, OTP 987654.
- Live keys go in the deployment environment only (Paperclip Secrets → server
  env), never in the repo. Agents never hold raw gateway keys.

## Open item

Real sandbox E2E (a human completing a sandbox payment in both gateways) waits
on Sajjan's Khalti merchant account + a browser pass; eSewa sandbox is already
usable end to end with the public test credentials.
