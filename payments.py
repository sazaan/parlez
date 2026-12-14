"""Payment gateway abstraction — Nepal first, international later.

Amounts are resolved server-side from PLANS; the browser never supplies a
price. Every provider requires an authoritative server-side status check after
the redirect. No gateway secret is ever sent to the client.

Pricing below was signed off by Sajjan (2026-12-14): monthly subscription only,
no annual plan. Disclose prices clearly at checkout before charging anyone.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import time
import uuid
from dataclasses import dataclass
import httpx


PLANS = {
    "free": {
        "name": "Free", "price_npr": 0, "duration_days": None,
        "features": ["A1–B2 practice paths", "AI tutor", "Flashcards", "Exam-style practice"],
    },
    "plus_monthly": {
        "name": "Allo Plus (monthly)", "price_npr": 499, "duration_days": 30,
        "features": ["More speaking practice", "Higher AI allowance", "Supports the platform"],
    },
    "plus_3mo": {
        "name": "Allo Plus (3 months)", "price_npr": 1299, "duration_days": 90,
        "features": ["Everything in monthly", "3 months for NPR 1,299 (≈ NPR 433/mo)", "Supports the platform"],
    },
}


class PaymentNotConfigured(RuntimeError):
    pass


class PaymentVerificationFailed(RuntimeError):
    pass


class PaymentIndeterminate(RuntimeError):
    """The provider could not confirm or deny the payment (transient) — retry later."""


@dataclass
class Verification:
    status: str  # paid | pending | failed
    provider_ref: str
    amount_npr: int


def new_attempt_id() -> str:
    return f"pay_{uuid.uuid4().hex[:20]}"


def _env(name: str, default: str = "") -> str:
    return os.getenv(name, default).strip()


def provider_configured(provider: str) -> bool:
    if provider == "khalti":
        return bool(_env("KHALTI_SECRET_KEY"))
    if provider == "esewa":
        return bool(_env("ESEWA_SECRET_KEY") and _env("ESEWA_PRODUCT_CODE"))
    if provider == "paddle":
        return bool(_env("PADDLE_API_KEY") and (
            _env("PADDLE_PRICE_MONTHLY") or _env("PADDLE_PRICE_3MO")
        ))
    return False


_PADDLE_PRICE_ENVS = {
    "plus_monthly": "PADDLE_PRICE_MONTHLY",
    "plus_3mo": "PADDLE_PRICE_3MO",
}


async def initiate(provider: str, attempt_id: str, plan_id: str, *, client=None) -> dict:
    """Return a checkout description for the static frontend."""
    plan = PLANS.get(plan_id)
    if not plan or plan["price_npr"] <= 0:
        raise ValueError("Unknown or free plan")
    if not provider_configured(provider):
        raise PaymentNotConfigured(f"{provider} is not configured on this deployment")

    owns_client = client is None
    client = client or httpx.AsyncClient(timeout=20.0)
    try:
        if provider == "khalti":
            return await _khalti_initiate(client, attempt_id, plan)
        if provider == "esewa":
            return _esewa_initiate(attempt_id, plan)
        if provider == "paddle":
            return await _paddle_initiate(client, attempt_id, plan_id)
        raise ValueError(f"Unsupported provider: {provider}")
    finally:
        if owns_client:
            await client.aclose()


async def _paddle_initiate(client, attempt_id, plan_id):
    """International Merchant-of-Record checkout (Paddle Billing).

    Paddle returns a hosted checkout URL; the webhook is handled by the same
    event-inbox pattern as the Nepal providers. Enable only with a sandbox key.
    """
    price_id = _env(_PADDLE_PRICE_ENVS.get(plan_id, ""))
    if not price_id:
        raise PaymentNotConfigured(f"No Paddle price configured for {plan_id}")
    base = _env("PADDLE_BASE_URL", "https://sandbox-api.paddle.com").rstrip("/")
    response = await client.post(
        f"{base}/transactions",
        headers={
            "Authorization": f"Bearer {_env('PADDLE_API_KEY')}",
            "Content-Type": "application/json",
        },
        json={
            "items": [{"priceId": price_id, "quantity": 1}],
            "successUrl": f"{_env('APP_BASE_URL', 'http://localhost:8000')}/payment-result?attempt={attempt_id}",
            "customData": {"attempt_id": attempt_id},
        },
    )
    if response.status_code not in (200, 201):
        raise PaymentVerificationFailed(f"Paddle initiation failed ({response.status_code})")
    data = response.json().get("data") or {}
    url = data.get("checkoutUrl") or data.get("checkout_url")
    if not url:
        raise PaymentVerificationFailed("Paddle returned no checkout URL")
    return {
        "provider": "paddle", "method": "redirect",
        "checkout_url": url, "provider_ref": data.get("id", attempt_id),
    }


async def _khalti_initiate(client, attempt_id, plan):
    base = _env("KHALTI_BASE_URL", "https://dev.khalti.com/api/v2/").rstrip("/")
    response = await client.post(
        f"{base}/epayment/initiate/",
        headers={"Authorization": f"Key {_env('KHALTI_SECRET_KEY')}", "Content-Type": "application/json"},
        json={
            "return_url": f"{_env('APP_BASE_URL', 'http://localhost:8000')}/api/payments/return/khalti",
            "website_url": _env("APP_BASE_URL", "http://localhost:8000"),
            "amount": plan["price_npr"] * 100,  # paisa
            "purchase_order_id": attempt_id,
            "purchase_order_name": plan["name"],
        },
    )
    if response.status_code != 200:
        raise PaymentVerificationFailed(f"Khalti initiation failed ({response.status_code})")
    data = response.json()
    return {
        "provider": "khalti",
        "method": "redirect",
        "checkout_url": data["payment_url"],
        "provider_ref": data.get("pidx"),
    }


def _esewa_callback_signature_ok(data: dict) -> bool:
    """Verify the callback's HMAC when the gateway includes one.

    Not every callback shape carries a signature; when it is absent the
    independent status-API cross-check below remains the grant authority.
    """
    signed = str(data.get("signed_field_names") or "")
    if not signed or "signature" not in data:
        return True
    fields = [field.strip() for field in signed.split(",") if field.strip()]
    message = ",".join(f"{field}={data.get(field, '')}" for field in fields)
    expected = base64.b64encode(
        hmac.new(_env("ESEWA_SECRET_KEY").encode(), message.encode(), hashlib.sha256).digest()
    ).decode()
    return hmac.compare_digest(expected, str(data["signature"]))


def _esewa_signature(total_amount: str, transaction_uuid: str, product_code: str) -> str:
    message = f"total_amount={total_amount},transaction_uuid={transaction_uuid},product_code={product_code}"
    digest = hmac.new(_env("ESEWA_SECRET_KEY").encode(), message.encode(), hashlib.sha256).digest()
    return base64.b64encode(digest).decode()


def _esewa_initiate(attempt_id, plan):
    base = _env("ESEWA_BASE_URL", "https://rc-epay.esewa.com.np/api/epay/main/v2/form").rstrip("/")
    amount = f"{plan['price_npr']:.2f}"
    product_code = _env("ESEWA_PRODUCT_CODE", "EPAYTEST")
    fields = {
        "amount": amount, "tax_amount": "0", "total_amount": amount,
        "transaction_uuid": attempt_id, "product_code": product_code,
        "product_service_charge": "0", "product_delivery_charge": "0",
        "success_url": f"{_env('APP_BASE_URL', 'http://localhost:8000')}/api/payments/return/esewa",
        "failure_url": f"{_env('APP_BASE_URL', 'http://localhost:8000')}/payment-result?ok=0",
        "signed_field_names": "total_amount,transaction_uuid,product_code",
    }
    fields["signature"] = _esewa_signature(amount, attempt_id, product_code)
    return {"provider": "esewa", "method": "form_post", "checkout_url": base, "fields": fields,
            "provider_ref": attempt_id}


async def verify(provider: str, attempt, params: dict, *, client=None) -> Verification:
    """Authoritative server-side verification. Browser callbacks are untrusted."""
    owns_client = client is None
    client = client or httpx.AsyncClient(timeout=20.0)
    try:
        if provider == "khalti":
            return await _khalti_verify(client, attempt, params)
        if provider == "esewa":
            return await _esewa_verify(client, attempt, params)
        raise ValueError(f"Unsupported provider: {provider}")
    finally:
        if owns_client:
            await client.aclose()


async def _khalti_verify(client, attempt, params):
    pidx = str(params.get("pidx") or attempt.get("provider_ref") or "")
    if not pidx:
        raise PaymentVerificationFailed("Missing pidx")
    data = await _khalti_lookup(client, pidx)
    try:
        total = int(data.get("total_amount") or 0)
    except (TypeError, ValueError) as exc:
        raise PaymentVerificationFailed("Khalti amount not numeric") from exc
    if data.get("status") != "Completed" or total != attempt["amount_npr"] * 100:
        raise PaymentVerificationFailed("Khalti payment not completed or amount mismatch")
    return Verification("paid", data.get("transaction_id", pidx), attempt["amount_npr"])


async def _khalti_lookup(client, pidx):
    """Khalti's documented lookup contract: POST with a JSON body."""
    base = _env("KHALTI_BASE_URL", "https://dev.khalti.com/api/v2/").rstrip("/")
    response = await client.post(
        f"{base}/epayment/lookup/",
        headers={"Authorization": f"Key {_env('KHALTI_SECRET_KEY')}", "Content-Type": "application/json"},
        json={"pidx": pidx},
    )
    if response.status_code != 200:
        raise PaymentVerificationFailed("Khalti lookup failed")
    return response.json()


