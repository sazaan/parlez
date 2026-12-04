# Rename Parlez → Allo (complete in-app rebrand)

- **Date:** 2026-12-04
- **Status:** executed 2026-12-04 — 199 pytest + Node tests green; audit shows 0 unauthorized `parlez` occurrences
- **Name:** Rebrand Parlez → Allo, keep Pip the parrot as mascot, Pip greets with "Allo!"

## 1. Description

The product name "Parlez" collides with several existing products (parlez.app, Parlez accent coach, Parlo family), so the brand becomes **Allo** — the French phone greeting. **Complete rename**: every user-visible, developer-visible and internal occurrence of the Parlez brand becomes Allo — including the DB filename, backup prefix and MFA key material (app is pre-launch/test, so a clean break beats legacy shims). Pip the parrot greets users with "Allo!". Domain purchase (`allo.*`) and GitHub repo/folder rename are deferred (manual, later).

## 2. Exclusions (the only things that keep "parlez")

| Excluded | Why |
|---|---|
| French verb "parlez" in course content (`courses/*.py`: "vous parlez", …) and tests asserting it | French grammar, not branding — user instruction: "do not change the course content" |
| `progress.html` past entries, `.kimchi/` docs | Historical records, not app branding; a *new* progress entry documents this rename |
| GitHub repo name / local folder name / domain | Deferred (manual), out of app scope |

**No other invariants.** In v1 these were protected but are now IN scope per "change everything": `data/parlez.db` → `data/allo.db`, MFA key material `parlez-admin-mfa-encryption-v1` → `allo-admin-mfa-encryption-v1`, backup prefix `parlez_*.db` → `allo_*.db`, admin path alias (dropped — no `/parlez-admin` alias, clean break), user cookie `token` (no brand in it — unchanged simply because there's nothing to rename).

## 3. Changes

### 3.1 Brand strings "Parlez" → "Allo" (case-sensitive, product-name contexts only)

- **HTML titles/meta:** `index.html`, `landing.html`, `checkout.html`, `guide.html`, `legal.html`, `admin.html` — `<title>`, `og:*`, `application-name`, footers, copyright.
- **Copy:** landing pricing card `<h3>Parlez Plus</h3>` → `Allo Plus`; legal.html attribution copy; admin console text; AI test prompt; TOTP QR label "Parlez Admin" → "Allo Admin".
- **JS:** visible brand strings in `app.js`, `learn.js`.
- **README.md** and `docs/PROJECT_OVERVIEW.html` (standing docs, not logs).
- **PWA manifest:** name "Allo — Learn French", short_name "Allo", description unchanged.
- **Payments:** plan display name "Parlez Plus" → "Allo Plus" (landing + `payments.py` display strings; sandbox-only, no migration).

### 3.2 Pip says "Allo!"

Greeting copy — Pip's "Allo!" appears at every greeting moment:

- `index.html` mascot loader (`Pip is getting things ready…` → leads with "Allo!")
- landing hero / first-contact moments (grep `Pip` + mascot usages and update each greeting)
- in-app welcome moment if present
- `mascot.svg` aria-labels: "Pip, the Parlez parrot" → "Pip, the Allo parrot" (character name **Pip** stays)

### 3.3 Developer-visible identifiers

| Current | New | One-time side effect |
|---|---|---|
| logger `parlez`, `parlez.observability` | `allo`, `allo.observability` | none |
| metrics `parlez_*` (8 metric names), attribute keys `parlez.*`, tracer names | `allo_*`, `allo.*` | dashboards/alerts referencing old names need update (none exist yet) |
| `OTEL_SERVICE_NAME` default + `.env.example` | `allo` | EC2 `.env` value updated at next deploy (checklist item) |
| `ADMIN_PATH` default `/parlez-admin` | `/allo-admin`, **`/parlez-admin` kept as a registered alias** | bookmarks keep working |
| admin cookie `parlez_admin` | `allo_admin` | admin re-login once |
| localStorage `parlezReminder`, `parlezReminderShown`, `parlezSidebarCollapsed` | `allo*` | sidebar/reminder prefs reset once |
| sessionStorage `parlezLearnSession` (`learn.js STORAGE_KEY`) | `alloLearnSession` | in-progress lesson session resets once (transient) |
| SW cache name `parlez-v1` | `allo-v1` | old caches purged automatically |
| `static/parlez-polish.css` | `static/allo-polish.css` | hard-refresh after deploy (already required) |
| admin username default `parlez-admin` (`scripts/generate_admin_credentials.py`) | `allo-admin` | only affects *new* installs; EC2 `.env` unchanged |
| docker-compose image `parlez-chatbot:local` | `allo-chatbot:local` | local only |
| `tests/conftest.py` temp prefix `parlez-test-` | `allo-test-` | none |

### 3.4 Tests

Update brand assertions in: `test_admin.py`, `test_api.py`, `test_generate_admin_credentials.py`, `test_landing.py`, `test_moderation.py`, `test_payments_sandbox.py` ("Parlez Plus (monthly)" → "Allo Plus (monthly)"), `test_security.py`, `test_observability.py` (metric names), `test_cache.js`.

### 3.5 Out of scope

- Domain (`allo.*` — buy later), GitHub repo rename, folder rename, subdomain change on EC2.
- No DB migration, no data backfill.

## 4. Impact

- **Files:** the sweep previously measured ~79 files / 286 `parlez` occurrences; after excluding the invariants (§2) and history files, the working set is the brand strings (§3.1), greeting copy (§3.2), identifiers (§3.3) and tests (§3.4).
- **Risky spots:** French "parlez" verb must survive — final verification greps every remaining `parlez`/`Parlez` occurrence and classifies it as invariant-or-bug; MFA key and DB path must be byte-identical after the change.
- **Tests:** full suite must pass — `venv/bin/python -m pytest tests/ -q` (199) + `node` tests (`tests/test_cache.js`) + `node --check` on touched JS.
- **Deploy notes (checklist in progress entry):** admin re-login once; hard-refresh/CSS cache; optional EC2 `.env` updates (`ADMIN_PATH`, `OTEL_SERVICE_NAME`).
- **Rollback:** single revert commit; no data changes to undo.

## 5. Execution outline (after approval)

1. Mechanical brand sweep (§3.1) with the invariant rules above.
2. Pip "Allo!" greeting copy (§3.2) + mascot aria-labels.
3. Identifier renames + `/parlez-admin` alias (§3.3).
4. Test updates (§3.4), then full verification (pytest + node).
5. Grep audit: classify every remaining `parlez` occurrence against §2.
6. New `progress.html` entry, commit, push.
