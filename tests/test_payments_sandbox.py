"""Sandbox payment flows for Khalti and eSewa with mocked HTTP.

No real network calls or credentials are used. These tests lock down the
sandbox URLs, paisa conversion, signature generation and the mandatory
authoritative status check.
"""

import asyncio
import base64
import json

import pytest

import main
import payments


class _Response:
    def __init__(self, status_code=200, payload=None):
        self.status_code = status_code
        self._payload = payload or {}

    def json(self):
        return self._payload


class _Client:
    def __init__(self, post_response=None, get_response=None):
        self.post_response = post_response
        self.get_response = get_response
        self.post_calls = []
        self.get_calls = []

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        pass

    async def post(self, url, headers=None, json=None):
        self.post_calls.append({"url": url, "headers": headers or {}, "json": json or {}})
        return self.post_response or _Response()

    async def get(self, url, params=None, headers=None):
        self.get_calls.append({"url": url, "params": params or {}, "headers": headers or {}})
        return self.get_response or _Response()

    async def aclose(self):
        pass


@pytest.fixture
def sandbox_env(monkeypatch):
    monkeypatch.setenv("APP_BASE_URL", "http://localhost:8000")
    monkeypatch.setenv("KHALTI_SECRET_KEY", "test-khalti-key")
    monkeypatch.setenv("KHALTI_BASE_URL", "https://dev.khalti.com/api/v2/")
    monkeypatch.setenv("ESEWA_SECRET_KEY", "8gBm/:&EnhH.1/q")
    monkeypatch.setenv("ESEWA_PRODUCT_CODE", "EPAYTEST")
    monkeypatch.setenv("ESEWA_BASE_URL", "https://rc-epay.esewa.com.np/api/epay/main/v2/form")
    monkeypatch.setenv("ESEWA_STATUS_URL", "https://rc-epay.esewa.com.np/api/epay/transaction/status/")


def test_khalti_sandbox_initiate_uses_paisa_and_attempt_id(sandbox_env):
    client = _Client(post_response=_Response(200, {
        "pidx": "pidx-123", "payment_url": "https://dev.khalti.com/checkout/pidx-123",
    }))
    result = asyncio.run(payments.initiate("khalti", "pay_abc", "plus_monthly", client=client))

    call = client.post_calls[0]
    assert call["url"] == "https://dev.khalti.com/api/v2/epayment/initiate/"
    assert call["headers"]["Authorization"] == "Key test-khalti-key"
    assert call["json"]["amount"] == payments.PLANS["plus_monthly"]["price_npr"] * 100
    assert call["json"]["purchase_order_id"] == "pay_abc"
    assert result["checkout_url"].endswith("pidx-123")
    assert result["provider_ref"] == "pidx-123"


def test_khalti_sandbox_verify_checks_status_and_amount(sandbox_env):
    attempt = {"amount_npr": 499, "provider_ref": "pidx-123"}
    client = _Client(post_response=_Response(200, {
        "status": "Completed", "total_amount": 49900, "transaction_id": "txn-1",
    }))
    result = asyncio.run(payments.verify("khalti", attempt, {"pidx": "pidx-123"}, client=client))

    assert result.status == "paid"
    assert result.provider_ref == "txn-1"
    # Official contract: POST /epayment/lookup/ with a JSON body.
    call = client.post_calls[0]
    assert call["url"] == "https://dev.khalti.com/api/v2/epayment/lookup/"
    assert call["json"] == {"pidx": "pidx-123"}

    bad = _Client(post_response=_Response(200, {"status": "Completed", "total_amount": 100}))
    with pytest.raises(payments.PaymentVerificationFailed):
        asyncio.run(payments.verify("khalti", attempt, {"pidx": "pidx-123"}, client=bad))