def _parse_amount(value) -> float:
    """Parse a gateway amount; eSewa formats NPR 3,999 as '3,999.0'."""
    try:
        return float(str(value).replace(",", "").strip())
    except (TypeError, ValueError) as exc:
        raise PaymentVerificationFailed(f"Amount not numeric: {value!r}") from exc


def _validate_esewa_status(status, attempt, product_code, transaction_uuid):
    """Cross-check the independent status API against the expected payment.

    Definitive disagreement raises PaymentVerificationFailed; transient or
    malformed responses raise PaymentIndeterminate so reconciliation can retry.
    """
    if not isinstance(status, dict):
        raise PaymentIndeterminate("eSewa status check returned an unexpected body")
    if str(status.get("status", "")).upper() != "COMPLETE":
        raise PaymentVerificationFailed("eSewa status check did not confirm completion")
    if status.get("product_code") != product_code:
        raise PaymentVerificationFailed("eSewa status check product code mismatch")
    if status.get("transaction_uuid") != transaction_uuid:
        raise PaymentVerificationFailed("eSewa status check transaction mismatch")
    status_amount = _parse_amount(status.get("total_amount", 0))
    if abs(status_amount - attempt["amount_npr"]) > 0.01:
        raise PaymentVerificationFailed("eSewa status check amount mismatch")


