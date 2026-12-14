"""Payment abstraction, entitlements and idempotent settlement."""

import time

import pytest

import main
import payments


def test_plans_endpoint(client):
    r = client.get("/api/plans")
    assert r.status_code == 200
    ids = [plan["id"] for plan in r.json()["plans"]]
    assert ids == ["free", "plus_monthly", "plus_yearly"]
    assert "placeholders" in r.json()["notice"]


def test_checkout_fails_closed_without_gateway_keys(auth_client, monkeypatch):
    monkeypatch.delenv("KHALTI_SECRET_KEY", raising=False)
    r = auth_client.post("/api/payments/checkout", json={"plan_id": "plus_monthly", "provider": "khalti"})
    assert r.status_code == 503


def test_free_entitlement_includes_core_features(auth_client):
    r = auth_client.get("/api/me/entitlements")
    assert r.status_code == 200
    data = r.json()
    assert data["plan"] == "free"
    assert data["features"]["lessons"] is True
    assert data["features"]["extended_speaking"] is False


def test_paid_entitlement_expires():
    storage = main.storage
    storage.set_entitlement("paid-user", "plus_monthly", "active", time.time() - 1, "khalti", "ref")
    expired = storage.get_entitlement("paid-user")
    assert payments.has_entitlement(expired, "extended_speaking") is False

    storage.set_entitlement("paid-user", "plus_yearly", "active", time.time() + 3600, "khalti", "ref")
    active = storage.get_entitlement("paid-user")
    assert payments.has_entitlement(active, "extended_speaking") is True


def test_settlement_is_idempotent():
    storage = main.storage
    attempt_id = payments.new_attempt_id()
    storage.create_payment_attempt(attempt_id, "settle-user", "plus_monthly", "khalti", 499)
    storage.set_attempt_provider_ref(attempt_id, "pidx-1")
    attempt = storage.get_payment_attempt(attempt_id)

    first = payments.grant_from_attempt(storage, attempt, payments.Verification("paid", "txn-1", 499))
    second = payments.grant_from_attempt(storage, attempt, payments.Verification("paid", "txn-1", 499))

    assert first["settled"] is True
    assert second["settled"] is False
    assert storage.get_payment_attempt(attempt_id)["status"] == "paid"
    assert storage.get_entitlement("settle-user")["plan"] == "plus_monthly"


# --- Reconciliation recheck for stale pending attempts ---

def _pending_attempt(storage, user_id, provider, provider_ref):
    attempt_id = payments.new_attempt_id()
    storage.create_payment_attempt(attempt_id, user_id, "plus_monthly", provider, 499)
    storage.set_attempt_provider_ref(attempt_id, provider_ref)
    return attempt_id


@pytest.fixture
def admin_with_csrf(client, monkeypatch):
    monkeypatch.setattr(main, "ADMIN_USERNAME", "root-admin")
    monkeypatch.setattr(
        main, "ADMIN_PASSWORD_HASH",
        __import__("bcrypt").hashpw(b"a-very-long-admin-password-2026", __import__("bcrypt").gensalt(rounds=4)).decode(),
    )
    monkeypatch.setattr(main, "ADMIN_SESSION_SECRET", "test-admin-session-secret-0123456789abcdef")
    monkeypatch.setattr(main, "ADMIN_SESSION_TTL_MINUTES", 15)
    monkeypatch.setattr(main, "ADMIN_AUTH_CONFIGURED", True)
    monkeypatch.setattr(main, "COOKIE_SECURE", False)
    login = client.post("/api/admin/login", json={
        "username": "root-admin", "password": "a-very-long-admin-password-2026",
    })
    assert login.status_code == 200, login.text
    csrf = client.get("/api/admin/session").json()["csrf_token"]
    return client, csrf