def test_esewa_sandbox_initiate_signs_required_fields(sandbox_env):
    result = asyncio.run(payments.initiate("esewa", "pay_abc", "plus_yearly"))

    assert result["provider"] == "esewa"
    assert result["method"] == "form_post"
    fields = result["fields"]
    assert fields["product_code"] == "EPAYTEST"
    assert fields["transaction_uuid"] == "pay_abc"
    assert fields["total_amount"] == f"{payments.PLANS['plus_yearly']['price_npr']:.2f}"
    expected = payments._esewa_signature(fields["total_amount"], "pay_abc", "EPAYTEST")
    assert fields["signature"] == expected
    assert result["checkout_url"].startswith("https://rc-epay.esewa.com.np")


def test_esewa_sandbox_verify_decodes_callback_and_checks_status(sandbox_env):
    attempt = {"id": "pay_abc", "amount_npr": 499}
    payload = {
        "product_code": "EPAYTEST", "transaction_uuid": "pay_abc",
        "total_amount": "499.00", "status": "COMPLETE", "transaction_code": "esewa-txn",
    }
    encoded = base64.b64encode(json.dumps(payload).encode()).decode()
    status_body = {
        "product_code": "EPAYTEST", "transaction_uuid": "pay_abc",
        "total_amount": "499.0", "status": "COMPLETE",
    }
    client = _Client(get_response=_Response(200, status_body))
    result = asyncio.run(payments.verify("esewa", attempt, {"data": encoded}, client=client))

    assert result.status == "paid"
    assert result.provider_ref == "esewa-txn"
    assert client.get_calls[0]["url"] == "https://rc-epay.esewa.com.np/api/epay/transaction/status/"


def test_esewa_verify_rejects_when_status_api_says_not_complete(sandbox_env):
    """A forged COMPLETE callback must fail if the status API disagrees."""
    attempt = {"id": "pay_abc", "amount_npr": 499}
    payload = {
        "product_code": "EPAYTEST", "transaction_uuid": "pay_abc",
        "total_amount": "499.00", "status": "COMPLETE", "transaction_code": "forged",
    }
    encoded = base64.b64encode(json.dumps(payload).encode()).decode()
    client = _Client(get_response=_Response(200, {"status": "PENDING"}))
    with pytest.raises(payments.PaymentVerificationFailed):
        asyncio.run(payments.verify("esewa", attempt, {"data": encoded}, client=client))


def test_esewa_verify_rejects_status_amount_mismatch(sandbox_env):
    attempt = {"id": "pay_abc", "amount_npr": 499}
    payload = {
        "product_code": "EPAYTEST", "transaction_uuid": "pay_abc",
        "total_amount": "499.00", "status": "COMPLETE",
    }
    encoded = base64.b64encode(json.dumps(payload).encode()).decode()
    client = _Client(get_response=_Response(200, {
        "product_code": "EPAYTEST", "transaction_uuid": "pay_abc",
        "total_amount": "100.0", "status": "COMPLETE",
    }))
    with pytest.raises(payments.PaymentVerificationFailed):
        asyncio.run(payments.verify("esewa", attempt, {"data": encoded}, client=client))


def test_esewa_verify_rejects_status_uuid_mismatch(sandbox_env):
    attempt = {"id": "pay_abc", "amount_npr": 499}
    payload = {
        "product_code": "EPAYTEST", "transaction_uuid": "pay_abc",
        "total_amount": "499.00", "status": "COMPLETE",
    }
    encoded = base64.b64encode(json.dumps(payload).encode()).decode()
    client = _Client(get_response=_Response(200, {
        "product_code": "EPAYTEST", "transaction_uuid": "other-uuid",
        "total_amount": "499.0", "status": "COMPLETE",
    }))
    with pytest.raises(payments.PaymentVerificationFailed):
        asyncio.run(payments.verify("esewa", attempt, {"data": encoded}, client=client))