async def _esewa_status_check(client, attempt):
    """Query eSewa's status API directly (no callback blob needed) — reconciliation path."""
    status_url = _env(
        "ESEWA_STATUS_URL",
        "https://rc-epay.esewa.com.np/api/epay/transaction/status/",
    ).rstrip("/")
    product_code = _env("ESEWA_PRODUCT_CODE", "EPAYTEST")
    total_amount = f"{attempt['amount_npr']:.2f}"
    response = await client.get(status_url, params={
        "product_code": product_code, "total_amount": total_amount,
        "transaction_uuid": attempt["id"],
    })
    if response.status_code != 200:
        raise PaymentIndeterminate(f"eSewa status check returned {response.status_code}")
    try:
        status = response.json()
    except ValueError as exc:
        raise PaymentIndeterminate("eSewa status check returned invalid JSON") from exc
    _validate_esewa_status(status, attempt, product_code, attempt["id"])
    return Verification("paid", status.get("ref_id", attempt["id"]), attempt["amount_npr"])


async def _esewa_verify(client, attempt, params):
    raw = params.get("data")
    if not raw:
        raise PaymentVerificationFailed("Missing eSewa data")
    try:
        data = json.loads(base64.b64decode(raw).decode())
    except (ValueError, UnicodeDecodeError):
        raise PaymentVerificationFailed("Invalid eSewa callback data")
    if data.get("product_code") != _env("ESEWA_PRODUCT_CODE", "EPAYTEST"):
        raise PaymentVerificationFailed("Product code mismatch")
    if not _esewa_callback_signature_ok(data):
        raise PaymentVerificationFailed("eSewa callback signature invalid")
    if data.get("transaction_uuid") != attempt["id"]:
        raise PaymentVerificationFailed("Transaction mismatch")
    if str(data.get("status", "")).upper() != "COMPLETE":
        raise PaymentVerificationFailed("eSewa payment not complete")
    if abs(_parse_amount(data.get("total_amount", 0)) - attempt["amount_npr"]) > 0.01:
        raise PaymentVerificationFailed("Amount mismatch")
    status_url = _env("ESEWA_STATUS_URL", "https://rc-epay.esewa.com.np/api/epay/transaction/status/")
    response = await client.get(status_url, params={
        "product_code": data["product_code"], "total_amount": data["total_amount"],
        "transaction_uuid": data["transaction_uuid"],
    })
    if response.status_code != 200:
        raise PaymentVerificationFailed("eSewa status check failed")
    # The callback (signature-verified above when present) is cross-checked
    # against this independent status response: every field must agree before
    # anything is granted. The status API is the grant authority.
    try:
        status = response.json()
    except ValueError as exc:
        raise PaymentVerificationFailed("eSewa status check returned invalid JSON") from exc
    _validate_esewa_status(status, attempt, data["product_code"], data["transaction_uuid"])
    return Verification("paid", data.get("transaction_code", attempt["id"]), attempt["amount_npr"])