def test_reconcile_grants_stale_khalti_pending_attempt(monkeypatch):
    import asyncio
    from tests.test_payments_sandbox import _Client, _Response
    monkeypatch.setenv("KHALTI_SECRET_KEY", "test-khalti-key")
    monkeypatch.setenv("KHALTI_BASE_URL", "https://dev.khalti.com/api/v2/")
    storage = main.storage
    attempt_id = _pending_attempt(storage, "recon-user", "khalti", "pidx-recon-1")

    client = _Client(get_response=_Response(200, {
        "status": "Completed", "total_amount": 49900, "transaction_id": "txn-recon-1",
    }))
    summary = asyncio.run(payments.reconcile_pending_attempts(storage, max_age_s=0, client=client))

    assert summary["settled"] == 1
    assert summary["failed"] == 0
    assert storage.get_payment_attempt(attempt_id)["status"] == "paid"
    assert storage.get_entitlement("recon-user")["plan"] == "plus_monthly"


def test_reconcile_marks_esewa_pending_failed_when_not_found(monkeypatch):
    import asyncio
    from tests.test_payments_sandbox import _Client, _Response
    monkeypatch.setenv("ESEWA_PRODUCT_CODE", "EPAYTEST")
    monkeypatch.setenv("ESEWA_STATUS_URL", "https://rc-epay.esewa.com.np/api/epay/transaction/status/")
    storage = main.storage
    attempt_id = _pending_attempt(storage, "recon-user-esewa", "esewa", "esewa-ref")

    client = _Client(get_response=_Response(200, {"status": "NOT_FOUND"}))
    summary = asyncio.run(payments.reconcile_pending_attempts(storage, max_age_s=0, client=client))

    assert summary["failed"] == 1
    assert summary["settled"] == 0
    assert storage.get_payment_attempt(attempt_id)["status"] == "failed"
    assert storage.get_entitlement("recon-user-esewa")["plan"] == "free"


def test_reconcile_run_twice_does_not_double_grant(monkeypatch):
    import asyncio
    from tests.test_payments_sandbox import _Client, _Response
    monkeypatch.setenv("KHALTI_SECRET_KEY", "test-khalti-key")
    monkeypatch.setenv("KHALTI_BASE_URL", "https://dev.khalti.com/api/v2/")
    storage = main.storage
    _pending_attempt(storage, "recon-twice", "khalti", "pidx-twice")

    client = _Client(get_response=_Response(200, {
        "status": "Completed", "total_amount": 49900, "transaction_id": "txn-twice",
    }))
    first = asyncio.run(payments.reconcile_pending_attempts(storage, max_age_s=0, client=client))
    second = asyncio.run(payments.reconcile_pending_attempts(storage, max_age_s=0, client=client))

    assert first["settled"] == 1
    assert second["settled"] == 0
    assert storage.get_entitlement("recon-twice")["plan"] == "plus_monthly"


def test_reconcile_endpoint_requires_admin(client):
    r = client.post("/api/admin/payments/reconcile")
    # 401/403 when admin auth is configured, 503 fail-closed when it is not.
    assert r.status_code in (401, 403, 503)


def test_reconcile_endpoint_returns_summary(admin_with_csrf, monkeypatch):
    import asyncio
    from tests.test_payments_sandbox import _Client, _Response

    async def fake_reconcile(storage, max_age_s=900, client=None):
        return {"checked": 2, "settled": 1, "failed": 1}

    monkeypatch.setattr(payments, "reconcile_pending_attempts", fake_reconcile)
    client, csrf = admin_with_csrf
    r = client.post("/api/admin/payments/reconcile", headers={"X-CSRF-Token": csrf})
    assert r.status_code == 200
    assert r.json() == {"checked": 2, "settled": 1, "failed": 1}


# --- Plan limits enforced in the API ---

def _user_id(username):
    from db import User
    with main.storage.Session() as session:
        row = session.query(User).filter_by(username=username).first()
        return row.id if row else None


def _grant_paid(username):
    user_id = _user_id(username)
    assert user_id
    main.storage.set_entitlement(user_id, "plus_monthly", "active", time.time() + 86400, "khalti", "ref")
    return user_id