def test_esewa_verify_rejects_non_json_status_body(sandbox_env):
    """A garbled status-check body must fail verification, not crash or pass."""
    attempt = {"id": "pay_abc", "amount_npr": 499}
    payload = {
        "product_code": "EPAYTEST", "transaction_uuid": "pay_abc",
        "total_amount": "499.00", "status": "COMPLETE",
    }
    encoded = base64.b64encode(json.dumps(payload).encode()).decode()

    class _Broken(_Response):
        def json(self):
            raise ValueError("not json")

    client = _Client(get_response=_Broken(200))
    with pytest.raises(payments.PaymentVerificationFailed):
        asyncio.run(payments.verify("esewa", attempt, {"data": encoded}, client=client))


def test_esewa_verify_accepts_comma_formatted_amounts(sandbox_env):
    """eSewa formats larger NPR sums with thousands separators (e.g. NPR 3,999)."""
    attempt = {"id": "pay_yearly", "amount_npr": 3999}
    payload = {
        "product_code": "EPAYTEST", "transaction_uuid": "pay_yearly",
        "total_amount": "3,999.00", "status": "COMPLETE", "transaction_code": "esewa-txn",
    }
    encoded = base64.b64encode(json.dumps(payload).encode()).decode()
    status_body = {
        "product_code": "EPAYTEST", "transaction_uuid": "pay_yearly",
        "total_amount": "3,999.0", "status": "COMPLETE",
    }
    client = _Client(get_response=_Response(200, status_body))
    result = asyncio.run(payments.verify("esewa", attempt, {"data": encoded}, client=client))
    assert result.status == "paid"
    assert result.amount_npr == 3999


def test_khalti_verify_handles_null_amount(sandbox_env):
    attempt = {"amount_npr": 499, "provider_ref": "pidx-123"}
    client = _Client(post_response=_Response(200, {
        "status": "Completed", "total_amount": None, "transaction_id": "txn-1",
    }))
    with pytest.raises(payments.PaymentVerificationFailed):
        asyncio.run(payments.verify("khalti", attempt, {"pidx": "pidx-123"}, client=client))


def test_khalti_recheck_survives_malformed_lookup_body(sandbox_env):
    class _Broken(_Response):
        def json(self):
            raise ValueError("not json")

    attempt = {"id": "pay_abc", "amount_npr": 499, "provider_ref": "pidx-123"}
    client = _Client(post_response=_Broken(200))
    with pytest.raises(payments.PaymentIndeterminate):
        asyncio.run(payments.check_attempt("khalti", attempt, client=client))


def test_khalti_recheck_survives_null_amount(sandbox_env):
    attempt = {"id": "pay_abc", "amount_npr": 499, "provider_ref": "pidx-123"}
    client = _Client(post_response=_Response(200, {
        "status": "Completed", "total_amount": None, "transaction_id": "txn-1",
    }))
    with pytest.raises(payments.PaymentIndeterminate):
        asyncio.run(payments.check_attempt("khalti", attempt, client=client))


def test_reconcile_survives_one_bad_attempt(monkeypatch):
    """One malformed provider response must not abort the whole reconciliation pass."""
    storage = main.storage
    from tests.test_payments import _pending_attempt
    good_id = _pending_attempt(storage, "recon-good", "khalti", "pidx-good")
    _pending_attempt(storage, "recon-bad", "khalti", "pidx-bad")

    real_recheck = payments._khalti_recheck

    async def flaky_recheck(client, attempt):
        if attempt["provider_ref"] == "pidx-bad":
            raise RuntimeError("unexpected garbage")
        return await real_recheck(client, attempt)

    monkeypatch.setattr(payments, "_khalti_recheck", flaky_recheck)
    client = _Client(post_response=_Response(200, {
        "status": "Completed", "total_amount": 49900, "transaction_id": "txn-good",
    }))
    summary = asyncio.run(payments.reconcile_pending_attempts(storage, max_age_s=0, client=client))
    assert storage.get_payment_attempt(good_id)["status"] == "paid"


