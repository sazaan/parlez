# Allo privacy posture — Phase 4 (ALL-10)

**Status:** engineering posture document, reviewed 2026-12-14. The user-facing
notice lives at `/legal` (`static/legal.html`); this document is the internal,
implementation-grounded counterpart. "Implemented" means observed in the
repository with tests; "follow-up" means an open work item listed in §8.

## 1. Principles

1. **Collect only what the product needs.** No passport/ID uploads, no
   unconsented analytics, no third-party ad trackers.
2. **Self-service rights.** Account deletion and password change (which
   revokes every session) are available without contacting the operator.
3. **No data sale.** Personal data is never sold.
4. **Deletion propagates.** Deleting an account removes its rows from every
   table that holds its data (§5).
5. **Vendor data flows are named.** Every external service that receives
   learner data is listed in §6.

## 2. Data inventory

| Record | Fields / contents | Stored in | Purpose | Retention |
| --- | --- | --- | --- | --- |
| Account | username, email (optional), bcrypt password hash, chosen level, referral code/link | `users` row | Provide the service | Until account deletion |
| Learning data | conversations, exercise history, flashcards, XP/ledger, streaks, badges, lesson completions, exam/speaking practice responses, chat facts (stated goals/preferences) | `users` JSON + normalized tables (`chat_messages`, `conversations`, `user_flashcards`, `exercise_events`, `test_results`, `lesson_completions`, `xp_ledger`, `streak_states`, `user_badges`, `exam_task_attempts`, `speaking_attempts`, `chat_facts`, `reward_events`) | Deliver + resume learning | Until account deletion |
| Funnel / experiments | event name + coarse properties (no learner text or answers), experiment variant | `learning_events`, `experiment_assignments` | Product measurement | Until account deletion |
| Usage metering | per-day LLM request/token counts | `llm_usage`, `token_usage` | Cost control / quotas | Until account deletion |
| Billing | payment attempts (provider, amount NPR, status), entitlements | `payment_attempts`, `entitlements` | Process purchases | Until account deletion; provider-side transaction records are the financial source of truth |
| Payment webhook inbox | provider callback payloads (idempotency record; payloads carry only the attempt id and amount NPR — no personal data) | `payment_events` | Prevent replay/double-grant of provider callbacks | Rolling **90-day** purge (`PAYMENT_EVENT_RETENTION_DAYS`, default 90; daily job) |
| Sharing | shared conversation snapshots, comments | `shared_links`, `comments` | User-chosen sharing | Until account deletion (snapshots) / comments removed on author deletion |
| Technical logs | structured JSON events (auth outcomes, admin audit, reliability) incl. IP address and request metadata; **no learner conversation text** in normal events | stdout (Docker `json-file` driver) | Security, reliability, rate limiting | Size-based rotation: **max 10 MB × 5 files per service** (hard ~50 MB bound per container; the driver has no time-based retention) — documented at `/legal` |
| Backups | full database copies | backup sidecar volume, last 30 nightly copies | Disaster recovery | Rolling ~30 days; see §5 |

## 3. What is not collected

- No government ID, passport, or immigration document uploads (none exist in
  the codebase).
- No advertising or social-media trackers; `static/` pages load only
  first-party code and Google Fonts (§6).
- Payment card numbers are never touched by Allo (checkout is delegated to
  the payment provider).
- Funnel events deliberately exclude learner text and answers
  (`learning_events.props`).

## 4. Consent surfaces

- Signup requires accepting the Terms & Privacy Policy (`accept_terms`,
  enforced server-side; signup is refused without it).
- Voice features are opt-in per click; typed input is always available.
- Sharing a conversation is explicit per conversation.

## 5. Retention and deletion propagation

Accounts are deleted self-service via `DELETE /api/auth/me` (Settings →
"Danger zone"; password re-confirmation required). Implementation:
`db.Storage.delete_user`, regression-tested in
`tests/test_account_deletion.py` with frontend wiring covered by
`tests/test_account_ui.py` and `tests/test_account_ui.cjs`.