def grant_from_attempt(storage, attempt, verification: Verification) -> dict:
    """Idempotently settle an attempt and update the entitlement.

    The whole settlement (event claim, attempt transition, entitlement write) is
    one transaction in storage.settle_payment, so a crash mid-grant rolls back
    and a retry simply succeeds — no paid-but-ungranted state is possible.
    """
    event_id = f"{attempt['provider']}:{verification.provider_ref}"
    plan = PLANS[attempt["plan_id"]]
    result = storage.settle_payment(
        event_id=event_id, provider=attempt["provider"], event_type="payment_completed",
        payload={"attempt_id": attempt["id"], "amount_npr": verification.amount_npr},
        attempt_id=attempt["id"], user_id=attempt["user_id"], plan_id=attempt["plan_id"],
        duration_days=plan.get("duration_days") or 30,
    )
    if result is None:
        return {"settled": False}
    return {"settled": True, "plan": attempt["plan_id"], "valid_until": result["valid_until"]}


def has_entitlement(entitlement: dict, feature: str) -> bool:
    """Single place for feature gating; free always includes the core lessons."""
    if entitlement.get("plan") == "free":
        return feature in {"lessons", "chat", "flashcards", "exam_style"}
    if entitlement.get("status") != "active":
        return False
    until = entitlement.get("valid_until")
    if until is not None and until < time.time():
        return False
    return True


async def check_attempt(provider: str, attempt: dict, *, client=None) -> Verification:
    """Authoritative provider-side status check that needs no callback blob.

    Used by reconciliation: it asks the gateway what happened to a pending
    payment instead of trusting the (possibly never-arriving) browser callback.
    """
    owns_client = client is None
    client = client or httpx.AsyncClient(timeout=20.0)
    try:
        if provider == "khalti":
            return await _khalti_recheck(client, attempt)
        if provider == "esewa":
            return await _esewa_status_check(client, attempt)
        raise ValueError(f"Unsupported provider: {provider}")
    finally:
        if owns_client:
            await client.aclose()


async def _khalti_recheck(client, attempt):
    pidx = str(attempt.get("provider_ref") or "")
    if not pidx:
        raise PaymentVerificationFailed("Missing pidx")
    response = await client.post(
        f"{_env('KHALTI_BASE_URL', 'https://dev.khalti.com/api/v2/').rstrip('/')}/epayment/lookup/",
        headers={"Authorization": f"Key {_env('KHALTI_SECRET_KEY')}", "Content-Type": "application/json"},
        json={"pidx": pidx},
    )
    if response.status_code != 200:
        raise PaymentIndeterminate(f"Khalti lookup returned {response.status_code}")
    try:
        data = response.json()
        if not isinstance(data, dict):
            raise ValueError("not a dict")
    except ValueError as exc:
        raise PaymentIndeterminate("Khalti lookup returned invalid JSON") from exc
    try:
        raw_total = data.get("total_amount")
        if raw_total is None:
            raise ValueError("amount missing")
        total = int(raw_total)
    except (TypeError, ValueError) as exc:
        raise PaymentIndeterminate("Khalti lookup amount not numeric") from exc
    status = str(data.get("status", ""))
    if status == "Completed":
        if total != attempt["amount_npr"] * 100:
            raise PaymentVerificationFailed("Khalti amount mismatch on recheck")
        return Verification("paid", data.get("transaction_id", pidx), attempt["amount_npr"])
    if status in {"Expired", "Error"}:
        raise PaymentVerificationFailed(f"Khalti payment {status.lower()} on recheck")
    # Not Found, Pending, user's browser still in the flow — nothing definitive.
    raise PaymentIndeterminate(f"Khalti status {status or 'unknown'} on recheck")


async def reconcile_pending_attempts(storage, *, max_age_s: float = 900, client=None) -> dict:
    """Re-check stale pending attempts against the gateways and settle or fail them.

    Settles through the same idempotent grant path as live callbacks. Attempts the
    gateways cannot confirm (transient errors, still pending) stay pending for the
    next pass; only definitive negatives are marked failed.
    """
    stale = storage.list_payment_attempts(status="pending", older_than=time.time() - max_age_s)
    summary = {"checked": len(stale), "settled": 0, "failed": 0}
    owns_client = client is None
    client = client or httpx.AsyncClient(timeout=20.0)
    try:
        for attempt in stale:
            try:
                verification = await check_attempt(attempt["provider"], attempt, client=client)
            except PaymentVerificationFailed:
                if storage.mark_attempt_failed(attempt["id"]):
                    summary["failed"] += 1
                continue
            except (PaymentIndeterminate, httpx.HTTPError):
                continue
            except Exception:
                # Unexpected provider garbage must never abort the whole pass;
                # leave this attempt pending for the next reconcile run.
                continue
            if verification.status == "paid" and grant_from_attempt(storage, attempt, verification)["settled"]:
                summary["settled"] += 1
    finally:
        if owns_client:
            await client.aclose()
    return summary
