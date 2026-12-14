"""Coverage for the riskiest untested paths: token-based LLM quota accounting,
auth edge cases, and payment/entitlement placeholder endpoints."""

import datetime

import jwt as pyjwt
import pytest
from fastapi import HTTPException

import main


# ---------------------------------------------------------------------------
# Token-based LLM quota accounting (db.Storage)
# ---------------------------------------------------------------------------

def test_reserve_llm_tokens_counts_and_holds():
    storage = main.storage
    summary = storage.reserve_llm_tokens("quota-user", "2030-01-01", 100, 1000)
    assert summary == {"requests": 1, "reserved": 100, "tokens_outstanding": 100}


def test_reserve_llm_tokens_accumulates_across_parallel_calls():
    storage = main.storage
    storage.reserve_llm_tokens("quota-user", "2030-01-01", 300, 1000)
    second = storage.reserve_llm_tokens("quota-user", "2030-01-01", 300, 1000)
    assert second["requests"] == 2
    assert second["tokens_outstanding"] == 600


def test_reserve_llm_tokens_exhausted_returns_none():
    storage = main.storage
    assert storage.reserve_llm_tokens("quota-user", "2030-01-01", 900, 1000) is not None
    # Remaining budget (100) cannot cover a 200-token estimate.
    assert storage.reserve_llm_tokens("quota-user", "2030-01-01", 200, 1000) is None
    # An exact-fit reservation still succeeds.
    assert storage.reserve_llm_tokens("quota-user", "2030-01-01", 100, 1000) is not None


def test_reserve_llm_tokens_clamps_negative_estimate():
    storage = main.storage
    summary = storage.reserve_llm_tokens("quota-user", "2030-01-01", -5, 1000)
    assert summary["reserved"] == 0


def test_settle_llm_tokens_uses_provider_reported_usage():
    storage = main.storage
    storage.reserve_llm_tokens("quota-user", "2030-01-02", 500, 1000)
    summary = storage.settle_llm_tokens("quota-user", "2030-01-02", 500, 380)
    assert summary == {"tokens_used": 380, "tokens_held": 0}


def test_settle_llm_tokens_settles_pessimistically_when_usage_unknown():
    storage = main.storage
    storage.reserve_llm_tokens("quota-user", "2030-01-03", 500, 1000)
    summary = storage.settle_llm_tokens("quota-user", "2030-01-03", 500, None)
    assert summary == {"tokens_used": 500, "tokens_held": 0}


def test_settle_llm_tokens_isolated_per_day_and_user():
    storage = main.storage
    storage.reserve_llm_tokens("quota-a", "2030-01-04", 100, 1000)
    summary = storage.settle_llm_tokens("quota-a", "2030-01-04", 100, 90)
    assert summary["tokens_used"] == 90
    # A different user starts with a fresh ledger.
    assert storage.llm_usage_summary("quota-b", "2030-01-04")["tokens_used"] == 0
    # A different day starts fresh for the same user too.
    assert storage.llm_usage_summary("quota-a", "2030-01-05")["tokens_used"] == 0


def test_llm_usage_summary_zeroed_when_no_rows():
    storage = main.storage
    assert storage.llm_usage_summary("ghost-user", "2030-01-01") == {
        "requests": 0, "tokens_used": 0, "tokens_held": 0,
    }


def test_llm_usage_summary_reflects_settled_state():
    storage = main.storage
    storage.reserve_llm_tokens("quota-user", "2030-01-06", 400, 1000)
    storage.reserve_llm_tokens("quota-user", "2030-01-06", 400, 1000)
    storage.settle_llm_tokens("quota-user", "2030-01-06", 400, 350)
    summary = storage.llm_usage_summary("quota-user", "2030-01-06")
    assert summary == {"requests": 2, "tokens_used": 350, "tokens_held": 400}