def test_esewa_verify_rejects_tampered_callback_signature(sandbox_env):
    """When the callback carries a signature, it must match the fields."""
    attempt = {"id": "pay_abc", "amount_npr": 499}
    payload = {
        "product_code": "EPAYTEST", "transaction_uuid": "pay_abc",
        "total_amount": "499.00", "status": "COMPLETE",
        "signed_field_names": "total_amount,transaction_uuid,product_code",
        "signature": "tampered-signature",
    }
    encoded = base64.b64encode(json.dumps(payload).encode()).decode()
    client = _Client(get_response=_Response(200, {
        "product_code": "EPAYTEST", "transaction_uuid": "pay_abc",
        "total_amount": "499.0", "status": "COMPLETE",
    }))
    with pytest.raises(payments.PaymentVerificationFailed):
        asyncio.run(payments.verify("esewa", attempt, {"data": encoded}, client=client))


def test_esewa_verify_accepts_valid_callback_signature(sandbox_env):
    attempt = {"id": "pay_abc", "amount_npr": 499}
    payload = {
        "product_code": "EPAYTEST", "transaction_uuid": "pay_abc",
        "total_amount": "499.00", "status": "COMPLETE", "transaction_code": "esewa-txn",
        "signed_field_names": "total_amount,transaction_uuid,product_code",
    }
    payload["signature"] = payments._esewa_signature("499.00", "pay_abc", "EPAYTEST")
    encoded = base64.b64encode(json.dumps(payload).encode()).decode()
    status_body = {
        "product_code": "EPAYTEST", "transaction_uuid": "pay_abc",
        "total_amount": "499.0", "status": "COMPLETE",
    }
    client = _Client(get_response=_Response(200, status_body))
    result = asyncio.run(payments.verify("esewa", attempt, {"data": encoded}, client=client))
    assert result.status == "paid"


def test_checkout_and_result_pages(client):
    r = client.get("/checkout")
    assert r.status_code == 200
    # Plans are embedded so the page renders even if the API call is blocked.
    assert "Allo Plus (monthly)" in r.text
    assert "__PLANS__" not in r.text
    result = client.get("/payment-result?attempt=pay_test")
    assert result.status_code == 200
    assert "Payment" in result.text


def test_paddle_sandbox_initiate(monkeypatch):
    monkeypatch.setenv("APP_BASE_URL", "http://localhost:8000")
    monkeypatch.setenv("PADDLE_API_KEY", "test-paddle-key")
    monkeypatch.setenv("PADDLE_PRICE_MONTHLY", "pri_monthly")
    monkeypatch.setenv("PADDLE_BASE_URL", "https://sandbox-api.paddle.com")
    client = _Client(post_response=_Response(201, {
        "data": {"id": "txn_1", "checkoutUrl": "https://sandbox-checkout.paddle.com/txn_1"},
    }))
    result = asyncio.run(payments.initiate("paddle", "pay_paddle", "plus_monthly", client=client))

    assert result["checkout_url"].endswith("txn_1")
    assert client.post_calls[0]["url"] == "https://sandbox-api.paddle.com/transactions"
    assert client.post_calls[0]["json"]["items"][0]["priceId"] == "pri_monthly"


def _create_attempt(auth_client, provider, monkeypatch):
    async def fake_initiate(provider, attempt_id, plan_id, client=None):
        return {
            "provider": provider, "method": "redirect",
            "checkout_url": f"https://dev.khalti.com/x/{attempt_id}", "provider_ref": "pidx-1",
        }

    monkeypatch.setattr(payments, "initiate", fake_initiate)
    created = auth_client.post("/api/payments/checkout", json={"plan_id": "plus_monthly", "provider": provider})
    assert created.status_code == 200
    return created.json()["attempt_id"]