def test_free_user_ai_turn_cap_is_tight(monkeypatch):
    """Free trial is bounded per user: FREE_DAILY_AI_TURNS, not the paid budget."""
    monkeypatch.setenv("FREE_DAILY_AI_TURNS", "3")
    user = {"id": "cap-user"}
    for _ in range(3):
        main.check_daily_llm_budget(user)
    with pytest.raises(main.HTTPException) as exc:
        main.check_daily_llm_budget(user)
    assert exc.value.status_code == 429


def test_paid_user_gets_full_daily_cap(auth_client, monkeypatch):
    monkeypatch.setenv("FREE_DAILY_AI_TURNS", "3")
    _grant_paid("testuser")
    user = {"id": _user_id("testuser")}
    for _ in range(10):
        main.check_daily_llm_budget(user)  # well past the free cap, under the paid cap


def test_speaking_attempts_require_paid_plan(auth_client):
    r = auth_client.post("/api/speaking/attempts", json={
        "scenario": "Bonjour !", "transcript": "Je m'appelle Ana.", "self_rating": 3,
    })
    assert r.status_code == 403
    assert r.json()["detail"]["code"] == "upgrade_required"


def test_speaking_attempts_allowed_for_paid_plan(auth_client):
    _grant_paid("testuser")
    r = auth_client.post("/api/speaking/attempts", json={
        "scenario": "Bonjour !", "transcript": "Je m'appelle Ana.", "self_rating": 3,
    })
    assert r.status_code == 200


def test_entitlements_endpoint_reports_paid_state(auth_client):
    _grant_paid("testuser")
    data = auth_client.get("/api/me/entitlements").json()
    assert data["features"]["extended_speaking"] is True
    assert data["plan"] == "plus_monthly"


def test_entitlements_endpoint_reports_days_remaining(auth_client):
    _grant_paid("testuser")
    data = auth_client.get("/api/me/entitlements").json()
    assert 0 < data["days_remaining"] <= 30
    storage = main.storage
    storage.set_entitlement(_user_id("testuser"), "free", "active", None, "", "")
    data = auth_client.get("/api/me/entitlements").json()
    assert data["days_remaining"] is None


# --- Manual cancel / refund flows (admin) ---

def test_admin_can_cancel_entitlement(auth_client, admin_with_csrf):
    _grant_paid("testuser")
    assert auth_client.get("/api/me/entitlements").json()["features"]["chat"] is True
    client, csrf = admin_with_csrf
    r = client.post(f"/api/admin/entitlements/{_user_id('testuser')}/cancel", headers={"X-CSRF-Token": csrf})
    assert r.status_code == 200
    data = auth_client.get("/api/me/entitlements").json()
    assert data["status"] == "cancelled"
    assert payments.has_entitlement(data, "extended_speaking") is False


def test_admin_cancel_is_idempotent(auth_client, admin_with_csrf):
    _grant_paid("testuser")
    client, csrf = admin_with_csrf
    first = client.post(f"/api/admin/entitlements/{_user_id('testuser')}/cancel", headers={"X-CSRF-Token": csrf})
    second = client.post(f"/api/admin/entitlements/{_user_id('testuser')}/cancel", headers={"X-CSRF-Token": csrf})
    assert first.status_code == 200 and second.status_code == 200


def test_admin_can_refund_entitlement(auth_client, admin_with_csrf):
    _grant_paid("testuser")
    client, csrf = admin_with_csrf
    r = client.post(f"/api/admin/entitlements/{_user_id('testuser')}/refund", headers={"X-CSRF-Token": csrf})
    assert r.status_code == 200
    data = auth_client.get("/api/me/entitlements").json()
    assert data["status"] == "refunded"
    assert payments.has_entitlement(data, "extended_speaking") is False


def test_cancel_refund_require_admin(auth_client):
    r = auth_client.post(f"/api/admin/entitlements/{_user_id('testuser')}/cancel")
    assert r.status_code in (401, 403, 503)