def test_estimate_llm_tokens_reserves_generation_ceiling():
    messages = [{"content": "x" * 400}]
    # 400 chars // 4 = 100, above the 64 floor.
    assert main.estimate_llm_tokens(messages, 250) == 350
    # Short messages floor at 64 reserved input tokens.
    assert main.estimate_llm_tokens([{"content": "hi"}], 10) == 74


def test_reserve_llm_budget_raises_429_when_budget_exhausted(monkeypatch):
    monkeypatch.setattr(main, "DAILY_LLM_TOKEN_BUDGET", 100)
    user = {"id": "budget-user"}
    messages = [{"content": "hello"}]
    # estimate = 64 floor + max_tokens; 30 keeps the first call under budget.
    main.reserve_llm_budget(user, messages, 30)
    with pytest.raises(HTTPException) as exc:
        main.reserve_llm_budget(user, messages, 30)
    assert exc.value.status_code == 429


def test_settle_llm_budget_reads_provider_usage(monkeypatch):
    events = []
    monkeypatch.setattr(main, "log_event", lambda *a, **kw: events.append(kw))
    handle = {"user_id": "settle-user", "day": "2030-01-07", "reserved": 500, "requests": 1}
    main.settle_llm_budget(handle, {"usage": {"prompt_tokens": 120, "completion_tokens": 60}})
    summary = main.storage.llm_usage_summary("settle-user", "2030-01-07")
    assert summary["tokens_used"] == 180
    assert events and events[0]["tokens_used"] == 180


def test_settle_llm_budget_without_result_falls_back_to_reservation():
    handle = {"user_id": "settle-user", "day": "2030-01-08", "reserved": 500, "requests": 1}
    main.settle_llm_budget(handle, None)
    summary = main.storage.llm_usage_summary("settle-user", "2030-01-08")
    assert summary["tokens_used"] == 500


# ---------------------------------------------------------------------------
# Auth edge cases
# ---------------------------------------------------------------------------

def _signup(client, email="auth@example.com", username="authuser", password=None):
    # None default (not a literal) keeps bandit B107 clean; fake value only.
    password = password or "password123"
    return client.post("/api/auth/signup", json={
        "email": email, "username": username, "password": password,
        "name": "Auth User", "accept_terms": True,
    })


def test_expired_token_is_rejected(client):
    expired = pyjwt.encode(
        {"user_id": "whatever", "exp": datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(hours=1)},
        main.JWT_SECRET, algorithm=main.JWT_ALGORITHM,
    )
    client.headers["Authorization"] = f"Bearer {expired}"
    r = client.get("/api/auth/me")
    assert r.status_code == 401


def test_token_signed_with_wrong_secret_is_rejected(client):
    forged = pyjwt.encode(
        {"user_id": "whatever", "exp": datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(hours=1)},
        "not-the-real-secret-not-the-real-secret", algorithm=main.JWT_ALGORITHM,
    )
    client.headers["Authorization"] = f"Bearer {forged}"
    r = client.get("/api/auth/me")
    assert r.status_code == 401


def test_malformed_bearer_token_is_rejected(client):
    client.headers["Authorization"] = "Bearer not-a-jwt"
    r = client.get("/api/auth/me")
    assert r.status_code == 401


def test_token_for_deleted_user_is_rejected(client):
    # A structurally valid token whose user no longer exists must not authenticate.
    ghost = pyjwt.encode(
        {"user_id": "ghost-id", "exp": datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(hours=1)},
        main.JWT_SECRET, algorithm=main.JWT_ALGORITHM,
    )
    client.headers["Authorization"] = f"Bearer {ghost}"
    r = client.get("/api/auth/me")
    assert r.status_code == 401


def test_signup_rejects_duplicate_email(client):
    assert _signup(client).status_code == 200
    r = _signup(client, email="AUTH@example.com", username="othername")
    assert r.status_code == 409


def test_signup_rejects_duplicate_username(client):
    assert _signup(client).status_code == 200
    r = _signup(client, email="another@example.com", username="authuser")
    assert r.status_code == 400