def test_khalti_return_via_get_settles(sandbox_env, auth_client, monkeypatch):
    """Khalti's real callback is a browser GET with query params — it must settle."""
    attempt_id = _create_attempt(auth_client, "khalti", monkeypatch)

    async def fake_verify(provider, attempt, params, client=None):
        assert params.get("pidx") == "pidx-1"
        return payments.Verification("paid", "txn-1", 499)

    monkeypatch.setattr(payments, "verify", fake_verify)
    r = auth_client.get(
        f"/api/payments/return/khalti?pidx=pidx-1&purchase_order_id={attempt_id}",
        follow_redirects=False,
    )
    assert r.status_code == 303
    assert "ok=1" in r.headers["location"]
    assert auth_client.get(f"/api/payments/attempt/{attempt_id}").json()["status"] == "paid"


def test_esewa_return_via_get_query_param_settles(sandbox_env, auth_client, monkeypatch):
    """eSewa's real success redirect carries the payload as a ?data= query parameter."""
    attempt_id = _create_attempt(auth_client, "esewa", monkeypatch)
    payload = {
        "product_code": "EPAYTEST", "transaction_uuid": attempt_id,
        "total_amount": "499.00", "status": "COMPLETE", "transaction_code": "esewa-txn",
    }

    async def fake_verify(provider, attempt, params, client=None):
        assert attempt["id"] == attempt_id
        return payments.Verification("paid", "esewa-txn", 499)

    monkeypatch.setattr(payments, "verify", fake_verify)
    encoded = base64.b64encode(json.dumps(payload).encode()).decode()
    r = auth_client.get(f"/api/payments/return/esewa?data={encoded}", follow_redirects=False)
    assert r.status_code == 303
    assert "ok=1" in r.headers["location"]


def test_esewa_return_via_form_post_settles(sandbox_env, auth_client, monkeypatch):
    """Some eSewa integrations deliver the payload as a urlencoded form POST."""
    attempt_id = _create_attempt(auth_client, "esewa", monkeypatch)

    async def fake_verify(provider, attempt, params, client=None):
        assert attempt["id"] == attempt_id
        return payments.Verification("paid", "esewa-txn", 499)

    monkeypatch.setattr(payments, "verify", fake_verify)
    payload = {
        "product_code": "EPAYTEST", "transaction_uuid": attempt_id,
        "total_amount": "499.00", "status": "COMPLETE", "transaction_code": "esewa-txn",
    }
    encoded = base64.b64encode(json.dumps(payload).encode()).decode()
    r = auth_client.post(
        "/api/payments/return/esewa", content=f"data={encoded}",
        headers={"Content-Type": "application/x-www-form-urlencoded"}, follow_redirects=False,
    )
    assert r.status_code == 303
    assert "ok=1" in r.headers["location"]


def test_provider_return_graceful_on_indeterminate(sandbox_env, auth_client, monkeypatch):
    """A transient verification problem redirects with ok=0, never a 500."""
    attempt_id = _create_attempt(auth_client, "khalti", monkeypatch)

    async def fake_verify(provider, attempt, params, client=None):
        raise payments.PaymentIndeterminate("lookup hiccup")

    monkeypatch.setattr(payments, "verify", fake_verify)
    r = auth_client.post(
        "/api/payments/return/khalti",
        json={"pidx": "pidx-1", "purchase_order_id": attempt_id}, follow_redirects=False,
    )
    assert r.status_code == 303
    assert "ok=0" in r.headers["location"]


def test_checkout_endpoint_returns_sandbox_url(sandbox_env, auth_client, monkeypatch):
    async def fake_initiate(provider, attempt_id, plan_id, client=None):
        return {
            "provider": provider, "method": "redirect",
            "checkout_url": f"https://dev.khalti.com/checkout/{attempt_id}",
            "provider_ref": f"pidx-{attempt_id}",
        }

    monkeypatch.setattr(payments, "initiate", fake_initiate)
    r = auth_client.post("/api/payments/checkout", json={"plan_id": "plus_monthly", "provider": "khalti"})

    assert r.status_code == 200
    data = r.json()
    assert data["attempt_id"].startswith("pay_")
    assert "dev.khalti.com" in data["checkout_url"]
    status = auth_client.get(f"/api/payments/attempt/{data['attempt_id']}")
    assert status.json()["status"] == "pending"