| Where the user's data lives | On deletion |
| --- | --- |
| `users` row (account, learning JSON) | Deleted; login with old credentials fails |
| Sessions | All tokens revoked (cookie cleared; user lookup fails) |
| `conversations`, `chat_messages` | Deleted |
| Flashcards, exercises, tests, lessons, XP, streaks, badges, exam/speaking attempts, chat facts, rewards | Deleted |
| Metering (`llm_usage`, `token_usage`), funnel (`learning_events`, `experiment_assignments`) | Deleted |
| Billing (`payment_attempts`, `entitlements`) | Deleted (privacy-first; provider records remain the financial source of truth) |
| Payment webhook inbox (`payment_events`) | Purged by age, not by deletion: the inbox is a shared idempotency record with no per-user key. Rows older than the retention window (default **90 days**, `PAYMENT_EVENT_RETENTION_DAYS`) are removed by a daily maintenance job. Payloads reviewed: they contain only the attempt id and amount NPR — no personal data. |
| `shared_links` (owner is inside the JSON blob) | Deleted |
| `comments` (author inside each group's list) | Author's comments removed; other authors' comments kept |
| Past backups | **Not rewritten.** A deleted account's data persists in previously taken backup copies until the rolling 30-copy window ages it out (see §8) |
| Provider-side copies (§6) | Governed by each provider's own retention; outside Allo's control |

Changing the password (`POST /api/auth/change-password`) bumps a per-user
`token_version`; every token minted before the change is rejected, which is
the "sign out everywhere" control. Logout clears the cookie.

**Full-account export** (portability): `GET /api/account/export` returns
every user-keyed record — account, conversations and messages, comments,
flashcards, exercise/test history, lesson completions, exam/speaking
attempts, chat facts, learning events, XP/badges/streak, payment records
and shared links — as one JSON document. Wired to a "Download all my data"
button in Settings; covered by `tests/test_phase4_followups.py`.

## 6. Vendor disclosures

| Vendor | Data received | When | Terms status |
| --- | --- | --- | --- |
| AI tutor provider (admin-selected: NVIDIA NIM, Google Gemini, OpenRouter, or OpenCode Zen endpoint) | System/lesson context, recent conversation turns, current message | Every tutor request | Operator must run the provider under paid terms with reviewed data-processing conditions before relying on it with learner data (decision pending — see PROJECT_OVERVIEW §7). Providers may retain inputs per their own policies. |
| Browser vendor (Web Speech recognition — typically Chrome/Apple) | Dictation audio | When the learner uses the microphone | Browser platform capability; disclose that audio may be processed by the browser vendor's online service. No Allo-side contract exists or is needed. |
| Browser vendor (Web Speech synthesis — some engines are network-based) | Spoken text | When the learner clicks Listen | Same disclosure. The former uncontracted Google Translate server TTS endpoint was removed in Phase 4; Allo's backend sends nothing to any speech provider. |
| Google Fonts | Page-load requests (fonts) | Any static page visit | Standard CDN; receives request metadata only, no learner data. |
| Payment providers (eSewa, Khalti — when billing ships) | Amount, plan, transaction identifiers; contact details as the provider requires | At checkout | To be completed when the merchant accounts are live. |
| Hosting | Everything traversing the server | Always | Self-hosted (Docker + Caddy); server logs are operator-managed. |

## 7. Security posture summary (Phase 4)

- Rate limiting keys on real client IPs: uvicorn trusts only
  `FORWARDED_ALLOW_IPS` (loopback default; production compose pins Caddy's
  static IP). Forwarded-header spoofing cannot poison per-IP buckets.
- Passwords are bcrypt-hashed; passwords re-confirmed for destructive
  actions; password change revokes all sessions.
- Account deletion propagates across all storage (tested).
- Admin console is separate (server-side sessions, TOTP MFA support, audit
  trail); admin actions are auditable.
- CSP forbids inline/third-party scripts and the removed Translate host;
  cookies are HttpOnly with configurable Secure/SameSite.

## 8. Explicit follow-ups (tracked on the Phase 4 task)

Status after the first follow-up pass (this commit):

1. **Password recovery** — OPEN, awaiting the email-delivery decision
   (decision card filed on the task: transactional service vs SMTP vs
   defer). Nothing implemented; recovery currently means contacting the
   operator. Cost of delay: users who lose access to both password and
   email cannot recover self-service.
2. **Per-user session listing/management UI** — OPEN, next slice: a
   server-side user-session table mirroring `admin_sessions`, with
   per-session revoke; no IPs or user agents stored. Token-version
   revocation exists today.
3. **Full-account data export** — DONE: `GET /api/account/export` +
   "Download all my data" in Settings (§5).
4. **Backup deletion propagation / restore-time filtering** — OPEN,
   awaiting the policy decision (accept the ~30-copy window vs re-apply
   deletions on restore). The legal page already notes that backups age
   out on a rolling window.
5. **Log retention policy** — DONE: explicit size-based rotation
   (10 MB × 5 files per service via the Docker `json-file` driver) in the
   compose files and documented at `/legal` and §2. The driver has no
   time-based retention; the size bound is the enforceable policy.
6. **Legal page finalization** — OPEN: operator details, PAN/VAT, and
   grievance contact are placeholders pending Nepal E-Commerce Act 2081
   review; vendor terms in §6 must be filled in as contracts are signed.
   Details can be supplied via the decision card on the task.
7. **Payment webhook inbox purge policy** — DONE: payloads reviewed (only
   attempt id + amount NPR, no personal data); rolling **90-day** purge
   (`PAYMENT_EVENT_RETENTION_DAYS`) runs at startup and daily (§2, §5).