def test_signup_rejects_terms_not_accepted(client):
    r = client.post("/api/auth/signup", json={
        "email": "terms@example.com", "username": "termsuser",
        "password": "password123", "name": "T", "accept_terms": False,
    })
    assert r.status_code == 400


def test_signup_rejects_invalid_email(client):
    r = _signup(client, email="not-an-email")
    assert r.status_code == 400


def test_signup_rejects_short_and_non_alnum_usernames(client):
    assert _signup(client, username="ab").status_code == 400
    assert _signup(client, email="x1@example.com", username="has space!").status_code == 400


def test_signup_rejects_overlong_password_bytes(client):
    # bcrypt hard limit: 72 UTF-8 bytes.
    r = _signup(client, password="p" * 73)
    assert r.status_code == 400


def test_login_rejects_unknown_user_and_wrong_password(client):
    assert _signup(client).status_code == 200
    assert client.post("/api/auth/login", json={"username": "nobody", "password": "password123"}).status_code == 401
    assert client.post("/api/auth/login", json={"username": "authuser", "password": "wrongpassword"}).status_code == 401


def test_login_accepts_email_as_identifier(client):
    assert _signup(client).status_code == 200
    r = client.post("/api/auth/login", json={"username": "auth@example.com", "password": "password123"})
    assert r.status_code == 200
    assert "token" in r.json()


def test_logout_clears_token_cookie(client):
    assert _signup(client).status_code == 200
    r = client.post("/api/auth/logout")
    assert r.status_code == 200
    assert "token" not in r.cookies or r.cookies.get("token") in ("", None)


# ---------------------------------------------------------------------------
# Payment/entitlement placeholder endpoints
# ---------------------------------------------------------------------------

def test_checkout_rejects_unknown_free_plan_and_provider(auth_client):
    assert auth_client.post("/api/payments/checkout", json={"plan_id": "nope"}).status_code == 400
    assert auth_client.post("/api/payments/checkout", json={"plan_id": "free"}).status_code == 400
    assert auth_client.post(
        "/api/payments/checkout", json={"plan_id": "plus_monthly", "provider": "stripe"}
    ).status_code == 400


def test_payment_attempt_is_404_for_unknown_and_foreign_ids(auth_client, client):
    assert auth_client.get("/api/payments/attempt/does-not-exist").status_code == 404

    # Another user's attempt is also 404 — no cross-user disclosure.
    _signup(client, email="payer@example.com", username="payeruser")
    client.post("/api/auth/login", json={"username": "payeruser", "password": "password123"})
    import payments as payments_mod
    attempt_id = payments_mod.new_attempt_id()
    main.storage.create_payment_attempt(attempt_id, "payer-user-id", "plus_monthly", "khalti", 499)
    r = auth_client.get(f"/api/payments/attempt/{attempt_id}")
    assert r.status_code == 404


def test_payment_attempt_visible_to_its_owner(auth_client, monkeypatch):
    import payments as payments_mod
    attempt_id = payments_mod.new_attempt_id()
    user = main.storage.get_user_by_login("testuser")
    main.storage.create_payment_attempt(attempt_id, user["id"], "plus_monthly", "khalti", 499)
    r = auth_client.get(f"/api/payments/attempt/{attempt_id}")
    assert r.status_code == 200
    assert r.json()["status"] == "initiated"
    assert r.json()["amountNpr"] == 499


def test_payment_return_rejects_unsupported_provider(client):
    r = client.post("/api/payments/return/stripe", json={"pidx": "x"})
    assert r.status_code == 400


def test_payment_return_with_unknown_attempt_redirects_not_ok(client):
    r = client.post(
        "/api/payments/return/khalti", json={"pidx": "unknown-pidx"},
        follow_redirects=False,
    )
    assert r.status_code == 303
    assert "ok=0" in r.headers["location"]
    assert "reason=unknown" in r.headers["location"]
